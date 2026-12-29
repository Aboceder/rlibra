#!/usr/bin/python3
"""Background worker that pre-fetches 64px avatar icons for Script Filter results.

Script Filters must return instantly, so uncached avatars are queued here. Once
downloaded, the next run of the Script Filter shows them as item icons.
"""
from __future__ import annotations

import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

WORKFLOW_DIR = Path(__file__).resolve().parent
if str(WORKFLOW_DIR) not in sys.path:
    sys.path.insert(0, str(WORKFLOW_DIR))

from rlibra_core import cache, images, paths  # noqa: E402


def main() -> None:
    try:
        data = cache.read_json(images.QUEUE_FILE, {})
        urls = data.get("urls") if isinstance(data, dict) else []
        size = int(data.get("size") or images.AVATAR_SIZE) if isinstance(data, dict) else images.AVATAR_SIZE
        if isinstance(urls, list) and urls:
            unique = []
            seen = set()
            for url in urls:
                if isinstance(url, str) and url.startswith(("http://", "https://")) and url not in seen:
                    seen.add(url)
                    unique.append(url)
            # Drop URLs that have already been cached by a previous worker run.
            pending = [u for u in unique if images.avatar_cached(u, size) is None][:40]
            if pending:
                with ThreadPoolExecutor(max_workers=6) as pool:
                    list(pool.map(lambda u: images.ensure_avatar(u, size), pending))
    finally:
        try:
            images.WORKER_LOCK.unlink()
        except OSError:
            pass


if __name__ == "__main__":
    try:
        main()
    except Exception:
        try:
            images.WORKER_LOCK.unlink()
        except OSError:
            pass