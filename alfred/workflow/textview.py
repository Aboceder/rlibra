#!/usr/bin/python3
"""Alfred Text View data source.

Alfred invokes this executable with the argument passed to the `rlview`
External Trigger (e.g. "post:FTOxNDS", "profile", "help", "preview") and
expects a JSON object on stdout: {"response": "<markdown>", "footer": "...",
"behaviour": {...}}.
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
    request = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        from rlibra_core import textviews

        result = textviews.render_request(request)
    except Exception as error:
        try:
            from rlibra_core import paths

            paths.log_error(f"textview.py failed: {error}\n{traceback.format_exc()}")
        except Exception:
            pass
        result = {
            "response": f"# 加载失败\n\n{error}\n\n---\n\n_按 Esc 关闭窗口，返回 Alfred 后重试。_",
            "footer": "Rlibra for Alfred · 出错",
            "behaviour": {"response": "replace", "scroll": "start"},
        }
    sys.stdout.write(json.dumps(result, ensure_ascii=False))
    sys.stdout.flush()


if __name__ == "__main__":
    main()