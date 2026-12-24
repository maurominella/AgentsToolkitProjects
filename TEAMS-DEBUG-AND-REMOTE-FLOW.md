# What happens behind "Debug in Teams" and "Launch Remote"

This guide explains, step by step, what the Microsoft 365 Agents Toolkit does when you start a
custom engine agent (bot) from Visual Studio Code, and how a Teams message reaches the agent and
gets an answer.

It refers to the Python projects built with the Microsoft 365 Agents SDK
([04-m365sdk-py-openai](04-m365sdk-py-openai), [06-m365sdk-py-a2a](06-m365sdk-py-a2a)). The
TypeScript projects (01-03) follow the same flow; the main difference is that their runtime
settings are written to `.localConfigs` instead of `.env`.

| Launch configuration | Environment | Where the agent runs | How Bot Service reaches it | Bot identity |
|---|---|---|---|---|
| **Debug in Teams** (Edge / Chrome / Desktop) | `local` | Your machine | Public dev tunnel | Entra app registration + client secret |
| **Launch Remote** (Edge / Chrome / Desktop) | `dev` | Azure App Service | HTTPS endpoint of the Web App | User-assigned managed identity (no secret) |

## Key concepts

- **Bot Service (Bot Framework)**: the Microsoft infrastructure that bridges Teams and your agent.
  Teams never calls the agent directly: it hands the message to Bot Service, which forwards it to
  the agent's *messaging endpoint*.
- **Bot registration**: the record, identified by `BOT_ID`, that tells Bot Service where the agent
  lives (messaging endpoint) and which identity it uses. `BOT_ID` is globally unique.
- **`BOT_ID`**: the client ID of the bot's Entra identity. It appears in three places: the
  Entra identity, the bot registration and the Teams app manifest (`bots[].botId`).
- **`TEAMS_APP_ID`**: the ID of the Teams app (the manifest `id`), registered in the Teams
  Developer Portal. It is different from `BOT_ID`.
- **Two tokens, both app-only** (no user is inside them):
  - **inbound**: issued by Bot Framework, `aud = BOT_ID`, sent with every request to the agent;
  - **outbound**: requested by the agent from Entra, `aud = https://api.botframework.com`, used to
    send replies back.
- **Who wrote the message** is not in the token: it is in the activity itself (`from.name`,
  `from.aadObjectId`). A *delegated* user token (for example to call Microsoft Graph on behalf of
  the user) requires a separate OAuth/SSO flow, configured in the bot registration's
  *OAuth Connection Settings*.

## "Debug in Teams" (environment `local`)

Goal: test the agent in the real Teams client **before** deploying it, while the code runs on your
machine. The agent is reachable from the internet through a dev tunnel.

The launch configuration is a VS Code *compound* (`.vscode/launch.json`) whose `preLaunchTask` is
`Start Agent Locally` (`.vscode/tasks.json`). That task runs, in sequence: *Validate
prerequisites*, *Start local tunnel*, *Provision*, *Deploy*.

### 0. Validate prerequisites

The Toolkit checks that you are signed in with a Microsoft 365 account that is allowed to upload
custom apps, and that port 3978 is free.

### 1. Create the tunnel

The *Start local tunnel* task creates a dev tunnel that forwards a public HTTPS URL to
`http://localhost:3978`, and writes it to `env/.env.local` as `BOT_ENDPOINT` and `BOT_DOMAIN`.

> **Comment**
> - The tunnel is created with `"access": "public"`, so anyone can reach it without signing in.
>   This is required: Bot Service cannot sign in to a dev tunnel. Security is enforced by the agent,
>   which validates the token on every request (see step 6).
> - A new tunnel, with a new URL, is created at every debug session. This is why provisioning runs
>   every time: it must update the messaging endpoint of the bot registration.
> - You do not need to create or protect the tunnel yourself; `devtunnel list` shows only tunnels
>   you create manually.

### 2. Provision (`m365agents.local.yml` → `provision`)

| Step | Action | What it does |
|---|---|---|
| 2A | `teamsApp/create` | Creates the Teams app in the Teams Developer Portal and writes its ID to `env/.env.local` as `TEAMS_APP_ID`. |
| 2B | `aadApp/create` | Creates the Entra app registration of the bot (multi-tenant, with a service principal and a client secret). Writes `BOT_ID` and `BOT_OBJECT_ID` to `env/.env.local` and `SECRET_BOT_PASSWORD` to `env/.env.local.user`. |
| 2C | `botFramework/create` | Creates or updates the bot registration on **dev.botframework.com** with `BOT_ID`, messaging endpoint `${BOT_ENDPOINT}/api/messages` and the Microsoft Teams channel. |
| 2D–2E | `teamsApp/zipAppPackage` | Resolves the `${{...}}` placeholders of `appPackage/manifest.json` (including `TEAMS_APP_ID` and `BOT_ID`) into `appPackage/build/manifest.local.json`, and zips it with the icons into `appPackage/build/appPackage.local.zip`. |
| — | `teamsApp/validateAppPackage` | Validates the package against the Teams rules. |
| 2F | `teamsApp/update` | Updates the Teams app created in 2A with the zip. |

> **Comment**
> - In `local` the bot registration lives on dev.botframework.com, so it does **not** appear as an
>   *Azure Bot* resource in the Azure portal. No Azure subscription is needed.
> - Provisioning is idempotent: once `TEAMS_APP_ID` and `BOT_ID` exist in `env/.env.local`, it
>   reuses them instead of creating new ones.
> - Nothing is *published*: the app is not submitted to the organization catalog.

### 3. Deploy (`m365agents.local.yml` → `deploy`)

In `local`, deploy does only one thing: `file/createOrUpdateEnvironmentFile` writes `.env` in the
project root with the values the agent needs at runtime:

- `CONNECTIONS__SERVICE_CONNECTION__SETTINGS__CLIENTID` = `BOT_ID`
- `CONNECTIONS__SERVICE_CONNECTION__SETTINGS__CLIENTSECRET` = the bot secret (used to reply, step 7B)
- `CONNECTIONS__SERVICE_CONNECTION__SETTINGS__TENANTID` = the tenant
- the Azure OpenAI settings (endpoint, deployment, key or authentication type).

> **Comment**
> - `TEAMS_APP_ID` and `BOT_ENDPOINT` stay in `env/.env.local`: the agent does not need them.
> - The agent never reads these variables by name. `load_dotenv()` loads `.env`, then
>   `load_configuration_from_env(os.environ)` turns all `CONNECTIONS__...` variables into the SDK
>   configuration used by `MsalConnectionManager` and by `jwt_authorization_middleware`.
> - `CONNECTIONS__SERVICE_CONNECTION__SETTINGS__ANONYMOUS_ALLOWED` must be `False` (or absent).
>   The Agents Playground deploy writes `True` to the **same** `.env`; if the local deploy does not
>   overwrite it, the agent accepts requests without a token through a public tunnel. Make sure
>   `m365agents.local.yml` sets it explicitly to `"False"`.

### 4. VS Code starts the agent and Teams

- **4A**: the *Start Python* configuration runs `src/app.py` under the debugger. The agent listens
  on `localhost:3978` and is reachable from the internet through the tunnel.
- **4B**: the browser opens
  `https://teams.microsoft.com/l/app/<TEAMS_APP_ID>?installAppPackage=true...`, which asks Teams to
  install the app for you (sideloading).

> **Comment**
> - If Teams shows **"This app cannot be found"**, keep the debug session running and upload the
>   package manually: *Apps* (⊞) → *Manage your apps* → *Upload an app* → *Upload a custom app* →
>   `appPackage/build/appPackage.local.zip`.
> - Make sure the browser is signed in with the same account and tenant used by the Toolkit.
> - The many *"Could not read source map"* messages in the Debug Console come from the browser
>   debugger attached to the Teams web pages. They are not errors of the agent and can be ignored.

### 5. Teams side

- **5A**: the user writes a message in the chat with the agent.
- **5B**: Teams sends the message to Bot Service, addressed to the `BOT_ID` it reads from the app
  manifest.

### 6. Bot Service side

- **6A**: looks up the bot registration by `BOT_ID` in the Bot Framework global registry.
- **6B**: reads the messaging endpoint from the registration.
- **6C**: issues an app-only token on behalf of Bot Framework, with `aud = BOT_ID`.
- **6D**: sends the message, as an *activity* (Activity Protocol), to the messaging endpoint, with
  the token in the `Authorization: Bearer` header. The request passes through the tunnel without
  tunnel-level authentication and reaches the agent.

> **Comment**
> - The token is not a signature of the message: it travels next to it, in the HTTP header.
> - The agent (`jwt_authorization_middleware`) validates signature, issuer, expiry and
>   `aud = BOT_ID`. A request without a token gets **401** when anonymous access is disabled.
> - Quick check while debugging (expected result: `401`):
>
>   ```bash
>   source <(grep '^BOT_ENDPOINT=' env/.env.local)
>   curl -s -o /dev/null -w '%{http_code}\n' -X POST -H 'Content-Type: application/json' \
>     -d '{}' "$BOT_ENDPOINT/api/messages"
>   ```

### 7. The agent

- **7A**: uses the user's text to build the answer (for example with Azure OpenAI).
- **7B**: uses `BOT_ID` and its secret to get an app-only token from Entra, with
  `aud = https://api.botframework.com` (that is, Bot Framework).
- **7C**: sends the answer to Bot Service, which delivers it to Teams, which shows it to the user.

## "Launch Remote" (environment `dev`)

Goal: run the agent in Azure, as it will run in production, and test it in Teams.

Unlike *Debug in Teams*, the **Launch Remote** configurations do **not** run any lifecycle task:
they only open Teams on `https://teams.microsoft.com/l/app/<TEAMS_APP_ID>?installAppPackage=true...`
(the *Desktop* variant opens the Teams desktop client), with `TEAMS_APP_ID` taken from
`env/.env.dev`. You must run **Provision** and **Deploy** for the `dev` environment first, from the
*Lifecycle* section of the Agents Toolkit panel (or with `atk provision --env dev` and
`atk deploy --env dev`).

### 1. No tunnel

The agent runs on Azure App Service and has its own public HTTPS address
(`https://<web-app>.azurewebsites.net`), so no tunnel is needed.

### 2. Provision (`m365agents.yml` → `provision`)

| Step | Action | What it does |
|---|---|---|
| 2A | `teamsApp/create` | Creates the Teams app in the Teams Developer Portal and writes `TEAMS_APP_ID` to `env/.env.dev`. |
| 2B | `arm/deploy` (`infra/azure.bicep`) | Creates the Azure resources in the selected subscription and resource group (see below), and writes the outputs (`BOT_ID`, `BOT_DOMAIN`, `BOT_AZURE_APP_SERVICE_RESOURCE_ID`, ...) to `env/.env.dev`. |
| 2C–2D | `teamsApp/zipAppPackage` | Builds `appPackage/build/appPackage.dev.zip` from the manifest, with `BOT_ID` and `TEAMS_APP_ID`. |
| — | `teamsApp/validateAppPackage` | Validates the package. |
| 2E | `teamsApp/update` | Updates the Teams app with the zip. |

Resources created by `infra/azure.bicep`:

- a **user-assigned managed identity**: its client ID becomes `BOT_ID`. It replaces the app
  registration and the secret used in `local`;
- an **App Service plan** and a **Web App** (Linux, Python, started with Gunicorn and the aiohttp
  worker). The runtime settings are written as **App Service application settings**: the
  `CONNECTIONS__...` values (`CLIENTID` = managed identity, `AUTHTYPE` = `UserManagedIdentity`,
  `TENANTID`) and the Azure OpenAI settings;
- an **Azure Bot** resource (`infra/botRegistration/azurebot.bicep`), visible in the Azure portal,
  with app type *UserAssignedMSI*, messaging endpoint `https://<web-app>/api/messages` and the
  Microsoft Teams channel.

> **Comment**
> - If `AZURE_SUBSCRIPTION_ID` and `AZURE_RESOURCE_GROUP_NAME` are empty in `env/.env.dev`, the
>   Toolkit asks you to choose them during provisioning.
> - The App Service plan SKU (`B1` by default, in `infra/azure.parameters.json`) has a cost.
> - With API-key authentication, the Azure OpenAI key is stored as a plain application setting.
>   Prefer Entra ID authentication with the managed identity, or a Key Vault reference.

### 3. Deploy (`m365agents.yml` → `deploy`)

`azureAppService/zipDeploy` uploads the `src/` folder (excluding the files listed in
`.webappignore`) to the Web App. App Service installs `src/requirements.txt` during the deployment
(`SCM_DO_BUILD_DURING_DEPLOYMENT=true`) and starts the agent.

> **Comment**
> - No `.env` file is written or uploaded: on Azure the agent reads its configuration from the
>   application settings, which App Service exposes as environment variables.
> - `ANONYMOUS_ALLOWED` is not set, so it defaults to `False`: requests without a token are rejected.
> - Run *Deploy* again after every code change; run *Provision* again only when the infrastructure,
>   the manifest or the settings change.

### 4. VS Code opens Teams

*Launch Remote* opens Teams with the app to install. If Teams shows "This app cannot be found",
upload `appPackage/build/appPackage.dev.zip` manually, as described for `local`.

### 5–6. Teams and Bot Service

Same as in `local`. The only difference is that the messaging endpoint read from the Azure Bot
resource is the App Service URL, so the request goes directly to the Web App over HTTPS, still with
the Bot Framework token (`aud = BOT_ID`, that is, the managed identity client ID) in the header.

### 7. The agent

- **7A**: builds the answer.
- **7B**: gets the token for `https://api.botframework.com` through its **managed identity**: no
  client secret exists or is stored anywhere.
- **7C**: sends the answer to Bot Service, which delivers it to Teams.

## Beyond testing: publishing

Both launch modes install the app only for you (sideloading). To make the agent available to other
users, run **Publish** (`m365agents.yml` → `publish`, `teamsApp/publishAppPackage`): it submits the
package to the organization catalog, where a Teams administrator must approve it in the Teams admin
center.
