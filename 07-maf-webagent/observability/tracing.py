# A365 Observability — best-effort instrumentation (verify against official sample)
"""Agent 365 tracing: one invoke_agent span per question, with its chat and execute_tool children."""
import asyncio
import logging
import os
from collections.abc import Iterator
from contextlib import asynccontextmanager, contextmanager
from uuid import uuid4

from agent_framework import ChatContext, FunctionInvocationContext, Message, chat_middleware, function_middleware
from agent_framework.observability import disable_instrumentation
from dotenv import load_dotenv
from microsoft.opentelemetry import use_microsoft_opentelemetry
from microsoft.opentelemetry.a365.core import (
    AgentDetails,
    BaggageBuilder,
    CallerDetails,
    Channel,
    ExecuteToolScope,
    InferenceCallDetails,
    InferenceOperationType,
    InferenceScope,
    InvokeAgentScope,
    InvokeAgentScopeDetails,
    Request,
    ToolCallDetails,
    UserDetails,
)
from microsoft.opentelemetry.a365.core.models.messages import (
    ChatMessage,
    InputMessages,
    MessageRole,
    OutputMessage,
    OutputMessages,
    TextPart,
    ToolCallRequestPart,
    ToolCallResponsePart,
)
from opentelemetry import trace

from observability import token_cache
from observability.observability_token_service import acquire_initial_token, run_token_service
from web_auth import User

load_dotenv()

logger = logging.getLogger(__name__)


def _setting(name: str) -> str:
    """Setting written to .env by `a365 setup all`."""
    return os.environ.get(f"AGENT365OBSERVABILITY__{name}", "")


AGENT = AgentDetails(
    agent_id=_setting("AGENTID"),
    agent_name=_setting("AGENTNAME"),
    agent_description=_setting("AGENTDESCRIPTION"),
    agent_blueprint_id=_setting("AGENTBLUEPRINTID"),
    tenant_id=_setting("TENANTID"),
)
CREDENTIALS = {
    "tenant_id": _setting("TENANTID"),
    "agent_id": _setting("AGENTID"),
    "client_id": _setting("CLIENTID"),
    "client_secret": _setting("CLIENTSECRET"),
    "use_managed_identity": _setting("USEMANAGEDIDENTITY").lower() == "true",
}
EXPORT = os.environ.get("ENABLE_A365_OBSERVABILITY_EXPORTER", "").lower() == "true"


def configure(**kwargs) -> None:
    """Set up tracing. Unless the exporter is enabled in .env, no span leaves the process."""
    # Agent Framework's own spans carry a random agent ID and would duplicate the scopes below.
    disable_instrumentation()
    use_microsoft_opentelemetry(
        enable_a365=True,
        a365_enable_observability_exporter=EXPORT,
        a365_use_s2s_endpoint=True,
        a365_token_resolver=token_cache.get_cached_token,
        # Spans contain the questions and answers: do not keep undelivered ones on disk.
        a365_exporter_disable_offline_storage=True,
        instrumentation_options={"agent_framework": {"enabled": False}},
        **kwargs,
    )


@asynccontextmanager
async def lifespan(_app):
    """FastAPI lifespan: keeps the export token fresh and flushes the spans on shutdown."""
    if not EXPORT:
        yield
        return
    try:
        await acquire_initial_token(**CREDENTIALS)
    except Exception:
        logger.warning("Initial observability token not acquired; retrying in the background.", exc_info=True)
    task = asyncio.create_task(run_token_service(**CREDENTIALS))
    try:
        yield
    finally:
        task.cancel()
        await asyncio.to_thread(trace.get_tracer_provider().force_flush)


@contextmanager
def agent_turn(question: str, user: User) -> Iterator[tuple[InvokeAgentScope, list]]:
    """Trace one question. Yields the scope and the middleware that traces its model and tool calls."""
    caller = UserDetails(user_id=user.id, user_name=user.name, user_email=user.email)
    # Each question is independent, so it is its own conversation.
    request = Request(content=question, conversation_id=str(uuid4()), channel=Channel(name="web"))
    with (
        BaggageBuilder().tenant_id(AGENT.tenant_id).agent_id(AGENT.agent_id).build(),
        InvokeAgentScope.start(
            request, InvokeAgentScopeDetails(), AGENT, CallerDetails(user_details=caller)
        ) as scope,
    ):
        yield scope, _middleware(request, caller)


def _middleware(turn: Request, caller: UserDetails) -> list:
    # Same conversation and channel as the turn, without its content: each call records its own.
    request = Request(conversation_id=turn.conversation_id, channel=turn.channel)

    @chat_middleware
    async def trace_chat(context: ChatContext, call_next):
        details = InferenceCallDetails(
            operationName=InferenceOperationType.CHAT,
            model=(context.options or {}).get("model") or getattr(context.client, "model", None) or "unknown",
            providerName="azure.ai.openai",
        )
        with InferenceScope.start(request, details, AGENT, caller) as scope:
            scope.record_input_messages(
                InputMessages([ChatMessage(MessageRole(m.role), _parts(m)) for m in context.messages])
            )
            await call_next()
            response = context.result
            usage = response.usage_details or {}
            scope.record_output_messages(
                OutputMessages(
                    [
                        OutputMessage(MessageRole(m.role), _parts(m), finish_reason=response.finish_reason)
                        for m in response.messages
                    ]
                )
            )
            scope.record_response_model(response.model)
            scope.record_input_tokens(usage.get("input_token_count"))
            scope.record_output_tokens(usage.get("output_token_count"))
            if response.finish_reason:
                scope.record_finish_reasons([response.finish_reason])

    @function_middleware
    async def trace_tool(context: FunctionInvocationContext, call_next):
        details = ToolCallDetails(
            tool_name=context.function.name,
            arguments=dict(context.arguments),
            tool_call_id=context.metadata.get("call_id"),
            description=context.function.description,
            tool_type="function",
        )
        with ExecuteToolScope.start(request, details, AGENT, caller) as scope:
            await call_next()
            scope.record_response(_text(context.result))

    return [trace_chat, trace_tool]


def _parts(message: Message) -> list:
    parts = []
    for content in message.contents:
        if content.type == "text":
            parts.append(TextPart(content.text))
        elif content.type == "function_call":
            parts.append(ToolCallRequestPart(content.name, content.call_id, content.arguments))
        elif content.type == "function_result":
            parts.append(ToolCallResponsePart(content.call_id, _text(content.result)))
    return parts


def _text(result) -> str:
    if isinstance(result, list):
        return "\n".join(getattr(item, "text", None) or str(item) for item in result)
    return str(result)
