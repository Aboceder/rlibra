"""2Libra API client (mirrors src/lib/api.ts from Aboceder/rlibra)."""
from __future__ import annotations

import json
import urllib.parse
from typing import Any, Optional

from . import auth, http
from .auth import AuthExpiredError
from .constants import API_BASE, HTTP_TIMEOUT
from .envelope import ApiError, parse_envelope


def _build_url(path: str, params: Optional[dict] = None) -> str:
    url = f"{API_BASE}{path}"
    if params:
        clean = {k: v for k, v in params.items() if v is not None}
        if clean:
            url = f"{url}?{urllib.parse.urlencode(clean)}"
    return url


def _request_api(
    method: str,
    path: str,
    params: Optional[dict] = None,
    payload: Any = None,
    auth_mode: str = "optional",
    headers: Optional[dict] = None,
    timeout: float = HTTP_TIMEOUT,
) -> Any:
    url = _build_url(path, params)
    token = None
    if auth_mode != "none":
        token = auth.get_valid_access_token()
    if auth_mode == "required" and not token:
        if not auth.has_auth():
            raise AuthExpiredError()
        raise ApiError("请先登录 2Libra。", 401, "unauthorized")

    def perform(use_token: Optional[str]) -> Any:
        request_headers = {"Accept": "application/json"}
        if use_token:
            request_headers["Authorization"] = f"Bearer {use_token}"
        if headers:
            for key, value in headers.items():
                if value:
                    request_headers[key] = value
        body = None
        if payload is not None:
            request_headers["Content-Type"] = "application/json"
            body = json.dumps(payload, ensure_ascii=False)
        response = http.request(method, url, headers=request_headers, body=body, timeout=timeout)
        return parse_envelope(response)

    try:
        return perform(token)
    except ApiError as error:
        if token and error.status == 401:
            try:
                refreshed = auth.refresh_access_token(failed_token=token)
            except AuthExpiredError:
                raise
            try:
                return perform(refreshed)
            except ApiError as retry_error:
                if retry_error.status == 401:
                    auth.clear_auth()
                    raise AuthExpiredError()
                if (
                    retry_error.status == 403
                    and retry_error.code == "insufficient_scope"
                    and auth_mode == "optional"
                ):
                    return perform(None)
                raise
        if (
            error.status == 403
            and error.code == "insufficient_scope"
            and auth_mode == "optional"
        ):
            return perform(None)
        if error.status == 401 and auth_mode != "none":
            # A protected endpoint still answers 401 although we sent no token:
            # the stored session is gone/expired, so surface a login prompt.
            auth.clear_auth()
            raise AuthExpiredError()
        raise


# ---------------------------------------------------------------------------
# Read APIs
# ---------------------------------------------------------------------------


def get_latest_posts(page: int = 1, limit: int = 20) -> dict:
    result = _request_api("GET", "/topics/latest", {"page": page, "limit": limit})
    if not isinstance(result, dict) or not isinstance(result.get("posts"), list):
        raise ApiError("帖子列表响应格式异常。", 0)
    return result


def get_hot_posts(page: int = 1, limit: int = 20, period: str = "24h") -> dict:
    result = _request_api("GET", "/topics/hot", {"page": page, "limit": limit, "period": period})
    if not isinstance(result, dict) or not isinstance(result.get("posts"), list):
        raise ApiError("帖子列表响应格式异常。", 0)
    return result


def search_posts(query: str, page: int = 1, limit: int = 20) -> dict:
    result = _request_api("GET", "/search", {"q": query, "type": "posts", "page": page, "limit": limit})
    if not isinstance(result, dict) or not isinstance(result.get("posts"), list):
        raise ApiError("搜索响应格式异常。", 0)
    return result


def get_post(short_id: str) -> dict:
    result = _request_api("GET", f"/topics/{urllib.parse.quote(short_id, safe='')}")
    if not isinstance(result, dict):
        raise ApiError("帖子不存在。", 404, "not_found")
    return result


def get_replies(short_id: str, page: int = 1, limit: int = 30) -> dict:
    result = _request_api(
        "GET",
        f"/topics/{urllib.parse.quote(short_id, safe='')}/replies",
        {"page": page, "limit": limit},
    )
    if result is None:
        raise ApiError("未找到评论。", 404, "not_found")
    if not isinstance(result, dict) or not isinstance(result.get("items"), list):
        raise ApiError("评论列表响应格式异常。", 0)
    return result


def get_emojis() -> list:
    result = _request_api("GET", "/emojis", auth_mode="none")
    if not isinstance(result, list):
        raise ApiError("表情列表响应格式异常。", 0)
    return result


def get_user_about(username: str) -> Optional[dict]:
    return _request_api("GET", f"/users/{urllib.parse.quote(username, safe='')}/about")


# ---------------------------------------------------------------------------
# Authenticated write APIs
# ---------------------------------------------------------------------------


def react_to_topic(short_id: str, payload: dict) -> Any:
    return _request_api(
        "POST",
        f"/topics/{urllib.parse.quote(short_id, safe='')}/reaction",
        payload=payload,
        auth_mode="required",
    )


def react_to_reply(reply_id: str, payload: dict) -> Any:
    return _request_api(
        "POST",
        f"/replies/{urllib.parse.quote(reply_id, safe='')}/reaction",
        payload=payload,
        auth_mode="required",
    )


def create_comment(short_id: str, payload: dict, idempotency_key: str) -> Any:
    return _request_api(
        "POST",
        f"/topics/{urllib.parse.quote(short_id, safe='')}/replies",
        payload=payload,
        auth_mode="required",
        headers={"Idempotency-Key": idempotency_key},
    )


def send_reward(payload: dict, idempotency_key: str) -> Any:
    return _request_api(
        "POST",
        "/rewards",
        payload=payload,
        auth_mode="required",
        headers={"Idempotency-Key": idempotency_key},
    )


def get_coin_balance() -> int:
    result = _request_api("GET", "/me/coins/balance", auth_mode="required")
    if not isinstance(result, dict) or not isinstance(result.get("coins"), (int, float)):
        raise ApiError("金币余额响应格式异常。", 0)
    return int(result.get("coins"))


def get_notifications(
    page: int = 1,
    limit: int = 20,
    notif_type: Optional[str] = None,
    unread_only: bool = False,
    keyword: Optional[str] = None,
) -> dict:
    params: dict = {
        "page": max(1, int(page)),
        "limit": min(50, max(1, int(limit))),
    }
    if notif_type:
        params["type"] = notif_type
    if unread_only:
        params["unread_only"] = "true"
    keyword = (keyword or "").strip()
    if keyword:
        params["keyword"] = keyword
    result = _request_api("GET", "/me/notifications", params, auth_mode="required")
    if not isinstance(result, dict) or not isinstance(result.get("list"), list):
        raise ApiError("通知列表响应格式异常。", 0)
    return result


def get_unread_count() -> int:
    result = _request_api("GET", "/me/notifications/unread-count", auth_mode="required")
    if not isinstance(result, dict) or not isinstance(result.get("unread_count"), (int, float)):
        raise ApiError("未读数响应格式异常。", 0)
    return int(result.get("unread_count"))


def mark_notifications_read(ids: Optional[list] = None) -> None:
    if ids is not None and len(ids) == 0:
        return
    payload = {"id": ids[:100]} if ids else None
    _request_api("POST", "/me/notifications/read", payload=payload, auth_mode="required")


def get_me() -> dict:
    result = _request_api("GET", "/me", auth_mode="required")
    if not isinstance(result, dict) or not isinstance(result.get("username"), str):
        raise ApiError("2Libra 返回了意外的用户信息。", 0)
    return result


def describe_error(error: Exception) -> str:
    if isinstance(error, AuthExpiredError):
        return error.message or "登录已过期，请重新登录 2Libra。"
    if isinstance(error, ApiError):
        message = str(error.message or "请求失败")
        details = []
        if error.code:
            details.append(f"code={error.code}")
        if error.field:
            details.append(f"field={error.field}")
        if error.required_scope:
            details.append("required_scope=" + ",".join(str(x) for x in error.required_scope))
        if details:
            return f"{message}（{'；'.join(details)}）"
        return message
    if isinstance(error, auth.AuthError):
        return error.message
    if isinstance(error, http.NetworkError):
        return str(error)
    return str(error) or "未知错误"