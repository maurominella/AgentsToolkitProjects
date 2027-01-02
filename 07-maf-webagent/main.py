import asyncio
from contextlib import asynccontextmanager
from uuid import uuid4

from monitoring_appinsights import logger
from dotenv import load_dotenv
from azure.identity import AzureCliCredential
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from opentelemetry import trace
from microsoft.opentelemetry.a365.core import (
    BaggageBuilder,
    InvokeAgentScope,
    InvokeAgentScopeDetails,
    Request,
    ServiceEndpoint,
)

from agent_framework import Agent, MCPStreamableHTTPTool
from agent_framework.openai import OpenAIChatClient
from observability.middleware import Agent365InferenceMiddleware, Agent365ToolMiddleware
from observability.obs_context import (
    A365_EXPORTER_ENABLED,
    AGENT_ID,
    SENSITIVE_DATA_ENABLED,
    TENANT_ID,
    agent_details,
    caller_details,
)
from observability.observability_token_service import (
    acquire_initial_token,
    is_configured as is_observability_token_service_configured,
    run_token_service,
)


load_dotenv()

tracer = trace.get_tracer("mafwebagent.tracer")


@asynccontextmanager
async def lifespan(_: FastAPI):
    token_task = None
    if A365_EXPORTER_ENABLED:
        if not is_observability_token_service_configured():
            logger.warning("A365 export is enabled, but the S2S token-service configuration is incomplete.")
        else:
            try:
                await acquire_initial_token()
            except Exception:
                logger.warning("Initial Agent 365 token acquisition failed; background retries will continue.", exc_info=True)
            token_task = asyncio.create_task(run_token_service())

    try:
        yield
    finally:
        if token_task is not None:
            token_task.cancel()
            try:
                await token_task
            except asyncio.CancelledError:
                pass
        provider = trace.get_tracer_provider()
        shutdown = getattr(provider, "shutdown", None)
        if callable(shutdown):
            shutdown()


app = FastAPI(lifespan=lifespan)

# possible queries 
# --> "Introduce yourself in one sentence and tell me how you can help."
# --> "Recommend a Microsoft Learn tutorial to create an Azure VM with Python."
# --> "what's the latest Azure OpenAI REST API api-version for calling GPT-5.6? give me the official link page also"

@app.get("/", response_class=HTMLResponse)
def read_root():
    logger.info("home page was called")
    return """
    <!doctype html>
    <html lang="en">
    <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <title>Microsoft Tech Assistant</title>
        <style>
            body { font-family: sans-serif; max-width: 720px; margin: 3rem auto; padding: 0 1rem; }
            form { display: flex; gap: 0.5rem; }
            input { flex: 1; padding: 0.75rem; }
            button { padding: 0.75rem 1rem; cursor: pointer; }
            #answer { margin-top: 1.5rem; line-height: 1.6; }
            #answer pre { overflow-x: auto; padding: 1rem; background: #f4f4f4; }
            #answer code { font-family: monospace; }
            #answer > :first-child { margin-top: 0; }
            #answer > :last-child { margin-bottom: 0; }
        </style>
    </head>
    <body>
        <h1>Microsoft Tech Assistant</h1>
        <form id="question-form">
            <input id="question" type="text" placeholder="Enter your question" required>
            <button type="submit">Submit</button>
        </form>
        <div id="answer" role="status" aria-live="polite"></div>
        <script src="https://cdn.jsdelivr.net/npm/marked@16.3.0/lib/marked.umd.min.js"></script>
        <script src="https://cdn.jsdelivr.net/npm/dompurify@3.2.6/dist/purify.min.js"></script>
        <script>
            const form = document.getElementById("question-form");
            const question = document.getElementById("question");
            const answer = document.getElementById("answer");

            form.addEventListener("submit", async (event) => {
                event.preventDefault();
                answer.textContent = "Processing...";

                try {
                    const response = await fetch(
                        `/invoke-agent/query?q=${encodeURIComponent(question.value)}`
                    );
                    if (!response.ok) {
                        throw new Error(`HTTP error ${response.status}`);
                    }
                    const data = await response.json();
                    answer.innerHTML = DOMPurify.sanitize(marked.parse(data.result));
                } catch (error) {
                    answer.textContent = `Unable to get a response: ${error.message}`;
                }
            });
        </script>
    </body>
    </html>
    """

@app.get("/invoke-agent/query")
async def invoke_agent_endpoint(q: str):
    logger.info(f"invoke_agent_endpoint called with query: {q}")
    result = await invoke_agent(q)
    return {"status": "Agent invoked", "result": result}

async def invoke_agent(query:str) -> str:
    client = OpenAIChatClient(
        # "endpoint" parameter not needed since it will be inferred from the environment variable AZURE_OPENAI_ENDPOINT
        # "model" parameter not needed since it will be inferred from the environment variable AZURE_OPENAI_CHAT_MODEL
        credential=AzureCliCredential(),
    )
    microsoft_learn = MCPStreamableHTTPTool(
        name="microsoft_learn",
        url="https://learn.microsoft.com/api/mcp",
        approval_mode="never_require",
        load_prompts=False,
    )
    agent = Agent(
        client=client,
        name="MicrosoftTechAssistant",
        instructions=(
            "You are a technical assistant specialized in Microsoft technologies. "
            "Always use the Microsoft Learn tools to answer technical questions, base your "
            "answers on the documentation you find and include links to the source pages. "
            "If the documentation does not contain the answer, say so instead of guessing. "
            "If a request is not about Microsoft technologies, politely decline it in one or two "
            "sentences, without offering to help with it, and say what you can help with. "
            "Always answer in English, concisely and professionally."
        ),
        tools=[microsoft_learn],
        middleware=(
            [Agent365InferenceMiddleware(), Agent365ToolMiddleware()]
            if A365_EXPORTER_ENABLED
            else None
        ),
    )

    async def run_agent() -> str:
        with tracer.start_as_current_span("mafwebagent") as mafspan:
            async with agent:
                answer = await agent.run(query)
            print(answer.text)
            mafspan.set_attribute("mafwebagent.answer", answer.text)
            return answer.text

    if not A365_EXPORTER_ENABLED:
        return await run_agent()

    request = Request(session_id=str(uuid4()))
    scope_details = InvokeAgentScopeDetails(
        endpoint=ServiceEndpoint(hostname="localhost", port=8080),
    )
    with BaggageBuilder().tenant_id(TENANT_ID).agent_id(AGENT_ID).build():
        with InvokeAgentScope.start(request, scope_details, agent_details, caller_details) as scope:
            if SENSITIVE_DATA_ENABLED:
                scope.record_input_messages([query])
            answer_text = await run_agent()
            if SENSITIVE_DATA_ENABLED:
                scope.record_output_messages([answer_text])
            return answer_text

# asyncio.run(invoke_agent())

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8080)