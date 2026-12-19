import asyncio

import httpx
from a2a.client import A2ACardResolver
from agent_framework.a2a import A2AAgent
from azure.identity.aio import AzureCliCredential

SERVER_URL = "http://localhost:9999/"
CAMPAIGN_BRIEF = "sector=Automobile; impressions=10200000"
STREAMING = True


class BearerTokenAuth(httpx.Auth):
    """Adds an Entra ID access token to every request (the credential caches and renews it)."""

    def __init__(self, credential, scopes: list[str]):
        self.credential = credential
        self.scopes = scopes

    async def async_auth_flow(self, request):
        token = await self.credential.get_token(*self.scopes)
        request.headers["Authorization"] = f"Bearer {token.token}"
        yield request


async def main():
    # Download the real Agent Card (public): with url= only, A2AAgent uses a minimal card
    # with capabilities.streaming=false and never streams.
    async with httpx.AsyncClient() as http_client:
        agent_card = await A2ACardResolver(http_client, SERVER_URL).get_agent_card()

    # Scopes required by the agent, as declared in its Agent Card (empty when no auth).
    # AzureCliCredential works per resource: ask for "<resource>/.default", which returns a
    # token with all the consented scopes of that API (here a2a_access).
    required = [s for req in agent_card.security_requirements for lst in req.schemes.values() for s in lst.list]
    scopes = sorted({s.rsplit("/", 1)[0] + "/.default" for s in required})
    print("required scopes:", required or "none")

    async with AzureCliCredential() as credential, httpx.AsyncClient(
        auth=BearerTokenAuth(credential, scopes) if scopes else None,
        timeout=httpx.Timeout(10.0, read=60.0),
    ) as http_client:
        agent = A2AAgent(name="PricingAgentClient", agent_card=agent_card, http_client=http_client)
        if STREAMING:
            async for update in agent.run(CAMPAIGN_BRIEF, stream=True):
                if update.text:
                    print(update.text, end="|", flush=True)  # "|" separates the streamed chunks
            print()
        else:
            response = await agent.run(CAMPAIGN_BRIEF)
            print(response.text)


asyncio.run(main())
