"""OAuth token storage, refresh and current-user helpers.

Tokens are stored with 0600 permissions in Alfred's Workflow Data directory.
No client secret is used; login uses OAuth 2.0 Authorization Code + PKCE via a
temporary loopback callback server (see login.py).
"""
from __future__ import annotations

import fcntl
import time
import urllib.parse
from contextlib import contextmanager
from typing import Any, Optional

from . import cache, http, paths
from .constants import API_BASE, OAUTH_CLIENT_ID, OAUTH_TOKEN_URL
from .envelope import ApiError, parse_envelope

AUTH_FILE = paths.DATA_DIR / "auth.json"
AUTH_LOCK_FILE = paths.DATA_DIR / "auth.lock"
AUTH_FIELDS = (
    "id",
    "username",
    "avatar_url",
    "level",
    "is_pro",
    "role",
    "user_number",
    "display_name",
)


class AuthError(Exception):
    def __init__(self, message: str, status: Optional[int] = None):
        super().__init__(message)
        self.message = message
        self.status = status


class AuthExpiredError(AuthError):
    def __init__(self, message: str = "登录已过期，请重新登录 2Libra。"):
        super().__init__(message, 401)


@contextmanager
def _auth_lock():
    paths.DATA_DIR.mkdir(parents=True, exist_ok=True)
    try:
        handle = open(AUTH_LOCK_FILE, "a+")
    except OSError:
        yield
        return
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        yield
    finally:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        try:
            handle.close()
        except OSError:
            pass


def load_auth() -> Optional[dict]:
    data = cache.read_json(AUTH_FILE)
    if isinstance(data, dict) and data.get("access_token"):
        return data
    return None


def save_auth(data: dict) -> None:
    cache.write_json_atomic(AUTH_FILE, data, mode=0o600)
    try:
        AUTH_FILE.chmod(0o600)
    except OSError:
        pass


def clear_auth() -> None:
    try:
        AUTH_FILE.unlink()
    except OSError:
        pass


def has_auth() -> bool:
    return load_auth() is not None


def user_snapshot() -> Optional[dict]:
    data = load_auth()
    if not data:
        return None
    user = data.get("user")
    return user if isinstance(user, dict) and user.get("username") else None


def update_user_snapshot(user: dict) -> None:
    if not isinstance(user, dict):
        return
    with _auth_lock():
        data = cache.read_json(AUTH_FILE)
        if not isinstance(data, dict):
            return
        snapshot = {}
        for field in AUTH_FIELDS:
            if field in user:
                snapshot[field] = user.get(field)
        data["user"] = snapshot
        save_auth(data)


def _apply_token_payload(data: dict, payload: dict) -> dict:
    now = time.time()
    try:
        expires_in = float(payload.get("expires_in") or 3600)
    except (TypeError, ValueError):
        expires_in = 3600.0
    expires_at = now + max(30.0, expires_in - 30.0)
    data["access_token"] = payload.get("access_token")
    refresh = payload.get("refresh_token")
    if refresh:
        data["refresh_token"] = refresh
    data["expires_at"] = expires_at
    if payload.get("scope"):
        data["scope"] = payload.get("scope")
    data["token_type"] = payload.get("token_type") or data.get("token_type") or "Bearer"
    data["updated_at"] = now
    return data


def save_token_payload(payload: dict, fallback_refresh_token: Optional[str] = None) -> dict:
    with _auth_lock():
        data = cache.read_json(AUTH_FILE)
        if not isinstance(data, dict):
            data = {}
        if fallback_refresh_token and not payload.get("refresh_token"):
            data["refresh_token"] = fallback_refresh_token
        _apply_token_payload(data, payload)
        if not data.get("refresh_token") and fallback_refresh_token:
            data["refresh_token"] = fallback_refresh_token
        save_auth(data)
        return data


def token_request(params: dict) -> dict:
    body = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
    response = http.request(
        "POST",
        OAUTH_TOKEN_URL,
        headers={
            "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        body=body,
    )
    payload = parse_envelope(response)
    if not isinstance(payload, dict) or not isinstance(payload.get("access_token"), str) or not payload.get("access_token"):
        raise AuthError("2Libra 未返回有效的访问令牌。")
    return payload


def _token_expired(data: dict) -> bool:
    try:
        return time.time() >= float(data.get("expires_at") or 0)
    except (TypeError, ValueError):
        return True


def _do_refresh(failed_token: Optional[str] = None) -> Optional[str]:
    """Refresh under the file lock. Returns None when the session is gone."""
    with _auth_lock():
        data = cache.read_json(AUTH_FILE)
        if not isinstance(data, dict) or not data.get("access_token"):
            return None
        token = data.get("access_token")
        if failed_token and token != failed_token and not _token_expired(data):
            return token
        if not failed_token and not _token_expired(data):
            return token
        refresh = data.get("refresh_token")
        if not refresh:
            try:
                AUTH_FILE.unlink()
            except OSError:
                pass
            return None
        try:
            payload = token_request(
                {
                    "grant_type": "refresh_token",
                    "refresh_token": refresh,
                    "client_id": OAUTH_CLIENT_ID,
                }
            )
        except ApiError as error:
            if error.status in (400, 401) or error.code in (400, 401):
                try:
                    AUTH_FILE.unlink()
                except OSError:
                    pass
                return None
            raise
        _apply_token_payload(data, payload)
        if not data.get("refresh_token"):
            data["refresh_token"] = refresh
        save_auth(data)
        return data.get("access_token")


def get_valid_access_token() -> Optional[str]:
    data = load_auth()
    if not data:
        return None
    if not _token_expired(data):
        return data.get("access_token")
    if not data.get("refresh_token"):
        clear_auth()
        return None
    try:
        return _do_refresh()
    except Exception:
        # Network trouble while refreshing: keep the auth file and surface as
        # a signed-out state for this invocation.
        return None


def refresh_access_token(failed_token: Optional[str] = None) -> str:
    data = load_auth()
    if not data:
        raise AuthExpiredError()
    try:
        token = _do_refresh(failed_token)
    except AuthError:
        raise
    except Exception as error:
        raise AuthError(f"刷新登录状态失败：{error}")
    if not token:
        raise AuthExpiredError()
    return token


def fetch_current_user(token: Optional[str] = None) -> Optional[dict]:
    if token is None:
        token = get_valid_access_token()
    if not token:
        return None
    response = http.request(
        "GET",
        f"{API_BASE}/me",
        headers={"Accept": "application/json", "Authorization": f"Bearer {token}"},
    )
    user = parse_envelope(response)
    if not isinstance(user, dict) or not isinstance(user.get("username"), str):
        raise ApiError("2Libra 返回了意外的用户信息。", 0)
    return user