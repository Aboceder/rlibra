"""Small JSON cache and pagination state helpers."""
from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any, Callable

from . import paths


def read_json(path: Path, default: Any = None) -> Any:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except Exception:
        return default


def write_json_atomic(path: Path, data: Any, mode: int | None = None) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, separators=(",", ":"))
        if mode is not None:
            os.chmod(tmp_name, mode)
        os.replace(tmp_name, str(path))
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def cache_path(name: str) -> Path:
    safe = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in name)
    return paths.API_CACHE_DIR / f"{safe}.json"


def get_cached(name: str, ttl: float, loader: Callable[[], Any], stale_ok: bool = False) -> Any:
    path = cache_path(name)
    entry = read_json(path)
    now = time.time()
    if isinstance(entry, dict) and "ts" in entry and "data" in entry:
        if now - float(entry.get("ts") or 0) < ttl:
            return entry["data"]
    try:
        data = loader()
    except Exception:
        if stale_ok and isinstance(entry, dict) and "data" in entry:
            return entry["data"]
        raise
    try:
        write_json_atomic(path, {"ts": now, "data": data})
    except OSError:
        pass
    return data


def delete_cache(name: str) -> None:
    try:
        cache_path(name).unlink()
    except OSError:
        pass


def delete_cache_prefix(prefix: str) -> None:
    try:
        for path in paths.API_CACHE_DIR.glob(f"{prefix}*.json"):
            try:
                path.unlink()
            except OSError:
                pass
    except OSError:
        pass


# ---------------------------------------------------------------------------
# Pagination state. Alfred has no infinite scroll, so lists keep a per-query
# "loaded page count". Selecting "加载更多" bumps the count and refills Alfred.
# ---------------------------------------------------------------------------

PAGING_FILE = paths.CACHE_DIR / "paging.json"


def _paging_key(scope: str, key: str) -> str:
    return f"{scope}|{key}"


def _load_paging() -> dict:
    data = read_json(PAGING_FILE, {})
    return data if isinstance(data, dict) else {}


def _save_paging(data: dict) -> None:
    try:
        write_json_atomic(PAGING_FILE, data)
    except OSError:
        pass


def get_page(scope: str, key: str) -> int:
    data = _load_paging()
    entry = data.get(_paging_key(scope, key))
    if not isinstance(entry, dict):
        return 1
    ts = float(entry.get("ts") or 0)
    if time.time() - ts > 600:
        return 1
    try:
        return max(1, int(entry.get("page") or 1))
    except (TypeError, ValueError):
        return 1


def set_page(scope: str, key: str, page: int) -> None:
    data = _load_paging()
    data[_paging_key(scope, key)] = {"page": max(1, int(page)), "ts": time.time()}
    _save_paging(data)


def bump_page(scope: str, key: str) -> int:
    current = get_page(scope, key)
    data = _load_paging()
    entry = data.get(_paging_key(scope, key))
    ts_ok = isinstance(entry, dict) and time.time() - float(entry.get("ts") or 0) <= 600
    page = (current if ts_ok else 1) + 1
    data[_paging_key(scope, key)] = {"page": page, "ts": time.time()}
    _save_paging(data)
    return page


def reset_page(scope: str, key: str) -> None:
    data = _load_paging()
    data.pop(_paging_key(scope, key), None)
    _save_paging(data)