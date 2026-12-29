#!/usr/bin/python3
"""Generate workflow icon PNGs from emoji + rounded backgrounds using AppKit (Swift).

Usage: python3 scripts/make_icons.py [--force]
Requires macOS with Swift (Xcode or Command Line Tools). Output: workflow/icons/<name>.png
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ICONS_DIR = ROOT / "workflow" / "icons"

ICONS = {
    "icon_new.png": ("🆕", "#EAF4FF"),
    "icon_hot.png": ("🔥", "#FFF0E6"),
    "icon_week.png": ("🗓️", "#EEF7F0"),
    "icon_notifications.png": ("🔔", "#FFF6DE"),
    "icon_unread.png": ("📬", "#FFF0E6"),
    "icon_profile.png": ("👤", "#EEF2FF"),
    "icon_login.png": ("🔑", "#FFF6DE"),
    "icon_logout.png": ("🚪", "#F2F2F7"),
    "icon_help.png": ("📖", "#EEF2FF"),
    "icon_external.png": ("🌐", "#EAF4FF"),
    "icon_search.png": ("🔍", "#EEF2FF"),
    "icon_post.png": ("📝", "#F4F1FF"),
    "icon_comment.png": ("💬", "#EAF7F6"),
    "icon_reply.png": ("↩️", "#EAF7F6"),
    "icon_heart.png": ("❤️", "#FFECEF"),
    "icon_gift.png": ("🎁", "#FFF0E6"),
    "icon_refresh.png": ("🔄", "#EEF7F0"),
    "icon_more.png": ("⬇️", "#EEF2FF"),
    "icon_check.png": ("✅", "#EEF7F0"),
    "icon_cancel.png": ("❌", "#FFECEF"),
    "icon_emoji.png": ("😀", "#FFF6DE"),
    "icon_warning.png": ("⚠️", "#FFF3D6"),
    "icon_info.png": ("ℹ️", "#EAF4FF"),
    "icon_back.png": ("⬅️", "#EEF2FF"),
    "icon_pin.png": ("📌", "#FFECEF"),
    "icon_star.png": ("⭐", "#FFF6DE"),
    "icon_follow.png": ("👥", "#EEF2FF"),
    "icon_badge.png": ("🏅", "#FFF6DE"),
    "icon_level.png": ("⬆️", "#EEF7F0"),
    "icon_attr.png": ("⚡", "#FFF6DE"),
    "icon_box.png": ("📦", "#F4F1FF"),
    "icon_system.png": ("📣", "#FFF0E6"),
    "icon_bell.png": ("🔔", "#FFF6DE"),
    "icon_at.png": ("📨", "#EAF4FF"),
    "icon_eye.png": ("👁️", "#EAF4FF"),
    "icon_lock.png": ("🔒", "#F2F2F7"),
}

SWIFT_RENDERER = Path(__file__).resolve().parent / "render_icons.swift"


def render_icons(specs: list) -> None:
    if not SWIFT_RENDERER.exists():
        raise RuntimeError(f"missing Swift renderer: {SWIFT_RENDERER}")
    with tempfile.TemporaryDirectory(prefix="rlibra-icon-") as tmp:
        spec_path = Path(tmp) / "icons.json"
        spec_path.write_text(json.dumps(specs, ensure_ascii=False), encoding="utf-8")
        env = os.environ.copy()
        env["RLIBRA_ICON_SPEC"] = str(spec_path)
        env["RLIBRA_ICON_OUT"] = str(ICONS_DIR)
        proc = subprocess.run(
            ["/usr/bin/swift", str(SWIFT_RENDERER)],
            env=env,
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"swift icon renderer failed: {proc.stderr.strip() or proc.stdout.strip()}")
    for item in specs:
        name = item["name"]
        target = ICONS_DIR / name
        if not target.exists() or target.stat().st_size == 0:
            raise RuntimeError(f"icon was not rendered: {name}")
        # NSImage may render at 2x on Retina displays; normalize to 128x128.
        subprocess.run(
            ["/usr/bin/sips", "-z", "128", "128", str(target)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        os.chmod(target, 0o644)


def main() -> None:
    force = "--force" in sys.argv
    ICONS_DIR.mkdir(parents=True, exist_ok=True)
    # App icon from the original MIT-licensed Rlibra artwork.
    app_icon = ROOT / "workflow" / "icon.png"
    icon_sources = [
        ROOT.parent / "assets" / "icon.png",  # repository layout: <repo>/alfred + <repo>/assets
        Path("/tmp/rlibra/assets/icon.png"),  # standalone development checkout
    ]
    source_icon = next((path for path in icon_sources if path.exists()), None)
    if source_icon and (not app_icon.exists() or force):
        shutil.copyfile(source_icon, app_icon)
        subprocess.run(["/usr/bin/sips", "-Z", "256", str(app_icon)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.chmod(app_icon, 0o644)

    pending = []
    for name, (emoji, bg) in ICONS.items():
        target = ICONS_DIR / name
        if force or not target.exists() or target.stat().st_size == 0:
            pending.append({"name": name, "emoji": emoji, "bg": bg})
    if pending:
        render_icons(pending)
    total = len(list(ICONS_DIR.glob("*.png")))
    print(f"generated {len(pending)} icons ({total} total) in {ICONS_DIR}")


if __name__ == "__main__":
    main()
