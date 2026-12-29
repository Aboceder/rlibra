"""HTTP transport with direct / proxy fallback, mirroring the original Rlibra client.

Supports standard proxy environment variables and macOS system proxy settings.
POST requests are never retried automatically to avoid duplicate side effects.
"""
from __future__ import annotations

import json
import os
import re
import socket
import ssl
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Optional, Union

from . import paths
from .constants import HTTP_TIMEOUT, USER_AGENT


class NetworkError(Exception):
    """Raised when a request never produced an HTTP response."""


class HttpResponse:
    def __init__(self, status: int, content_type: str, body: Union[str, bytes]):
        self.status = status
        self.content_type = content_type or ""
        self.body = body


_PROXY_CACHE_FILE = paths.CACHE_DIR / "_proxy.json"
_TRANSPORT_FILE = paths.CACHE_DIR / "_transport.json"
_PROXY_TTL = 60.0


def _normalize_proxy_url(value: Optional[str]) -> Optional[str]:
    raw = (value or "").strip()
    if not raw:
        return None
    candidate = raw if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", raw) else f"http://{raw}"
    try:
        parsed = urllib.parse.urlsplit(candidate)
        if parsed.scheme not in ("http", "https"):
            return None
        if not parsed.hostname:
            return None
        # urlsplit/urlunsplit round-trip
        return urllib.parse.urlunsplit(parsed)
    except Exception:
        return None


def _read_env_proxy() -> Optional[str]:
    for key in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
        proxy = _normalize_proxy_url(os.environ.get(key))
        if proxy:
            return proxy
    return None


def _read_mac_system_proxy() -> Optional[str]:
    if os.uname().sysname != "Darwin":
        return None
    try:
        output = subprocess.check_output(
            ["/usr/sbin/scutil", "--proxy"], stderr=subprocess.DEVNULL, timeout=1.0
        ).decode("utf-8", "replace")
    except Exception:
        return None
    for scheme in ("HTTPS", "HTTP"):
        enabled = re.search(rf"\b{scheme}Enable\s*:\s*1\b", output)
        host_match = re.search(rf"\b{scheme}Proxy\s*:\s*(\S+)", output)
        port_match = re.search(rf"\b{scheme}Port\s*:\s*(\d+)", output)
        if not enabled or not host_match or not port_match:
            continue
        host = host_match.group(1).strip().strip('"')
        port = port_match.group(1)
        if not host or host == "0.0.0.0":
            continue
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        proxy = _normalize_proxy_url(f"http://{host}:{port}")
        if proxy:
            return proxy
    return None


def detect_proxy() -> Optional[str]:
    if os.environ.get("RLIBRA_NO_PROXY") == "1":
        return None
    try:
        cached = json.loads(_PROXY_CACHE_FILE.read_text("utf-8"))
        if isinstance(cached, dict) and time.time() - float(cached.get("ts") or 0) < _PROXY_TTL:
            return cached.get("value")
    except Exception:
        pass
    value = _read_env_proxy() or _read_mac_system_proxy()
    try:
        _PROXY_CACHE_FILE.write_text(
            json.dumps({"ts": time.time(), "value": value}), "utf-8"
        )
    except OSError:
        pass
    return value


def _preferred_transport() -> Optional[str]:
    try:
        data = json.loads(_TRANSPORT_FILE.read_text("utf-8"))
        if isinstance(data, dict) and time.time() - float(data.get("ts") or 0) < 600:
            return data.get("value")
    except Exception:
        pass
    return None


def _remember_transport(value: str) -> None:
    try:
        _TRANSPORT_FILE.write_text(json.dumps({"ts": time.time(), "value": value}), "utf-8")
    except OSError:
        pass


def _sanitize_url(url: str) -> str:
    # Percent-encode non-ASCII characters while preserving existing escapes.
    return urllib.parse.quote(url, safe=":/?&=#%+@[]!$,;'()*~")


def _decode_body(raw: bytes, binary: bool) -> Union[str, bytes]:
    if binary:
        return raw
    return raw.decode("utf-8", "replace")


def _request_once(
    method: str,
    url: str,
    headers: dict,
    body: Optional[bytes],
    timeout: float,
    proxy_url: Optional[str],
    binary: bool,
) -> HttpResponse:
    handlers = []
    if proxy_url:
        handlers.append(urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url}))
    else:
        handlers.append(urllib.request.ProxyHandler({}))
    context = ssl.create_default_context()
    handlers.append(urllib.request.HTTPSHandler(context=context))
    opener = urllib.request.build_opener(*handlers)

    request = urllib.request.Request(_sanitize_url(url), data=body, headers=headers, method=method)
    try:
        with opener.open(request, timeout=timeout) as response:
            content_type = response.headers.get("content-type", "") if response.headers else ""
            raw = response.read()
            return HttpResponse(int(response.status), content_type, _decode_body(raw, binary))
    except urllib.error.HTTPError as error:
        try:
            raw = error.read()
        except Exception:
            raw = b""
        content_type = ""
        try:
            content_type = error.headers.get("content-type", "") if error.headers else ""
        except Exception:
            pass
        return HttpResponse(int(error.code or 0), content_type, _decode_body(raw, binary))


def request(
    method: str,
    url: str,
    headers: Optional[dict] = None,
    body: Optional[Union[str, bytes]] = None,
    timeout: float = HTTP_TIMEOUT,
    binary: bool = False,
) -> HttpResponse:
    """Perform an HTTP request and return the response (including 4xx/5xx statuses).

    Raises NetworkError when no HTTP response could be obtained.
    """
    method = method.upper()
    merged_headers = {
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
    }
    if headers:
        for key, value in headers.items():
            if value is not None and value != "":
                merged_headers[key] = value

    raw_body: Optional[bytes] = None
    if body is not None:
        raw_body = body if isinstance(body, bytes) else str(body).encode("utf-8")

    proxy_url = detect_proxy()
    preferred = _preferred_transport()
    if preferred == "proxy" and proxy_url:
        transports = ["proxy", "direct"]
    elif proxy_url:
        transports = ["direct", "proxy"]
    else:
        transports = ["direct"]

    last_error: Optional[Exception] = None
    for transport in transports:
        using_proxy = transport == "proxy"
        attempts = 1 if using_proxy else (2 if method == "GET" else 1)
        for attempt in range(attempts):
            try:
                response = _request_once(
                    method,
                    url,
                    merged_headers,
                    raw_body,
                    timeout,
                    proxy_url if using_proxy else None,
                    binary,
                )
                _remember_transport(transport)
                return response
            except (urllib.error.URLError, socket.timeout, TimeoutError, ssl.SSLError, OSError) as error:
                last_error = error
                reason = getattr(error, "reason", None) or error
                # For security/validation style errors, retrying through a proxy
                # may still help (matching the original client's proxy fallback).
                if attempt + 1 < attempts:
                    time.sleep(0.25)
                    continue
                break

    reason = getattr(last_error, "reason", None) or last_error
    raise NetworkError(f"网络请求失败：{reason}")


def request_json(
    method: str,
    url: str,
    headers: Optional[dict] = None,
    body: Optional[str] = None,
    timeout: float = HTTP_TIMEOUT,
) -> HttpResponse:
    merged = {"Accept": "application/json"}
    if headers:
        merged.update(headers)
    return request(method, url, headers=merged, body=body, timeout=timeout)