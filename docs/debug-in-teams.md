# "Debug in Teams" (environment `local`)

Goal: test the agent in the real Teams client **before** deploying it, while the code runs on your
machine. The agent is reachable from the internet through a dev tunnel.

The launch configuration is a VS Code *compound* (`.vscode/launch.json`) whose `preLaunchTask` is
`Start Agent Locally` (`.vscode/tasks.json`). That task runs, in sequence: *Validate
prerequisites*, *Start local tunnel*, *Provision*, *Deploy*.

## 0. Validate prerequisites

The Toolkit checks that you are signed in with a Microsoft 365 account that is allowed to upload
custom apps, and that port 3978 is free.

## 1. Create the tunnel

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

## 2. Provision (`m365agents.local.yml` → `provision`)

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

## 3. Deploy (`m365agents.local.yml` → `deploy`)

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

## 4. VS Code starts the agent and Teams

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

## 5. Teams side

- **5A**: the user writes a message in the chat with the agent.
- **5B**: Teams sends the message to Bot Service, addressed to the `BOT_ID` it reads from the app
  manifest.

## 6. Bot Service side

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

## 7. The agent

- **7A**: uses the user's text to build the answer (for example with Azure OpenAI).
- **7B**: uses `BOT_ID` and its secret to get an app-only token from Entra, with
  `aud = https://api.botframework.com` (that is, Bot Framework).
- **7C**: sends the answer to Bot Service, which delivers it to Teams, which shows it to the user.

## 8. Cleanup (start again from scratch)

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

See also: [Key concepts](key-concepts.md), [Provision, deploy and "Launch Remote"](deploy-to-azure.md).

[Back to the README](../README.md)
