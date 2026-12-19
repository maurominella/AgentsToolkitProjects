# AgentsTookitProjects

This repository contains sample projects for exploring and testing the
capabilities exposed by the Microsoft 365 Agents SDK using the Microsoft 365
Agents Toolkit extension for Visual Studio Code.

Projects may use TypeScript, Python, or .NET.

## Projects

Folder names follow the pattern `NN-<sdk>-<language>-<what>`:

- `teams-ts`: Teams custom engine agents (bots) in TypeScript with the Teams SDK
  (`@microsoft/teams.*`), built from the Agents Toolkit templates. 01 and 02 stream answers in
  personal chats and send a single reply in group chats; 03 is a plain echo bot.
- `maf-py`: Python samples built with Microsoft Agent Framework (MAF).
- `m365sdk-py`: Python custom engine agents built with the Microsoft 365 Agents SDK
  (`microsoft-agents-*`).

| Folder | What it calls | How |
|---|---|---|
| [01-teams-ts-openai-sdk](01-teams-ts-openai-sdk) | Azure OpenAI deployment | Teams AI SDK (`ChatPrompt` + `OpenAIChatModel`) |
| [02-teams-ts-foundry](02-teams-ts-foundry) | Microsoft Foundry prompt agent | `openai` SDK, Responses API |
| [03-teams-ts-echo](03-teams-ts-echo) | Nothing (echo) | Teams SDK only, no LLM |
| [04-maf-py-a2a](04-maf-py-a2a) | MAF agent over A2A | MAF `A2AExecutor` server + `A2AAgent` client |
| [05-m365sdk-py-openai](05-m365sdk-py-openai) | Azure OpenAI deployment | M365 Agents SDK + `openai` SDK (`AsyncAzureOpenAI`) |
| [06-m365sdk-py-a2a](06-m365sdk-py-a2a) | A2A agent of 04-maf-py-a2a | M365 Agents SDK + MAF `A2AAgent` client |

### 01-teams-ts-openai-sdk

Close to the template output, but it uses integrated security (Microsoft Entra ID)
instead of an API key to call Azure OpenAI:

- locally, `AzureCliCredential` (the `az login` user);
- when the bot runs on Azure (`RUNNING_ON_AZURE=1`), `ManagedIdentityCredential`
  with the bot's user-assigned managed identity (`CLIENT_ID`).

Both identities need the **Cognitive Services OpenAI User** role on the Azure OpenAI
resource. Token scope: `https://cognitiveservices.azure.com/.default`.

### 02-teams-ts-foundry

Replaces the Azure OpenAI call with a call to a Foundry agent through the Responses
API (`FOUNDRY_AGENT_ENDPOINT`, `FOUNDRY_API_VERSION`). The agent carries its own
instructions and model, so the bot only sends the conversation.

The bot calls Foundry with its own identity, so Teams users see no sign-in or consent
prompt. Token scope: `https://ai.azure.com/.default`. The credential is chosen in this order:

1. `ClientSecretCredential` with a custom registered application (`FOUNDRY_ENABLED_APP_ID`,
   `FOUNDRY_ENABLED_APP_SECRET`, `FOUNDRY_ENABLED_APP_TENANT_ID`): an app-only token,
   used for local tests;
2. otherwise, on Azure, the bot's managed identity;
3. otherwise, `AzureCliCredential`.

The identity needs the **Azure AI User** role on the Foundry project.

### 03-teams-ts-echo

Minimal Teams SDK agent: it answers every message with `Echo: <text>`, without LLM or external
calls. It keeps only the bot authentication (managed identity on Azure), so it shows the bare
structure of a Teams agent before adding a model or a remote agent.

### 04-maf-py-a2a

A minimal A2A server and client in Python, both built with Microsoft Agent Framework (MAF):

- [a2a-maf-server.py](04-maf-py-a2a/a2a-maf-server.py): a MAF `Agent` (Azure OpenAI) with a
  `quote` tool, exposed over A2A through `A2AExecutor` on `http://localhost:9999`;
- [a2a-maf-client.py](04-maf-py-a2a/a2a-maf-client.py): calls the server through `A2AAgent`, built
  from the server's Agent Card; with `STREAMING = True` it prints each chunk separated by `|`.

The server streams (`AgentCapabilities(streaming=True)` + `A2AExecutor(agent, stream=True)`) and
uses `OpenAIChatCompletionClient` (Chat Completions). With `OpenAIChatClient` (Responses API) the
final `output_text.done` event is forwarded by `A2AExecutor` as an `append` artifact update, so
A2A clients receive the answer twice.

#### Entra ID authentication

`A2A_AUTH_TYPE` in `.env` selects `none` or `entra_id`. With `entra_id`:

- the Agent Card stays public and declares a `Bearer` (JWT) security scheme with the required
  scope `A2A_AUTH_AUDIENCE/A2A_AUTH_SCOPE` (e.g. `api://<app-id>/a2a_access`);
- [entra_auth.py](04-maf-py-a2a/entra_auth.py) protects the JSON-RPC endpoint: the token must be
  signed by Entra ID for `A2A_AUTH_TENANT_ID`, have the API as audience and carry the `a2a_access`
  scope (`scp`), otherwise the server answers 401/403;
- the client reads the required scope from the Agent Card and sends an `az login` token, requested
  as `api://<app-id>/.default` (`AzureCliCredential` works per resource).

Prerequisites: an app registration that exposes the `a2a_access` scope, with the Azure CLI
(`04b07795-8ddb-461a-bbee-02f9e1bf7b46`) as an authorized client application.

#### Libraries

Pinned in [requirements.txt](04-maf-py-a2a/requirements.txt):

| Library | Purpose |
|---|---|
| `agent-framework-a2a` | MAF A2A integration (`A2AExecutor`, `A2AAgent`) + MAF core |
| `agent-framework-openai` | MAF `OpenAIChatClient` (Azure OpenAI) |
| `a2a-sdk[http-server]` | A2A protocol: Agent Card, JSON-RPC routes, Starlette |
| `openai` | OpenAI / Azure OpenAI SDK |
| `azure-identity` | Entra ID authentication (requires `az login`) |
| `uvicorn` | ASGI server that hosts the A2A agent |
| `python-dotenv` | loads `AZURE_OPENAI_ENDPOINT` and `AZURE_OPENAI_CHAT_DEPLOYMENT_NAME` from `.env` |

#### Environment preparation (first time)

1. Navigate to the folder:

   ```bash
   cd ~/git_repos/AgentsToolkitProjects/04-maf-py-a2a
   ```

2. Initialise a uv project on Python 3.13:

   ```bash
   uv init . --python 3.13
   ```

3. Create the local virtual environment and activate it (Windows/WSL, Linux, and macOS):

   ```bash
   uv venv
   source .venv/bin/activate
   ```

4. Install the dependencies, either from the requirements file:

   ```bash
   uv add --active -r requirements.txt
   ```

   or directly:

   ```bash
   uv add --active agent-framework-a2a==1.0.0b261215 agent-framework-openai==1.19.1 "a2a-sdk[http-server]==1.4.1" azure-identity==1.27.1 uvicorn==0.58.0 openai==3.74.1 python-dotenv==1.2.4
   ```

   Do **not** add `--prerelease=allow`: it pulls `httpx 1.0.dev`, which breaks `a2a-sdk`.

5. Confirm what got installed:

   ```bash
   uv pip list
   ```

6. When a `pyproject.toml` already exists, sync the environment:

   ```bash
   uv sync --active
   ```

7. Deactivate when finished:

   ```bash
   deactivate
   ```

#### Recreate the identical environment from uv.lock (e.g. after a fresh clone)

The committed `uv.lock` pins every package, including transitive ones such as `httpx`, to an
exact version and hash. Do **not** repeat `uv init` / `uv add`: they would re-resolve the
dependencies and could pick newer versions.

1. Navigate to the folder (`pyproject.toml`, `uv.lock` and `.python-version` are already there):

   ```bash
   cd ~/git_repos/AgentsToolkitProjects/04-maf-py-a2a
   ```

2. Create `.venv` and install exactly what is in `uv.lock`. `--frozen` uses the lock as-is and
   never updates it; uv installs Python 3.13 from `.python-version` if needed:

   ```bash
   uv sync --frozen
   ```

3. Create your local `.env` from the template and fill in the values:

   ```bash
   cp .env.sample .env
   ```

4. Run the server and, from a second terminal, the client:

   ```bash
   uv run python a2a-maf-server.py
   uv run python a2a-maf-client.py
   ```

To upgrade on purpose later, run `uv lock --upgrade`, test, then commit the new `uv.lock`.

### 05-m365sdk-py-openai

Python custom engine agent generated by the Agents Toolkit wizard with the Microsoft 365
Agents SDK (`microsoft-agents-hosting-aiohttp`, `microsoft-agents-authentication-msal`). It calls
Azure OpenAI through the `openai` SDK (`AsyncAzureOpenAI`).

It supports both authentication methods, selected by `AZURE_OPENAI_AUTH_TYPE` in
`env/.env.<environment>` (`local`, `playground`, `dev`):

- `api_key` (template default): uses `SECRET_AZURE_OPENAI_API_KEY` from `env/.env.<environment>.user`;
- `entra_id` (integrated security, as in 01):
  - locally, `AzureCliCredential` (the `az login` user);
  - on Azure (`RUNNING_ON_AZURE=1`, set by `infra/azure.bicep`), `ManagedIdentityCredential`
    with the bot's user-assigned managed identity (`BOT_ID`).

Keep `SECRET_AZURE_OPENAI_API_KEY` in the `.user` file even with `entra_id` (any non-empty value):
when it is missing or empty, the Toolkit prompts for it and the run fails with
`select option is empty`. With `entra_id` the key is ignored.

Both identities need the **Cognitive Services OpenAI User** role on the Azure OpenAI resource.
Token scope: `https://cognitiveservices.azure.com/.default`.

#### Streaming

`ENABLE_STREAMING` in `env/.env.<environment>` selects how the answer is sent:

- `true` (default): `reply_streaming()` calls Azure OpenAI with `stream=True` and forwards each
  chunk to the SDK's `context.streaming_response` (`queue_text_chunk()`, then `end_stream()`).
  The SDK turns them into Teams/Copilot streaming activities (an informative update, partial
  text throttled to about one update per second, then the final message). On channels without
  streaming support it buffers the chunks and sends a single message.
- `false`: `reply_single_message()` waits for the whole completion and sends one message with
  `context.send_activity()`.

### 06-m365sdk-py-a2a

Copy of 05 where the bot is only a bridge: instead of calling Azure OpenAI, it forwards each user
message to the A2A agent of [04-maf-py-a2a](04-maf-py-a2a) with the Microsoft Agent Framework
`A2AAgent` client (`agent-framework-a2a`), and sends the answer back to Teams/Copilot.

- `A2A_AGENT_URL` in `env/.env.<environment>` (default `http://localhost:9999/`): start
  `04-maf-py-a2a/a2a-maf-server.py` first. On Azure the URL must be reachable from App Service,
  so `localhost` does not work there.
- `ENABLE_STREAMING`, as in 05: `reply_streaming()` forwards each `A2AAgent.run(..., stream=True)`
  update to `context.streaming_response`; `reply_single_message()` sends the whole answer at once.
- The `A2AAgent` is built from the real Agent Card (`A2ACardResolver`): with `url=` only it uses a
  minimal card with `capabilities.streaming=false` and never streams.
- When the Agent Card requires a bearer token, every A2A call carries an `az login` token (see
  04, *Entra ID authentication*). On Azure a managed identity would get an app-only token with
  `roles` instead of `scp`, so the 04 server would need an app role check: not implemented yet.
- The A2A call has no authentication (the 04 server does not require it).

## Git preparation

Run from this folder, before initializing Git or creating the GitHub repository.
Authenticate with `gh auth login` if needed; the repository will belong to the
authenticated GitHub account.

```bash
PROJECT="$(basename "$PWD")" &&
git init . -q -b main &&
git config --local user.email "mauro.minella@microsoft.com" &&
git config --local user.name "Mauro Minella" &&
git add . &&
git commit -m "first commit" &&
gh repo create "$PROJECT" --public --source . --push \
  --description "Sample projects testing Microsoft 365 Agents SDK capabilities with the Microsoft 365 Agents Toolkit extension for VS Code."
```

From the repository root, `git add .` and `git add -A` both stage additions,
modifications, and deletions. From a subfolder, `git add .` only stages that
subfolder, while `git add -A` stages the entire repository.

The shared [.gitignore](.gitignore) excludes dependencies, build outputs, local
Toolkit state, `.env` files and `.env*.user` files for TypeScript, Python, and .NET
projects. Other environment files (e.g. `env/.env.local`, `.env.sample`) are committed:
check that they contain no secrets before committing to this public repository.