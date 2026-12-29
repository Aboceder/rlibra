#!/usr/bin/python3
"""Build / install Rlibra.alfredworkflow.

Usage:
  python3 build.py                 # generate workflow/info.plist + Rlibra.alfredworkflow
  python3 build.py --install       # also install into the active Alfred preferences
  python3 build.py --install --restart   # ... and restart Alfred to load it

The workflow objects use fixed UUIDs so that reinstalling updates the same
workflow instead of creating duplicates.
"""
from __future__ import annotations

import argparse
import json
import os
import plistlib
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WORKFLOW_DIR = ROOT / "workflow"
OUTPUT_FILE = ROOT / "Rlibra.alfredworkflow"
BUNDLE_ID = "com.rlibra.alfred"
WORKFLOW_VERSION = "1.0.0"
WORKFLOW_UID = "A7F3E4C2-6B1D-4C8E-9F2A-3D5B7C9E1A4F"

# Fixed object UIDs
UID_FILTER_RL = "3C1A9B10-5D2E-4F40-9A61-000000000001"
UID_FILTER_RLN = "3C1A9B10-5D2E-4F40-9A61-000000000002"
UID_FILTER_RLU = "3C1A9B10-5D2E-4F40-9A61-000000000003"
UID_ACTION = "3C1A9B10-5D2E-4F40-9A61-000000000010"
UID_TRIGGER = "3C1A9B10-5D2E-4F40-9A61-000000000020"
UID_TEXTVIEW = "3C1A9B10-5D2E-4F40-9A61-000000000021"

README_TEXT = """# Rlibra for Alfred

非官方 2Libra 客户端 Alfred Workflow，参考 Raycast 扩展 Rlibra（https://github.com/Aboceder/rlibra，MIT）实现。

## 快速开始
- 输入 `rl` 打开主菜单：最新帖子、今日热议、近期热议、通知、未读通知、个人信息 / 登录、帮助、退出登录。
- 输入 `rl 关键词` 搜索全站帖子（至少 2 个字符）。
- 输入 `rln` 打开通知中心，`rlu` 只看未读通知。
- 输入 `rl help` 在 Alfred 文本视图中查看完整命令、快捷键与金币规则。

## 常用快捷键
- 帖子：↩ 阅读 · ⌘↩ 浏览器打开 · ⌥↩ 互动列表 · ⌃↩ 表态 · ⇧↩ 打赏
- 互动列表：↩ 回复 · ⌥↩ 表态 · ⌃↩ 打赏 · ⌘↩ 复制内容 / 查看详情
- 通知：↩ 打开并标为已读 · ⌘↩ 浏览器打开 · ⌥↩ 仅标为已读

## 登录
使用 2Libra 官方 OAuth 2.0 PKCE 流程，在浏览器中授权，令牌仅保存在本机 Alfred Workflow Data 目录（0600）。

本 Workflow 独立开发，与 2Libra 官方无关；内容版权归原作者所有。
"""


def script_filter_config(keyword: str, mode: str, title: str, subtext: str) -> dict:
    return {
        "alfredfiltersresults": False,
        "alfredfiltersresultsmatchmode": 0,
        "argumenttreatemptyqueryasnil": False,
        "argumenttrimmode": 0,
        "argumenttype": 1,
        "escaping": 102,
        "keyword": keyword,
        "queuedelaycustom": 3,
        "queuedelayimmediatelyinitially": True,
        "queuedelaymode": 0,
        "queuemode": 1,
        "runningsubtext": "正在加载 2Libra…",
        "script": f'/usr/bin/python3 rlibra.py {mode} "$1"',
        "scriptargtype": 1,
        "scriptfile": "",
        "subtext": subtext,
        "title": title,
        "type": 0,
        "withspace": True,
    }


def make_script_filter(uid: str, keyword: str, mode: str, title: str, subtext: str) -> dict:
    return {
        "config": script_filter_config(keyword, mode, title, subtext),
        "type": "alfred.workflow.input.scriptfilter",
        "uid": uid,
        "version": 3,
    }


def make_action() -> dict:
    return {
        "config": {
            "concurrently": False,
            "escaping": 102,
            "script": '/usr/bin/python3 action.py "$1"',
            "scriptargtype": 1,
            "scriptfile": "",
            "type": 0,
        },
        "type": "alfred.workflow.action.script",
        "uid": UID_ACTION,
        "version": 2,
    }


def make_trigger() -> dict:
    return {
        "config": {
            "availableviaurlhandler": True,
            "triggerid": "rlview",
        },
        "type": "alfred.workflow.trigger.external",
        "uid": UID_TRIGGER,
        "version": 1,
    }


def make_text_view() -> dict:
    return {
        "config": {
            "behaviour": 2,
            "fontmode": 0,
            "fontsizing": 0,
            "footertext": "Rlibra · 2Libra 客户端",
            "inputfile": "textview.py",
            "inputtype": 1,
            "loadingtext": "正在加载内容…",
            "outputmode": 0,
            "scriptinput": 0,
            "spellchecking": 0,
            "stackview": False,
        },
        "type": "alfred.workflow.userinterface.text",
        "uid": UID_TEXTVIEW,
        "version": 1,
    }


def make_connections(uid: str, destination: str) -> dict:
    return {
        uid: [
            {
                "destinationuid": destination,
                "modifiers": 0,
                "modifiersubtext": "",
                "vitoclose": False,
            }
        ]
    }


def build_info_plist() -> dict:
    objects = [
        make_script_filter(UID_FILTER_RL, "rl", "rl", "Rlibra", "浏览 2Libra 帖子、搜索、通知与互动"),
        make_script_filter(UID_FILTER_RLN, "rln", "rln", "Rlibra 通知", "2Libra 通知中心：筛选、搜索与已读管理"),
        make_script_filter(UID_FILTER_RLU, "rlu", "rlu", "Rlibra 未读", "只看 2Libra 未读通知"),
        make_action(),
        make_trigger(),
        make_text_view(),
    ]
    connections = {
        UID_FILTER_RL: make_connections(UID_FILTER_RL, UID_ACTION)[UID_FILTER_RL],
        UID_FILTER_RLN: make_connections(UID_FILTER_RLN, UID_ACTION)[UID_FILTER_RLN],
        UID_FILTER_RLU: make_connections(UID_FILTER_RLU, UID_ACTION)[UID_FILTER_RLU],
        UID_TRIGGER: make_connections(UID_TRIGGER, UID_TEXTVIEW)[UID_TRIGGER],
    }
    uidata = {
        UID_FILTER_RL: {"x": 40, "y": 40},
        UID_FILTER_RLN: {"x": 40, "y": 150},
        UID_FILTER_RLU: {"x": 40, "y": 260},
        UID_ACTION: {"x": 300, "y": 150},
        UID_TRIGGER: {"x": 40, "y": 380},
        UID_TEXTVIEW: {"x": 300, "y": 380},
    }
    return {
        "bundleid": BUNDLE_ID,
        "category": "Productivity",
        "createdby": "Rlibra",
        "description": "非官方 2Libra 客户端：匿名浏览帖子与评论、全站搜索、通知中心、OAuth 登录、回复、表态、打赏与个人信息。参考 Aboceder/rlibra。",
        "disabled": False,
        "name": "Rlibra",
        "objects": objects,
        "readme": README_TEXT,
        "uidata": uidata,
        "connections": connections,
        "variablesdontexport": [],
        "version": WORKFLOW_VERSION,
        "webaddress": "https://github.com/Aboceder/rlibra",
    }


def write_info_plist() -> Path:
    path = WORKFLOW_DIR / "info.plist"
    with open(path, "wb") as handle:
        plistlib.dump(build_info_plist(), handle, sort_keys=True)
    return path


SCRIPT_FILES = {"rlibra.py", "action.py", "textview.py", "login.py", "avatar_worker.py"}


def normalize_permissions() -> None:
    for name in SCRIPT_FILES:
        path = WORKFLOW_DIR / name
        if path.exists():
            os.chmod(path, 0o755)
    for path in WORKFLOW_DIR.rglob("*"):
        if path.is_file() and path.suffix in (".py", ".plist", ".png") and path.name not in SCRIPT_FILES:
            os.chmod(path, 0o644)


def iter_workflow_files():
    for path in sorted(WORKFLOW_DIR.rglob("*")):
        if not path.is_file():
            continue
        parts = path.relative_to(WORKFLOW_DIR).parts
        if any(part == "__pycache__" or part.startswith(".") for part in parts):
            continue
        if path.suffix in (".pyc", ".pyo"):
            continue
        yield path


def build_package() -> Path:
    if OUTPUT_FILE.exists():
        OUTPUT_FILE.unlink()
    with zipfile.ZipFile(OUTPUT_FILE, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in iter_workflow_files():
            arcname = path.relative_to(WORKFLOW_DIR).as_posix()
            info = zipfile.ZipInfo(arcname)
            info.date_time = time.localtime(path.stat().st_mtime)[:6]
            info.compress_type = zipfile.ZIP_DEFLATED
            mode = 0o755 if (path.name in SCRIPT_FILES or os.access(path, os.X_OK)) else 0o644
            if path.name in ("textview.py", "login.py", "avatar_worker.py", "rlibra.py", "action.py"):
                mode = 0o755
            else:
                mode = 0o644
            info.external_attr = (mode & 0xFFFF) << 16
            archive.writestr(info, path.read_bytes())
    os.chmod(OUTPUT_FILE, 0o644)
    return OUTPUT_FILE


def active_alfred_prefs() -> Path:
    support = Path.home() / "Library" / "Application Support" / "Alfred"
    prefs_file = support / "prefs.json"
    try:
        data = json.loads(prefs_file.read_text("utf-8"))
        for key in ("current", "prefs", "syncfolder"):
            value = data.get(key) if isinstance(data, dict) else None
            if isinstance(value, str) and value:
                candidate = Path(value).expanduser()
                if (candidate / "workflows").is_dir():
                    return candidate
    except Exception:
        pass
    # Default non-synced location
    return support / "Alfred.alfredpreferences"


def install(restart: bool = False) -> Path:
    prefs = active_alfred_prefs()
    workflows_dir = prefs / "workflows"
    if not workflows_dir.is_dir():
        raise RuntimeError(f"Alfred workflows directory not found: {workflows_dir}")
    target = workflows_dir / f"user.workflow.{WORKFLOW_UID}"
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True, exist_ok=True)
    for path in iter_workflow_files():
        rel = path.relative_to(WORKFLOW_DIR)
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dest)
        if path.name in SCRIPT_FILES:
            os.chmod(dest, 0o755)
        else:
            os.chmod(dest, 0o644)
    for name in SCRIPT_FILES:
        candidate = target / name
        if candidate.exists():
            os.chmod(candidate, 0o755)
    print(f"installed workflow: {target}")
    if restart:
        restart_alfred()
    return target


def restart_alfred() -> None:
    subprocess.run(
        ["/usr/bin/osascript", "-e", 'tell application "Alfred 5" to quit'],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    time.sleep(1.0)
    subprocess.run(
        ["/usr/bin/open", "-a", "Alfred 5"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    time.sleep(1.5)
    print("restarted Alfred 5")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--install", action="store_true", help="install into the active Alfred preferences")
    parser.add_argument("--restart", action="store_true", help="restart Alfred after installing")
    args = parser.parse_args()

    normalize_permissions()
    plist_path = write_info_plist()
    package = build_package()
    print(f"wrote {plist_path}")
    print(f"built {package} ({package.stat().st_size:,} bytes)")
    if args.install:
        install(restart=args.restart)


if __name__ == "__main__":
    main()