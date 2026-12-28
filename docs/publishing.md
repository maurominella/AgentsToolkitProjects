# Publishing

Both launch modes ([*Debug in Teams*](debug-in-teams.md) and
[*Launch Remote*](deploy-to-azure.md)) install the app only for you (sideloading). *Provision*
registers the app in the Teams Developer Portal and *Deploy* uploads the code, but neither makes
the app available to other users. To do that, choose **one** of these paths:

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

## What to run after a change

| What changed | What to do |
|---|---|
| Agent code (`src/`) | *Deploy* only: users get the new version immediately, with no new package or approval |
| Manifest or icons (`appPackage/`) | Increase `version`, then run *Publish* again, or rebuild the zip and update the existing app in the admin center |
| Infrastructure (`infra/`) | *Provision*, then *Deploy* if the code changed too |

## Upload the package as an administrator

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

## Approve the app in the Teams admin center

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

## Make the agent available in Microsoft 365 Copilot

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

[Back to the README](../README.md)
