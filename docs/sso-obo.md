# Calling downstream services on behalf of the user (SSO + OBO)

Example: the Custom Bot must return the size of the folders in the root of the OneDrive of the user
who writes in Teams. It needs a token that represents that user, issued and signed by Entra, with
`aud` = Microsoft Graph and the delegated scope `Files.Read`.

## Design: a dedicated "obo-sso" app registration

The Custom Bot uses **two identities**:

- **`BOT_ID`**: the *messaging identity*, used only with Bot Service;
- **obo-sso**: a separate Entra app registration, dedicated to SSO and to the on-behalf-of (OBO)
  exchange towards the downstream services.

Keeping them separate isolates the delegated permissions and the secrets of the two roles. In `dev`
it is also mandatory: `BOT_ID` is a managed identity, which cannot be used for SSO.

obo-sso is *generic* in the sense that it serves **every downstream service of this bot**. It
cannot serve other bots, because its Application ID URI contains `BOT_ID` (see below).

## Configuration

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

## Runtime flow: four tokens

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

## SSO or sign-in card?

Without SSO, the Custom Bot sends a *Sign in* card and the user signs in on the Entra page; Entra
redirects to `token.botframework.com` and the Token Service obtains the token. This needs fewer
settings, but:

- the user sees a sign-in prompt;
- the user can sign in with an account different from the Teams one. The token is bound to the Teams
  user who started the sign-in, but not to the same Entra account: to enforce it, compare the `oid`
  claim of the token with `from.aadObjectId`;
- opening a sign-in window is inconvenient or impossible in some clients (mobile, Copilot).

SSO avoids the prompt, always uses the account signed in to Teams, and works in every client.

See also: [Key concepts](key-concepts.md).

[Back to the README](../README.md)
