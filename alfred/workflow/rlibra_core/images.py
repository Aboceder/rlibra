"""Image download + local resizing helpers.

Alfred's Text View only renders local images and has no size syntax, so all
remote images (avatars, 2Libra emoji, content images) are downloaded and
pre-scaled with sips into the workflow cache directory.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Iterable, Optional

from . import http, paths

SIPS = "/usr/bin/sips"
AVATAR_SIZE = 64
TEXT_AVATAR_SIZE = 40
EMOJI_SIZE = 24
CONTENT_MAX_PX = 600
MAX_IMAGE_BYTES = 20 * 1024 * 1024


def sha1_hex(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def _atomic_replace(src: Path, dst: Path) -> None:
    try:
        os.replace(str(src), str(dst))
    except OSError:
        try:
            src.unlink()
        except OSError:
            pass


def _sips_resize(src: Path, dst: Path, max_px: int, fmt: str = "png") -> None:
    tmp_out = dst.with_name(f".tmp-{uuid.uuid4().hex}.{fmt}")
    args = [SIPS, "-Z", str(int(max_px))]
    if fmt:
        args += ["-s", "format", fmt]
    args += [str(src), "--out", str(tmp_out)]
    try:
        proc = subprocess.run(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
        if proc.returncode != 0 or not tmp_out.exists() or tmp_out.stat().st_size == 0:
            raise RuntimeError("sips 缩放失败")
        os.replace(str(tmp_out), str(dst))
    finally:
        if tmp_out.exists():
            try:
                tmp_out.unlink()
            except OSError:
                pass


def _download_image(url: str, timeout: float = 8.0) -> bytes:
    response = http.request(
        "GET",
        url,
        headers={"Accept": "image/*,*/*;q=0.8"},
        timeout=timeout,
        binary=True,
    )
    if response.status != 200:
        raise RuntimeError(f"HTTP {response.status}")
    content_type = (response.content_type or "").lower()
    if "text/html" in content_type or "json" in content_type:
        raise RuntimeError("响应不是图片")
    if content_type and not content_type.startswith("image/") and "octet-stream" not in content_type:
        raise RuntimeError(f"不支持的图片类型：{content_type}")
    body = response.body if isinstance(response.body, (bytes, bytearray)) else b""
    if not body:
        raise RuntimeError("图片为空")
    if len(body) > MAX_IMAGE_BYTES:
        raise RuntimeError("图片过大")
    return bytes(body)


def _download_and_resize(url: str, dst: Path, max_px: int, fmt: str = "png", timeout: float = 8.0) -> Path:
    if dst.exists() and dst.stat().st_size > 0:
        return dst
    dst.parent.mkdir(parents=True, exist_ok=True)
    raw = _download_image(url, timeout=timeout)
    paths.TMP_DIR.mkdir(parents=True, exist_ok=True)
    tmp_in = paths.TMP_DIR / f"img-{uuid.uuid4().hex}.download"
    try:
        tmp_in.write_bytes(raw)
        _sips_resize(tmp_in, dst, max_px, fmt)
    finally:
        try:
            tmp_in.unlink()
        except OSError:
            pass
    return dst


# ---------------------------------------------------------------------------
# Avatars
# ---------------------------------------------------------------------------


def avatar_path(url: str, size: int = AVATAR_SIZE) -> Path:
    return paths.AVATAR_CACHE_DIR / f"{sha1_hex(url)}_{int(size)}.png"


def avatar_cached(url: Optional[str], size: int = AVATAR_SIZE) -> Optional[str]:
    if not url or not isinstance(url, str):
        return None
    if url.startswith("data:"):
        return None
    path = avatar_path(url, size)
    try:
        if path.exists() and path.stat().st_size > 0:
            return str(path)
    except OSError:
        pass
    return None


def ensure_avatar(url: Optional[str], size: int = AVATAR_SIZE) -> Optional[str]:
    if not url or not isinstance(url, str) or url.startswith("data:"):
        return None
    if not url.startswith("http://") and not url.startswith("https://"):
        return None
    path = avatar_path(url, size)
    cached = avatar_cached(url, size)
    if cached:
        return cached
    try:
        _download_and_resize(url, path, size, "png", timeout=6.0)
        return str(path)
    except Exception:
        return None


# ---------------------------------------------------------------------------
# 2Libra emoji images
# ---------------------------------------------------------------------------


def emoji_path(img_url: str, size: int = EMOJI_SIZE) -> Path:
    return paths.EMOJI_CACHE_DIR / f"{sha1_hex(img_url)}_{int(size)}.png"


def emoji_cached(img_url: Optional[str], size: int = EMOJI_SIZE) -> Optional[str]:
    if not img_url or not isinstance(img_url, str):
        return None
    path = emoji_path(img_url, size)
    try:
        if path.exists() and path.stat().st_size > 0:
            return str(path)
    except OSError:
        pass
    return None


def ensure_emoji(img_url: Optional[str], size: int = EMOJI_SIZE) -> Optional[str]:
    if not img_url or not isinstance(img_url, str):
        return None
    if not img_url.startswith("http://") and not img_url.startswith("https://"):
        return None
    path = emoji_path(img_url, size)
    cached = emoji_cached(img_url, size)
    if cached:
        return cached
    try:
        _download_and_resize(img_url, path, size, "png", timeout=6.0)
        return str(path)
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Content images
# ---------------------------------------------------------------------------


def content_path(url: str) -> Path:
    return paths.CONTENT_CACHE_DIR / f"{sha1_hex(url)}.png"


def content_cached(url: Optional[str]) -> Optional[str]:
    if not url or not isinstance(url, str):
        return None
    path = content_path(url)
    try:
        if path.exists() and path.stat().st_size > 0:
            return str(path)
    except OSError:
        pass
    return None


def ensure_content_image(url: Optional[str]) -> Optional[str]:
    if not url or not isinstance(url, str):
        return None
    if not (url.startswith("http://") or url.startswith("https://")):
        return None
    path = content_path(url)
    cached = content_cached(url)
    if cached:
        return cached
    try:
        _download_and_resize(url, path, CONTENT_MAX_PX, "png", timeout=10.0)
        return str(path)
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Batch helpers
# ---------------------------------------------------------------------------


def ensure_avatars(urls: Iterable[str], size: int = TEXT_AVATAR_SIZE) -> dict:
    """Download several avatars concurrently. Returns {url: local_path}."""
    unique = []
    seen = set()
    for url in urls:
        if isinstance(url, str) and url.startswith(("http://", "https://")) and url not in seen:
            seen.add(url)
            unique.append(url)
    results: dict = {}
    if not unique:
        return results
    with ThreadPoolExecutor(max_workers=8) as pool:
        for url, path in zip(unique, pool.map(lambda u: ensure_avatar(u, size), unique)):
            if path:
                results[url] = path
    return results


def ensure_emoji_images(emojis: Iterable[dict], size: int = EMOJI_SIZE) -> dict:
    """Download several emoji images concurrently. Returns {code: local_path}."""
    items = {}
    for emoji in emojis:
        code = emoji.get("code")
        img_url = emoji.get("img_url")
        if code and img_url and code not in items:
            items[code] = img_url
    results: dict = {}
    if not items:
        return results
    codes = list(items.keys())
    with ThreadPoolExecutor(max_workers=8) as pool:
        for code, path in zip(codes, pool.map(lambda c: ensure_emoji(items[c], size), codes)):
            if path:
                results[code] = path
    return results


def ensure_content_images(urls: Iterable[str]) -> dict:
    unique = []
    seen = set()
    for url in urls:
        if isinstance(url, str) and url.startswith(("http://", "https://")) and url not in seen:
            seen.add(url)
            unique.append(url)
    results: dict = {}
    if not unique:
        return results
    with ThreadPoolExecutor(max_workers=6) as pool:
        for url, path in zip(unique, pool.map(ensure_content_image, unique)):
            if path:
                results[url] = path
    return results


# ---------------------------------------------------------------------------
# Background avatar prefetch for list icons
# ---------------------------------------------------------------------------

QUEUE_FILE = paths.CACHE_DIR / "avatar_queue.json"
WORKER_LOCK = paths.CACHE_DIR / "avatar_worker.lock"


def prefetch_avatars(urls: Iterable[str], size: int = AVATAR_SIZE) -> None:
    missing = []
    seen = set()
    for url in urls:
        if not isinstance(url, str) or not url.startswith(("http://", "https://")):
            continue
        if url in seen:
            continue
        seen.add(url)
        if avatar_cached(url, size) is None:
            missing.append(url)
    if not missing:
        return
    try:
        if WORKER_LOCK.exists() and time.time() - WORKER_LOCK.stat().st_mtime < 20:
            return
        WORKER_LOCK.write_text(str(os.getpid()), "utf-8")
        # cache module is imported lazily to keep this module light
        from . import cache

        cache.write_json_atomic(QUEUE_FILE, {"size": size, "urls": missing})
        env = os.environ.copy()
        env["RLIBRA_DATA_DIR"] = str(paths.DATA_DIR)
        env["RLIBRA_CACHE_DIR"] = str(paths.CACHE_DIR)
        subprocess.Popen(
            [sys.executable, str(paths.WORKFLOW_DIR / "avatar_worker.py")],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=env,
            start_new_session=True,
        )
    except Exception:
        try:
            WORKER_LOCK.unlink()
        except OSError:
            pass