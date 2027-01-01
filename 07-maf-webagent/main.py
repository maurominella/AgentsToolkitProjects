from monitoring_appinsights import logger

import os
from dotenv import load_dotenv
from azure.identity import AzureCliCredential
from agent_framework import Agent, MCPStreamableHTTPTool
from agent_framework.openai import OpenAIChatClient

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from opentelemetry import trace

from a365_context import AGENT_ID, agent365_context


app = FastAPI()

load_dotenv()

tracer = trace.get_tracer("mafwebagent.tracer")

AGENT_NAME = "MicrosoftTechAssistant"
PORT = 8080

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
                    const response = await fetch("/invoke-agent/query", {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({ q: question.value })
                    });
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

class Question(BaseModel):
    q: str

# POST, not GET: the URL is always recorded in the telemetry, so it must not contain the question
@app.post("/invoke-agent/query")
async def invoke_agent_endpoint(question: Question, request: Request):
    logger.info(f"invoke_agent_endpoint called with query: {question.q}")
    result = await invoke_agent(question.q, request.client.host if request.client else None)
    return {"status": "Agent invoked", "result": result}

async def invoke_agent(query: str, client_ip: str | None = None) -> str:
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
        id=AGENT_ID,  # must match the identity registered in Agent 365
        name=AGENT_NAME,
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
    )

    with (
        agent365_context(AGENT_NAME, client_ip, PORT),
        tracer.start_as_current_span("mafwebagent") as mafspan,
    ):
        async with agent:
            answer = await agent.run(query)
        print(answer.text)   
    
        mafspan.set_attribute("mafwebagent.answer", answer.text)
        return answer.text

# asyncio.run(invoke_agent())

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=PORT)