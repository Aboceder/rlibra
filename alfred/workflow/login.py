#!/usr/bin/python3
"""2Libra OAuth 2.0 Authorization Code + PKCE login helper.

Launched detached by the `login` action. Starts a temporary loopback HTTP
server on 127.0.0.1:<random port>, opens the 2Libra authorization page in the
default browser, waits for the callback, exchanges the code for tokens, saves
the session and notifies the user. Finally it re-opens Alfred with the query
saved in login_then.txt (if any).
"""
from __future__ import annotations

import base64
import hashlib
import html
import http.server
import json
import os
import secrets
import subprocess
import sys
import time
import traceback
import urllib.parse
from pathlib import Path

WORKFLOW_DIR = Path(__file__).resolve().parent
if str(WORKFLOW_DIR) not in sys.path:
    sys.path.insert(0, str(WORKFLOW_DIR))

from rlibra_core import auth, cache, constants, paths, util  # noqa: E402
from rlibra_core.envelope import ApiError  # noqa: E402

LOCK_FILE = paths.DATA_DIR / "login.lock"
THEN_FILE = paths.DATA_DIR / "login_then.txt"
STATUS_FILE = paths.DATA_DIR / "login_status.json"


def base64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def acquire_lock() -> bool:
    now = time.time()
    if LOCK_FILE.exists():
        try:
            data = json.loads(LOCK_FILE.read_text("utf-8"))
            pid = int(data.get("pid") or 0)
            if _pid_alive(pid) and now - float(data.get("ts") or 0) < constants.LOGIN_TIMEOUT_SECONDS + 30:
                return False
        except Exception:
            pass
    paths.DATA_DIR.mkdir(parents=True, exist_ok=True)
    try:
        LOCK_FILE.write_text(json.dumps({"pid": os.getpid(), "ts": now}), "utf-8")
    except OSError:
        return False
    return True


def release_lock() -> None:
    try:
        data = json.loads(LOCK_FILE.read_text("utf-8"))
        if int(data.get("pid") or 0) == os.getpid():
            LOCK_FILE.unlink()
    except Exception:
        try:
            LOCK_FILE.unlink()
        except OSError:
            pass


def write_login_url(url: str) -> None:
    try:
        (paths.DATA_DIR / "login_url.txt").write_text(url, "utf-8")
    except OSError:
        pass


def write_status(state: str, message: str = "", username: str = "") -> None:
    try:
        cache.write_json_atomic(
            STATUS_FILE,
            {"state": state, "message": message, "username": username, "ts": time.time()},
        )
    except Exception:
        pass


PAGE_TEMPLATE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
  :root {{ color-scheme: light dark; }}
  body {{ margin: 0; min-height: 100vh; display: flex; align-items: center; justify-content: center;
         font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Helvetica Neue", sans-serif;
         background: #f5f6fa; color: #1d1d1f; }}
  @media (prefers-color-scheme: dark) {{ body {{ background: #17181c; color: #f2f2f7; }} .card {{ background: #24262c; box-shadow: none; }} }}
  .card {{ max-width: 440px; margin: 24px; padding: 36px 32px; border-radius: 16px; background: #fff;
          box-shadow: 0 10px 40px rgba(0,0,0,.08); text-align: center; }}
  .mark {{ font-size: 42px; margin-bottom: 12px; }}
  h1 {{ font-size: 22px; margin: 0 0 12px; }}
  p {{ font-size: 15px; line-height: 1.6; margin: 0; opacity: .82; }}
</style>
</head>
<body>
  <div class="card">
    <div class="mark">{mark}</div>
    <h1>{title}</h1>
    <p>{message}</p>
  </div>
</body>
</html>
"""


def page_html(title: str, message: str, mark: str) -> bytes:
    return PAGE_TEMPLATE.format(title=html.escape(title), message=html.escape(message), mark=mark).encode("utf-8")


def make_handler(result: dict, expected_state: str):
    class CallbackHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A003
            pass

        def _send(self, status: int, title: str, message: str, mark: str) -> None:
            body = page_html(title, message, mark)
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                self.wfile.write(body)
            except OSError:
                pass

        def do_GET(self):  # noqa: N802
            parsed = urllib.parse.urlsplit(self.path)
            if parsed.path != constants.OAUTH_CALLBACK_PATH:
                self._send(404, "页面不存在", "Rlibra 登录回调只监听 /oauth/callback。", "🔎")
                return
            params = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)

            def first(name: str) -> str:
                values = params.get(name)
                return values[0] if values else ""

            state = first("state")
            if not state or not secrets.compare_digest(state, expected_state):
                result["error"] = "state_mismatch"
                result["done"] = True
                self._send(400, "授权校验失败", "state 参数不匹配。请关闭此页面，回到 Alfred 重新登录。", "⚠️")
                return
            error = first("error")
            if error:
                description = first("error_description") or error
                result["error"] = description
                result["done"] = True
                self._send(400, "授权未完成", f"2Libra 返回：{description}。请关闭此页面，回到 Alfred 重试。", "⚠️")
                return
            code = first("code")
            if not code:
                result["error"] = "missing_code"
                result["done"] = True
                self._send(400, "授权回调不完整", "回调中缺少授权码 code。请关闭此页面，回到 Alfred 重试。", "⚠️")
                return
            result["code"] = code
            result["done"] = True
            self._send(200, "授权成功", "已成功登录 2Libra，可以关闭此页面并返回 Alfred。", "✅")

    return CallbackHandler


def open_browser(url: str) -> None:
    if os.environ.get("RLIBRA_NO_BROWSER") == "1":
        return
    try:
        subprocess.Popen(
            ["/usr/bin/open", url],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
        )
    except Exception:
        try:
            import webbrowser

            webbrowser.open(url)
        except Exception:
            pass


def _refill_after_login() -> None:
    if os.environ.get("RLIBRA_NO_REFILL") == "1":
        return
    then = ""
    try:
        if THEN_FILE.exists():
            then = THEN_FILE.read_text("utf-8").strip()
    except OSError:
        then = ""
    try:
        THEN_FILE.unlink()
    except OSError:
        pass
    util.refill(then or "rl")


def run_login() -> None:
    state = base64url(secrets.token_bytes(32))
    verifier = base64url(secrets.token_bytes(48))
    challenge = base64url(hashlib.sha256(verifier.encode("ascii")).digest())

    result = {"done": False, "code": None, "error": None}
    handler = make_handler(result, state)
    try:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    except Exception as error:
        util.notify("2Libra 登录失败", f"无法启动本机回环登录服务：{error}")
        write_status("error", "server_start_failed")
        return
    server.daemon_threads = True
    server.timeout = 0.25
    try:
        port = server.server_address[1]
        redirect_uri = f"http://127.0.0.1:{port}{constants.OAUTH_CALLBACK_PATH}"
        authorize_params = {
            "response_type": "code",
            "client_id": constants.OAUTH_CLIENT_ID,
            "redirect_uri": redirect_uri,
            "scope": " ".join(constants.OAUTH_SCOPES),
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        authorize_url = f"{constants.OAUTH_AUTHORIZE_URL}?{urllib.parse.urlencode(authorize_params, quote_via=urllib.parse.quote)}"
        write_status("waiting", "等待浏览器授权")
        write_login_url(authorize_url)
        open_browser(authorize_url)
        util.notify("Rlibra 登录", "请在浏览器中完成 2Libra 授权…", "授权成功后请返回 Alfred")

        deadline = time.time() + constants.LOGIN_TIMEOUT_SECONDS
        while not result["done"] and time.time() < deadline:
            try:
                server.handle_request()
            except Exception:
                break
        if not result["done"]:
            result["error"] = "timeout"
    finally:
        try:
            server.server_close()
        except Exception:
            pass

    if result["error"]:
        error_code = result["error"]
        if error_code == "state_mismatch":
            message = "授权校验失败（state 不匹配），请重新登录。"
        elif error_code == "timeout":
            message = "授权超时，请重新登录。"
        elif error_code == "missing_code":
            message = "授权回调缺少 code，请重新登录。"
        else:
            message = f"2Libra 授权失败：{error_code}"
        write_status("error", message)
        util.notify("2Libra 登录失败", message)
        return

    try:
        token_payload = auth.token_request(
            {
                "grant_type": "authorization_code",
                "code": result["code"],
                "redirect_uri": redirect_uri,
                "client_id": constants.OAUTH_CLIENT_ID,
                "code_verifier": verifier,
            }
        )
    except Exception as error:
        message = error.message if isinstance(error, (ApiError, auth.AuthError)) else str(error)
        write_status("error", message)
        util.notify("2Libra 登录失败", message)
        return

    try:
        user = auth.fetch_current_user(token=token_payload.get("access_token"))
    except Exception as error:
        message = error.message if isinstance(error, (ApiError, auth.AuthError)) else str(error)
        write_status("error", message)
        util.notify("2Libra 登录失败", message)
        return
    if not user:
        write_status("error", "无法获取当前用户信息")
        util.notify("2Libra 登录失败", "无法获取当前用户信息。")
        return

    try:
        auth.save_token_payload(token_payload)
        auth.update_user_snapshot(user)
    except Exception as error:
        write_status("error", str(error))
        util.notify("2Libra 登录失败", f"保存登录令牌失败：{error}")
        return

    username = str(user.get("username") or "")
    write_status("success", "登录成功", username)
    util.notify("2Libra 登录成功", f"已登录为 @{username}" if username else "已完成授权")
    _refill_after_login()


def main() -> None:
    if not acquire_lock():
        util.notify("Rlibra 登录", "登录流程已在进行中，请在浏览器中完成授权。")
        return
    try:
        run_login()
    except Exception as error:
        paths.log_error(f"login.py failed: {error}\n{traceback.format_exc()}")
        write_status("error", str(error))
        util.notify("2Libra 登录失败", str(error)[:200])
    finally:
        release_lock()


if __name__ == "__main__":
    main()