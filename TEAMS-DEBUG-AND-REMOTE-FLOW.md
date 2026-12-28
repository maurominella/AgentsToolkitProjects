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

## Contents

- [Key concepts](#key-concepts)
  - [Calling downstream services on behalf of the user (SSO + OBO)](#calling-downstream-services-on-behalf-of-the-user-sso--obo)
- ["Debug in Teams" (environment `local`)](#debug-in-teams-environment-local)
- ["Launch Remote" (environment `dev`)](#launch-remote-environment-dev)
- [Beyond testing: publishing](#beyond-testing-publishing)
  - [What to run after a change](#what-to-run-after-a-change)
  - [Upload the package as an administrator](#upload-the-package-as-an-administrator)
  - [Approve the app in the Teams admin center](#approve-the-app-in-the-teams-admin-center)
  - [Make the agent available in Microsoft 365 Copilot](#make-the-agent-available-in-microsoft-365-copilot)

## Key concepts

- **Bot Service (Bot Framework)**: the Microsoft infrastructure that bridges Teams and your agent.
  Teams never calls the agent directly: it hands the message to Bot Service, which forwards it to
  the agent's *messaging endpoint*.
- **Bot registration**: the record, identified by `BOT_ID`, that tells Bot Service where the agent
  lives (messaging endpoint) and which identity it uses. `BOT_ID` is globally unique.
  - In `dev` it is an **Azure resource**: you create it as **Azure Bot**, and its resource type is
    `Microsoft.BotService/botServices`, listed in the portal under **Bot Services**. The name can
    be confusing, because "Bot Service" also designates the Microsoft infrastructure above.
  - In `local` it is not an Azure resource: it lives on dev.botframework.com.
  - In this guide, **Azure Bot** is this registration, while **Custom Bot** is the real bot: your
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
  [Calling downstream services on behalf of the user](#calling-downstream-services-on-behalf-of-the-user-sso--obo).

### Calling downstream services on behalf of the user (SSO + OBO)

Example: the Custom Bot must return the size of the folders in the root of the OneDrive of the user
who writes in Teams. It needs a token that represents that user, issued and signed by Entra, with
`aud` = Microsoft Graph and the delegated scope `Files.Read`.

#### Design: a dedicated "obo-sso" app registration

The Custom Bot uses **two identities**:

- **`BOT_ID`**: the *messaging identity*, used only with Bot Service;
- **obo-sso**: a separate Entra app registration, dedicated to SSO and to the on-behalf-of (OBO)
  exchange towards the downstream services.

Keeping them separate isolates the delegated permissions and the secrets of the two roles. In `dev`
it is also mandatory: `BOT_ID` is a managed identity, which cannot be used for SSO.

obo-sso is *generic* in the sense that it serves **every downstream service of this bot**. It
cannot serve other bots, because its Application ID URI contains `BOT_ID` (see below).

#### Configuration

| Where | Setting | Value |
|---|---|---|
| obo-sso app registration | Application ID URI | `api://botid-<BOT_ID>` (for a standalone bot). The API belongs to obo-sso even though the URI contains the bot ID. |
| | Expose an API | Scope `access_as_user`, with the Teams clients pre-authorized: `1fec8e78-bce4-4aaf-ab1b-5451cc387264` (desktop and mobile) and `5e3ce6c0-2b1f-4285-8d4b-75ee78787346` (web). Other Microsoft 365 clients, such as Copilot, have their own client IDs. |
| | API permissions | The **delegated** permissions of every downstream service, for example Microsoft Graph `Files.Read`, with user or admin consent. |
| | Redirect URI (Web) | `https://token.botframework.com/.auth/web/redirect` |
| | Certificates & secrets | A client secret. |
| Teams app manifest | `webApplicationInfo.id` | obo-sso client ID (different from `bots[].botId`). |
| | `webApplicationInfo.resource` | `api://botid-<BOT_ID>` |
| | `validDomains` | Add `token.botframework.com`. |
| Azure Bot → OAuth Connection Settings | Service Provider | *Microsoft Entra ID v2 with client secrets* |
| | Client id / Client secret | obo-sso client ID and secret. |
| | Token Exchange URL | `api://botid-<BOT_ID>` |
| | Tenant ID | Your tenant. |
| | Scopes | `api://botid-<BOT_ID>/access_as_user` |
| Custom Bot secrets | obo-sso client ID + secret | Used to create a confidential client application that performs the OBO exchange. |

> **Comment**
> - `api://botid-<BOT_ID>` must be **identical** in three places: the Application ID URI of
>   obo-sso, `webApplicationInfo.resource` and the Token Exchange URL of the OAuth connection.
> - The Scopes field names the resource too. A scope is `<resource>/<permission>`: a bare permission
>   such as `Files.Read` means Microsoft Graph (`https://graph.microsoft.com/Files.Read`).

#### Runtime flow: four tokens

| # | Token | On behalf of | `aud` | Purpose |
|---|---|---|---|---|
| 1 | Inbound | Bot Framework (app) | `BOT_ID` | Bot Service → Custom Bot |
| 2 | SSO | **User** | obo-sso (`api://botid-<BOT_ID>`) | Teams → Custom Bot, input of the exchange |
| 3 | Downstream | **User** | Microsoft Graph | Custom Bot → Graph |
| 4 | Outbound | Custom Bot (app) | `https://api.botframework.com` | Custom Bot → Bot Service, to reply |

1. The message arrives with token 1, as usual.
2. The Custom Bot needs the user token and **starts a sign-in**: with the SDK, `auth_handlers=[...]`
   on the route does it. With SSO, Teams silently obtains token 2 from Entra for the signed-in user
   and sends it to the bot (`signin/tokenExchange`). The Bot Framework Token Service stores it per
   user, and the Custom Bot reads it with `agent_app.auth.get_token(context, "<handler>")`.
3. The Custom Bot, as the obo-sso **confidential client**, exchanges token 2 for token 3 (OBO).
   Only obo-sso can do it, because token 2 is addressed to obo-sso: the `BOT_ID` credentials cannot.
   One exchange is needed for each downstream resource:

   ```python
   sso_token = (await agent_app.auth.get_token(context, "SSO")).token

   cca = msal.ConfidentialClientApplication(
       OBO_APP_ID,
       authority=f"https://login.microsoftonline.com/{TENANT_ID}",
       client_credential=OBO_APP_SECRET,
   )
   graph = cca.acquire_token_on_behalf_of(
       user_assertion=sso_token,
       scopes=["https://graph.microsoft.com/Files.Read"],
   )
   ```

   The SDK can do the same exchange with `agent_app.auth.exchange_token(context, scopes=[...],
   auth_handler_id="SSO")`, using an SDK connection configured with the obo-sso credentials
   (`OBOCONNECTIONNAME` in the handler settings).
4. The Custom Bot calls Graph with token 3, builds the answer and replies with token 4.

> **Comment**
> - All tokens are **issued and signed by Entra** (token 1 by Bot Framework). Tokens 2 and 3
>   represent the user, but the user does not sign them.
> - The user token is **not** created together with token 1: it exists only after the sign-in.
> - Consent is still needed once, from the user or, for everyone, from an administrator.
>   Otherwise the SSO fails and the user sees the sign-in card.
> - **Alternative without OBO in the bot**: one OAuth connection per downstream resource, with
>   the downstream scopes (for example `Files.Read`) in the Scopes field. The Token Service performs
>   the exchange and the Custom Bot only calls `get_token`.
> - The code above is a sketch: this flow has not been tested yet in the projects of this
>   repository.

#### SSO or sign-in card?

Without SSO, the Custom Bot sends a *Sign in* card and the user signs in on the Entra page; Entra
redirects to `token.botframework.com` and the Token Service obtains the token. This needs fewer
settings, but:

- the user sees a sign-in prompt;
- the user can sign in with an account different from the Teams one. The token is bound to the Teams
  user who started the sign-in, but not to the same Entra account: to enforce it, compare the `oid`
  claim of the token with `from.aadObjectId`;
- opening a sign-in window is inconvenient or impossible in some clients (mobile, Copilot).

SSO avoids the prompt, always uses the account signed in to Teams, and works in every client.

[Back to contents](#contents)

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

### 8. Cleanup (start again from scratch)

Provisioning reuses the IDs saved in `env/.env.local`. To repeat it from scratch, delete what it
created **and** clear those IDs. If you only clear the IDs, provisioning creates new objects and the
old ones stay behind, orphaned.

1. Stop the debug session: the agent and the tunnel stop.
2. In Teams, uninstall the app: *Apps* (⊞) → *Manage your apps* → the app → *Uninstall*. Stopping
   the debugger does not remove it.
3. In the [Teams Developer Portal](https://dev.teams.microsoft.com/apps), delete the app with ID
   `TEAMS_APP_ID`, and under *Tools* → *Bot management* delete the bot registration with ID
   `BOT_ID`.
4. Delete the Entra app registration of the bot (its service principal is deleted with it):

   ```bash
   az ad app delete --id <BOT_ID>
   ```

5. Clear the generated values:
   - in `env/.env.local`: `TEAMS_APP_ID`, `TEAMS_APP_TENANT_ID`, `BOT_ID`, `BOT_OBJECT_ID`,
     `BOT_DOMAIN`, `BOT_ENDPOINT`;
   - in `env/.env.local.user`: `SECRET_BOT_PASSWORD` (keep the Azure OpenAI values);
   - optionally delete `.env` and `appPackage/build/`, which are regenerated.

The next *Debug in Teams* recreates everything with new IDs.

[Back to contents](#contents)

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
> - **After provisioning, the Web App exists but contains no code.** Runtime, application
>   settings, managed identity and startup command (`gunicorn ... app:app`) are already set, but
>   `src/` is uploaded only by *Deploy*. Until then the Web App is empty and does not work: the
>   startup command cannot find `app.py`, so opening its URL probably shows an error such as
>   *Application Error* rather than the default App Service page. The Azure Bot already points to
>   it, so messages from Teams fail until you deploy.
> - **App Service on Linux runs every app in a container.** Here the container uses a
>   Microsoft-provided Python image: *Deploy* copies the code to `/home/site/wwwroot`, App Service
>   installs `requirements.txt` and runs the startup command. No Dockerfile is needed. You can also
>   bring your own Docker image (*Web App for Containers*). App Service on Windows does not use
>   containers: apps run in a sandbox on the host.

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

### 8. Cleanup (start again from scratch)

As in `local`, delete what provisioning created **and** clear the IDs saved in `env/.env.dev`.

1. Delete the four Azure resources created by `infra/azure.bicep`. They share the same name,
   `bot<RESOURCE_SUFFIX>` (see `BOT_DOMAIN`):

   ```bash
   RG=<AZURE_RESOURCE_GROUP_NAME>; N=bot<RESOURCE_SUFFIX>
   az resource delete -g $RG -n $N --resource-type Microsoft.BotService/botServices
   az webapp delete -g $RG -n $N
   az appservice plan delete -g $RG -n $N --yes
   az identity delete -g $RG -n $N
   ```

   > **Warning**: delete the whole resource group (`az group delete -n $RG`) only if it was
   > created for this agent alone. A shared resource group may contain other resources, such as
   > Foundry projects, storage accounts or other bots.

2. Remove the Teams app:
   - in Teams, uninstall it (*Apps* (⊞) → *Manage your apps* → the app → *Uninstall*);
   - in the [Teams Developer Portal](https://dev.teams.microsoft.com/apps), delete the app with ID
     `TEAMS_APP_ID`;
   - if you published it (`TEAMS_APP_PUBLISHED_APP_ID` is set) or uploaded it as an administrator,
     also delete it from the admin center (in the Teams admin center: *Teams apps* → *Manage apps* →
     the app → *Actions* → *Delete*).
3. Clear the generated values in `env/.env.dev`: `TEAMS_APP_ID`, `TEAMS_APP_TENANT_ID`, `BOT_ID`,
   `BOT_TENANT_ID`, `BOT_DOMAIN`, `BOT_AZURE_APP_SERVICE_RESOURCE_ID`,
   `TEAMS_APP_PUBLISHED_APP_ID` and the `CONNECTIONS__...` values (they are outputs of
   `azure.bicep` and are written again). Clear `RESOURCE_SUFFIX` to get new resource names; keep
   `AZURE_SUBSCRIPTION_ID` and `AZURE_RESOURCE_GROUP_NAME` to reuse them, or clear them to be asked
   again.

Then run *Provision*, *Deploy* and, if needed, *Publish* again.

[Back to contents](#contents)

## Beyond testing: publishing

Both launch modes install the app only for you (sideloading). *Provision* registers the app in the
Teams Developer Portal and *Deploy* uploads the code, but neither makes the app available to other
users. To do that, choose **one** of these paths:

| Path | What happens | Approval |
|---|---|---|
| **Publish** in the Toolkit (`m365agents.yml` → `publish`, `teamsApp/publishAppPackage`) | Submits the package to the organization catalog | Yes, by an administrator |
| [Teams Developer Portal](https://dev.teams.microsoft.com/apps) → the app → *Publish* → *Publish to your org* | Same result as *Publish*; no zip to upload, because *Provision* already registered the app there | Yes, by an administrator |
| [Teams admin center](https://admin.teams.microsoft.com/policies/manage-apps) → *Manage apps* → *Upload new app* | An administrator adds the zip to the catalog | No |
| [Microsoft 365 admin center](https://admin.microsoft.com) → upload a custom app | An administrator uploads the zip, chooses the users and installs the app for them | No |

- **You are not an administrator**: run *Publish*, then ask for the
  [approval](#approve-the-app-in-the-teams-admin-center).
- **You are an administrator**: [upload the package](#upload-the-package-as-an-administrator) to the
  Microsoft 365 admin center. *Publish* is not needed.

### What to run after a change

| What changed | What to do |
|---|---|
| Agent code (`src/`) | *Deploy* only: users get the new version immediately, with no new package or approval |
| Manifest or icons (`appPackage/`) | Increase `version`, then run *Publish* again, or rebuild the zip and update the existing app in the admin center |
| Infrastructure (`infra/`) | *Provision*, then *Deploy* if the code changed too |

### Upload the package as an administrator

1. Build the package: Microsoft 365 Agents Toolkit panel → *Utility* → *Zip App Package*,
   environment `dev`. The result is `appPackage/build/appPackage.dev.zip`. *Deploy* does not build
   it, and a zip built before the last manifest change still contains the old values.
2. Check that the package contains the IDs of `env/.env.dev`:

   ```bash
   grep -E '^(TEAMS_APP_ID|BOT_ID)=' env/.env.dev
   unzip -p appPackage/build/appPackage.dev.zip manifest.json | grep -E '"(id|botId)"'
   ```

3. In the Microsoft 365 admin center, upload the zip as a custom app, assign it first only to
   yourself and install it.
4. Test the agent in Teams (*Apps* (⊞) → search for the app) and, if the manifest contains
   [`copilotAgents`](#make-the-agent-available-in-microsoft-365-copilot), in Microsoft 365 Copilot.
   Then extend it to the other users.

> **Comment**
> - **Wrong `BOT_ID` when building from the terminal**: `atk package --env dev` also loads the
>   `.env` file in the project root. If a local debug session left a `BOT_ID` there, it overrides
>   the one in `env/.env.dev`: the package is valid, but it points to the `local` bot. Pass the
>   right value explicitly:
>
>   ```bash
>   BOT_ID=$(sed -n 's/^BOT_ID=//p' env/.env.dev) atk package --env dev
>   ```
>
> - The app may take hours to appear in the Teams admin center. This does not prevent using it.
> - Different apps can have the same name, for example after provisioning a project again. Compare
>   the description and the developer name, or list the IDs with the Teams PowerShell module:
>   `Get-TeamsApp -DistributionMethod organization | Format-Table DisplayName, Id, ExternalId`.
>   `ExternalId` is the manifest `id`, that is, `TEAMS_APP_ID`.

### Approve the app in the Teams admin center

This step is needed only after *Publish* (from the Toolkit or the Developer Portal).

*Publish* does **not** make the app available yet: it *submits* it, and the Toolkit writes the
catalog ID to `env/.env.dev` as `TEAMS_APP_PUBLISHED_APP_ID`. At the end it shows the link to the
Teams admin center.

1. Open the [Teams admin center](https://admin.teams.microsoft.com/policies/manage-apps) →
   *Teams apps* → *Manage apps*.
2. Find the app (for example filter by status *Submitted*) and open it.
3. The app shows **Pending action** under the **Publish** button. This is not an error: the
   pending action is the administrator's approval. Select **Publish**.

> **Comment**
> - No permission or setup policy needs to change for the approval.
> - If **Publish** (or *Upload new app*, *Delete*, *Block app*) is disabled and a banner says
>   *"We're setting up your new app management experience... This can take up to 30 minutes"*, the
>   portal is still enabling the feature: wait, reload the page and try again.
> - After the approval, users find the app in the Teams store under *Built for your org*. Who can
>   install it is governed by the app permission policies.
> - Each new version published with *Publish* must be approved again.
> - **Increase `version` in `appPackage/manifest.json` before every new *Publish*** of an app that
>   is already in the catalog (for example `1.0.0` → `1.0.1`), after any change to the manifest or
>   the package. With the same version, the update is rejected with `Unable to call Graph API. API:
>   publishTeamsAppUpdate. Error: BadRequest`. Do not confuse it with `manifestVersion`, the schema
>   version.

### Make the agent available in Microsoft 365 Copilot

The template manifest describes only a Teams bot (`bots`). To use the same agent also in Microsoft
365 Copilot as a **custom engine agent**, add `copilotAgents` to `appPackage/manifest.json`:

```json
"copilotAgents": {
  "customEngineAgents": [
    {
      "type": "bot",
      "id": "${{BOT_ID}}"
    }
  ]
}
```

Requirements:

- `id` must match `bots[].botId`, and that bot must include the `personal` scope;
- the app short name and short description must be defined;
- the manifest version must support `copilotAgents` (the template uses 1.31, which does).

> **Note**: the `personal` scope is a **prerequisite, not a switch**. It enables the one-to-one
> chat with the bot in Teams, but it does not make the app available in Copilot: the
> `copilotAgents.customEngineAgents` entry is what does it, and it must point to a bot that has the
> `personal` scope. The template bot already has it.

If the app is already in the catalog, increase `version` in the manifest (see above). Then:

- **as an administrator**, rebuild the zip and
  [upload it](#upload-the-package-as-an-administrator);
- **otherwise**, run **Publish** again: it rebuilds the package with the new manifest, updates the
  app in the Teams Developer Portal and submits it to the catalog. Then have the new version
  approved in the Teams admin center. If the previous submission is still pending, check *Last
  updated* to make sure you approve the latest version.

*Provision* and *Deploy* are not needed, because neither the infrastructure nor the code changes.

Users with a Microsoft 365 Copilot license find the agent in the Copilot agent store, and
administrators see it under *Agents* in the Microsoft 365 admin center.

> **Comment**
> - Without `copilotAgents`, the app is only a Teams app: it appears among the Teams apps and the
>   *Integrated apps* of the Microsoft 365 admin center, but not as an agent.
> - Replace the template placeholders ("My App, Inc.", `example.com` URLs, short and full
>   descriptions) before publishing to the organization.
> - Being listed as an agent does not add Agent 365 identity or telemetry: those require the
>   Agent 365 integration (blueprint and Microsoft OpenTelemetry instrumentation).

[Back to contents](#contents)
