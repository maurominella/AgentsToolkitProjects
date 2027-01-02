# A365 Observability — best-effort instrumentation (verify against official sample)
# A365 auth mode: S2S — telemetry uses an app-only token on the S2S route.

import os
from collections.abc import Awaitable, Callable

from agent_framework import ChatContext, ChatMiddleware, FunctionInvocationContext, FunctionMiddleware
from microsoft.opentelemetry.a365.core import (
    ExecuteToolScope,
    InferenceCallDetails,
    InferenceOperationType,
    InferenceScope,
    Request,
    ToolCallDetails,
)

from observability.obs_context import SENSITIVE_DATA_ENABLED, agent_details


class Agent365InferenceMiddleware(ChatMiddleware):
    async def process(
        self,
        context: ChatContext,
        call_next: Callable[[], Awaitable[None]],
    ) -> None:
        request = Request(
            content=[str(message) for message in context.messages] if SENSITIVE_DATA_ENABLED else None,
        )
        details = InferenceCallDetails(
            operationName=InferenceOperationType.CHAT,
            model=os.environ.get("AZURE_OPENAI_CHAT_MODEL", "unknown"),
            providerName="azure-openai",
        )
        with InferenceScope.start(request, details, agent_details):
            await call_next()


class Agent365ToolMiddleware(FunctionMiddleware):
    async def process(
        self,
        context: FunctionInvocationContext,
        call_next: Callable[[], Awaitable[None]],
    ) -> None:
        details = ToolCallDetails(
            tool_name=context.function.name,
            arguments=str(context.arguments) if SENSITIVE_DATA_ENABLED else None,
            tool_type="function",
        )
        with ExecuteToolScope.start(Request(), details, agent_details) as scope:
            await call_next()
            if SENSITIVE_DATA_ENABLED and context.result is not None:
                scope.record_response(str(context.result))
