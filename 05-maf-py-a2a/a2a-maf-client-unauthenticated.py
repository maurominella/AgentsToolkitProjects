import asyncio

import httpx
from a2a.client import A2ACardResolver
from agent_framework.a2a import A2AAgent

SERVER_URL = "http://localhost:9999/"
CAMPAIGN_BRIEF = "sector=Automotive; impressions=10200000"


async def main():
    # The real Agent Card is needed: with url= only, A2AAgent assumes streaming=false.
    async with httpx.AsyncClient() as http_client:
        agent_card = await A2ACardResolver(http_client, SERVER_URL).get_agent_card()

    agent = A2AAgent(agent_card=agent_card, timeout=httpx.Timeout(10.0, read=60.0))
    async for update in agent.run(CAMPAIGN_BRIEF, stream=True):
        if update.text:
            print(update.text, end="|", flush=True)
    print()


asyncio.run(main())
