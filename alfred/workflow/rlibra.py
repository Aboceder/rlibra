#!/usr/bin/python3
"""Alfred Script Filter entry point.

Usage: rlibra.py <rl|rln|rlu> [query]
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
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    mode = sys.argv[1] if len(sys.argv) > 1 else "rl"
    query = sys.argv[2] if len(sys.argv) > 2 else ""
    try:
        from rlibra_core import paths, views

        result = views.render(mode, query)
    except Exception as error:  # never leave Alfred with an empty/invalid JSON
        try:
            from rlibra_core import paths

            paths.log_error(f"rlibra.py failed: {error}\n{traceback.format_exc()}")
        except Exception:
            pass
        result = {
            "skipknowledge": True,
            "items": [
                {
                    "title": "Rlibra 出错",
                    "subtitle": f"{error}（按 Enter 返回主菜单）",
                    "valid": True,
                    "arg": json.dumps({"a": "refill", "q": "rl"}, ensure_ascii=False),
                }
            ],
        }
    sys.stdout.write(json.dumps(result, ensure_ascii=False))
    sys.stdout.flush()


if __name__ == "__main__":
    main()