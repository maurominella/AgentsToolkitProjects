# 05-maf-py-a2a

[Back to the README](../README.md)

A minimal A2A server and client in Python, both built with Microsoft Agent Framework (MAF):

- [a2a-maf-server.py](a2a-maf-server.py): a MAF `Agent` (Azure OpenAI) with a
  `quote` tool, exposed over A2A through `A2AExecutor` on `http://localhost:9999`;
- [a2a-maf-client.py](a2a-maf-client.py): calls the server through `A2AAgent`, built
  from the server's Agent Card; with `STREAMING = True` it prints each chunk separated by `|`.

The server streams (`AgentCapabilities(streaming=True)` + `A2AExecutor(agent, stream=True)`) and
uses `OpenAIChatCompletionClient` (Chat Completions). With `OpenAIChatClient` (Responses API) the
final `output_text.done` event is forwarded by `A2AExecutor` as an `append` artifact update, so
A2A clients receive the answer twice.

## Entra ID authentication

`A2A_AUTH_TYPE` in `.env` selects `none` or `entra_id`. With `entra_id`:

- the Agent Card stays public and declares a `Bearer` (JWT) security scheme with the required
  scope `A2A_AUTH_AUDIENCE/A2A_AUTH_SCOPE` (e.g. `api://<app-id>/a2a_access`);
- [entra_auth.py](entra_auth.py) protects the JSON-RPC endpoint: the token must be
  signed by Entra ID for `A2A_AUTH_TENANT_ID`, have the API as audience and carry the `a2a_access`
  scope (`scp`), otherwise the server answers 401/403;
- the client reads the required scope from the Agent Card and sends an `az login` token, requested
  as `api://<app-id>/.default` (`AzureCliCredential` works per resource).

Prerequisites: an app registration that exposes the `a2a_access` scope, with the Azure CLI
(`04b07795-8ddb-461a-bbee-02f9e1bf7b46`) as an authorized client application.

## Libraries

Pinned in [requirements.txt](requirements.txt):

| Library | Purpose |
|---|---|
| `agent-framework-a2a` | MAF A2A integration (`A2AExecutor`, `A2AAgent`) + MAF core |
| `agent-framework-openai` | MAF `OpenAIChatClient` (Azure OpenAI) |
| `a2a-sdk[http-server]` | A2A protocol: Agent Card, JSON-RPC routes, Starlette |
| `openai` | OpenAI / Azure OpenAI SDK |
| `azure-identity` | Entra ID authentication (requires `az login`) |
| `uvicorn` | ASGI server that hosts the A2A agent |
| `python-dotenv` | loads `AZURE_OPENAI_ENDPOINT` and `AZURE_OPENAI_CHAT_DEPLOYMENT_NAME` from `.env` |

## Environment preparation (first time)

1. Navigate to the folder:

   ```bash
   cd ~/git_repos/AgentsToolkitProjects/05-maf-py-a2a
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

## Recreate the identical environment from uv.lock (e.g. after a fresh clone)

The committed `uv.lock` pins every package, including transitive ones such as `httpx`, to an
exact version and hash. Do **not** repeat `uv init` / `uv add`: they would re-resolve the
dependencies and could pick newer versions.

1. Navigate to the folder (`pyproject.toml`, `uv.lock` and `.python-version` are already there):

   ```bash
   cd ~/git_repos/AgentsToolkitProjects/05-maf-py-a2a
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
