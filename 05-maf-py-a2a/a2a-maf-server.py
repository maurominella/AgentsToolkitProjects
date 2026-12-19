import os, asyncio, uvicorn
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import (
    AgentCapabilities,
    AgentCard,
    AgentInterface,
    AgentSkill,
    HTTPAuthSecurityScheme,
    SecurityRequirement,
    SecurityScheme,
)
from a2a.utils.constants import PROTOCOL_VERSION_CURRENT
from agent_framework import Agent
from agent_framework.a2a import A2AExecutor
from agent_framework.openai import OpenAIChatCompletionClient
from azure.identity import DefaultAzureCredential, AzureCliCredential
from dotenv import load_dotenv
from starlette.applications import Starlette
from starlette.responses import FileResponse
from starlette.routing import Route

from entra_auth import EntraIdAuthMiddleware

load_dotenv()

TEST = False
FAVICON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "favicon.ico")

HOST = "localhost"
PORT = 9999
CAMPAIGN_BRIEF = "sector=Travel; impressions:9200000"

# A2A authentication: "none" or "entra_id" (bearer token for the Entra ID app registration)
A2A_AUTH_TYPE = os.environ.get("A2A_AUTH_TYPE", "none")
if A2A_AUTH_TYPE not in ("none", "entra_id"):
    raise ValueError(f"A2A_AUTH_TYPE must be none or entra_id, not {A2A_AUTH_TYPE!r}")

# --- Agent logic ---
# --- Deterministic pricing logic: base CPM per sector ---
CPM_BASE = {"Automotive": 18.0, "Finance": 22.0, "FMCG": 12.0,
            "Travel": 16.0, "Telco": 14.0, "default": 15.0}

def quote(brief: str) -> str:
    """Calculate a campaign quote from a sector and a number of impressions.

    The brief must use semicolon-separated ``key=value`` pairs. The function
    applies the sector's CPM rate, or the default rate for an unknown sector.

    Args:
        brief: Campaign details containing the sector and impressions.

    Returns:
        A formatted quote with the impressions, CPM rate, and total price.

    Example:
        ``quote("sector=Travel; impressions=9200000")`` returns
        ``"Quote - sector Travel: 9,200,000 impressions x CPM 16.0 EUR = 147,200 EUR."``
    """
    parts = dict(p.split("=") for p in brief.replace(" ", "").split(";") if "=" in p)
    sector = parts.get("sector", "default")
    impressions = float(parts.get("impressions", 5_000_000))
    cpm = CPM_BASE.get(sector, CPM_BASE["default"])
    price = impressions / 1000 * cpm
    return (f"Quote - sector {sector}: {impressions:,.0f} impressions "
            f"x CPM {cpm} EUR = {price:,.0f} EUR.")


# --- Minimal Agent Card ---
agent_card = AgentCard(
    name="Minimal A2A Agent with Microsoft Agent Framework.",
    description="Ultra-minimal A2A demo.",
    version="1.0",
    supported_interfaces=[
        AgentInterface(
            url=f"http://{HOST}:{PORT}/",
            protocol_binding="JSONRPC",
            protocol_version=PROTOCOL_VERSION_CURRENT,
        ),
    ],
    capabilities=AgentCapabilities(streaming=True),
    # Tell clients that a bearer token with the a2a_access scope is required
    security_schemes={
        "entra_id": SecurityScheme(
            http_auth_security_scheme=HTTPAuthSecurityScheme(
                scheme="Bearer",
                bearer_format="JWT",
                description="Microsoft Entra ID access token",
            )
        )
    }
    if A2A_AUTH_TYPE == "entra_id"
    else None,
    security_requirements=[
        SecurityRequirement(
            schemes={"entra_id": {"list": [f"{os.environ['A2A_AUTH_AUDIENCE']}/{os.environ['A2A_AUTH_SCOPE']}"]}}
        )
    ]
    if A2A_AUTH_TYPE == "entra_id"
    else None,
    default_input_modes=["text"],
    default_output_modes=["text"],
    skills=[
        AgentSkill(
            id="quote",
            name="Quote",
            description="Calculates a quote for a brief.",
            tags=["pricing"],
        )
    ],
)

# --- Agent creation with Microsoft Agent Framework ---
# Reads AZURE_OPENAI_ENDPOINT from the environment.

credential = DefaultAzureCredential(
    exclude_environment_credential=True
)

agent = Agent(
    client=OpenAIChatCompletionClient(
        model=os.environ["AZURE_OPENAI_CHAT_DEPLOYMENT_NAME"],
        credential=credential,
    ),
    name="PricingAgent",
    instructions="Use the tool to calculate the quote (il tool quote).",
    tools=[quote],
)

# --- Server ---
handler = DefaultRequestHandler(
    agent_executor=A2AExecutor(agent, stream=True),
    task_store=InMemoryTaskStore(),
    agent_card=agent_card,
)

app = Starlette(
    routes=[
        *create_agent_card_routes(agent_card),
        *create_jsonrpc_routes(handler, rpc_url="/"),
        Route("/favicon.ico", lambda request: FileResponse(FAVICON)),
    ]
)

if A2A_AUTH_TYPE == "entra_id":
    # The Agent Card stays public (clients read it to discover the auth requirements)
    app.add_middleware(
        EntraIdAuthMiddleware,
        tenant_id=os.environ["A2A_AUTH_TENANT_ID"],
        audience=os.environ["A2A_AUTH_AUDIENCE"],
        required_scope=os.environ["A2A_AUTH_SCOPE"],
        public_paths={"/.well-known/agent-card.json", "/favicon.ico"},
    )

if TEST:
    # --- Example usage of the agent ---
    result = asyncio.run(agent.run(CAMPAIGN_BRIEF))
    print(result.text)  


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=PORT)