import asyncio
from agent_framework.a2a import A2AAgent

SERVER_URL = "http://localhost:9999/"
CAMPAIGN_BRIEF = "sector=Automobile; impressions=10200000"

async def main():
    # A2AAgent fetches the Agent Card and wraps the remote A2A agent as a MAF agent.
    async with A2AAgent(name="PricingAgentClient", url=SERVER_URL) as agent:
        response = await agent.run(CAMPAIGN_BRIEF)
        print(response.text)


asyncio.run(main())