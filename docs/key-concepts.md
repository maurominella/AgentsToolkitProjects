# Key concepts

These guides explain, step by step, what the Microsoft 365 Agents Toolkit does when you start a
custom engine agent (bot) from Visual Studio Code, and how a Teams message reaches the agent and
gets an answer.

They refer to the Python projects built with the Microsoft 365 Agents SDK
([04-m365sdk-py-openai](../04-m365sdk-py-openai), [06-m365sdk-py-a2a](../06-m365sdk-py-a2a)). The
TypeScript projects (01-03) follow the same flow; the main difference is that their runtime
settings are written to `.localConfigs` instead of `.env`.

| Launch configuration | Environment | Where the agent runs | How Bot Service reaches it | Bot identity |
|---|---|---|---|---|
| [**Debug in Teams**](debug-in-teams.md) (Edge / Chrome / Desktop) | `local` | Your machine | Public dev tunnel | Entra app registration + client secret |
| [**Launch Remote**](deploy-to-azure.md) (Edge / Chrome / Desktop) | `dev` | Azure App Service | HTTPS endpoint of the Web App | User-assigned managed identity (no secret) |

## Terms

- **Bot Service (Bot Framework)**: the Microsoft infrastructure that bridges Teams and your agent.
  Teams never calls the agent directly: it hands the message to Bot Service, which forwards it to
  the agent's *messaging endpoint*.
- **Bot registration**: the record, identified by `BOT_ID`, that tells Bot Service where the agent
  lives (messaging endpoint) and which identity it uses. `BOT_ID` is globally unique.
  - In `dev` it is an **Azure resource**: you create it as **Azure Bot**, and its resource type is
    `Microsoft.BotService/botServices`, listed in the portal under **Bot Services**. The name can
    be confusing, because "Bot Service" also designates the Microsoft infrastructure above.
  - In `local` it is not an Azure resource: it lives on dev.botframework.com.
  - In these guides, **Azure Bot** is this registration, while **Custom Bot** is the real bot: your
    code, which runs on your machine (`local`) or in an Azure App Service (`dev`).
- **`BOT_ID`**: the client ID of the bot's Entra identity. It appears in three places: the
  Entra identity, the bot registration and the Teams app manifest (`bots[].botId`).
- **`TEAMS_APP_ID`**: the ID of the Teams app (the manifest `id`), registered in the Teams
  Developer Portal. It is different from `BOT_ID`.
- **Two messaging tokens, both app-only** (no user is inside them), always present:
  - **inbound**: issued by Bot Framework, `aud = BOT_ID`, sent with every request to the agent;
  - **outbound**: requested by the agent from Entra, `aud = https://api.botframework.com`, used to
    send replies back.
- **Who wrote the message** is not in the token: it is in the activity itself (`from.name`,
  `from.aadObjectId`). This tells the Custom Bot *who* the user is, but grants no access to the
  user's data.
- **Acting on behalf of the user** (for example reading the user's OneDrive through Microsoft
  Graph) requires a **delegated user token** for the downstream service. See
  [Calling downstream services on behalf of the user](sso-obo.md).

[Back to the README](../README.md)
