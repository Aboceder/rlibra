"""macOS integration helpers used by actions and the login helper."""
from __future__ import annotations

import os
import subprocess
import time
import urllib.parse

from . import paths
from .constants import BUNDLE_ID, SITE_URL

OSASCRIPT = "/usr/bin/osascript"
ALFRED_APP_NAME = "Alfred 5"


def dry_run() -> bool:
    return os.environ.get("RLIBRA_DRY_RUN") == "1"


def _dry_log(kind: str, payload: str) -> None:
    try:
        with open(paths.data_file("dry_run.log"), "a", encoding="utf-8") as handle:
            handle.write(f"{time.time():.3f}\t{kind}\t{payload}\n")
    except Exception:
        pass


def applescript_escape(value: str) -> str:
    return (
        str(value)
        .replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
        .replace("\r", " ")
    )


def run_osascript(script: str, timeout: float = 5.0) -> None:
    if dry_run():
        _dry_log("osascript", script)
        return
    subprocess.run(
        [OSASCRIPT, "-e", script],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=timeout,
        check=False,
    )


def notify(title: str, message: str = "", subtitle: str = "") -> None:
    """Show a macOS notification via osascript (best effort)."""
    safe_title = str(title)[:80]
    safe_message = " ".join(str(message or "").split())[:240]
    script = f'display notification "{applescript_escape(safe_message)}" with title "{applescript_escape(safe_title)}"'
    if subtitle:
        script += f' subtitle "{applescript_escape(str(subtitle)[:80])}"'
    try:
        run_osascript(script, timeout=5.0)
    except Exception:
        pass


def refill(query: str) -> None:
    """Re-open Alfred and fill the query, triggering the matching Script Filter."""
    text = str(query or "")
    # Alfred's search field is single-line; the reply mini-language decodes a
    # literal backslash-n back into a newline, so preserve newlines this way.
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\\n")
    script = f'tell application "{ALFRED_APP_NAME}" to search "{applescript_escape(text)}"'
    try:
        run_osascript(script, timeout=6.0)
    except Exception as error:
        paths.log_error(f"refill failed: {error}\nquery={query[:200]}")


def trigger_textview(argument: str) -> None:
    url = f"alfred://runtrigger/{BUNDLE_ID}/rlview/?argument={urllib.parse.quote(argument, safe='')}"
    if dry_run():
        _dry_log("textview", argument)
        return
    try:
        subprocess.run(
            ["/usr/bin/open", url],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5.0,
            check=False,
        )
    except Exception as error:
        paths.log_error(f"trigger_textview failed: {error}\narg={argument[:200]}")


def open_url(url: str) -> bool:
    if not isinstance(url, str) or not url.startswith(("http://", "https://")):
        return False
    if dry_run():
        _dry_log("open", url)
        return True
    try:
        subprocess.run(
            ["/usr/bin/open", url],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5.0,
            check=False,
        )
        return True
    except Exception:
        return False


def copy_to_clipboard(text: str) -> bool:
    if dry_run():
        _dry_log("copy", text)
        return True
    try:
        subprocess.run(
            ["/usr/bin/pbcopy"],
            input=str(text).encode("utf-8"),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=3.0,
            check=False,
        )
        return True
    except Exception:
        return False


def profile_url(username: str) -> str:
    return f"{SITE_URL}/user/{urllib.parse.quote(str(username), safe='')}/about"