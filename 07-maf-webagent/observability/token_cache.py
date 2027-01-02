# A365 Observability — best-effort instrumentation (verify against official sample)
"""In-memory cache of the app-only Observability API tokens, read synchronously by the exporter."""
import threading
from datetime import datetime, timedelta, timezone

_lock = threading.Lock()
_cache: dict[tuple[str, str], tuple[str, datetime]] = {}
_EXPIRY_BUFFER = timedelta(minutes=5)


def cache_token(agent_id: str, tenant_id: str, token: str, expires_in: timedelta) -> None:
    with _lock:
        _cache[(agent_id, tenant_id)] = (token, datetime.now(timezone.utc) + expires_in)


def get_cached_token(agent_id: str, tenant_id: str) -> str | None:
    with _lock:
        token, expires_at = _cache.get((agent_id, tenant_id), (None, None))
    if expires_at is None or datetime.now(timezone.utc) + _EXPIRY_BUFFER >= expires_at:
        return None
    return token
