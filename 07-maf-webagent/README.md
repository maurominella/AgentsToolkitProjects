# 07-maf-webagent

A web agent with its own page, **not** published to Teams or Copilot, brought under the governance of
Microsoft Agent 365 in three different ways.

## The story: three ways to Agent 365

> *"Our agent is a web app. Can IT, security and compliance still see what it does?"*

Yes: Agent 365 needs an identity and telemetry, not Teams. The three scenarios answer three questions, one
after the other:

| | Question | Starting point | How | Result |
|---|---|---|---|---|
| **1. Manual** | What does it really take? | Application Insights, anonymous page | By hand, step by step | It works, and every step is understood. The caller is always the same person: the page is anonymous |
| **2. Skill** | Can the Agent 365 Skills do it for me? | Same as 1 | GitHub Copilot with the skills | The agent is visible, but the telemetry is incomplete and counted twice |
| **3. Skill, "pure"** | And on an app with sign-in and no telemetry? | Entra sign-in, no instrumentation | Skills, with a newer model | Almost everything is right, and each question belongs to **the user who asked it** |

**The lesson:** the skills work, but the result can vary a lot, and in all three cases the app *looks* fine.
Only the portals tell the difference, so always finish with the
[checklist](docs/agent365_manuale_vs_skill.md#lista-di-controllo).

### Where to look

| | Start | Result | What changed | Read |
|---|---|---|---|---|
| **1** | [`07-step1-appinsights_tag`](https://github.com/maurominella/AgentsToolkitProjects/tree/07-step1-appinsights_tag/07-maf-webagent) | [`07-step2-agent365-s2s_tag`](https://github.com/maurominella/AgentsToolkitProjects/tree/07-step2-agent365-s2s_tag/07-maf-webagent), also in `main` | [diff](https://github.com/maurominella/AgentsToolkitProjects/compare/07-step1-appinsights_tag...07-step2-agent365-s2s_tag) | [The manual story](docs/agent365_enable.md) |
| **2** | [`07-step1-appinsights_tag`](https://github.com/maurominella/AgentsToolkitProjects/tree/07-step1-appinsights_tag/07-maf-webagent) | [`agent365_with_skills_branch`](https://github.com/maurominella/AgentsToolkitProjects/tree/agent365_with_skills_branch/07-maf-webagent) | [diff](https://github.com/maurominella/AgentsToolkitProjects/compare/07-step1-appinsights_tag...agent365_with_skills_branch) | [The comparison](docs/agent365_manuale_vs_skill.md) |
| **3** | [`2f62950`](https://github.com/maurominella/AgentsToolkitProjects/tree/2f62950/07-maf-webagent) | [`agent365_entraauth_branch`](https://github.com/maurominella/AgentsToolkitProjects/tree/agent365_entraauth_branch/07-maf-webagent) | [diff](https://github.com/maurominella/AgentsToolkitProjects/compare/2f62950...agent365_entraauth_branch) | [The comparison](docs/agent365_manuale_vs_skill.md) |

The two documents are in Italian. Scenario 2 and 3 are experiments: they stay on their branches and are not
merged into `main`.

### Try a scenario yourself

You need the tools listed in [step 1 of the manual story](docs/agent365_enable.md#passo-1-preparare-gli-strumenti)
(in Italian), a tenant with an assigned Microsoft 365 E7 or Agent 365 license, and a Global Administrator.

**1. Put aside your local files**, if you already ran another scenario. Git ignores them, so they would stay
there and the skill would find the agent already registered. From `07-maf-webagent`:

```bash
mkdir ~/agent365-previous
mv .env a365*.json .a365-workspace-detection.local.json ~/agent365-previous/    # skip the missing ones
```

**2. Go to the starting point** of the scenario:

```bash
git switch -c my-demo_branch 07-step1-appinsights_tag    # scenarios 1 and 2
git switch -c my-demo_branch 2f62950                     # scenario 3

git restore --source=origin/main -- ../.gitignore        # keeps the Agent 365 secrets out of Git
```

**3. Check that the app works** before touching it:

```bash
cp .env.sample .env      # then fill in the values
uv sync
uv run main.py           # http://localhost:8080
```

For scenario 3, first create an app registration for the page: single tenant, redirect URI of type *Web*
`http://localhost:8080/auth/callback`, and a client secret.

**4. Integrate the agent**, with a **new agent name** (letters, numbers and hyphens, up to 20 characters):

- **Scenario 1:** follow [the manual story](docs/agent365_enable.md#passo-2-registrare-lagente) from step 2.
- **Scenarios 2 and 3:** open only the `07-maf-webagent` folder in VS Code and, in a new chat in agent mode:

  > *Set up this project for Agent 365, using the Agent 365 skills. Run the commands yourself, but ask me
  > before creating anything in the tenant. Work only from the files in this folder: don't look at other Git
  > branches or tags. Don't commit.*

  Choose *Register* and *Observability*, *S2S*, and no endpoint. Approve the consent in the browser within 3
  minutes.

**5. Verify, then clean up:**

- ask a question (two different users in scenario 3) and look for it in the admin center, Defender and
  Purview. It can take from a few minutes to more than an hour;
- go through the [checklist](docs/agent365_manuale_vs_skill.md#lista-di-controllo);
- **revoke the delegated permissions** of the new blueprint: the setup grants access to mail, chats and files
  of the whole tenant, and this agent does not use them.

## The agent

A FastAPI page shows a text box; the
question is sent to `POST /invoke-agent/query`, which runs the `MicrosoftTechAssistant` agent, built with
Microsoft Agent Framework (MAF). It answers technical questions about Microsoft technologies:

- model: Azure OpenAI (`OpenAIChatClient`, `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_CHAT_MODEL`),
  authenticated with `AzureCliCredential` (the `az login` user);
- tool: the Microsoft Learn MCP server (`MCPStreamableHTTPTool`, `https://learn.microsoft.com/api/mcp`),
  so answers can cite official documentation.

The rest of this README describes the code in `main`, which was built in these steps:

| Step | Git tag | Content |
|---|---|---|
| 0 | `07-step0-baseline_tag` | The agent, without telemetry. |
| 1 | `07-step1-appinsights_tag` | Telemetry to Application Insights (this README). |
| 2 | `07-step2-agent365-s2s_tag` | Telemetry to Agent 365 too: the agent authenticates as itself (S2S), the web page is anonymous. This is scenario 1. |

## Contents

- [The story: three ways to Agent 365](#the-story-three-ways-to-agent-365)
  - [Where to look](#where-to-look)
  - [Try a scenario yourself](#try-a-scenario-yourself)
- [The agent](#the-agent)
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

- **Tags** (`*_tag`) mark the fixed starting point of each step and never move.
- **Branches** (`*_branch`) are where you work: they move forward with every commit.

Both are labels on a commit: merging a branch moves `main` to its commits, it does not copy the tag.
For a step-by-step explanation, see [docs/git.md](docs/git.md) (in Italian).

**Develop a step** on its own branch, starting from the tag of the previous one:

```bash
git switch -c dev-07-agent365_branch 07-step1-appinsights_tag
# ...commit as often as needed...

# when the step is done, bring it to main and mark it
git switch main && git merge dev-07-agent365_branch
git tag -a 07-step2-agent365-s2s_tag -m "07 step 2, telemetry to Agent 365"
git push origin main 07-step2-agent365-s2s_tag
```

**Practice a step** from a clean starting point, for example step 1 from the baseline:

```bash
git switch -c demo-<date>_branch 07-step0-baseline_tag
cd 07-maf-webagent && uv sync                # packages of that version
# ...live changes...
git diff 07-step1-appinsights_tag -- .       # compare with the solution

# commit or discard the changes, then go back and delete the branch
git switch main && uv sync
git branch -D demo-<date>_branch
```

Git does not restore what lives outside the repository: Azure resources (Application Insights),
Entra and Agent 365 objects, and ignored local files such as `.env`.

[Back to contents](#contents)

## Step 1: telemetry to Application Insights

### Code changes

> This is the code at the tag `07-step1-appinsights_tag`. Step 2 replaces `configure_azure_monitor()`
> and its package with `use_microsoft_opentelemetry()` from `microsoft-opentelemetry`, which can also
> export to Agent 365: see [docs/agent365_enable.md](docs/agent365_enable.md) (in Italian).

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

- **Question and answer only**: the flag is not needed. [Query 3](docs/kql_queries.md#3-questions-and-answers)
  reads copy 2, so it works with both values.
- **System prompt, messages exchanged with the model, tool arguments and results**: set the flag to
  `true` and restart the app. Only the new requests are affected.

> **`false` does not mean "no sensitive data in Application Insights".** The question is written by
> `logger.info(...)` and the answer by `set_attribute(...)`, whatever the flag. To keep them out of
> the telemetry, remove them from the code too; query 3 will then not find them.
>
> The question is sent with a `POST` for the same reason: the URL of a request is always recorded, so
> with `GET ...?q=<question>` it would stay in the telemetry anyway.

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
`operation_ParentId` is the ID of the span that was active. To see it, run
[query 7](docs/kql_queries.md#7-a-log-next-to-its-request).

[Back to contents](#contents)

### KQL queries

The queries are in **[docs/kql_queries.md](docs/kql_queries.md)**, with an explanation of each one:

| To see... | Query |
|---|---|
| all the logs, including those of the libraries | [1](docs/kql_queries.md#1-all-logs-of-the-app) |
| only the logs written by this app | [2](docs/kql_queries.md#2-only-the-applications-own-logs) |
| one row per request, with question and final answer | [3](docs/kql_queries.md#3-questions-and-answers) |
| the HTTP requests and their `operation_Id` | [4](docs/kql_queries.md#4-requests-and-their-operation_id) |
| everything that happened in one request | [5](docs/kql_queries.md#5-everything-about-one-request) |
| where the time was spent in one request | [6](docs/kql_queries.md#6-only-the-timeline-bars-of-one-request) |
| how a log is linked to its request | [7](docs/kql_queries.md#7-a-log-next-to-its-request) |

[Back to contents](#contents)

### Timeline of a request (end-to-end transaction)

1. Copy the `operation_Id` of a `POST /invoke-agent/query` request
   ([query 4](docs/kql_queries.md#4-requests-and-their-operation_id)).
2. In Application Insights open **Transaction search**, paste the `operation_Id` in the search box
   and open a result.

   > The resource may be shared: the list on the left also shows other telemetry, such as
   > availability tests. Open an item of `07-maf-webagent`.

3. The **End-to-end transaction details** view shows the Gantt timeline of the request:

```text
Request        POST /invoke-agent/query                      ~13.6 s
└─ Internal  mafwebagent                                      ~13.5 s  (custom span)
   ├─ MCP send server/discover → POST learn.microsoft.com/api/mcp
   ├─ initialize
   ├─ tools/list → MCP send tools/list → POST /api/mcp
   └─ Invoke Agent  MicrosoftTechAssistant                    ~12.2 s
      ├─ LLM  gpt-5.4-mini (chat) → POST /openai/v1/responses   (decides to call the tools)
      ├─ Execute Tool  microsoft_docs_search → POST /api/mcp    (x2, in parallel)
      ├─ LLM  gpt-5.4-mini (chat)                               (decides to call another tool)
      ├─ Execute Tool  microsoft_docs_fetch → POST /api/mcp
      ├─ LLM  gpt-5.4-mini (chat)   (x2)
      ├─ Execute Tool  microsoft_docs_fetch → POST /api/mcp
      └─ LLM  gpt-5.4-mini (chat)                               (writes the final answer)
```

Durations and the number of model and tool calls change from one request to another.

![End-to-end transaction timeline of one request](docs/image_01_timeline.png)

> The screenshots were taken when the question was still sent with a `GET`.

Select a span to see its details. On an **LLM** span, the **Input + Output** tab shows the system
prompt, the user message and the generated tool calls (with `ENABLE_SENSITIVE_DATA=true`); the
header shows the number of spans, chat calls, tool calls, total duration and tokens.

Application Insights also has an **Agents (preview)** view, which aggregates runs, tokens and
tools per agent.

#### From the timeline to Logs (and back)

**View in Logs** opens Logs with a query for all the telemetry of the operation. If the editor
already contains another query, the result can be confusing:

![Logs editor with two queries](docs/image_02_logs.png)

- The editor holds **two queries**, separated by an empty line. **Run** executes only the query
  where the cursor is.
- Here the cursor was on the second query (`requests ... ago(3h)`), which lists **all** the
  requests of the last 3 hours. Every question asked in the web page is a separate request with its
  own `operation_Id`, so 4 questions give 4 rows, each with its own timeline. The first query
  returns the telemetry of only one of them (`157f9cf...`).

**One `operation_Id` = one timeline.** To open the timeline of any row, copy its `operation_Id` and
search it in **Transaction search**.

**To rebuild the timeline in Logs**, use the same `operation_Id` in
[query 5](docs/kql_queries.md#5-everything-about-one-request) (spans and logs) or
[query 6](docs/kql_queries.md#6-only-the-timeline-bars-of-one-request) (only the bars).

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
