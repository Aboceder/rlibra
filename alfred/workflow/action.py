#!/usr/bin/python3
"""Alfred Run Script dispatcher.

Every Script Filter item argument is a JSON string describing an action.
"""
from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

WORKFLOW_DIR = Path(__file__).resolve().parent
if str(WORKFLOW_DIR) not in sys.path:
    sys.path.insert(0, str(WORKFLOW_DIR))


def main() -> None:
    raw = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        from rlibra_core import actions, paths, util

        try:
            payload = json.loads(raw) if raw else {}
        except Exception:
            util.notify("Rlibra", "无法解析操作参数")
            return
        actions.perform(payload)
    except Exception as error:
        try:
            from rlibra_core import paths, util

            paths.log_error(f"action.py failed: {error}\n{traceback.format_exc()}")
            util.notify("Rlibra 出错", str(error)[:200])
        except Exception:
            pass


if __name__ == "__main__":
    main()