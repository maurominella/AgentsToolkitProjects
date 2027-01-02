# A365 Observability — best-effort instrumentation (verify against official sample)

import os

from microsoft.opentelemetry.a365.core import AgentDetails, CallerDetails, UserDetails


def _env_enabled(name: str) -> bool:
    return os.environ.get(name, "false").lower() == "true"


TENANT_ID = os.environ.get("AGENT365OBSERVABILITY__TENANTID", "")
AGENT_ID = os.environ.get("AGENT365OBSERVABILITY__AGENTID") or os.environ.get("AGENT_ID", "")
BLUEPRINT_ID = os.environ.get("AGENT365OBSERVABILITY__AGENTBLUEPRINTID", "")
AGENT_NAME = os.environ.get("AGENT365OBSERVABILITY__AGENTNAME", "")
SENSITIVE_DATA_ENABLED = _env_enabled("ENABLE_SENSITIVE_DATA")
A365_EXPORTER_ENABLED = _env_enabled("ENABLE_A365_OBSERVABILITY_EXPORTER")

agent_details = AgentDetails(
    agent_id=AGENT_ID,
    agent_name=AGENT_NAME,
    agent_description=os.environ.get("AGENT365OBSERVABILITY__AGENTDESCRIPTION", ""),
    agent_blueprint_id=BLUEPRINT_ID,
    tenant_id=TENANT_ID,
)

caller_details = CallerDetails(
    user_details=UserDetails(
        user_id=os.environ.get("AGENT365_SPONSOR_USER_ID") or BLUEPRINT_ID,
        user_email=os.environ.get("AGENT365_SPONSOR_USER_EMAIL", ""),
        user_name=os.environ.get("AGENT365_SPONSOR_USER_NAME") or AGENT_NAME,
    ),
)
