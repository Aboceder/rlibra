"""Path helpers. Workflow files live at WORKFLOW_DIR; user data and caches are separate."""
from __future__ import annotations

import os
from pathlib import Path

BUNDLE_ID = "com.rlibra.alfred"


def _default_data_dir() -> Path:
    return Path.home() / "Library/Application Support/Alfred/Workflow Data" / BUNDLE_ID


def _default_cache_dir() -> Path:
    return Path.home() / "Library/Caches/com.runningwithcrayons.Alfred/Workflow Data" / BUNDLE_ID


def _env_path(name: str) -> Path | None:
    value = os.environ.get(name)
    if value and value.strip():
        return Path(value.strip()).expanduser()
    return None


WORKFLOW_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = (
    _env_path("RLIBRA_DATA_DIR")
    or _env_path("alfred_workflow_data")
    or _default_data_dir()
)
CACHE_DIR = (
    _env_path("RLIBRA_CACHE_DIR")
    or _env_path("alfred_workflow_cache")
    or _default_cache_dir()
)

API_CACHE_DIR = CACHE_DIR / "api"
AVATAR_CACHE_DIR = CACHE_DIR / "avatars"
EMOJI_CACHE_DIR = CACHE_DIR / "emoji"
CONTENT_CACHE_DIR = CACHE_DIR / "content"
TMP_DIR = CACHE_DIR / "tmp"

for _directory in (
    DATA_DIR,
    CACHE_DIR,
    API_CACHE_DIR,
    AVATAR_CACHE_DIR,
    EMOJI_CACHE_DIR,
    CONTENT_CACHE_DIR,
    TMP_DIR,
):
    try:
        _directory.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass


def icon_path(name: str) -> str:
    """Absolute path to a workflow icon. Falls back to the app icon."""
    candidate = WORKFLOW_DIR / "icons" / name
    if candidate.exists():
        return str(candidate)
    return str(WORKFLOW_DIR / "icon.png")


def data_file(*parts: str) -> Path:
    path = DATA_DIR.joinpath(*parts)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return path


def log_error(message: str) -> None:
    """Best-effort error log that never prints to stdout (Alfred parses stdout)."""
    try:
        import time

        with open(data_file("error.log"), "a", encoding="utf-8") as handle:
            handle.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {message}\n")
            handle.flush()
            try:
                if handle.tell() > 200_000:
                    handle.seek(0)
            except OSError:
                pass
    except Exception:
        pass