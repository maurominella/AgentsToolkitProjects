# AgentsTookitProjects

This repository contains sample projects for exploring and testing the
capabilities exposed by the Microsoft 365 Agents SDK using the Microsoft 365
Agents Toolkit extension for Visual Studio Code.

Projects may use TypeScript, Python, or .NET.

## Projects

All four projects are Teams custom engine agents (bots) built from the Agents
Toolkit "AI Chat Agent" TypeScript template. They stream answers in personal
chats and send a single reply in group chats.

| Folder | What it calls | How |
|---|---|---|
| [01-m365agent-openai-sdk](01-m365agent-openai-sdk) | Azure OpenAI deployment | Teams AI SDK (`ChatPrompt` + `OpenAIChatModel`) |
| [02-m365agent-foundry](02-m365agent-foundry) | Microsoft Foundry prompt agent | `openai` SDK, Responses API |
| [03-m365agent-openai-http](03-m365agent-openai-http) | Azure OpenAI deployment | Custom HTTP calls with `fetch()` |
| [04-m365agent-a2a](04-m365agent-a2a) | Remote agent over A2A | `@a2a-js/sdk` client, Agent2Agent protocol |

### 01-m365agent-openai-sdk

Close to the template output, but it uses integrated security (Microsoft Entra ID)
instead of an API key to call Azure OpenAI:

- locally, `AzureCliCredential` (the `az login` user);
- when the bot runs on Azure (`RUNNING_ON_AZURE=1`), `ManagedIdentityCredential`
  with the bot's user-assigned managed identity (`CLIENT_ID`).

Both identities need the **Cognitive Services OpenAI User** role on the Azure OpenAI
resource. Token scope: `https://cognitiveservices.azure.com/.default`.

### 02-m365agent-foundry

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

### 03-m365agent-openai-http

Same scenario as 01, with the same integrated security, but the SDK call is replaced
by a custom HTTP call to the Azure OpenAI Chat Completions endpoint. It parses the
Server-Sent Events stream itself, forwarding chunks to Teams as they arrive.

### 04-m365agent-a2a

Forwards each message to a remote agent through the Agent2Agent (A2A) protocol, using the
official `@a2a-js/sdk` client (the same SDK used by the A2A guide on Microsoft Learn), and
streams the agent's reply back to Teams. The SDK handles Agent Card discovery, JSON-RPC
and Server-Sent Events, so there is no custom HTTP or SSE code.

The bot sends a bearer token to the remote agent. `A2A_AUTH_MODE` selects it:

- `entra`: an Entra ID access token for the agent's API (`A2A_AGENT_SCOPE`), from
  `AzureCliCredential` locally or the bot's managed identity on Azure;
- `static`: a shared token, for a quick smoke test.

A local A2A test agent (`a2a-test-agent/`) starts with F5. It streams its reply word by
word and validates the token, so streaming and authentication can be verified end to end.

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
Toolkit state, and `.env*.user` files for TypeScript, Python, and .NET projects.
Environment files without the `.user` suffix remain eligible for version control:
check that they contain no secrets before committing to this public repository.