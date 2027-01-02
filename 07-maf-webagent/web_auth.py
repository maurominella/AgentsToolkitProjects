"""Sign-in with Microsoft Entra ID for the web page (authorization code flow, MSAL)."""
import os
import secrets
import time
from dataclasses import dataclass
from functools import lru_cache
from urllib.parse import urlencode

import msal
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

COOKIE = "session_id"
SIGN_IN_SECONDS = 10 * 60  # time allowed to complete the sign-in
SESSION_SECONDS = 8 * 60 * 60

router = APIRouter(prefix="/auth")


@dataclass(frozen=True)
class User:
    id: str  # Entra object ID
    name: str
    email: str


# In memory: the browser only holds a random ID. Restarting the app signs everybody out.
_sign_ins: dict[str, tuple[float, dict]] = {}
_sessions: dict[str, tuple[float, User]] = {}


def _store(items: dict, value, seconds: int) -> str:
    now = time.time()
    for key in [key for key, (expires, _) in items.items() if expires < now]:
        del items[key]
    key = secrets.token_urlsafe(32)
    items[key] = (now + seconds, value)
    return key


def _read(items: dict, key: str | None):
    expires, value = items.get(key or "", (0, None))
    return value if expires > time.time() else None


def _authority() -> str:
    return f"https://login.microsoftonline.com/{os.environ['WEB_TENANT_ID']}"


@lru_cache
def _msal_app() -> msal.ConfidentialClientApplication:
    return msal.ConfidentialClientApplication(
        os.environ["WEB_CLIENT_ID"],
        client_credential=os.environ["WEB_CLIENT_SECRET"],
        authority=_authority(),
    )


def _redirect_with_cookie(url: str, value: str, seconds: int) -> RedirectResponse:
    response = RedirectResponse(url, status_code=303)
    response.set_cookie(
        COOKIE,
        value,
        max_age=seconds,
        httponly=True,
        samesite="lax",
        secure=os.environ["WEB_REDIRECT_URI"].startswith("https://"),
    )
    return response


def current_user(request: Request) -> User | None:
    return _read(_sessions, request.cookies.get(COOKIE))


def require_user(request: Request) -> User:
    """FastAPI dependency for the endpoints that need a signed-in user."""
    user = current_user(request)
    if user is None:
        raise HTTPException(status_code=401, detail="Sign-in required")
    return user


@router.get("/login")
def login():
    # No scopes: MSAL adds the basic ones (openid, profile), enough to know who the user is.
    flow = _msal_app().initiate_auth_code_flow(scopes=[], redirect_uri=os.environ["WEB_REDIRECT_URI"])
    return _redirect_with_cookie(flow["auth_uri"], _store(_sign_ins, flow, SIGN_IN_SECONDS), SIGN_IN_SECONDS)


@router.get("/callback")
def callback(request: Request):
    key = request.cookies.get(COOKIE)
    flow = _read(_sign_ins, key)
    _sign_ins.pop(key or "", None)  # a sign-in can be completed only once
    try:
        # MSAL checks state, nonce and PKCE, and exchanges the code for the ID token.
        result = _msal_app().acquire_token_by_auth_code_flow(flow or {}, dict(request.query_params))
    except ValueError:  # missing, expired or mismatching sign-in
        result = {"error": "invalid_sign_in"}
    if "error" in result:
        print("Sign-in failed:", result["error"], result.get("error_description", ""))
        return HTMLResponse('Sign-in failed. <a href="/auth/login">Try again</a>', status_code=400)

    claims = result["id_token_claims"]
    user = User(claims["oid"], claims.get("name", ""), claims.get("preferred_username", ""))
    return _redirect_with_cookie("/", _store(_sessions, user, SESSION_SECONDS), SESSION_SECONDS)


@router.get("/logout")
def logout(request: Request):
    _sessions.pop(request.cookies.get(COOKIE, ""), None)
    home = os.environ["WEB_REDIRECT_URI"].removesuffix("/auth/callback") + "/"
    url = f"{_authority()}/oauth2/v2.0/logout?{urlencode({'post_logout_redirect_uri': home})}"
    response = RedirectResponse(url, status_code=303)
    response.delete_cookie(COOKIE)
    return response
