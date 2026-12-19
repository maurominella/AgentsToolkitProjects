import json
import os
import sys
import traceback
from dotenv import load_dotenv

from microsoft_agents.hosting.core import (
    AgentApplication,
    TurnState,
    TurnContext,
    MemoryStorage,
)
from microsoft_agents.activity import (
    load_configuration_from_env,
    ActivityTypes,
)
from microsoft_agents.hosting.aiohttp import CloudAdapter
from microsoft_agents.authentication.msal import MsalConnectionManager
import httpx
from a2a.client import A2ACardResolver
from agent_framework.a2a import A2AAgent
from azure.identity.aio import AzureCliCredential

from config import Config

load_dotenv()

# Load configuration
config = Config(os.environ)
agents_sdk_config = load_configuration_from_env(os.environ)

# Client of the remote A2A agent (05-maf-py-a2a/a2a-maf-server.py), created on the
# first message and then reused.
_a2a_agent: A2AAgent | None = None


class BearerTokenAuth(httpx.Auth):
    """Adds an Entra ID access token to every request (the credential caches and renews it)."""

    def __init__(self, credential, scopes: list[str]):
        self.credential = credential
        self.scopes = scopes

    async def async_auth_flow(self, request):
        token = await self.credential.get_token(*self.scopes)
        request.headers["Authorization"] = f"Bearer {token.token}"
        yield request


async def get_a2a_agent() -> A2AAgent:
    """Return the A2A client, built from the remote agent's real Agent Card.

    With url= only, A2AAgent uses a minimal card with capabilities.streaming=false
    and never streams, even if the remote agent supports it.
    When the card requires a bearer token (security_requirements), every call carries
    an Entra ID token of the `az login` user.
    """
    global _a2a_agent
    if _a2a_agent is None:
        async with httpx.AsyncClient() as http_client:
            agent_card = await A2ACardResolver(http_client, config.a2a_agent_url).get_agent_card()

        # AzureCliCredential works per resource: "<resource>/.default" returns a token
        # with all the consented scopes of that API (e.g. a2a_access)
        required = [s for req in agent_card.security_requirements for lst in req.schemes.values() for s in lst.list]
        scopes = sorted({s.rsplit("/", 1)[0] + "/.default" for s in required})
        http_client = httpx.AsyncClient(
            auth=BearerTokenAuth(AzureCliCredential(), scopes) if scopes else None,
            timeout=httpx.Timeout(10.0, read=60.0),
        )
        _a2a_agent = A2AAgent(name="A2AAgentClient", agent_card=agent_card, http_client=http_client)
    return _a2a_agent


def is_supports_files_enabled():
    candidates = [
        os.path.join(os.getcwd(), "appPackage", "manifest.json"),
        os.path.join(os.path.dirname(__file__), "..", "appPackage", "manifest.json"),
        os.path.join(os.path.dirname(__file__), "..", "..", "appPackage", "manifest.json"),
    ]
    for manifest_path in candidates:
        if os.path.exists(manifest_path):
            try:
                with open(manifest_path, "r", encoding="utf-8") as f:
                    manifest = json.load(f)
                bots = manifest.get("bots", [])
                if isinstance(bots, list):
                    return any(bot.get("supportsFiles") is True for bot in bots)
            except (json.JSONDecodeError, OSError):
                continue
    return False


# Define storage and application
storage = MemoryStorage()
connection_manager = MsalConnectionManager(**agents_sdk_config)
adapter = CloudAdapter(connection_manager=connection_manager)

agent_app = AgentApplication[TurnState](
    storage=storage,
    adapter=adapter,
    connection_manager=connection_manager,
    **agents_sdk_config
)

_supports_files_warning = (
    '⚠️ Notice: The "supportsFiles" option is currently enabled in the app manifest, '
    "but file attachment handling is not a supported feature for Custom Engine Agents at this time. "
    "Please refer to the known issues documentation for more details: "
    "https://learn.microsoft.com/en-us/microsoft-365/copilot/extensibility/known-issues#custom-engine-agents"
    if is_supports_files_enabled()
    else ""
)
_supports_files_warned = False


@agent_app.conversation_update("membersAdded")
async def on_members_added(context: TurnContext, _state: TurnState):
    global _supports_files_warned
    await context.send_activity("Hi there! I'm an agent to chat with you.")
    if _supports_files_warning and not _supports_files_warned:
        _supports_files_warned = True
        await context.send_activity(_supports_files_warning)


# Listen for ANY message to be received. MUST BE AFTER ANY OTHER MESSAGE HANDLERS
@agent_app.activity(ActivityTypes.message)
async def on_message(context: TurnContext, _state: TurnState):
    global _supports_files_warned
    if _supports_files_warning and not _supports_files_warned:
        _supports_files_warned = True
        await context.send_activity(_supports_files_warning)
    if config.enable_streaming:
        await reply_streaming(context, context.activity.text)
    else:
        await reply_single_message(context, context.activity.text)


async def reply_single_message(context: TurnContext, question: str):
    """No streaming: wait for the A2A agent's whole answer, then send one message."""
    a2a_agent = await get_a2a_agent()
    response = await a2a_agent.run(question)
    await context.send_activity(response.text)


async def reply_streaming(context: TurnContext, question: str):
    """Streaming: forward each A2A update to the M365 Agents SDK StreamingResponse.

    StreamingResponse handles the channel side: in Teams/Copilot it sends typing
    activities with the partial text (throttled), then the final message; on channels
    without streaming support it buffers the chunks and sends a single message.
    If the A2A agent does not support streaming (Agent Card capabilities.streaming=false),
    its whole answer arrives as a single update.
    """
    streaming_response = context.streaming_response
    streaming_response.set_generated_by_ai_label(True)
    streaming_response.queue_informative_update("Asking the A2A agent...")

    try:
        a2a_agent = await get_a2a_agent()
        async for update in a2a_agent.run(question, stream=True):
            if update.text:
                streaming_response.queue_text_chunk(update.text)
                print(update.text)
    finally:
        await streaming_response.end_stream()


@agent_app.error
async def on_error(context: TurnContext, error: Exception):
    # This check writes out errors to console log .vs. app insights.
    # NOTE: In production environment, you should consider logging this to Azure
    #       application insights.
    print(f"\n [on_turn_error] unhandled error: {error}", file=sys.stderr)
    traceback.print_exc()

    # Send a message to the user
    await context.send_activity("The agent encountered an error or bug.")
