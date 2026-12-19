"""Entra ID (bearer JWT) protection for the A2A server."""

import asyncio

import jwt
from starlette.datastructures import Headers
from starlette.responses import JSONResponse


class EntraIdAuthMiddleware:
    """ASGI middleware that requires a valid Entra ID access token on every request,
    except the public paths (Agent Card, favicon).

    The token must be signed by Entra ID for the tenant, have the API as audience and
    carry the required delegated scope (scp claim).
    """

    def __init__(self, app, *, tenant_id: str, audience: str, required_scope: str, public_paths: set[str]):
        self.app = app
        self.required_scope = required_scope
        self.public_paths = public_paths
        self.jwks_client = jwt.PyJWKClient(
            f"https://login.microsoftonline.com/{tenant_id}/discovery/v2.0/keys", cache_keys=True
        )
        # v1 tokens: iss=sts.windows.net, aud=App ID URI; v2 tokens: iss=login.microsoftonline.com, aud=client ID
        self.issuers = [f"https://sts.windows.net/{tenant_id}/", f"https://login.microsoftonline.com/{tenant_id}/v2.0"]
        self.audiences = [audience]
        if audience.startswith("api://"):
            self.audiences.append(audience.removeprefix("api://"))

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] in self.public_paths:
            await self.app(scope, receive, send)
            return

        authorization = Headers(scope=scope).get("authorization", "")
        if not authorization.lower().startswith("bearer "):
            await self._unauthorized("Missing bearer token")(scope, receive, send)
            return

        token = authorization[7:]
        try:
            # PyJWKClient downloads the signing keys with a blocking call: keep it off the event loop
            signing_key = await asyncio.to_thread(self.jwks_client.get_signing_key_from_jwt, token)
            claims = jwt.decode(
                token, signing_key.key, algorithms=["RS256"], audience=self.audiences, issuer=self.issuers
            )
        except jwt.PyJWTError as e:
            await self._unauthorized(f"Invalid token: {e}")(scope, receive, send)
            return

        if self.required_scope not in claims.get("scp", "").split():
            response = JSONResponse({"error": f"Missing scope {self.required_scope}"}, status_code=403)
            await response(scope, receive, send)
            return

        await self.app(scope, receive, send)

    @staticmethod
    def _unauthorized(message: str) -> JSONResponse:
        return JSONResponse({"error": message}, status_code=401, headers={"WWW-Authenticate": "Bearer"})
