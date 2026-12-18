# Teams agent that calls a remote A2A agent

This project starts from the Agents Toolkit "Basic AI Chatbot" template, built on top of [Microsoft Teams SDK](https://aka.ms/teams-ai-library-v2).
Instead of calling a model, the `app.on('message')` handler forwards the user's message to a remote agent through the
[Agent2Agent (A2A) protocol](https://a2a-protocol.org/), using the official [`@a2a-js/sdk`](https://github.com/a2aproject/a2a-js) client,
and streams the remote agent's reply back to Teams.

## Get started with the template

> **Prerequisites**
>
> To run the template in your local dev machine, you will need:
>
> - [Node.js](https://nodejs.org/), supported versions: 22.
> - [Microsoft 365 Agents Toolkit Visual Studio Code Extension](https://aka.ms/teams-toolkit) latest version or [Microsoft 365 Agents Toolkit CLI](https://aka.ms/teamsfx-toolkit-cli).
> - For `entra` authentication, an Entra ID app registration that exposes the A2A agent's API (see [Authentication](#authentication)).

> For local debugging using Microsoft 365 Agents Toolkit CLI, you need to do some extra steps described in [Set up your Microsoft 365 Agents Toolkit CLI for local debugging](https://aka.ms/teamsfx-cli-debugging).

1. First, select the Microsoft 365 Agents Toolkit icon on the left in the VS Code toolbar.
1. Copy *env/.env.playground.user.sample* to *env/.env.playground.user* and choose `A2A_AUTH_MODE`:
   - `static`: set `SECRET_A2A_STATIC_TOKEN` to any random value;
   - `entra`: set `A2A_AGENT_SCOPE`, `A2A_ENTRA_TENANT_ID` and `A2A_ENTRA_APP_ID`, then run `az login` in that tenant.
1. Press F5 to start debugging which launches your app in Microsoft 365 Agents Playground using a web browser. Select `Debug in Microsoft 365 Agents Playground`.
   The debug task also starts the local A2A test agent on `A2A_AGENT_URL` (`http://127.0.0.1:41241`).
1. Send any message in the personal chat: the test agent's reply, which includes the authenticated caller's name, appears word by word.

**Congratulations**! You are running an application that can now interact with users in Microsoft 365 Agents Playground:

![Basic AI Chatbot](https://github.com/user-attachments/assets/984af126-222b-4c98-9578-0744790b103a)

## How it works

[src/app/a2a.ts](./src/app/a2a.ts) contains all the A2A-specific code, built on `@a2a-js/sdk`:

- `createA2AClient()` reads the Agent Card from `{A2A_AGENT_URL}/.well-known/agent-card.json` and picks the transport
  the agent declares (JSON-RPC or HTTP+JSON). It adds `Authorization: Bearer <token>` to every A2A call through the SDK's
  `createAuthenticatingFetchWithRetry`. The v0.3 compatibility layer is enabled, so agents that still implement A2A v0.3 also work.
- `askA2AAgent()` converts A2A events into text. Personal chats call `sendMessageStream()`: `working` status messages
  become Teams informative updates (`stream.update`) and text from `artifact-update` and `message` events is emitted as it
  arrives (`stream.emit`). Group chats call `sendMessage()` and send one complete reply. `failed`, `rejected` and `canceled`
  tasks raise an error; `input-required` and `auth-required` tasks show the agent's question to the user.

The SDK handles the Agent Card, JSON-RPC and the Server-Sent Events stream, so the project has no custom HTTP or SSE parsing.
[src/app/app.ts](./src/app/app.ts) keeps the template's structure and stores the A2A `contextId` of each conversation, so the
remote agent can relate follow-up messages.

### Authentication

`A2A_AUTH_MODE` selects how the Teams agent authenticates to the remote agent:

| Mode | Token | Use |
| - | - | - |
| `static` | `SECRET_A2A_STATIC_TOKEN` | Smoke test without Entra ID |
| `entra` | Entra ID access token for `A2A_AGENT_SCOPE` | Realistic scenario |

In `entra` mode the token comes from `AzureCliCredential` locally (a delegated token for the `az login` user) and from the
bot's user-assigned managed identity when `RUNNING_ON_AZURE=1` (an app-only token). The app registration of the remote agent must:

- expose an API with the identifier URI `api://<app-id>` and access token version 2;
- define the delegated scope `A2A.Invoke.User`, pre-authorizing Azure CLI (`04b07795-8ddb-461a-bbee-02f9e1bf7b46`) for local runs;
- define the application role `A2A.Invoke`, assigned to the bot's managed identity for Azure runs.

After `atk provision --env dev`, assign the role to the managed identity (requires permission to grant app roles):

```bash
MI_ID=<principal-id-of-the-bot-managed-identity>
API_SP=$(az ad sp show --id <app-id> --query id -o tsv)
ROLE_ID=$(az ad sp show --id <app-id> --query "appRoles[?value=='A2A.Invoke'].id" -o tsv)
az rest --method POST --url "https://graph.microsoft.com/v1.0/servicePrincipals/$MI_ID/appRoleAssignments" \
  --body "{\"principalId\":\"$MI_ID\",\"resourceId\":\"$API_SP\",\"appRoleId\":\"$ROLE_ID\"}"
```

On Azure, `A2A_AGENT_URL` (in *env/.env.dev*) must point to an agent reachable from App Service, not to the local test agent.

The local test agent validates the token signature against the tenant's keys, and checks the issuer, the audience
(`A2A_ENTRA_APP_ID`) and either the scope or the role.

### Local A2A test agent

[a2a-test-agent/server.ts](./a2a-test-agent/server.ts) is a minimal A2A server built with the SDK's `DefaultRequestHandler` and
Express. It publishes a public Agent Card that declares `streaming: true` and a bearer security scheme, rejects requests without
a valid token with HTTP 401 (403 when the permission is missing), and replies with one `artifact-update` event per word. It is
excluded from the build and from the Azure deployment. Run it on its own with `npm run dev:a2a-agent:playground` or
`npm run dev:a2a-agent`. To call a real agent, set `A2A_AGENT_URL` to its base URL and remove the test agent task from
[.vscode/tasks.json](./.vscode/tasks.json).

### Tests

`npm test` starts the test agent in-process and checks streaming, the complete reply, `contextId` reuse, and that a wrong
token is rejected with 401. The Entra ID test runs only when `A2A_ENTRA_TENANT_ID` and `A2A_ENTRA_APP_ID` are set, and needs
`az login`. Run `npm run build` to compile.

## What's included in the template

| Folder       | Contents                                            |
| - | - |
| `.vscode`    | VSCode files for debugging                          |
| `appPackage` | Templates for the application manifest        |
| `env`        | Environment files                                   |
| `infra`      | Templates for provisioning Azure resources          |
| `src`        | The source code for the application                 |

The following files can be customized and demonstrate an example implementation to get you started.

| File                                 | Contents                                           |
| - | - |
|`src/index.ts`| Application entry point. |
|`src/config.ts`| Defines the environment variables.|
|`src/app/app.ts`| Forwards each message to the remote A2A agent and streams the reply to Teams.|
|`src/app/a2a.ts`| A2A client creation and event-to-text conversion, using `@a2a-js/sdk`.|
|`src/app/a2a.test.ts`| Tests against the local A2A test agent.|
|`a2a-test-agent/server.ts`| Local A2A test agent with streaming and bearer authentication.|

The following are Microsoft 365 Agents Toolkit specific project files. You can [visit a complete guide on Github](https://github.com/OfficeDev/TeamsFx/wiki/Teams-Toolkit-Visual-Studio-Code-v5-Guide#overview) to understand how Microsoft 365 Agents Toolkit works.

| File                                 | Contents                                           |
| - | - |
|`m365agents.yml`|This is the main Microsoft 365 Agents Toolkit project file. The project file defines two primary things:  Properties and configuration Stage definitions. |
|`m365agents.local.yml`|This overrides `m365agents.yml` with actions that enable local execution and debugging.|
|`m365agents.playground.yml`| This overrides `m365agents.yml` with actions that enable local execution and debugging in Microsoft 365 Agents Playground.|

## Extend the template

To extend the Basic AI Chatbot template with more AI capabilities, explore [Microsoft Teams SDK documentation](https://aka.ms/m365-agents-toolkit/teams-agent-extend-ai).
For agent-to-agent scenarios in Teams, see [Communicate With Other Agents Using Agent2Agent (A2A)](https://learn.microsoft.com/microsoftteams/platform/agents-in-teams/integrate-ai/agent-to-agent).

## Additional information and references

- [Microsoft 365 Agents Toolkit Documentations](https://docs.microsoft.com/microsoftteams/platform/toolkit/teams-toolkit-fundamentals)
- [Microsoft 365 Agents Toolkit CLI](https://aka.ms/teamsfx-toolkit-cli)
- [Microsoft 365 Agents Toolkit Samples](https://github.com/OfficeDev/TeamsFx-Samples)
