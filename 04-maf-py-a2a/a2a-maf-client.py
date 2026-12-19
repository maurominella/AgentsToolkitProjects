import asyncio

import httpx
from a2a.client import A2ACardResolver
from agent_framework.a2a import A2AAgent

SERVER_URL = "http://localhost:9999/"
CAMPAIGN_BRIEF = "sector=Automobile; impressions=10200000"
STREAMING = True


async def main():
    # Download the real Agent Card: with url= only, A2AAgent uses a minimal card
    # with capabilities.streaming=false and never streams.
    async with httpx.AsyncClient() as http_client:
        agent_card = await A2ACardResolver(http_client, SERVER_URL).get_agent_card()

    async with A2AAgent(name="PricingAgentClient", agent_card=agent_card) as agent:
        if STREAMING:
            async for update in agent.run(CAMPAIGN_BRIEF, stream=True):
                if update.text:
                    print(update.text, end="|", flush=True)  # "|" separates the streamed chunks
            print()
        else:
            response = await agent.run(CAMPAIGN_BRIEF)
            print(response.text)


asyncio.run(main())
