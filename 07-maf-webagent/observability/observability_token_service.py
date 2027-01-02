# A365 Observability — best-effort instrumentation (verify against official sample)
# A365 auth mode: S2S — FMI 3-hop chain (direct HTTP POST + MSAL).

import asyncio
import logging
import os
from datetime import timedelta

import httpx
import msal

from observability import token_cache
from observability.obs_context import A365_EXPORTER_ENABLED, AGENT_ID, TENANT_ID

logger = logging.getLogger(__name__)

FMI_SCOPE = "api://AzureADTokenExchange/.default"
OBSERVABILITY_SCOPES = ["api://9b975845-388f-4429-889e-eab1ef63949c/.default"]
REFRESH_INTERVAL_SECONDS = 50 * 60

BLUEPRINT_CLIENT_ID = (
    os.environ.get("AGENT365OBSERVABILITY__CLIENTID")
    or os.environ.get("CONNECTIONS__SERVICE_CONNECTION__SETTINGS__CLIENTID", "")
)
BLUEPRINT_CLIENT_SECRET = (
    os.environ.get("AGENT365OBSERVABILITY__CLIENTSECRET")
    or os.environ.get("CONNECTIONS__SERVICE_CONNECTION__SETTINGS__CLIENTSECRET", "")
)
USE_MANAGED_IDENTITY = os.environ.get("AGENT365_USE_MANAGED_IDENTITY", "false").lower() == "true"


def is_configured() -> bool:
    if not A365_EXPORTER_ENABLED or not all((TENANT_ID, AGENT_ID, BLUEPRINT_CLIENT_ID)):
        return False
    return USE_MANAGED_IDENTITY or bool(BLUEPRINT_CLIENT_SECRET)


async def acquire_initial_token() -> None:
    await _acquire_and_register_token()


async def run_token_service() -> None:
    logger.info("Observability token service started (managed identity=%s).", USE_MANAGED_IDENTITY)
    while True:
        try:
            await _acquire_and_register_token()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.warning(
                "Failed to acquire the Agent 365 observability token; retrying in %d seconds.",
                REFRESH_INTERVAL_SECONDS,
                exc_info=True,
            )
        await asyncio.sleep(REFRESH_INTERVAL_SECONDS)


async def _acquire_and_register_token() -> None:
    authority = f"https://login.microsoftonline.com/{TENANT_ID}"
    token_url = f"{authority}/oauth2/v2.0/token"

    if USE_MANAGED_IDENTITY:
        t1_token = await _acquire_t1_via_msi(token_url)
    else:
        t1_token = await _acquire_t1_via_client_secret(token_url)

    identity_app = msal.ConfidentialClientApplication(
        client_id=AGENT_ID,
        client_credential={"client_assertion": t1_token},
        authority=authority,
    )
    result = identity_app.acquire_token_for_client(scopes=OBSERVABILITY_SCOPES)
    if "access_token" not in result:
        raise RuntimeError(
            f"Failed to acquire the Agent 365 observability token: "
            f"{result.get('error_description', result)}"
        )

    token_cache.cache_token(
        AGENT_ID,
        TENANT_ID,
        result["access_token"],
        expires_in=timedelta(minutes=55),
    )
    logger.info("Agent 365 observability token registered for agent %s.", AGENT_ID)


async def _acquire_t1_via_msi(token_url: str) -> str:
    from azure.identity.aio import ManagedIdentityCredential

    async with ManagedIdentityCredential() as credential:
        msi_token = await credential.get_token("api://AzureADTokenExchange")

    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            token_url,
            data={
                "grant_type": "client_credentials",
                "client_id": BLUEPRINT_CLIENT_ID,
                "client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer",
                "client_assertion": msi_token.token,
                "scope": FMI_SCOPE,
                "fmi_path": AGENT_ID,
            },
        )
        response.raise_for_status()
        result = response.json()

    if "access_token" not in result:
        raise RuntimeError(f"FMI token exchange via managed identity failed: {result}")
    return result["access_token"]


async def _acquire_t1_via_client_secret(token_url: str) -> str:
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            token_url,
            data={
                "grant_type": "client_credentials",
                "client_id": BLUEPRINT_CLIENT_ID,
                "client_secret": BLUEPRINT_CLIENT_SECRET,
                "scope": FMI_SCOPE,
                "fmi_path": AGENT_ID,
            },
        )
        response.raise_for_status()
        result = response.json()

    if "access_token" not in result:
        raise RuntimeError(f"FMI token exchange via client secret failed: {result}")
    return result["access_token"]
