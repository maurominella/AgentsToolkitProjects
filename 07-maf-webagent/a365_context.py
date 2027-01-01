"""Identity and caller details that Agent 365 requires on the spans of an agent run."""
import os
import socket
import uuid

from microsoft.opentelemetry.a365.core import BaggageBuilder

AGENT_ID = os.environ.get("AGENT365OBSERVABILITY__AGENTID")  # the agent identity, NOT the blueprint


def agent365_context(agent_name: str, client_ip: str | None, port: int):
    """Context manager: the spans of the agent started inside it get these attributes."""
    def setting(name: str) -> str | None:
        return os.environ.get(f"AGENT365OBSERVABILITY__{name}")

    return (
        BaggageBuilder()
        .tenant_id(setting("TENANTID"))
        .agent_id(AGENT_ID)
        .agent_name(agent_name)
        .agent_blueprint_id(setting("AGENTBLUEPRINTID"))
        # The web page has no login: the caller is the sponsor, not who asks the question.
        .user_id(setting("SPONSORID"))
        .user_name(setting("SPONSORNAME"))
        .user_email(setting("SPONSOREMAIL"))
        .user_client_ip(client_ip or "0.0.0.0")
        .conversation_id(str(uuid.uuid4()))  # no chat history: every question is a conversation
        .channel_name("web")
        .invoke_agent_server(socket.gethostname(), port)
        .build()
    )
