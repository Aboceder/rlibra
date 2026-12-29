"""2Libra API envelope parsing and error types."""
from __future__ import annotations

import json
from typing import Any, Optional

from .http import HttpResponse


class ApiError(Exception):
    def __init__(
        self,
        message: str,
        status: int = 0,
        code: Optional[str] = None,
        field: Optional[str] = None,
        retry_via_proxy: bool = False,
        required_scope: Optional[list] = None,
        retry_after: Optional[float] = None,
    ):
        super().__init__(message)
        self.message = message
        self.status = int(status or 0)
        self.code = code
        self.field = field
        self.retry_via_proxy = retry_via_proxy
        self.required_scope = required_scope
        self.retry_after = retry_after


def _is_envelope(value: Any) -> bool:
    return isinstance(value, dict) and isinstance(value.get("c"), (int, float)) and not isinstance(value.get("c"), bool)


def parse_envelope(response: HttpResponse) -> Any:
    body = response.body
    if isinstance(body, bytes):
        body = body.decode("utf-8", "replace")
    status = response.status
    content_type = response.content_type or ""
    try:
        payload = json.loads(body)
    except Exception:
        if "text/html" in content_type.lower():
            raise ApiError(
                f"2Libra 返回了 HTML 页面而不是 API 响应（HTTP {status}）。请检查网络或代理设置。",
                status,
                retry_via_proxy=True,
            )
        if not body.strip():
            raise ApiError(f"2Libra 返回了空响应（HTTP {status}）。", status, retry_via_proxy=True)
        raise ApiError(f"无法解析 2Libra 的响应（HTTP {status}）。", status, retry_via_proxy=True)

    if not _is_envelope(payload):
        raise ApiError(f"2Libra 响应格式异常（HTTP {status}）。", status, retry_via_proxy=True)

    code_value = payload.get("c", 0)
    if status < 200 or status >= 300 or code_value != 0:
        message = payload.get("m") or f"请求失败（HTTP {status}）"
        raise ApiError(
            str(message),
            int(code_value or status),
            payload.get("code"),
            payload.get("field"),
            False,
            payload.get("required_scope"),
            payload.get("retry_after"),
        )

    return payload.get("d")