"""App-only (S2S) token used to export telemetry to Agent 365.

blueprint + secret --> assertion (fmi_path = agent ID) --> token of the agent identity
"""
import json
import logging
import os
import urllib.error
import urllib.parse
import urllib.request
from functools import lru_cache

from azure.identity import ClientAssertionCredential
from opentelemetry.instrumentation.utils import suppress_instrumentation

OBSERVABILITY_SCOPE = "api://9b975845-388f-4429-889e-eab1ef63949c/.default"
ASSERTION_SCOPE = "api://AzureADTokenExchange/.default"

logger = logging.getLogger(__name__)


def _get_assertion(tenant_id: str, agent_id: str) -> str:
    # Direct POST: MSAL for Python does not properly support fmi_path.
    body = urllib.parse.urlencode({
        "grant_type": "client_credentials",
        "client_id": os.environ["AGENT365OBSERVABILITY__CLIENTID"],  # the blueprint
        "client_secret": os.environ["AGENT365OBSERVABILITY__CLIENTSECRET"],
        "scope": ASSERTION_SCOPE,
        "fmi_path": agent_id,
    }).encode()
    url = f"https://login.microsoftonline.com/{tenant_id}/oauth2/v2.0/token"
    try:
        with urllib.request.urlopen(url, data=body, timeout=10) as response:
            return json.load(response)["access_token"]
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"HTTP {error.code}: {error.read().decode(errors='replace')}") from None


@lru_cache
def _get_credential(tenant_id: str, agent_id: str) -> ClientAssertionCredential:
    # The credential caches the token and renews it when needed.
    return ClientAssertionCredential(
        tenant_id, agent_id, func=lambda: _get_assertion(tenant_id, agent_id)
    )


def get_token(agent_id: str, tenant_id: str) -> str | None:
    """Token resolver for use_microsoft_opentelemetry(a365_token_resolver=...).

    Returns None on failure: a telemetry problem must not affect the agent.
    """
    try:
        with suppress_instrumentation():  # keep these calls out of the telemetry
            return _get_credential(tenant_id, agent_id).get_token(OBSERVABILITY_SCOPE).token
    except Exception as error:
        logger.error("Agent 365 token request failed for agent %s: %s", agent_id, error)
        return None
