# 06-m365sdk-py-a2a

[Back to the README](../README.md)

Copy of [04](../04-m365sdk-py-openai) where the bot is only a bridge: instead of calling Azure OpenAI, it forwards each user
message to the A2A agent of [05-maf-py-a2a](../05-maf-py-a2a) with the Microsoft Agent Framework
`A2AAgent` client (`agent-framework-a2a`), and sends the answer back to Teams/Copilot.

- `A2A_AGENT_URL` in `env/.env.<environment>` (default `http://localhost:9999/`): start
  `05-maf-py-a2a/a2a-maf-server.py` first. On Azure the URL must be reachable from App Service,
  so `localhost` does not work there.
- `ENABLE_STREAMING`, as in 04: `reply_streaming()` forwards each `A2AAgent.run(..., stream=True)`
  update to `context.streaming_response`; `reply_single_message()` sends the whole answer at once.
- The `A2AAgent` is built from the real Agent Card (`A2ACardResolver`): with `url=` only it uses a
  minimal card with `capabilities.streaming=false` and never streams.
- When the Agent Card requires a bearer token, every A2A call carries an `az login` token (see
  [05, *Entra ID authentication*](../05-maf-py-a2a/README.md#entra-id-authentication)). On Azure a managed identity would get an app-only token with
  `roles` instead of `scp`, so the 05 server would need an app role check: not implemented yet.

## Template instructions

This app template is built on top of [Microsoft 365 Agents SDK](https://aka.ms/m365sdkdocs).
This agent is a bridge: it forwards each user message to a remote agent through the Agent2Agent (A2A) protocol, using the Microsoft Agent Framework `A2AAgent` client, and sends the answer back to Teams/Copilot. The remote agent is [05-maf-py-a2a/a2a-maf-server.py](../05-maf-py-a2a/a2a-maf-server.py).

### Get started with the template

> **Prerequisites**
>
> To run the template in your local dev machine, you will need:
>
> - [Python](https://www.python.org/), version 3.8 to 3.11.
> - [Python extension](https://code.visualstudio.com/docs/languages/python), version v2024.0.1 or higher.
> - [Microsoft 365 Agents Toolkit Visual Studio Code Extension](https://aka.ms/teams-toolkit) latest version or [Microsoft 365 Agents Toolkit CLI](https://aka.ms/teams-toolkit-cli).
> - The A2A agent running: `cd ../05-maf-py-a2a && uv run python a2a-maf-server.py` (listens on `http://localhost:9999`).
> - A [Microsoft 365 account for development](https://docs.microsoft.com/microsoftteams/platform/toolkit/accounts).

#### Configurations
1. Open the command box and enter `Python: Create Environment` to create and activate your desired virtual environment. Remember to select `src/requirements.txt` as dependencies to install when creating the virtual environment.
1. In *env/.env.local* (or *env/.env.playground*), set `A2A_AGENT_URL` (default `http://localhost:9999/`) and `ENABLE_STREAMING` (`true`/`false`).

#### Conversation with agent
1. Select the Microsoft 365 Agents Toolkit icon on the left in the VS Code toolbar.
1. In the Account section, sign in with your [Microsoft 365 account](https://docs.microsoft.com/microsoftteams/platform/toolkit/accounts) if you haven't already.
1. Press F5 to start debugging which launches your app in Teams using a web browser. Select `Debug in Teams (Edge)` or `Debug in Teams (Chrome)`.
1. When Teams launches in the browser, select the Add button in the dialog to install your app to Teams.
1. You will receive a welcome message from the agent, or send any message to get a response.

**Congratulations**! You are running an application that can now interact with users in Teams:

> For local debugging using Microsoft 365 Agents Toolkit CLI, you need to do some extra steps described in [Set up your Microsoft 365 Agents Toolkit CLI for local debugging](https://aka.ms/teamsfx-cli-debugging).

![ai chat agent](https://user-images.githubusercontent.com/7642967/258726187-8306610b-579e-4301-872b-1b5e85141eff.png)

### What's included in the template

| Folder       | Contents                                            |
| - | - |
| `.vscode/`   | VS Code files for debugging                         |
| `appPackage/` | Templates for the Teams application manifest        |
| `env/`       | Environment files                                   |
| `infra/`     | Templates for provisioning Azure resources          |
| `src/`       | The source code for the application                 |

The following files can be customized and demonstrate an example implementation to get you started.

| File                                 | Contents                                           |
| - | - |
|`src/agent.py`| Handles the agent app logic, built with Microsoft 365 Agents SDK.|
|`src/config.py`| Defines the environment variables.|
|`src/app.py`| Hosts the agent using aiohttp|


### Additional information and references

- [Microsoft 365 Agents Toolkit Documentations](https://docs.microsoft.com/microsoftteams/platform/toolkit/teams-toolkit-fundamentals)
- [Microsoft 365 Agents Toolkit CLI](https://aka.ms/teamsfx-toolkit-cli)
- [Microsoft 365 Agents Toolkit Samples](https://github.com/OfficeDev/TeamsFx-Samples)
- [Microsoft 365 Agents SDK](https://github.com/microsoft/Agents)
- [Microsoft 365 Agents for Python](https://github.com/microsoft/Agents-for-python)
- [Microsoft 365 Agents SDK QuickStart](https://github.com/microsoft/Agents/tree/main/samples/python/quickstart)
