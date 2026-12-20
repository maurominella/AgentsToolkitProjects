import os

import uvicorn
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill
from a2a.utils.constants import PROTOCOL_VERSION_CURRENT
from agent_framework import Agent
from agent_framework.a2a import A2AExecutor
from agent_framework.openai import OpenAIChatCompletionClient
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv
from starlette.applications import Starlette

load_dotenv()

HOST = "localhost"
PORT = 9999

CPM_BASE = {"Automotive": 18.0, "Finance": 22.0, "FMCG": 12.0,
            "Travel": 16.0, "Telco": 14.0, "default": 15.0}


def quote(brief: str) -> str:
    """Calculate a campaign quote from a brief like "sector=Travel; impressions=9200000"."""
    parts = dict(p.split("=") for p in brief.replace(" ", "").split(";") if "=" in p)
    sector = parts.get("sector", "default")
    impressions = float(parts.get("impressions", 5_000_000))
    cpm = CPM_BASE.get(sector, CPM_BASE["default"])
    price = impressions / 1000 * cpm
    return (f"Quote - sector {sector}: {impressions:,.0f} impressions "
            f"x CPM {cpm} EUR = {price:,.0f} EUR.")


agent_card = AgentCard(
    name="Minimal A2A Agent with Microsoft Agent Framework.",
    description="Ultra-minimal A2A demo (unauthenticated).",
    version="1.0",
    supported_interfaces=[
        AgentInterface(
            url=f"http://{HOST}:{PORT}/",
            protocol_binding="JSONRPC",
            protocol_version=PROTOCOL_VERSION_CURRENT,
        ),
    ],
    capabilities=AgentCapabilities(streaming=True),
    default_input_modes=["text"],
    default_output_modes=["text"],
    skills=[
        AgentSkill(id="quote", name="Quote", description="Calculates a quote for a brief.", tags=["pricing"])
    ],
)

agent = Agent(
    client=OpenAIChatCompletionClient(
        model=os.environ["AZURE_OPENAI_CHAT_DEPLOYMENT_NAME"],
        credential=DefaultAzureCredential(exclude_environment_credential=True),
    ),
    name="PricingAgent",
    instructions="Use the tool to calculate the quote.",
    tools=[quote],
)

handler = DefaultRequestHandler(
    agent_executor=A2AExecutor(agent, stream=True),
    task_store=InMemoryTaskStore(),
    agent_card=agent_card,
)

app = Starlette(
    routes=[
        *create_agent_card_routes(agent_card),
        *create_jsonrpc_routes(handler, rpc_url="/"),
    ]
)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=PORT)
