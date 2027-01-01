# KQL queries for 07-maf-webagent

Queries to read the telemetry of this sample in Application Insights. For the meaning of logs,
traces and spans see the [README](../README.md#logs-or-traces-opentelemetry-and-application-insights-names).

| # | Query | Question it answers |
|---|---|---|
| 1 | [All logs of the app](#1-all-logs-of-the-app) | What was logged, by my code and by the libraries? |
| 2 | [Only the application's own logs](#2-only-the-applications-own-logs) | What did *my* code log? |
| 3 | [Questions and answers](#3-questions-and-answers) | What did the users ask, and what did the agent answer? |
| 4 | [Requests and their operation_Id](#4-requests-and-their-operation_id) | Which HTTP requests arrived, and how long did they take? |
| 5 | [Everything about one request](#5-everything-about-one-request) | What happened, step by step, in this request? |
| 6 | [Only the timeline bars of one request](#6-only-the-timeline-bars-of-one-request) | Where was the time spent in this request? |
| 7 | [A log next to its request](#7-a-log-next-to-its-request) | How is a log linked to the request that wrote it? |

Queries 1-4 and 7 run as they are. Queries 5 and 6 need an `operation_Id`: get it from query 3 or 4.

## How to run them

1. In the Azure portal open the Application Insights resource, then **Logs**, in **KQL mode**.
2. Paste **one query** and select **Run**. If the editor holds several queries separated by empty
   lines, **Run** executes only the one where the cursor is.
3. No rows? All the queries read the **last 30 minutes**: change `ago(30m)` to, for example,
   `ago(3h)` or `ago(1d)`. New telemetry can also take a few minutes to appear.

## How to read them

A query starts from a table and passes its rows through a series of steps, one for each `|`:

| Step | Meaning |
|---|---|
| `where` | Keep only the rows that match the condition. |
| `project` | Choose the columns to show; `new_name = column` renames one. |
| `order by ... desc` | Sort, newest (or largest) first; `asc` is the opposite. |
| `union A, B` | Put the rows of several tables together. A column missing from a table is empty. |
| `summarize ... by X` | Group the rows with the same `X` into one row. |

These columns are used in almost every query:

| Column | Meaning |
|---|---|
| `cloud_RoleName` | The application, from `OTEL_SERVICE_NAME`. Needed when the resource is shared by several apps. |
| `operation_Id` | The trace ID: the same for all the telemetry of one request. |
| `id`, `operation_ParentId` | The ID of a span, and the ID of the span that contains it. |
| `customDimensions` | The custom attributes of a log or span, such as `log_source` or `mafwebagent.answer`. |
| `itemType` | The kind of record: `request`, `dependency`, `trace` (a log) or `exception`. |

## Overview of the app

### 1. All logs of the app

```kusto
traces                                                                  // the table of the logs
| where timestamp > ago(30m) and cloud_RoleName == "07-maf-webagent"    // recent, only this app
| project timestamp, message, cloud_RoleName, operation_Id
| order by timestamp desc                                               // newest first
```

It includes the logs of the libraries. With `ENABLE_SENSITIVE_DATA=true` there are also many JSON
records: the GenAI events of Agent Framework (system prompt, user message, tool calls, tool results,
final answer).

### 2. Only the application's own logs

```kusto
traces
| where timestamp > ago(30m) and cloud_RoleName == "07-maf-webagent"
| where customDimensions.log_source == "app"    // the tag added by monitoring_appinsights.py
| project timestamp, message, operation_Id
| order by timestamp desc
```

Same as query 1, without the noise of the libraries. An `operation_Id` made only of zeros means that
the log was written outside a request, for example at startup.

### 3. Questions and answers

```kusto
union traces, dependencies    // the question is a log, the answer is in a span
| where timestamp > ago(30m) and cloud_RoleName == "07-maf-webagent"
| summarize                   // merge all the records of a request into one row
    question = take_anyif(message, message startswith "invoke_agent_endpoint called"),
    answer   = take_anyif(tostring(customDimensions["mafwebagent.answer"]), name == "mafwebagent"),
    start    = min(timestamp)
  by operation_Id
| where isnotempty(question)  // drop what is not a question, such as the home page
| order by start desc
```

`take_anyif(value, condition)` takes the value from a record of the group that matches the condition:
here the text of the log written by `logger.info(...)`, and the attribute set on the `mafwebagent`
span. Both are written by `main.py`, so the query works with
[any value of `ENABLE_SENSITIVE_DATA`](../README.md#what-enable_sensitive_data-controls).

> When you expand a row, the portal hides the empty columns: if `answer` is missing, it is empty (for
> example because the request failed).

### 4. Requests and their operation_Id

```kusto
requests                      // the HTTP requests received by the app
| where timestamp > ago(30m) and cloud_RoleName == "07-maf-webagent"
| project timestamp, name, duration, operation_Id    // duration is in milliseconds
| order by timestamp desc
```

The questions are the rows named `POST /invoke-agent/query`; `GET /` is the home page. Copy the
`operation_Id` of a row to use it in queries 5 and 6, or in **Transaction search** to open its
[timeline](../README.md#timeline-of-a-request-end-to-end-transaction).

## Details of one request

Replace `<operation_Id>` with the value copied from query 3 or 4, keeping the quotes.

### 5. Everything about one request

```kusto
union requests, dependencies, traces, exceptions
| where timestamp > ago(30m)
| where operation_Id == "<operation_Id>"    // replace with yours
| project timestamp, itemType, name, duration, span_id = id, parent_id = operation_ParentId, message
| order by timestamp asc                    // in the order in which things happened
```

It is the timeline of the portal as a table:

- `request` and `dependency` rows are the **bars**: the incoming `POST /invoke-agent/query`, the MCP
  calls, `invoke_agent`, the `chat` calls and `execute_tool`. They have a `name` and a `duration`.
- `trace` rows are the **logs**: they have a `message` and no `duration`.
- A row whose `parent_id` is the `span_id` of another row is nested under it in the timeline.

### 6. Only the timeline bars of one request

```kusto
union requests, dependencies                // only the spans, no logs
| where timestamp > ago(30m)
| where operation_Id == "<operation_Id>"    // replace with yours
| project timestamp, itemType, name, duration,
          gen_ai_operation = tostring(customDimensions["gen_ai.operation.name"]),
          span_id = id, parent_id = operation_ParentId
| order by timestamp asc
```

`gen_ai_operation` is filled only for the AI steps (such as `invoke_agent`, `chat` and
`execute_tool`), so they stand out from the HTTP calls. To find the slowest steps, change the last
line to `| order by duration desc`.

### 7. A log next to its request

```kusto
let op = toscalar(            // op = operation_Id of the latest "home page was called" log
    traces
    | where timestamp > ago(30m) and cloud_RoleName == "07-maf-webagent"
    | where message == "home page was called"
    | top 1 by timestamp desc
    | project operation_Id);
union requests, dependencies, traces
| where timestamp > ago(30m)
| where operation_Id == op
| project timestamp, itemType, name, message, id, operation_ParentId
| order by timestamp asc
```

Open the home page first. The `operation_ParentId` of the log is the `id` of the `GET /` request: the
log was written while that span was active. `let` gives a name to a value, `toscalar` turns the
one-row result into a single value.
