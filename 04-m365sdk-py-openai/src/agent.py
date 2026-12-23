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
from openai import AsyncAzureOpenAI
from azure.identity.aio import AzureCliCredential, ManagedIdentityCredential, get_bearer_token_provider

from config import Config

load_dotenv()

# Load configuration
config = Config(os.environ)
agents_sdk_config = load_configuration_from_env(os.environ)

# specifically for Azure OpenAI integrated authentication - START
# Azure OpenAI authentication, selected by AZURE_OPENAI_AUTH_TYPE:
# - api_key: AZURE_OPENAI_API_KEY (template default);
# - entra_id: the bot's user-assigned managed identity on Azure,
#   the `az login` user locally.
if config.azure_openai_auth_type == "api_key":
    auth = {"api_key": config.azure_openai_api_key}
else:
    credential = (
        ManagedIdentityCredential(client_id=config.managed_identity_client_id)
        if config.running_on_azure
        else AzureCliCredential()
    )
    auth = {
        "azure_ad_token_provider": get_bearer_token_provider(
            credential, "https://cognitiveservices.azure.com/.default"
        )
    }

# Async client: it does not block the aiohttp event loop while waiting for the model
client = AsyncAzureOpenAI(
    api_version="2025-04-01-preview",
    azure_endpoint=config.azure_openai_endpoint,
    azure_deployment=config.azure_openai_deployment_name,
    **auth,
)
# specifically for Azure OpenAI integrated authentication - END

system_prompt = "You are an AI agent that can chat with users."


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
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": context.activity.text},
    ]

    if config.enable_streaming:
        await reply_streaming(context, messages)
    else:
        await reply_single_message(context, messages)


async def reply_single_message(context: TurnContext, messages: list[dict]):
    """No streaming: wait for the whole completion, then send one message."""
    result = await client.chat.completions.create(messages=messages, model="")

    answer = ""
    for choice in result.choices:
        answer += choice.message.content or ""

    await context.send_activity(answer)


async def reply_streaming(context: TurnContext, messages: list[dict]):
    """Streaming: forward each OpenAI chunk to the M365 Agents SDK StreamingResponse.

    StreamingResponse handles the channel side: in Teams/Copilot it sends typing
    activities with the partial text (throttled), then the final message; on channels
    without streaming support it buffers the chunks and sends a single message.
    """
    streaming_response = context.streaming_response
    streaming_response.set_generated_by_ai_label(True)
    streaming_response.queue_informative_update("Thinking...")

    try:
        stream = await client.chat.completions.create(
            messages=messages, model="", stream=True
        )
        async for chunk in stream:
            # Azure sends chunks without choices (e.g. content filter results)
            if chunk.choices and chunk.choices[0].delta.content:
                streaming_response.queue_text_chunk(chunk.choices[0].delta.content)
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
