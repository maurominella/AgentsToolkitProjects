# A365 Observability — best-effort instrumentation (verify against official sample)
"""App-only token for the Agent 365 Observability API (auth mode: S2S).

Hop 1+2: blueprint (client secret or managed identity) -> token for the agent identity (fmi_path)
Hop 3:   agent identity, with that token as assertion  -> Observability API token
"""
import asyncio
import logging
from datetime import timedelta

import httpx
import msal
from azure.identity.aio import ManagedIdentityCredential

from observability import token_cache

logger = logging.getLogger(__name__)

FMI_SCOPE = "api://AzureADTokenExchange/.default"
OBSERVABILITY_SCOPES = ["api://9b975845-388f-4429-889e-eab1ef63949c/.default"]
REFRESH_SECONDS = 50 * 60
RETRY_SECONDS = 60


async def acquire_initial_token(**credentials) -> None:
    """Warm the cache before the first request."""
    await _acquire_and_cache_token(**credentials)


async def run_token_service(**credentials) -> None:
    """Keep the cached token fresh until the task is cancelled."""
    while True:
        try:
            await _acquire_and_cache_token(**credentials)
            delay = REFRESH_SECONDS
        except Exception:
            logger.warning("Observability token not acquired; retrying in %d seconds.", RETRY_SECONDS, exc_info=True)
            delay = RETRY_SECONDS
        await asyncio.sleep(delay)


async def _acquire_and_cache_token(
    tenant_id: str, agent_id: str, client_id: str, client_secret: str, use_managed_identity: bool
) -> None:
    authority = f"https://login.microsoftonline.com/{tenant_id}"
    if use_managed_identity:
        async with ManagedIdentityCredential() as credential:
            assertion = (await credential.get_token("api://AzureADTokenExchange")).token
        blueprint_credential = {
            "client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer",
            "client_assertion": assertion,
        }
    else:
        blueprint_credential = {"client_secret": client_secret}

    # Direct POST: MSAL Python does not send fmi_path correctly.
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{authority}/oauth2/v2.0/token",
            data={
                "grant_type": "client_credentials",
                "client_id": client_id,
                "scope": FMI_SCOPE,
                "fmi_path": agent_id,
                **blueprint_credential,
            },
        )
    agent_identity_token = _checked(response.json())["access_token"]

    def request_observability_token() -> dict:
        identity = msal.ConfidentialClientApplication(
            agent_id, client_credential={"client_assertion": agent_identity_token}, authority=authority
        )
        return identity.acquire_token_for_client(scopes=OBSERVABILITY_SCOPES)

    result = _checked(await asyncio.to_thread(request_observability_token))
    token_cache.cache_token(
        agent_id, tenant_id, result["access_token"], timedelta(seconds=int(result["expires_in"]))
    )


def _checked(result: dict) -> dict:
    if "access_token" not in result:
        raise RuntimeError(f"Token request failed: {result.get('error')}: {result.get('error_description')}")
    return result
