# 07-maf-webagent

A web agent built with Microsoft Agent Framework (MAF). A FastAPI page shows a text box; the
question is sent to `GET /invoke-agent/query?q=...`, which runs the `MicrosoftTechAssistant` agent. It
answers technical questions about Microsoft technologies:

- model: Azure OpenAI (`OpenAIChatClient`, `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_CHAT_MODEL`),
  authenticated with `AzureCliCredential` (the `az login` user);
- tool: the Microsoft Learn MCP server (`MCPStreamableHTTPTool`, `https://learn.microsoft.com/api/mcp`),
  so answers can cite official documentation.

This agent is **not** meant to be used from Teams or Copilot: it has its own web UI. It is the
sample used to show, step by step, how to add observability:

| Step | Git tag | Content |
|---|---|---|
| 0 | `07-step0-baseline` | The agent, without telemetry. |
| 1 | `07-step1-appinsights` | Telemetry to Application Insights (this README). |
| 2 | `07-step2-agent365` | Telemetry to Agent 365, with the Agent 365 Skills (to do). |

## Contents

- [Run the sample](#run-the-sample)
- [Repeat the demo (Git workflow)](#repeat-the-demo-git-workflow)
- [Step 1: telemetry to Application Insights](#step-1-telemetry-to-application-insights)
  - [Code changes](#code-changes)
  - [Configuration](#configuration)
  - [What `ENABLE_SENSITIVE_DATA` controls](#what-enable_sensitive_data-controls)
  - [Startup warning about GenAI tracing](#startup-warning-about-genai-tracing)
  - [Logs or traces? OpenTelemetry and Application Insights names](#logs-or-traces-opentelemetry-and-application-insights-names)
  - [KQL queries](#kql-queries)
  - [Timeline of a request (end-to-end transaction)](#timeline-of-a-request-end-to-end-transaction)
    - [From the timeline to Logs (and back)](#from-the-timeline-to-logs-and-back)
  - [Why `tools/list` does not show the MCP tools](#why-toolslist-does-not-show-the-mcp-tools)

## Run the sample

This sample has its own Python environment (FastAPI, Agent Framework, Azure Monitor):

```bash
cd 07-maf-webagent
az login
uv sync                  # or: python -m venv .venv && pip install -r requirements.txt
cp .env.sample .env      # then fill in the values
uv run main.py           # http://localhost:8080
```

Example questions:

- *Introduce yourself in one sentence and tell me how you can help.*
- *What's the latest Azure OpenAI REST API api-version for calling GPT-5.6? Give me the official
  link page also.*

[Back to contents](#contents)

## Repeat the demo (Git workflow)

- **Tags** mark the fixed starting point of each step and never move.
- **Branches** are where you work: they move forward with every commit.

```bash
# develop a step on its own branch
git switch -c dev-07-appinsights 07-step0-baseline
# ...commit as often as needed...

# when the step is done, bring it to main and mark it
git switch main && git merge dev-07-appinsights
git tag 07-step1-appinsights
git push --all && git push --tags

# clean demo, from any step
git switch -c demo-<date> 07-step0-baseline
# ...live changes...
git switch main && git branch -D demo-<date>
```

Git does not restore what lives outside the repository: Azure resources (Application Insights),
Entra and Agent 365 objects, and ignored local files such as `.env`.

[Back to contents](#contents)

## Step 1: telemetry to Application Insights

### Code changes

1. **Add the shared module** `monitoring_appinsights.py` (from the OpenTelemetry module built for
   these samples). It:
   - calls `load_dotenv()` first;
   - if `APPLICATIONINSIGHTS_CONNECTION_STRING` is set, sets `OTEL_SERVICE_NAME` (which becomes
     `cloud_RoleName`) and calls `configure_azure_monitor(logging_level=logging.INFO)`;
   - exposes a `logger` whose records carry `customDimensions.log_source == "app"`, so the app's
     own logs can be isolated from library logs.

2. **Import it first** in `main.py`, before `agent_framework` and the other libraries:

   ```python
   from monitoring_appinsights import logger   # loads .env and configures Azure Monitor
   ```

   > Agent Framework reads its observability settings (such as `ENABLE_SENSITIVE_DATA`) **when it
   > is imported**. If `.env` is loaded later, those settings are ignored. Configuring Azure Monitor
   > before the other imports is also the recommended order.

3. **Add application logs**:

   ```python
   logger.info("home page was called")
   logger.info(f"invoke_agent_endpoint called with query: {q}")
   ```

4. **Add a custom span** around the agent run, with the answer as an attribute:

   ```python
   from opentelemetry import trace
   tracer = trace.get_tracer("mafwebagent.tracer")

   with tracer.start_as_current_span("mafwebagent") as mafspan:
       async with agent:
           answer = await agent.run(query)
       mafspan.set_attribute("mafwebagent.answer", answer.text)
   ```

   > The span is opened **around** `async with agent:`, so it measures the connection to the MCP
   > server plus the whole agent run, and it is the parent of their spans. If it were opened after
   > `agent.run()`, it would last about 0 ms and have no children.

5. **Add the dependency** `azure-monitor-opentelemetry` to `pyproject.toml` and `requirements.txt`.

No code is needed for the GenAI spans: Agent Framework instruments the agent, the model calls
and the tool calls by default (`ENABLE_INSTRUMENTATION`), and `configure_azure_monitor()` exports
them together with the HTTP requests and dependencies.

[Back to contents](#contents)

### Configuration

`.env` (see `.env.sample`):

| Variable | Purpose |
|---|---|
| `APPLICATIONINSIGHTS_CONNECTION_STRING` | Enables the export to Application Insights. |
| `OTEL_SERVICE_NAME` | `07-maf-webagent`: becomes `cloud_RoleName`, to filter this app in a shared Application Insights resource. |
| `ENABLE_SENSITIVE_DATA` | `true` lets Agent Framework record prompts, messages, tool arguments and results in the telemetry (see [below](#what-enable_sensitive_data-controls)). **Test environments only**; keep `false` in `.env.sample`. |
| `OTEL_SEMCONV_STABILITY_OPT_IN` | Optional, `gen_ai_latest_experimental`: also records the tool definitions on the model spans (see [below](#why-toolslist-does-not-show-the-mcp-tools)). |

[Back to contents](#contents)

### What `ENABLE_SENSITIVE_DATA` controls

It is a setting **of Agent Framework**: it tells the framework whether it can record the content of
the conversations. It has no effect on what the application code records.

For this reason the final answer can be recorded twice, by two different authors:

| | Copy 1 | Copy 2 |
|---|---|---|
| Written by | Agent Framework, automatically | The code in `main.py` |
| How | JSON log with `finish_reason: "stop"` | `mafspan.set_attribute("mafwebagent.answer", answer.text)` |
| Application Insights table | `traces` | `dependencies` |
| Depends on the flag? | **Yes**, only with `true` | **No**, always written |

- **Question and answer only**: the flag is not needed. The [query below](#kql-queries) reads copy 2,
  so it works with both values.
- **System prompt, messages exchanged with the model, tool arguments and results**: set the flag to
  `true` and restart the app. Only the new requests are affected.

> **`false` does not mean "no sensitive data in Application Insights".** The question is written by
> `logger.info(...)` and the answer by `set_attribute(...)`, whatever the flag. To keep them out of
> the telemetry, remove them from the code too; the query below will then not find them.

[Back to contents](#contents)

### Startup warning about GenAI tracing

The first log in Application Insights may be:

> *GenAI tracing is not enabled. Set environment variable AZURE_EXPERIMENTAL_ENABLE_GENAI_TRACING=true
> to enable this experimental feature.*

It is harmless. `configure_azure_monitor()` tries to enable the instrumentors of some Azure AI
libraries, including `azure-ai-projects` (installed as a dependency); that library's GenAI tracing
is experimental and turns itself off with this warning. This agent calls the model through Agent
Framework, which has its own instrumentation, so **do not** set the variable: it would probably
duplicate the spans of the same calls.

[Back to contents](#contents)

### Logs or traces? OpenTelemetry and Application Insights names

`logger.info("home page was called")` is a **log**, even though Application Insights stores it in
the `traces` table. The two products use the same words with different meanings:

| In this sample | OpenTelemetry | Application Insights table |
|---|---|---|
| `logger.info("home page was called")` | Log record | `traces` |
| `GET /` received by FastAPI (automatic) | Server span | `requests` |
| `tracer.start_as_current_span("mafwebagent")` | Internal span | `dependencies` |
| Outgoing HTTP calls (model, MCP server) | Client span | `dependencies` |

- **The `traces` table** is older than OpenTelemetry. Its name comes from .NET, where
  `Trace.WriteLine()` and `TrackTrace()` write diagnostic text messages.
- **An OpenTelemetry trace** is the set of spans of one operation. It is not in the `traces` table:
  its spans are in `requests` and `dependencies`, linked by the same `operation_Id`.
- **The Logs page** of the portal is the KQL editor for *all* the tables, so finding a record there
  does not mean that it is a log.

A log written while a span is active is linked to it: `operation_Id` is the trace ID and
`operation_ParentId` is the ID of the span that was active. This query shows the latest
"home page was called" log next to its request:

```kusto
let op = toscalar(
    traces
    | where cloud_RoleName == "07-maf-webagent" and message == "home page was called"
    | top 1 by timestamp desc
    | project operation_Id);
union requests, dependencies, traces
| where operation_Id == op
| project timestamp, itemType, name, message, id, operation_ParentId
| order by timestamp asc
```

[Back to contents](#contents)

### KQL queries

Run them in Application Insights → **Logs**. Adjust the time range.

**All logs of the app.** With `ENABLE_SENSITIVE_DATA=true` this includes many JSON records: the
GenAI events of Agent Framework (system prompt, user message, tool calls, MCP tool results, final
answer).

```kusto
traces
| where timestamp > ago(30m) and cloud_RoleName == "07-maf-webagent"
| project timestamp, message, cloud_RoleName, operation_Id
| order by timestamp desc
```

**Only the application's own logs** (tagged by `monitoring_appinsights.py`):

```kusto
traces
| where timestamp > ago(30m) and cloud_RoleName == "07-maf-webagent"
| where customDimensions.log_source == "app"
| project timestamp, message, operation_Id
| order by timestamp desc
```

**One row per request, with question and final answer.** Every request has its own
`operation_Id`. The question is a log (`traces`), the answer is an attribute of the `mafwebagent`
span (`dependencies`), so the query needs both tables. It works with any value of
`ENABLE_SENSITIVE_DATA`.

```kusto
union traces, dependencies
| where timestamp > ago(30m) and cloud_RoleName == "07-maf-webagent"
| summarize
    question = take_anyif(message, message startswith "invoke_agent_endpoint called"),
    answer   = take_anyif(tostring(customDimensions["mafwebagent.answer"]), name == "mafwebagent"),
    start    = min(timestamp)
  by operation_Id
| where isnotempty(question)
| order by start desc
```

> When you expand a row, the portal hides the empty columns: if `answer` is missing, it is empty (for
> example because the request failed).

**Find the requests and their `operation_Id`.** Spans are in `requests` and `dependencies`, not in
`traces`. The form sends the question with a `GET`, so look for `GET /invoke-agent/query`.

```kusto
requests
| where timestamp > ago(1h) and cloud_RoleName == "07-maf-webagent"
| project timestamp, name, duration, operation_Id
| order by timestamp desc
```

[Back to contents](#contents)

### Timeline of a request (end-to-end transaction)

1. Copy the `operation_Id` of a `GET /invoke-agent/query` request (query above).
2. In Application Insights open **Transaction search**, paste the `operation_Id` in the search box
   and open a result.

   > The resource may be shared: the list on the left also shows other telemetry, such as
   > availability tests. Open an item of `07-maf-webagent`.

3. The **End-to-end transaction details** view shows the Gantt timeline of the request:

```text
Request        GET /invoke-agent/query                       ~11.1 s
└─ Internal  mafwebagent                                      ~11.0 s  (custom span)
   ├─ MCP send server/discover → POST learn.microsoft.com/api/mcp
   ├─ initialize
   ├─ tools/list → MCP send tools/list → POST /api/mcp
   └─ Invoke Agent  MicrosoftTechAssistant                    ~9.8 s
      ├─ LLM  gpt-5.4-mini (chat) → POST /openai/v1/responses   (decides to call a tool)
      ├─ Execute Tool  microsoft_docs_search → POST /api/mcp
      ├─ LLM  gpt-5.4-mini (chat)                               (decides to call another tool)
      ├─ Execute Tool  microsoft_docs_fetch → POST /api/mcp
      ├─ LLM  gpt-5.4-mini (chat)
      └─ LLM  gpt-5.4-mini (chat)                               (writes the final answer)
```

Durations and the number of model and tool calls change from one request to another.

![End-to-end transaction timeline of one request](image_01_timeline.png)

> The screenshot was taken before the agent was renamed, so it shows a different agent name.

Select a span to see its details. On an **LLM** span, the **Input + Output** tab shows the system
prompt, the user message and the generated tool calls (with `ENABLE_SENSITIVE_DATA=true`); the
header shows the number of spans, chat calls, tool calls, total duration and tokens.

Application Insights also has an **Agents (preview)** view, which aggregates runs, tokens and
tools per agent.

#### From the timeline to Logs (and back)

**View in Logs** opens Logs with a query for all the telemetry of the operation. If the editor
already contains another query, the result can be confusing:

![Logs editor with two queries](image_02_logs.png)

- The editor holds **two queries**, separated by an empty line. **Run** executes only the query
  where the cursor is.
- Here the cursor was on the second query (`requests ... ago(3h)`), which lists **all** the
  requests of the last 3 hours. Every question asked in the web page is a separate request with its
  own `operation_Id`, so 4 questions give 4 rows, each with its own timeline. The first query
  returns the telemetry of only one of them (`157f9cf...`).

**One `operation_Id` = one timeline.** To open the timeline of any row, copy its `operation_Id` and
search it in **Transaction search**.

**To rebuild the timeline in Logs**, put the cursor on a single query like this one and run it (the
`operation_Id` is the one of the timeline above: replace it with yours).
`id` and `operation_ParentId` give the parent-child structure of the spans:

```kusto
union requests, dependencies, traces, exceptions
| where timestamp > ago(1d)
| where operation_Id == "be34c9cec1962babb4d06a5daaaa409a"
| extend kind = itemType, span_id = id, parent_id = operation_ParentId
| project timestamp, kind, name, duration, span_id, parent_id, message
| order by timestamp asc
```

- `requests` and `dependencies` are the bars of the timeline (`duration` in ms): the incoming
  `GET /invoke-agent/query`, the MCP calls, `invoke_agent`, the `chat` calls and `execute_tool`.
- `traces` are the logs of the operation (the **Logs & Events** of the timeline), including the
  GenAI events when `ENABLE_SENSITIVE_DATA=true`.
- A span whose `parent_id` is the `span_id` of another one is nested under it in the timeline.

To list only the bars, with the GenAI operation of each span:

```kusto
union requests, dependencies
| where timestamp > ago(1d)
| where operation_Id == "be34c9cec1962babb4d06a5daaaa409a"
| project timestamp, itemType, name, duration,
          gen_ai_operation = tostring(customDimensions["gen_ai.operation.name"]),
          span_id = id, parent_id = operation_ParentId
| order by timestamp asc
```

[Back to contents](#contents)

### Why `tools/list` does not show the MCP tools

The `tools/list` span, and its children `MCP send tools/list` and `POST /api/mcp`, show only that
the call happened, its duration and its result: the MCP library records the request ID and the
errors, never the content of the response. No setting changes this, and `ENABLE_SENSITIVE_DATA`
covers only the GenAI content (prompts, tool arguments and results), not the MCP protocol messages.

To see the list of tools:

1. **On the LLM span**: set `OTEL_SEMCONV_STABILITY_OPT_IN=gen_ai_latest_experimental`. Agent
   Framework then records `gen_ai.tool.definitions` (the tools passed to the model, that is the ones
   returned by the MCP server) in the **Metadata** of the LLM span. It enables the latest,
   experimental GenAI conventions, so other attribute names may change too.
2. **With your own log or span attribute**, after connecting to the MCP server:

   ```python
   names = [f.name for f in microsoft_learn.functions]
   logger.info("MCP tools: %s", names)
   trace.get_current_span().set_attribute("mcp.tools", names)
   ```

[Back to contents](#contents)
