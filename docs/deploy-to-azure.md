# Provision, deploy and "Launch Remote" (environment `dev`)

Goal: run the agent in Azure, as it will run in production, and test it in Teams.

Unlike *Debug in Teams*, the **Launch Remote** configurations do **not** run any lifecycle task:
they only open Teams on `https://teams.microsoft.com/l/app/<TEAMS_APP_ID>?installAppPackage=true...`
(the *Desktop* variant opens the Teams desktop client), with `TEAMS_APP_ID` taken from
`env/.env.dev`. You must run **Provision** and **Deploy** for the `dev` environment first, from the
*Lifecycle* section of the Agents Toolkit panel (or with `atk provision --env dev` and
`atk deploy --env dev`).

## 1. No tunnel

The agent runs on Azure App Service and has its own public HTTPS address
(`https://<web-app>.azurewebsites.net`), so no tunnel is needed.

## 2. Provision (`m365agents.yml` → `provision`)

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

## 3. Deploy (`m365agents.yml` → `deploy`)

`azureAppService/zipDeploy` uploads the `src/` folder (excluding the files listed in
`.webappignore`) to the Web App. App Service installs `src/requirements.txt` during the deployment
(`SCM_DO_BUILD_DURING_DEPLOYMENT=true`) and starts the agent.

> **Comment**
> - No `.env` file is written or uploaded: on Azure the agent reads its configuration from the
>   application settings, which App Service exposes as environment variables.
> - `ANONYMOUS_ALLOWED` is not set, so it defaults to `False`: requests without a token are rejected.
> - Run *Deploy* again after every code change; run *Provision* again only when the infrastructure,
>   the manifest or the settings change.

## 4. VS Code opens Teams

*Launch Remote* opens Teams with the app to install. If Teams shows "This app cannot be found",
upload `appPackage/build/appPackage.dev.zip` manually, as described for
[`local`](debug-in-teams.md#4-vs-code-starts-the-agent-and-teams).

## 5–6. Teams and Bot Service

Same as in [`local`](debug-in-teams.md#5-teams-side). The only difference is that the messaging endpoint read from the Azure Bot
resource is the App Service URL, so the request goes directly to the Web App over HTTPS, still with
the Bot Framework token (`aud = BOT_ID`, that is, the managed identity client ID) in the header.

## 7. The agent

- **7A**: builds the answer.
- **7B**: gets the token for `https://api.botframework.com` through its **managed identity**: no
  client secret exists or is stored anywhere.
- **7C**: sends the answer to Bot Service, which delivers it to Teams.

## 8. Cleanup (start again from scratch)

As in [`local`](debug-in-teams.md#8-cleanup-start-again-from-scratch), delete what provisioning created **and** clear the IDs saved in `env/.env.dev`.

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

Then run *Provision*, *Deploy* and, if needed, [*Publish*](publishing.md) again.

See also: [Key concepts](key-concepts.md), [Publishing](publishing.md).

[Back to the README](../README.md)
