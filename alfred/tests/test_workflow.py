#!/usr/bin/python3
"""Automated tests for Rlibra for Alfred.

Runs entirely against a local mock 2Libra API server, so no real account,
coins, or network access are involved.

Usage: /usr/bin/python3 tests/test_workflow.py -v
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW_DIR = ROOT / "workflow"
PYTHON = "/usr/bin/python3"

TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAFgwJ/lK3Q6wAAAABJRU5ErkJggg=="
)

TMP_ROOT = Path(tempfile.mkdtemp(prefix="rlibra-test-"))
DATA_DIR = TMP_ROOT / "data"
CACHE_DIR = TMP_ROOT / "cache"
BASE_URL = ""
STATE = None
MODS = {}

CLI_ENV = {}


# ---------------------------------------------------------------------------
# Mock 2Libra server
# ---------------------------------------------------------------------------


class MockState:
    def __init__(self):
        self.base = ""
        self.reset()

    def reset(self):
        self.requests = []
        self.balance = 1000
        self.expected_challenge = None
        self.refresh_counter = 0
        self.retry_seen = set()
        self.notifications = self._make_notifications()

    def _make_notifications(self):
        base = self.base
        return [
            {
                "id": "n1",
                "type": "reply",
                "payload": {
                    "commentText": "回复了你 :sigh:",
                    "postTitle": "测试帖子标题",
                    "postShortId": "ABC123",
                    "postNodeSlug": "test-node",
                    "commentId": "c1",
                    "path": "/post/test-node/ABC123?p=1",
                },
                "from_user": {"id": "u_bob", "username": "bob", "avatar_url": f"{base}/img/avatar_bob.png"},
                "is_read": False,
                "created_at": "2026-12-29T09:00:00Z",
                "related_id": "c1",
            },
            {
                "id": "n2",
                "type": "follow",
                "payload": {"followerUsername": "dave"},
                "from_user": {"id": "u_dave", "username": "dave", "avatar_url": f"{base}/img/avatar_dave.png"},
                "is_read": False,
                "created_at": "2026-12-29T09:10:00Z",
            },
            {
                "id": "n3",
                "type": "system",
                "payload": {"message": "系统维护通知", "path": "/blog/my"},
                "from_user": None,
                "is_read": True,
                "created_at": "2026-12-29T06:00:00Z",
            },
            {
                "id": "n4",
                "type": "reaction",
                "payload": {
                    "reactions": {"👍": 2, "❤️": 1},
                    "reactionType": "post",
                    "postTitle": "测试帖子标题",
                    "postShortId": "ABC123",
                    "postNodeSlug": "test-node",
                },
                "from_user": {"id": "u_carol", "username": "carol"},
                "is_read": False,
                "created_at": "2026-12-29T09:20:00Z",
            },
        ]


def make_me(base):
    return {
        "id": "u_me",
        "username": "tester",
        "user_number": 4321,
        "display_name": "测试员",
        "avatar_url": f"{base}/img/avatar_me.png",
        "level": 5,
        "is_pro": True,
        "role": None,
        "equipped_badges": [],
        "created_at": "2025-01-02T03:04:05Z",
        "follower_count": 12,
        "following_count": 3,
        "post_count": 7,
        "comment_count": 8,
        "home_view": 99,
        "has_readme": True,
        "user_attributes": {
            "karma_attr": 10,
            "experience_attr": 20,
            "charm_attr": 30,
            "luck_attr": 40,
            "diligence_attr": 50,
            "craft_attr": 60,
        },
    }


def make_about(base):
    return {
        "content": "你好 {{posts}}，测试 :sigh: <b>加粗</b>\n[carousel: 轮播内容]\n@alice 和 @bob",
        "is_public": True,
        "updated_at": "2026-12-20T08:00:00Z",
        "emojiMap": {"sigh": f"{base}/img/emoji/sigh.png"},
        "achievement_count": {"posts": 42},
    }


def make_emojis(base):
    return [
        {"id": "e1", "code": ":sigh:", "name": "叹气", "img_url": f"{base}/img/emoji/sigh.png", "names": ["sigh"], "keywords": ["tired"]},
        {"id": "e2", "code": ":doge:", "name": "狗头", "img_url": f"{base}/img/emoji/doge.png", "names": ["doge"], "keywords": ["doge", "dog"]},
        {"id": "e3", "code": ":doge_ninja:", "name": "忍者狗头", "img_url": f"{base}/img/emoji/ninja.png", "names": ["ninja"], "keywords": ["dog"]},
    ]


def make_post_detail(base):
    return {
        "id": "p1",
        "short_id": "ABC123",
        "node": {
            "id": "n1",
            "name": "测试节点",
            "slug": "test-node",
            "main_emojis": ["❤️", "👍"],
            "sub_emojis": ["🎉", "💡", "🔥", "😄", "😕", "🤔"],
            "parent_slug": None,
        },
        "title": "测试帖子标题",
        "content": (
            "这是正文，@alice 你好 :sigh::doge:\n\n"
            f"![内容图]({base}/img/content.png)\n\n"
            "```python\nprint(\":sigh:\")\n```\n\n"
            "> 引用一段话\n\n"
            "未知短码 :notemoji: 保留原样。"
        ),
        "author": {
            "id": "u_author",
            "username": "alice",
            "avatar_url": f"{base}/img/avatar_alice.png",
            "is_pro": True,
            "level": 6,
            "role": "guardian",
            "equipped_badges": [],
        },
        "created_at": "2026-12-29T08:00:00Z",
        "updated_at": "2026-12-29T08:30:00Z",
        "tags": [{"name": "测试"}, {"name": "Rlibra"}],
        "is_pinned": False,
        "comment_count": 6,
        "comments_closed": False,
        "views": 888,
        "rewards": [
            {"user_id": "u_x", "user": {"id": "u_x", "username": "carol"}, "amount": 50, "created_at": "2026-12-29T09:00:00Z"}
        ],
        "access_guard": {"type": "none", "level": None, "passed": True},
        "type": "default",
        "reactions_summary": [{"emoji": "👍", "count": 2, "mine": False}, {"emoji": "❤️", "count": 1, "mine": True}],
        "my_reactions": ["❤️"],
        "is_anonymous_author": False,
        "content_html": "",
    }


def make_replies(base):
    alice = {
        "id": "u_author",
        "username": "alice",
        "avatar_url": f"{base}/img/avatar_alice.png",
        "is_pro": True,
        "level": 6,
        "role": "guardian",
    }
    bob = {
        "id": "u_bob",
        "username": "bob",
        "avatar_url": f"{base}/img/avatar_bob.png",
        "is_pro": False,
        "level": 3,
        "role": "admin",
    }
    mod = {"id": "u_mod", "username": "mod", "avatar_url": f"{base}/img/avatar_mod.png", "is_pro": False, "level": 9, "role": "admin"}
    ghost = {"id": "u_ghost", "username": "ghost", "avatar_url": "", "is_pro": False, "level": 1, "role": None}
    me = {"id": "u_me", "username": "tester", "avatar_url": "", "is_pro": True, "level": 5, "role": None}

    c3 = {
        "id": "c3",
        "content": "有个问题想请教",
        "author": bob,
        "parent_id": "c2",
        "parent": {"id": "c2", "author": {"username": "alice"}},
        "floor": None,
        "flat_floor": 3,
        "located_floor": 1,
        "created_at": "2026-12-29T08:30:00Z",
        "reactions_summary": [],
        "my_reactions": [],
        "rewards": [],
        "children": [],
    }
    c2 = {
        "id": "c2",
        "content": "回复作者 :doge:",
        "author": alice,
        "parent_id": "c1",
        "parent": {"id": "c1", "author": {"username": "bob"}},
        "floor": None,
        "flat_floor": 2,
        "located_floor": 1,
        "created_at": "2026-12-29T08:20:00Z",
        "reactions_summary": [],
        "my_reactions": [],
        "rewards": [{"user_id": "u_me", "user": {"id": "u_me", "username": "tester"}, "amount": 100}],
        "children": [c3],
    }
    c1 = {
        "id": "c1",
        "content": f"第一条评论 :sigh: @alice\n\n![img]({base}/img/content.png)",
        "author": bob,
        "floor": 1,
        "flat_floor": 1,
        "located_floor": 1,
        "created_at": "2026-12-29T08:10:00Z",
        "reactions_summary": [{"emoji": "👍", "count": 1, "mine": False}],
        "my_reactions": [],
        "rewards": [{"user_id": "u_x", "user": {"id": "u_x", "username": "carol"}, "amount": 30}],
        "children": [c2],
    }
    c4 = {
        "id": "c4",
        "content": "",
        "author": ghost,
        "floor": 2,
        "flat_floor": 4,
        "located_floor": 2,
        "created_at": "2026-12-29T08:40:00Z",
        "is_deleted": True,
        "reactions_summary": [],
        "my_reactions": [],
        "rewards": [],
        "children": [],
    }
    c5 = {
        "id": "c5",
        "content": "我自己的评论",
        "author": me,
        "floor": 3,
        "flat_floor": 5,
        "located_floor": 3,
        "created_at": "2026-12-29T08:50:00Z",
        "reactions_summary": [],
        "my_reactions": [],
        "rewards": [],
        "children": [],
    }
    cp = {
        "id": "cp",
        "content": "置顶评论 :doge:",
        "author": mod,
        "floor": None,
        "flat_floor": None,
        "located_floor": 0,
        "created_at": "2026-12-29T07:00:00Z",
        "reactions_summary": [],
        "my_reactions": [],
        "rewards": [],
        "children": [],
    }
    return {
        "items": [c1, c4, c5],
        "pinned_comments": [cp],
        "pinned_comment_ids": ["cp"],
        "total": 6,
        "page": 1,
        "limit": 100,
        "total_pages": 1,
    }


def make_post_summary(short_id, title, base, pinned=False, page2=False):
    if page2:
        return {
            "short_id": short_id,
            "title": title,
            "node": {"id": "n2", "name": "第二节点", "slug": "second"},
            "author": {"id": "u_erin", "username": "erin", "avatar_url": ""},
            "created_at": "2026-12-27T10:00:00Z",
            "comment_count": 0,
            "views": 0,
            "is_pinned": False,
        }
    return {
        "short_id": short_id,
        "title": title,
        "node": {"id": "n1", "name": "测试节点", "slug": "test-node"},
        "author": {"id": "u_author", "username": "alice", "avatar_url": f"{base}/img/avatar_alice.png"},
        "created_at": "2026-12-29T10:00:00Z",
        "comment_count": 6,
        "views": 888,
        "is_pinned": pinned,
    }


class MockHandler(BaseHTTPRequestHandler):
    state: MockState = None  # type: ignore

    def log_message(self, format, *args):  # noqa: A003
        pass

    # ----- response helpers -----
    def _send_bytes(self, status, content_type, data):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        try:
            self.wfile.write(data)
        except OSError:
            pass

    def _send_json(self, obj, status=200):
        self._send_bytes(status, "application/json; charset=utf-8", json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def _ok(self, data, status=200):
        self._send_json({"c": 0, "m": "", "d": data}, status)

    def _fail(self, status, message, code=None, extra=None):
        payload = {"c": status, "m": message}
        if code:
            payload["code"] = code
        if extra:
            payload.update(extra)
        self._send_json(payload, status)

    def _body(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        try:
            return json.loads(raw.decode("utf-8")) if raw else None
        except Exception:
            return raw.decode("utf-8", "replace")

    def _record(self, method, path, query, body=None):
        self.state.requests.append(
            {
                "method": method,
                "path": path,
                "query": query,
                "headers": {k.lower(): v for k, v in self.headers.items()},
                "body": body,
                "raw": self._raw_body,
            }
        )

    def _authorized(self):
        header = self.headers.get("Authorization") or ""
        return header.startswith("Bearer ")

    def _check_token(self):
        header = self.headers.get("Authorization") or ""
        if header == "Bearer expired-token" or not header.startswith("Bearer "):
            self._fail(401, "请先登录 2Libra。", "unauthorized")
            return False
        return True

    # ----- GET -----
    def do_GET(self):  # noqa: N802
        self._raw_body = b""
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)
        self._record("GET", path, query)
        base = self.state.base
        if path.startswith("/api/v1/me") and not self._check_token():
            return

        if path.startswith("/img/"):
            self._send_bytes(200, "image/png", TINY_PNG)
            return
        if path == "/oauth/authorize":
            self._send_bytes(200, "text/html; charset=utf-8", b"<html><body>Authorize</body></html>")
            return
        if path == "/api/v1/emojis":
            self._ok(make_emojis(base))
            return
        if path == "/api/v1/topics/latest":
            page = int((query.get("page") or ["1"])[0])
            if page <= 1:
                posts = [make_post_summary("ABC123", "测试帖子标题", base, pinned=True)]
            elif page == 2:
                posts = [make_post_summary("DEF456", "第二页帖子", base, page2=True)]
            else:
                posts = []
            self._ok({"posts": posts, "total": 26, "page": page, "limit": 20, "total_pages": 2})
            return
        if path == "/api/v1/topics/hot":
            page = int((query.get("page") or ["1"])[0])
            period = (query.get("period") or ["24h"])[0]
            posts = [make_post_summary("ABC123", f"热议帖子（{period}）", base)] if page == 1 else []
            self._ok({"posts": posts, "total": 1, "page": page, "limit": 20, "total_pages": 1})
            return
        if path == "/api/v1/search":
            q = (query.get("q") or [""])[0]
            if q == "none":
                self._ok({"posts": [], "total": 0, "page": 1, "limit": 20, "total_pages": 1})
            else:
                self._ok({"posts": [make_post_summary("ABC123", f"搜索结果：{q}", base)], "total": 1, "page": 1, "limit": 20, "total_pages": 1})
            return
        if path == "/api/v1/topics/ABC123":
            self._ok(make_post_detail(base))
            return
        if path == "/api/v1/topics/ABC123/replies":
            payload = make_replies(base)
            payload["page"] = int((query.get("page") or ["1"])[0])
            payload["limit"] = int((query.get("limit") or ["30"])[0])
            self._ok(payload)
            return
        if path == "/api/v1/me":
            if (self.headers.get("Authorization") or "") == "Bearer expired-token":
                self._fail(401, "Token 已过期", "unauthorized")
                return
            if not self._authorized():
                self._fail(401, "请先登录")
                return
            self._ok(make_me(base))
            return
        if path == "/api/v1/me/coins/balance":
            self._ok({"coins": self.state.balance})
            return
        if path == "/api/v1/me/notifications":
            items = [dict(item) for item in self.state.notifications]
            if (query.get("unread_only") or [""])[0] == "true":
                items = [i for i in items if not i.get("is_read")]
            ntype = (query.get("type") or [""])[0]
            if ntype:
                items = [i for i in items if i.get("type") == ntype]
            keyword = (query.get("keyword") or [""])[0].strip().lower()
            if keyword:
                def matches(item):
                    hay = json.dumps({"payload": item.get("payload"), "type": item.get("type"), "from": item.get("from_user")}, ensure_ascii=False).lower()
                    return keyword in hay
                items = [i for i in items if matches(i)]
            self._ok({"list": items, "total": len(items), "page": 1, "limit": 20, "total_pages": 1})
            return
        if path == "/api/v1/me/notifications/unread-count":
            count = sum(1 for i in self.state.notifications if not i.get("is_read"))
            self._ok({"unread_count": count})
            return
        if path.startswith("/api/v1/users/") and path.endswith("/about"):
            self._ok(make_about(base))
            return
        self._fail(404, f"未知接口：{path}", "not_found")

    # ----- POST -----
    def do_POST(self):  # noqa: N802
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        self._raw_body = raw
        body = None
        if raw:
            if path == "/api/oauth/token":
                body = {k: v[0] for k, v in urllib.parse.parse_qs(raw.decode("utf-8")).items()}
            else:
                try:
                    body = json.loads(raw.decode("utf-8"))
                except Exception:
                    body = raw.decode("utf-8", "replace")
        self._record("POST", path, query, body)
        base = self.state.base

        if path == "/api/oauth/token":
            form = urllib.parse.parse_qs(raw.decode("utf-8"))
            grant = (form.get("grant_type") or [""])[0]
            if grant == "authorization_code":
                code = (form.get("code") or [""])[0]
                verifier = (form.get("code_verifier") or [""])[0]
                computed = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
                if code != "test-code" or computed != self.state.expected_challenge:
                    self._send_json({"c": 400, "m": "invalid_grant", "code": "invalid_grant"}, 400)
                    return
                self._send_json({"c": 0, "m": "", "d": {"access_token": "login-access", "refresh_token": "login-refresh", "expires_in": 3600, "scope": "profile read", "token_type": "Bearer"}})
                return
            if grant == "refresh_token":
                token = (form.get("refresh_token") or [""])[0]
                if token == "bad-refresh":
                    self._send_json({"c": 401, "m": "Refresh token 无效或已过期"}, 401)
                    return
                self.state.refresh_counter += 1
                self._send_json({"c": 0, "m": "", "d": {"access_token": f"refreshed-{self.state.refresh_counter}", "refresh_token": f"refresh-{self.state.refresh_counter + 1}", "expires_in": 3600, "token_type": "Bearer"}})
                return
            self._send_json({"c": 400, "m": "unsupported_grant_type"}, 400)
            return

        if path.startswith("/api/v1/topics/") and path.endswith("/reaction"):
            if not self._authorized():
                self._fail(401, "请先登录")
                return
            self._ok({"ok": True})
            return
        if path.startswith("/api/v1/replies/") and path.endswith("/reaction"):
            if not self._authorized():
                self._fail(401, "请先登录")
                return
            self._ok({"ok": True})
            return
        if path == "/api/v1/topics/ABC123/replies":
            if not self._authorized():
                self._fail(401, "请先登录")
                return
            key = self.headers.get("Idempotency-Key") or ""
            if isinstance(body, dict) and body.get("content") == "retry-me" and key not in self.state.retry_seen:
                self.state.retry_seen.add(key)
                self._fail(409, "请求处理中", "idempotency_in_progress")
                return
            self._ok({"id": "new-comment"})
            return
        if path == "/api/v1/rewards":
            if not self._authorized():
                self._fail(401, "请先登录")
                return
            self._ok({"id": "reward-1", "amount": body.get("amount") if isinstance(body, dict) else None, "user_id": "u_me"})
            return
        if path == "/api/v1/me/notifications/read":
            if not self._authorized():
                self._fail(401, "请先登录")
                return
            ids = body.get("id") if isinstance(body, dict) and isinstance(body.get("id"), list) else None
            for item in self.state.notifications:
                if ids is None or item.get("id") in ids:
                    item["is_read"] = True
            self._ok({"ok": True})
            return
        self._fail(404, f"未知接口：{path}", "not_found")


# ---------------------------------------------------------------------------
# Module setup
# ---------------------------------------------------------------------------


def _wipe_dir(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path, ignore_errors=True)
    path.mkdir(parents=True, exist_ok=True)


def setUpModule():
    global STATE, BASE_URL, CLI_ENV
    STATE = MockState()
    MockHandler.state = STATE
    server = ThreadingHTTPServer(("127.0.0.1", 0), MockHandler)
    port = server.server_address[1]
    BASE_URL = f"http://127.0.0.1:{port}"
    STATE.base = BASE_URL
    threading.Thread(target=server.serve_forever, daemon=True).start()
    globals()["SERVER"] = server

    _wipe_dir(DATA_DIR)
    _wipe_dir(CACHE_DIR)
    for key in list(os.environ.keys()):
        if key.lower() in ("https_proxy", "http_proxy", "all_proxy"):
            os.environ.pop(key, None)
    env = {
        "RLIBRA_DATA_DIR": str(DATA_DIR),
        "RLIBRA_CACHE_DIR": str(CACHE_DIR),
        "RLIBRA_SITE_URL": BASE_URL,
        "RLIBRA_API_BASE": f"{BASE_URL}/api/v1",
        "RLIBRA_OAUTH_AUTHORIZE_URL": f"{BASE_URL}/oauth/authorize",
        "RLIBRA_OAUTH_TOKEN_URL": f"{BASE_URL}/api/oauth/token",
        "RLIBRA_NO_PROXY": "1",
        "RLIBRA_DRY_RUN": "1",
        "RLIBRA_NO_BROWSER": "1",
        "RLIBRA_NO_REFILL": "1",
    }
    os.environ.update(env)
    CLI_ENV = os.environ.copy()

    if str(WORKFLOW_DIR) not in sys.path:
        sys.path.insert(0, str(WORKFLOW_DIR))
    for name in (
        "constants",
        "paths",
        "cache",
        "http",
        "envelope",
        "auth",
        "api",
        "images",
        "text",
        "comments",
        "notifications",
        "reactions",
        "rewards",
        "service",
        "util",
        "views",
        "textviews",
        "actions",
    ):
        MODS[name] = __import__(f"rlibra_core.{name}", fromlist=["*"])


def tearDownModule():
    try:
        SERVER.shutdown()
        SERVER.server_close()
    except Exception:
        pass
    shutil.rmtree(TMP_ROOT, ignore_errors=True)


def reset_runtime():
    _wipe_dir(DATA_DIR)
    _wipe_dir(CACHE_DIR)
    for sub in ("api", "avatars", "emoji", "content", "tmp"):
        (CACHE_DIR / sub).mkdir(parents=True, exist_ok=True)
    STATE.reset()


def clear_api_cache():
    for f in (CACHE_DIR / "api").glob("*.json"):
        try:
            f.unlink()
        except OSError:
            pass


def write_auth(access="valid-access", refresh="refresh-1", expires_in=3600.0, user=None):
    now = time.time()
    auth_data = {
        "access_token": access,
        "refresh_token": refresh,
        "expires_at": now + expires_in,
        "scope": "profile read read:me read:economy write:comment interact write:economy",
        "token_type": "Bearer",
        "updated_at": now,
    }
    if user is None:
        user = {"id": "u_me", "username": "tester", "is_pro": True, "level": 5, "role": None, "avatar_url": f"{BASE_URL}/img/avatar_me.png"}
    auth_data["user"] = user
    path = DATA_DIR / "auth.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(auth_data), "utf-8")
    os.chmod(path, 0o600)


def sign_in():
    write_auth()


def run_script(script_name, *args):
    proc = subprocess.run(
        [PYTHON, str(WORKFLOW_DIR / script_name), *args],
        cwd=str(WORKFLOW_DIR),
        env=CLI_ENV,
        capture_output=True,
        text=True,
        timeout=90,
    )
    if proc.returncode != 0:
        raise AssertionError(f"{script_name} exited {proc.returncode}: {proc.stderr}")
    return proc.stdout


def run_view(query="", mode="rl"):
    out = run_script("rlibra.py", mode, query)
    return json.loads(out)


def run_action(payload):
    raw = json.dumps(payload, ensure_ascii=False)
    proc = subprocess.run(
        [PYTHON, str(WORKFLOW_DIR / "action.py"), raw],
        cwd=str(WORKFLOW_DIR),
        env=CLI_ENV,
        capture_output=True,
        text=True,
        timeout=90,
    )
    if proc.returncode != 0:
        raise AssertionError(f"action.py exited {proc.returncode}: {proc.stderr}")
    return proc.stdout


def direct_open(url, timeout=5):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    return opener.open(url, timeout=timeout)


def dry_log():
    path = DATA_DIR / "dry_run.log"
    if not path.exists():
        return ""
    return path.read_text("utf-8")


def last_post_requests(method, path_contains):
    return [r for r in STATE.requests if r["method"] == method and path_contains in r["path"]]


# ---------------------------------------------------------------------------
# Pure unit tests
# ---------------------------------------------------------------------------


class TestPureHelpers(unittest.TestCase):
    def test_relative_time(self):
        text = MODS["text"]
        now = datetime.now().astimezone().replace(microsecond=0)
        iso = lambda dt: dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.assertEqual(text.format_relative_time(iso(now - timedelta(seconds=20)), now), "几秒前")
        self.assertEqual(text.format_relative_time(iso(now - timedelta(minutes=5)), now), "5 分钟前")
        self.assertEqual(text.format_relative_time(iso(now - timedelta(hours=3)), now), "3 小时前")
        self.assertEqual(text.format_relative_time(iso(now - timedelta(days=2)), now), "2 天前")
        self.assertEqual(text.format_relative_time(iso(now - timedelta(days=40)), now), "1 个月前")
        self.assertEqual(text.format_relative_time(iso(now - timedelta(days=400)), now), (now - timedelta(days=400)).strftime("%Y-%m-%d"))
        self.assertEqual(text.format_relative_time(iso(now + timedelta(hours=1)), now), "刚刚")
        self.assertEqual(text.format_relative_time(iso(now + timedelta(days=3)), now), (now + timedelta(days=3)).strftime("%Y-%m-%d"))
        yesterday_afternoon = (now - timedelta(days=1)).replace(hour=14, minute=30)
        self.assertEqual(text.format_relative_time(iso(yesterday_afternoon), now), "昨天 14:30")
        self.assertEqual(text.format_relative_time(None, now), "未知")
        self.assertEqual(text.format_relative_time("not-a-date", now), "not-a-date")

    def test_reaction_costs(self):
        r = MODS["reactions"]
        self.assertEqual(r.get_reaction_cost("post", "👍"), {"coins": 45, "authorReward": 24, "special": True})
        self.assertEqual(r.get_reaction_cost("post", "❤️"), {"coins": 45, "authorReward": 24, "special": True})
        self.assertEqual(r.get_reaction_cost("comment", "👍"), {"coins": 35, "authorReward": 16, "special": True})
        self.assertEqual(r.get_reaction_cost("comment", "❤"), {"coins": 35, "authorReward": 16, "special": True})
        self.assertEqual(r.get_reaction_cost("post", "🎉"), {"coins": 20, "authorReward": 0, "special": False})
        self.assertEqual(r.get_reaction_cost("post", "👍", is_self=True)["authorReward"], 0)
        self.assertEqual(r.get_reaction_cost("comment", "❤️", is_self=True)["coins"], 35)
        self.assertIn("已表态", r.reaction_action_title("post", "👍", True))
        self.assertIn("花费 45 金币", r.reaction_action_title("post", "👍", False))
        self.assertIn("作者 +24", r.reaction_action_title("post", "👍", False))
        self.assertNotIn("作者", r.reaction_action_title("post", "🎉", False))
        self.assertEqual(r.recommended_emojis(["❤️", "👍"], ["❤️"], ["🎉"]), ["❤️", "👍", "🎉"])
        self.assertEqual(r.recommended_emojis([], []), ["👍", "❤️"])
        self.assertEqual(r.recommended_emojis(["x" * 17, " 👍 "]), ["👍"])
        self.assertTrue(r.has_my_reaction(["❤️"], [], "❤️"))
        self.assertTrue(r.has_my_reaction([], [{"emoji": "👍", "mine": True}], "👍"))
        self.assertFalse(r.has_my_reaction([], [{"emoji": "👍", "mine": False}], "❤️"))
        self.assertTrue(r.resolve_reaction_active({"reacted": False}, True) is False)
        self.assertTrue(r.resolve_reaction_active({"type": "removed"}, True) is False)
        self.assertTrue(r.resolve_reaction_active({}, True) is True)

    def test_comment_interaction_path(self):
        text = MODS["text"]
        self.assertEqual(text.comment_interaction_path("/post/a/S", "c1", 1, 1), "/post/a/S?commentId=c1")
        self.assertEqual(text.comment_interaction_path("/post/a/S", "c1", 30, 30), "/post/a/S?commentId=c1")
        self.assertEqual(text.comment_interaction_path("/post/a/S", "c1", 31, 31), "/post/a/S?commentId=c1&p=2_2")
        self.assertEqual(text.comment_interaction_path("/post/a/S", "c1", 45, 60), "/post/a/S?commentId=c1&p=2_2")
        self.assertEqual(text.comment_interaction_path("", "c1", 45, 60), "")

    def test_comment_located_flat_floor(self):
        text = MODS["text"]
        nested = {"id": "x", "parent": {"id": "p", "floor": 7}}
        self.assertEqual(text.comment_located_floor(nested), 7)
        self.assertEqual(text.comment_flat_floor({"flat_floor": 4, "floor": 2}), 4)
        self.assertEqual(text.comment_flat_floor({"floor": 2}), 2)
        self.assertIsNone(text.comment_flat_floor({}))

    def test_post_path_and_url(self):
        text = MODS["text"]
        post = {"short_id": "ABC 123", "node": {"slug": "test node"}}
        self.assertEqual(text.post_path(post), "/post/test%20node/ABC%20123")
        self.assertTrue(text.post_url(post).endswith("/post/test%20node/ABC%20123"))
        self.assertEqual(text.post_path({"short_id": "X", "node": {}}), "")
        self.assertEqual(text.post_url({"short_id": "X"}), BASE_URL)

    def test_markdown_rendering(self):
        text = MODS["text"]
        lookup = text.create_emoji_lookup(make_emojis(BASE_URL))
        emoji_map = {":sigh:": "/tmp/sigh.png", ":doge:": "/tmp/doge.png"}
        rendered = text.render_markdown(
            "你好 @alice 和 :sigh::doge: 以及 :unknown: 和 :notemoji:",
            lookup,
            emoji_image=lambda e: emoji_map.get(e["code"]),
        )
        self.assertIn("[@alice](%s/user/alice/about)" % BASE_URL, rendered)
        self.assertIn("![叹气](/tmp/sigh.png)![狗头](/tmp/doge.png)", rendered)
        self.assertIn(":notemoji:", rendered)
        self.assertIn(":unknown:", rendered)

        # Protected segments are not mention-linked.
        protected = text.render_markdown("`@alice` [x](https://e.com/@alice) @bob", lookup)
        self.assertIn("`@alice`", protected)
        self.assertIn("https://e.com/@alice", protected)
        self.assertIn("[@bob](", protected)

        # Content images: local path when downloaded, link fallback when not.
        with_image = text.render_markdown(
            "![pic](https://example.com/a.png) ![bad](https://example.com/b.png)",
            lookup,
            image_resolver=lambda url: "/tmp/a.png" if url.endswith("a.png") else None,
        )
        self.assertIn("![pic](/tmp/a.png)", with_image)
        self.assertIn("[🖼 bad](https://example.com/b.png)", with_image)

        # Unclosed code fence is closed.
        fenced = text.render_markdown("```python\nprint(1)", lookup)
        self.assertTrue(fenced.endswith("```"))

    def test_comment_preview(self):
        text = MODS["text"]
        self.assertEqual(text.comment_preview({"is_deleted": True}), "该评论已删除")
        self.assertEqual(text.comment_preview({"content": "   "}), "（无内容）")
        preview = text.comment_preview({"content": "**加粗** 和 :doge: ![img](http://x/a.png) " + "a" * 100})
        self.assertIn("[图片]", preview)
        self.assertNotIn("**", preview)
        self.assertTrue(preview.endswith("…"))
        self.assertLessEqual(len(preview), 90)

    def test_notifications_helpers(self):
        n = MODS["notifications"]
        STATE.reset()
        items = STATE.notifications
        lookup = MODS["text"].create_emoji_lookup(make_emojis(BASE_URL))
        titles = [n.notification_title(i) for i in items]
        self.assertEqual(titles, ["bob · 回复", "dave · 新关注", "系统通知", "carol · 表态"])
        self.assertEqual(n.notification_summary(items[0], lookup), "回复了你 [sigh] · 测试帖子标题")
        self.assertEqual(n.notification_summary(items[1], lookup), "关注了你")
        self.assertEqual(n.notification_summary(items[2], lookup), "系统维护通知")
        self.assertEqual(n.notification_summary(items[3], lookup), "👍 2 · ❤️ 1 · 测试帖子标题")
        t1 = n.notification_target(items[0])
        self.assertEqual(t1["shortId"], "ABC123")
        self.assertEqual(t1["url"], f"{BASE_URL}/post/test-node/ABC123?p=1&commentId=c1")
        t2 = n.notification_target(items[1])
        self.assertEqual(t2["username"], "dave")
        self.assertEqual(t2["url"], f"{BASE_URL}/user/dave/about")
        t3 = n.notification_target(items[2])
        self.assertEqual(t3["url"], f"{BASE_URL}/blog/my")
        t4 = n.notification_target(items[3])
        self.assertEqual(t4["shortId"], "ABC123")
        self.assertEqual(t4["url"], f"{BASE_URL}/post/test-node/ABC123")
        self.assertEqual(n.parse_short_id("/post/test-node/XYZ?p=1"), "XYZ")
        self.assertIsNone(n.parse_short_id("https://evil.example/post/a/b"))

    def test_rewards_helpers(self):
        rw = MODS["rewards"]
        self.assertEqual(rw.parse_reward_amount("200"), (200, None))
        self.assertEqual(rw.parse_reward_amount("")[0], None)
        self.assertIsNotNone(rw.parse_reward_amount("99")[1])
        self.assertIsNotNone(rw.parse_reward_amount("501")[1])
        self.assertIsNotNone(rw.parse_reward_amount("1.5")[1])
        self.assertEqual(rw.find_reward_by_user([{"user_id": "u1", "amount": 10}], "u1")["amount"], 10)
        self.assertEqual(rw.find_reward_by_user([{"user": {"id": "u2"}, "amount": 20}], "u2")["amount"], 20)
        self.assertIsNone(rw.find_reward_by_user([], "u1"))
        self.assertEqual(
            rw.build_reward_payload({"kind": "post", "id": "p1", "path": "/post/a/b"}, 300),
            {"type": "post", "amount": 300, "post_id": "p1", "path": "/post/a/b"},
        )
        self.assertEqual(
            rw.build_reward_payload({"kind": "comment", "id": "c1", "path": None}, 100),
            {"type": "comment", "amount": 100, "comment_id": "c1"},
        )

    def test_envelope_parsing(self):
        envelope = MODS["envelope"]
        http_mod = MODS["http"]
        ok = envelope.parse_envelope(http_mod.HttpResponse(200, "application/json", '{"c":0,"m":"","d":{"x":1}}'))
        self.assertEqual(ok, {"x": 1})
        with self.assertRaises(envelope.ApiError) as ctx:
            envelope.parse_envelope(http_mod.HttpResponse(400, "application/json", '{"c":123,"m":"参数错误","code":"bad","field":"q"}'))
        self.assertEqual(ctx.exception.message, "参数错误")
        self.assertEqual(ctx.exception.code, "bad")
        self.assertEqual(ctx.exception.field, "q")
        with self.assertRaises(envelope.ApiError) as ctx:
            envelope.parse_envelope(http_mod.HttpResponse(502, "text/html", "<html>bad gateway</html>"))
        self.assertIn("HTML", ctx.exception.message)
        with self.assertRaises(envelope.ApiError) as ctx:
            envelope.parse_envelope(http_mod.HttpResponse(200, "application/json", ""))
        self.assertIn("空响应", ctx.exception.message)
        with self.assertRaises(envelope.ApiError) as ctx:
            envelope.parse_envelope(http_mod.HttpResponse(200, "application/json", '{"x":1}'))
        self.assertIn("格式异常", ctx.exception.message)

    def test_access_guard_and_roles(self):
        text = MODS["text"]
        self.assertEqual(text.access_guard_label({"type": "login"}), "登录后可见")
        self.assertEqual(text.access_guard_label({"type": "level", "level": 5}), "需要等级 5")
        self.assertTrue(text.access_guard_passed({"type": "level", "passed": True}))
        self.assertFalse(text.access_guard_passed({"type": "level", "passed": False}))
        self.assertTrue(text.access_guard_passed(None))
        self.assertEqual(text.comment_role_tags({"author": {"id": "a", "role": "admin"}}, "a"), ["OP", "Admin"])
        self.assertEqual(text.comment_role_tags({"author": {"id": "b"}, "alias_id": "x"}, "a"), [])
        self.assertEqual(text.author_label({"username": "u", "level": 3}, True), "u · Lv.3")
        self.assertEqual(text.author_label(None), "匿名")


class TestCommentTree(unittest.TestCase):
    def test_tree_structure_and_floors(self):
        c = MODS["comments"]
        data = make_replies(BASE_URL)
        tree = c.build_comment_display_tree(data["items"], data["pinned_comments"])
        flat = c.flatten_display_tree(tree)
        by_id = {e["comment"]["id"]: e for e in flat}
        self.assertEqual([e["comment"]["id"] for e in flat], ["cp", "c1", "c2", "c3", "c4", "c5"])
        self.assertTrue(by_id["cp"]["isPinned"])
        self.assertEqual(by_id["cp"]["floorPath"], "4")  # fallback: 1,2,3 used by roots
        self.assertEqual(by_id["c1"]["floorPath"], "1")
        self.assertEqual(by_id["c2"]["floorPath"], "1.1")
        self.assertEqual(by_id["c3"]["floorPath"], "1.1.1")
        self.assertEqual(by_id["c2"]["depth"], 1)
        self.assertEqual(by_id["c3"]["depth"], 2)
        self.assertEqual(by_id["c1"]["replyParentId"], "c1")
        self.assertEqual(by_id["c2"]["replyParentId"], "c2")
        self.assertEqual(by_id["c3"]["replyParentId"], "c2")  # inherited for depth >= 2
        self.assertEqual(by_id["c4"]["floorPath"], "2")
        self.assertEqual(by_id["c5"]["floorPath"], "3")

    def test_reply_fields(self):
        service = MODS["service"]
        c = MODS["comments"]
        data = make_replies(BASE_URL)
        flat = c.flatten_display_tree(c.build_comment_display_tree(data["items"], data["pinned_comments"]))
        by_id = {e["comment"]["id"]: e for e in flat}
        self.assertEqual(service.build_reply_fields({"kind": "post"}), {"level": 0})
        self.assertEqual(
            service.build_reply_fields({"kind": "comment", "id": "c1", "depth": 0, "replyParentId": "c1"}),
            {"parentId": "c1", "replyCommentId": "c1", "level": 1},
        )
        self.assertEqual(
            service.build_reply_fields({"kind": "comment", "id": "c2", "depth": 1, "replyParentId": "c2"}),
            {"parentId": "c2", "replyCommentId": "c2", "level": 2},
        )
        self.assertEqual(
            service.build_reply_fields({"kind": "comment", "id": "c3", "depth": 2, "replyParentId": "c2"}),
            {"parentId": "c2", "replyCommentId": "c3", "level": 3},
        )

    def test_merge_and_cycle_safe(self):
        c = MODS["comments"]
        merged = c.merge_comments([{"id": "a"}], [{"id": "a"}, {"id": "b"}])
        self.assertEqual([x["id"] for x in merged], ["a", "b"])
        # duplicate root ids + duplicate child ids are skipped
        item = {"id": "r1", "content": "x", "children": [{"id": "ch1", "content": "y", "children": [{"id": "r1", "content": "cycle"}]}]}
        flat = c.flatten_display_tree(c.build_comment_display_tree([item, item], []))
        self.assertEqual([e["comment"]["id"] for e in flat], ["r1", "ch1"])


# ---------------------------------------------------------------------------
# Script Filter views (subprocess CLI against mock API)
# ---------------------------------------------------------------------------


class TestViews(unittest.TestCase):
    def setUp(self):
        reset_runtime()

    def test_menu_signed_out(self):
        data = run_view("", "rl")
        titles = [i["title"] for i in data["items"]]
        self.assertIn("最新帖子", titles)
        self.assertIn("登录 2Libra…", titles)
        self.assertNotIn("退出登录", titles)
        self.assertTrue(all("arg" in i or not i["valid"] for i in data["items"]))
        self.assertTrue(data["skipknowledge"])

    def test_menu_signed_in_with_unread(self):
        sign_in()
        data = run_view("", "rl")
        notif = [i for i in data["items"] if i["title"] == "通知中心"][0]
        self.assertIn("3 条未读", notif["subtitle"])
        titles = [i["title"] for i in data["items"]]
        self.assertIn("个人信息", titles)
        self.assertIn("退出登录", titles)

    def test_feed_and_pagination(self):
        sign_in()
        data = run_view("new")
        titles = [i["title"] for i in data["items"]]
        self.assertEqual(titles[0], "📌 测试帖子标题")
        self.assertTrue(titles[-1].startswith("刷新列表"))
        more = [i for i in data["items"] if i["title"] == "加载更多…"]
        self.assertEqual(len(more), 1)
        self.assertIn("第 2/2 页", more[0]["subtitle"])
        first = data["items"][0]
        self.assertEqual(json.loads(first["arg"]), {"a": "read", "sid": "ABC123"})
        self.assertEqual(json.loads(first["mods"]["alt"]["arg"])["q"], "rl interact ABC123")
        self.assertIn("💬 6", first["subtitle"])
        self.assertIn("👁 888", first["subtitle"])
        self.assertIn("📌", first["title"])

        # Load more via action → paging bumped → next view contains page 2 item
        run_action(json.loads(more[0]["arg"]))
        self.assertIn('tell application "Alfred 5" to search "rl new"', dry_log())
        data2 = run_view("new")
        titles2 = [i["title"] for i in data2["items"]]
        self.assertIn("第二页帖子", titles2)
        self.assertIn("测试帖子标题", [t.replace("📌 ", "") for t in titles2])
        # page 2 requested from API
        latest_reqs = [r for r in STATE.requests if r["path"] == "/api/v1/topics/latest"]
        self.assertIn("2", [r["query"].get("page", [""])[0] for r in latest_reqs])

        # Reset page via action
        reset_item = [i for i in data2["items"] if i["title"] == "刷新列表"][0]
        run_action(json.loads(reset_item["arg"]))
        data3 = run_view("new")
        self.assertNotIn("第二页帖子", [i["title"] for i in data3["items"]])

    def test_hot_periods(self):
        data = run_view("hot")
        self.assertTrue(data["items"][0]["title"].startswith("热议帖子（24h）"))
        data = run_view("week")
        self.assertTrue(data["items"][0]["title"].startswith("热议帖子（7d）"))

    def test_search(self):
        data = run_view("Alfred 教程")
        first = data["items"][0]
        self.assertEqual(first["title"], "搜索结果：Alfred 教程")
        search_reqs = [r for r in STATE.requests if r["path"] == "/api/v1/search"]
        self.assertEqual(search_reqs[-1]["query"]["q"][0], "Alfred 教程")
        self.assertEqual(search_reqs[-1]["query"]["type"][0], "posts")

        too_short = run_view("a")
        self.assertFalse(too_short["items"][0]["valid"])
        self.assertIn("至少 2 个字符", too_short["items"][0]["title"])

        empty = run_view("none")
        self.assertTrue(any(i["title"] == "没有匹配的帖子" for i in empty["items"]))

        forced = run_view("search hot")
        self.assertEqual(forced["items"][0]["title"], "搜索结果：hot")

        too_long = run_view("x" * 101)
        self.assertFalse(too_long["items"][0]["valid"])
        self.assertIn("过长", too_long["items"][0]["title"])

    def test_interact_signed_out(self):
        data = run_view("interact ABC123")
        titles = [i["title"] for i in data["items"]]
        self.assertEqual(titles[0], "测试帖子标题")
        self.assertEqual(titles[1], "📌 4 · mod · Lv.9 [Admin]")
        self.assertEqual(titles[2], "1 · bob · Lv.3 [Admin]")
        self.assertEqual(titles[3], "1.1 · alice · Lv.6 [OP / Guardian]")
        self.assertEqual(titles[4], "1.1.1 · bob · Lv.3 [Admin]")
        self.assertEqual(titles[5], "2 · ghost · Lv.1")  # deleted comment still has author/level
        self.assertEqual(titles[6], "3 · tester · Lv.5")
        # Signed out: default action for post is login then reply composer
        post_arg = json.loads(data["items"][0]["arg"])
        self.assertEqual(post_arg["a"], "login")
        self.assertEqual(post_arg["then"], "rl reply ABC123 -1")
        # Comment 1 default also login-backed reply
        c1_arg = json.loads(data["items"][2]["arg"])
        self.assertEqual(c1_arg["a"], "login")
        self.assertEqual(c1_arg["then"], "rl reply ABC123 2")
        # Deleted comment default: read (no content to copy)
        deleted_arg = json.loads(data["items"][5]["arg"])
        self.assertEqual(deleted_arg, {"a": "read", "sid": "ABC123"})

    def test_interact_signed_in(self):
        sign_in()
        data = run_view("interact ABC123")
        items = data["items"]
        post_item = items[0]
        self.assertEqual(json.loads(post_item["arg"]), {"a": "refill", "q": "rl reply ABC123 -1"})
        self.assertIn("👍 2", post_item["subtitle"])
        self.assertIn("❤️ 1", post_item["subtitle"])
        self.assertEqual(set(post_item["mods"].keys()), {"cmd", "alt", "ctrl", "shift"})
        # comment c1 (index 2)
        c1_item = items[2]
        self.assertEqual(json.loads(c1_item["arg"]), {"a": "refill", "q": "rl reply ABC123 2"})
        self.assertIn("👍 1", c1_item["subtitle"])
        self.assertIn("[图片]", c1_item["subtitle"])
        # c2 was already rewarded by the current user → badge shown
        c2_item = items[3]
        self.assertIn("已打赏 100 金币", c2_item["subtitle"])
        self.assertEqual(json.loads(c1_item["mods"]["alt"]["arg"])["q"], "rl react ABC123 2")
        self.assertEqual(json.loads(c1_item["mods"]["ctrl"]["arg"])["q"], "rl reward ABC123 2")
        self.assertEqual(json.loads(c1_item["mods"]["cmd"]["arg"])["a"], "copy")
        # deleted comment has no react/reward mods
        deleted = items[5]
        self.assertNotIn("alt", deleted.get("mods", {}))
        self.assertNotIn("ctrl", deleted.get("mods", {}))
        self.assertEqual(json.loads(deleted["arg"]), {"a": "read", "sid": "ABC123"})
        self.assertEqual(items[-1]["title"], "刷新互动列表")

    def test_reply_composer(self):
        sign_in()
        data = run_view("reply ABC123 -1 顶层评论\\n第二行")
        main = data["items"][0]
        self.assertEqual(main["title"], "发表评论")
        self.assertTrue(main["valid"])
        arg = json.loads(main["arg"])
        self.assertEqual(arg["a"], "comment_do")
        self.assertEqual(arg["content"], "顶层评论\n第二行")
        self.assertEqual(arg["idx"], -1)
        self.assertEqual(arg["back"], "rl interact ABC123")
        self.assertIn("预览 Markdown", [i["title"] for i in data["items"]])
        self.assertTrue(any("回复目标：帖子" in i["title"] for i in data["items"]))

        data2 = run_view("reply ABC123 2 回复 bob")
        self.assertIn("回复 评论 #1 · @bob", data2["items"][0]["title"])
        self.assertTrue(any("回复目标：评论 #1 · @bob" in i["title"] for i in data2["items"]))

        # empty content → guidance, no valid submit
        data3 = run_view("reply ABC123 2")
        self.assertFalse(data3["items"][0]["valid"])
        self.assertIn("输入评论内容", data3["items"][0]["title"])

        # too long → invalid, no submit
        data4 = run_view("reply ABC123 2 " + "字" * 20001)
        self.assertFalse(data4["items"][0]["valid"])
        self.assertIn("过长", data4["items"][0]["title"])

        # signed out → login prompt preserves content
        sign_out_all()
        data5 = run_view("reply ABC123 2 保留我")
        arg5 = json.loads(data5["items"][0]["arg"])
        self.assertEqual(arg5["a"], "login")
        self.assertEqual(arg5["then"], "rl reply ABC123 2 保留我")

        # target deleted
        sign_in()
        data6 = run_view("reply ABC123 5 hi")
        self.assertIn("无法回复该评论", data6["items"][0]["title"])

    def test_react_view_and_confirm(self):
        sign_in()
        data = run_view("react ABC123 0")
        titles = [i["title"] for i in data["items"]]
        self.assertIn("❤️ 已表态，选择以撤回", titles)
        self.assertIn("👍 花费 45 金币，作者 +24", titles)
        self.assertIn("🎉 花费 20 金币", titles)
        # self comment c5 → author reward 0, title shows 35 coins for 👍
        self_react = run_view("react ABC123 6")
        self_true = [i["title"] for i in self_react["items"]]
        self.assertIn("👍 花费 35 金币", [t for t in self_true if "👍" in t][0])
        self.assertTrue(any("给自己的内容表态不产生作者奖励" in i["subtitle"] for i in self_react["items"]))

        # confirm add 👍 on post
        confirm = run_view("confirm-react ABC123 0 👍")
        main = confirm["items"][0]
        self.assertEqual(main["title"], "确认表态 👍 · 花费 45 金币")
        arg = json.loads(main["arg"])
        self.assertEqual(arg["a"], "react_do")
        self.assertEqual(arg["emoji"], "👍")
        self.assertEqual(confirm["items"][1]["title"], "取消")
        self.assertTrue(any("作者将获得 24 金币" in i["subtitle"] + i["title"] for i in confirm["items"]))

        # confirm remove ❤️ on post
        confirm_remove = run_view("confirm-react ABC123 0 ❤️")
        self.assertEqual(confirm_remove["items"][0]["title"], "确认撤回表态 ❤️")
        self.assertTrue(any("不会退回" in i["subtitle"] for i in confirm_remove["items"]))

        # comment target confirm
        confirm_c = run_view("confirm-react ABC123 2 🎉")
        self.assertEqual(confirm_c["items"][0]["title"], "确认表态 🎉 · 花费 20 金币")

        # signed out
        sign_out_all()
        out = run_view("react ABC123 0")
        self.assertEqual(json.loads(out["items"][0]["arg"]), {"a": "login", "then": "rl react ABC123 0"})

    def test_reward_views(self):
        sign_in()
        data = run_view("reward ABC123 0")
        self.assertFalse(data["items"][0]["valid"])
        self.assertIn("输入打赏金额", data["items"][0]["title"])
        self.assertIn("1000 金币", " ".join(i["subtitle"] for i in data["items"]))
        random_item = [i for i in data["items"] if i["title"].startswith("随机金额")][0]
        self.assertTrue(random_item["valid"])
        self.assertEqual(json.loads(random_item["arg"])["mode"], "random")

        # valid fixed amount → first item goes to confirm page
        data2 = run_view("reward ABC123 0 200")
        first = data2["items"][0]
        self.assertTrue(first["valid"])
        self.assertEqual(json.loads(first["arg"]), {"a": "refill", "q": "rl confirm-reward ABC123 0 200"})
        self.assertIn("打赏 200 金币", first["title"])

        # invalid amounts
        for bad in ("99", "501", "abc"):
            out = run_view(f"reward ABC123 0 {bad}")
            self.assertFalse(out["items"][0]["valid"])
            self.assertIn("金额无效", out["items"][0]["title"])

        # insufficient balance
        STATE.balance = 50
        clear_api_cache()
        out = run_view("reward ABC123 0 200")
        self.assertFalse(out["items"][0]["valid"])
        self.assertIn("余额不足", out["items"][0]["title"])
        STATE.balance = 1000
        clear_api_cache()

        # self comment c5 → cannot reward
        out = run_view("reward ABC123 6")
        self.assertIn("不能打赏自己的内容", out["items"][0]["title"])
        # already rewarded comment c2 (rewarded by current user)
        out = run_view("reward ABC123 3")
        self.assertIn("已经打赏过该内容", out["items"][0]["title"])

        # confirm page
        confirm = run_view("confirm-reward ABC123 0 200")
        main = confirm["items"][0]
        self.assertEqual(main["title"], "确认打赏 200 金币")
        arg = json.loads(main["arg"])
        self.assertEqual(arg["a"], "reward_do")
        self.assertEqual(arg["mode"], "fixed")
        self.assertEqual(arg["amount"], 200)
        self.assertIn("约剩 800 金币", main["subtitle"])

        STATE.balance = 100
        clear_api_cache()
        confirm2 = run_view("confirm-reward ABC123 0 200")
        self.assertFalse(confirm2["items"][0]["valid"])
        self.assertIn("余额不足", confirm2["items"][0]["title"])
        STATE.balance = 1000
        clear_api_cache()

        # signed out
        sign_out_all()
        out = run_view("reward ABC123 0 200")
        self.assertEqual(json.loads(out["items"][0]["arg"])["then"], "rl reward ABC123 0 200")

    def test_notifications_views(self):
        sign_in()
        data = run_view("", "rln")
        titles = [i["title"] for i in data["items"]]
        self.assertIn("● bob · 回复", titles)
        self.assertIn("● dave · 新关注", titles)
        self.assertIn("系统通知", titles)
        self.assertIn("● carol · 表态", titles)
        self.assertTrue(any("全部标为已读" in i["title"] for i in data["items"]))
        self.assertTrue(any(i["title"] == "只看未读通知" for i in data["items"]))

        unread = run_view("", "rlu")
        utitles = [i["title"] for i in unread["items"]]
        self.assertIn("● bob · 回复", utitles)
        self.assertNotIn("系统通知", utitles)

        filtered = run_view("reply", "rln")
        self.assertEqual([i["title"] for i in filtered["items"] if i.get("arg")][0], "● bob · 回复")
        self.assertIn("筛选：回复", " ".join(i["subtitle"] for i in filtered["items"]))

        kw = run_view("dave", "rln")
        self.assertTrue(any(i["title"] == "● dave · 新关注" for i in kw["items"]))
        self.assertFalse(any(i["title"] == "● bob · 回复" for i in kw["items"]))

        kw_unread = run_view("测试帖子", "rlu")
        ktitles = [i["title"] for i in kw_unread["items"]]
        self.assertIn("● bob · 回复", ktitles)
        self.assertIn("● carol · 表态", ktitles)
        self.assertNotIn("● dave · 新关注", ktitles)

        notif_arg = json.loads([i for i in data["items"] if i["title"] == "● bob · 回复"][0]["arg"])
        self.assertEqual(notif_arg["a"], "notif_open")
        self.assertEqual(notif_arg["sid"], "ABC123")
        self.assertTrue(notif_arg["unread"])
        n2 = [i for i in data["items"] if i["title"] == "● dave · 新关注"][0]
        self.assertEqual(json.loads(n2["mods"]["cmd"]["arg"])["target"], "url")

        too_long = run_view("x" * 51, "rln")
        self.assertIn("搜索词过长", too_long["items"][0]["title"])

        sign_out_all()
        out = run_view("", "rln")
        self.assertEqual(json.loads(out["items"][0]["arg"])["a"], "login")
        self.assertEqual(json.loads(out["items"][0]["arg"])["then"], "rln")

    def test_emoji_view(self):
        data = run_view("emoji dog")
        titles = [i["title"] for i in data["items"] if i["valid"]]
        self.assertTrue(any(":doge:" in t for t in titles))
        code = json.loads(data["items"][0]["arg"])["text"]
        self.assertTrue(code.startswith(":"))
        self.assertTrue(Path(data["items"][0]["icon"]["path"]).exists())

    def test_help_page(self):
        data = run_view("help")
        self.assertEqual(data["items"][0]["title"], "打开 Rlibra 帮助")
        self.assertEqual(json.loads(data["items"][0]["arg"]), {"a": "view", "v": "help"})


def sign_out_all():
    try:
        (DATA_DIR / "auth.json").unlink()
    except OSError:
        pass
    # Clear any cached unread/me data so views see the signed-out state
    for sub in (CACHE_DIR / "api",):
        if sub.exists():
            for f in sub.glob("*.json"):
                try:
                    f.unlink()
                except OSError:
                    pass


# ---------------------------------------------------------------------------
# Text View content (in-process, deterministic assets from mock server)
# ---------------------------------------------------------------------------


class TestTextViews(unittest.TestCase):
    def setUp(self):
        reset_runtime()
        sign_in()

    def test_post_textview(self):
        views = MODS["textviews"]
        result = views.render_request("post:ABC123")
        md = result["response"]
        self.assertTrue(md.startswith("# 测试帖子标题"))
        self.assertIn("**alice** ✨Pro", md)
        self.assertIn("Lv.6", md)
        self.assertIn("Guardian", md)
        self.assertIn("📂 测试节点", md)
        self.assertIn("💬 6 条评论", md)
        self.assertIn("👁 888 次浏览", md)
        self.assertIn("`#测试`", md)
        self.assertIn("[@alice](" + BASE_URL + "/user/alice/about)", md)
        self.assertIn("![叹气](" + str(CACHE_DIR), md)
        self.assertIn("![狗头](" + str(CACHE_DIR), md)
        self.assertIn("![内容图](" + str(CACHE_DIR), md)
        self.assertIn('print(":sigh:")', md)  # code blocks are not emoji-rewritten
        self.assertIn(":notemoji:", md)
        self.assertIn("🎁 已打赏 50 金币：@carol +50", md)
        self.assertIn("`👍 2`", md)
        # Pinned comment first with fallback floor #4, role tags
        self.assertIn("📌 **mod** ｜ Admin · Lv.9", md)
        self.assertIn("#4", md)
        # OP tag on nested comments & level 6
        self.assertIn("**alice** ✨Pro ｜ OP · Guardian · Lv.6", md)
        # c2 (depth 1, content does not start with @) gets parent mention before content
        self.assertIn(f"[@bob]({BASE_URL}/user/bob/about) 回复作者", md)
        # c3 (depth 2) is quoted inside its parent chain
        self.assertIn("> > ![avatar]", md)
        self.assertIn("**bob** ｜ Admin · Lv.3", md)
        # deleted comment
        self.assertIn("**该评论已删除**", md)
        # reward line for comment
        self.assertIn("🎁 已打赏 30 金币：@carol +30", md)
        self.assertIn("🎁 已打赏 100 金币：@tester +100", md)
        self.assertIn(f"[在 2Libra 查看原文]({BASE_URL}/post/test-node/ABC123)", md)
        # local files exist
        for line in md.splitlines():
            if "![" in line and str(CACHE_DIR) in line:
                import re as _re
                for path in _re.findall(r"!\[[^\]]*\]\((/[^)]+)\)", line):
                    self.assertTrue(Path(path).exists(), path)
                    self.assertTrue(str(path).startswith(str(CACHE_DIR)))
        self.assertEqual(result["behaviour"]["response"], "replace")

    def test_post_textview_access_guard(self):
        # Patch the cached post to simulate a guarded post (in-process only)
        views = MODS["textviews"]
        service = MODS["service"]
        original = service.get_post_cached
        guarded = make_post_detail(BASE_URL)
        guarded["access_guard"] = {"type": "level", "level": 10, "passed": False}
        service.get_post_cached = lambda sid, force=False: guarded
        try:
            result = views.render_request("post:ABC123")
        finally:
            service.get_post_cached = original
        self.assertIn("访问受限：需要等级 10", result["response"])
        self.assertNotIn("这是正文", result["response"])

    def test_profile_textview(self):
        views = MODS["textviews"]
        result = views.render_request("profile")
        md = result["response"]
        self.assertIn("# 测试员", md)
        self.assertIn("**@tester** ✨Pro ｜ Lv.5", md)
        self.assertIn("UID 4321", md)
        self.assertIn("12 粉丝", md)
        self.assertIn("关注 3", md)
        self.assertIn("金币余额：** 1,000 金币", md)
        self.assertIn("## 六维属性", md)
        self.assertIn("**财富：** 10", md)
        self.assertIn("**经验：** 20", md)
        self.assertIn("**魅力：** 30", md)
        self.assertIn("**幸运：** 40", md)
        self.assertIn("**勤奋：** 50", md)
        self.assertIn("**技艺：** 60", md)
        # about cleanup: {{posts}} → 42, HTML stripped, carousel line removed, mentions linked
        self.assertIn("你好 42，测试", md)
        self.assertNotIn("<b>", md)
        self.assertNotIn("carousel", md)
        self.assertIn("[@alice](" + BASE_URL + "/user/alice/about)", md)
        self.assertIn("_更新于 2026-12-20 ", md)
        self.assertIn(f"[在 2Libra 查看个人主页]({BASE_URL}/user/tester/about)", md)

        sign_out_all()
        out = views.render_request("profile")
        self.assertIn("请先登录 2Libra", out["response"])

    def test_help_and_error_views(self):
        views = MODS["textviews"]
        help_md = views.render_request("help")["response"]
        for keyword in ("rl notif", "rlu", "rl interact", "rl reply", "金币规则", "OAuth 2.0", "45 金币", "3,000"):
            self.assertIn(keyword, help_md)
        error = views.render_request("bogus")
        self.assertIn("加载失败", error["response"])
        self.assertIn("未知的请求", error["response"])

    def test_preview_view(self):
        views = MODS["textviews"]
        actions = MODS["actions"]
        (DATA_DIR / "preview.json").write_text(json.dumps({"content": "预览 :doge: 内容", "target_label": "评论 #1 · @bob"}), "utf-8")
        result = views.render_request("preview")
        self.assertIn("> 回复 评论 #1 · @bob", result["response"])
        self.assertIn("预览", result["response"])
        self.assertIn("![狗头](", result["response"])


# ---------------------------------------------------------------------------
# Actions (subprocess with dry-run, against mock API)
# ---------------------------------------------------------------------------


class TestActions(unittest.TestCase):
    def setUp(self):
        reset_runtime()
        sign_in()

    def test_navigation_and_clipboard_actions(self):
        run_action({"a": "refill", "q": "rl new"})
        run_action({"a": "open", "url": "https://2libra.com"})
        run_action({"a": "copy", "text": "复制内容", "notify": "已复制"})
        run_action({"a": "read", "sid": "ABC123"})
        run_action({"a": "view", "v": "help"})
        log = dry_log()
        self.assertIn('search "rl new"', log)
        self.assertIn("\topen\thttps://2libra.com", log)
        self.assertIn("\tcopy\t复制内容", log)
        self.assertIn("\ttextview\tpost:ABC123", log)
        self.assertIn("\ttextview\thelp", log)

    def test_react_do_post_and_comment(self):
        run_action({"a": "react_do", "sid": "ABC123", "idx": 0, "emoji": "👍", "back": "rl interact ABC123"})
        reqs = last_post_requests("POST", "/api/v1/topics/ABC123/reaction")
        self.assertEqual(len(reqs), 1)
        self.assertEqual(reqs[0]["body"], {
            "emoji": "👍",
            "recUserId": "u_author",
            "path": "/post/test-node/ABC123",
            "postTitle": "测试帖子标题",
            "nodeId": "n1",
        })
        self.assertEqual(reqs[0]["headers"].get("authorization"), "Bearer valid-access")
        log = dry_log()
        self.assertIn("已表态 👍", log)
        self.assertIn('search "rl interact ABC123"', log)

        # Toggle ❤️ (currently active for post) → should resolve as removed
        run_action({"a": "react_do", "sid": "ABC123", "idx": 0, "emoji": "❤️", "back": "rl interact ABC123"})
        self.assertIn("已撤回表态 ❤️", dry_log())

        # Comment reaction: index 2 = c1, locatedFloor 1, flatFloor 1
        run_action({"a": "react_do", "sid": "ABC123", "idx": 2, "emoji": "🎉", "back": "rl interact ABC123"})
        reqs = last_post_requests("POST", "/api/v1/replies/c1/reaction")
        self.assertEqual(len(reqs), 1)
        body = reqs[0]["body"]
        self.assertEqual(body["emoji"], "🎉")
        self.assertEqual(body["recUserId"], "u_bob")
        self.assertEqual(body["path"], "/post/test-node/ABC123?commentId=c1")
        self.assertEqual(body["locatedFloor"], 1)
        self.assertEqual(body["flatFloor"], 1)
        self.assertEqual(body["nodeId"], "n1")
        self.assertTrue(body["comment"].startswith("第一条评论"))
        self.assertLessEqual(len(body["comment"]), 2000)

    def test_comment_do_post_level_and_nested_levels(self):
        content = "顶层评论\n第二行"
        run_action({"a": "comment_do", "sid": "ABC123", "idx": -1, "content": content, "back": "rl interact ABC123"})
        reqs = last_post_requests("POST", "/api/v1/topics/ABC123/replies")
        self.assertEqual(len(reqs), 1)
        self.assertEqual(reqs[0]["body"], {"content": content, "level": 0})
        key1 = reqs[0]["headers"].get("idempotency-key")
        self.assertTrue(key1 and len(key1) >= 16)
        self.assertIn("评论已发布", dry_log())

        # Reply to c2 (target idx 3, depth 1) → level 2, parentId=c2, replyCommentId=c2
        STATE.requests.clear()
        run_action({"a": "comment_do", "sid": "ABC123", "idx": 3, "content": "回复二级", "back": "rl interact ABC123"})
        reqs = last_post_requests("POST", "/api/v1/topics/ABC123/replies")
        self.assertEqual(reqs[0]["body"], {"content": "回复二级", "parentId": "c2", "replyCommentId": "c2", "level": 2})
        self.assertIn("回复已发布", dry_log())

        # Reply to c3 (target idx 4, depth 2) → level 3, parentId inherited c2, replyCommentId=c3
        STATE.requests.clear()
        run_action({"a": "comment_do", "sid": "ABC123", "idx": 4, "content": "回复三级", "back": "rl interact ABC123"})
        reqs = last_post_requests("POST", "/api/v1/topics/ABC123/replies")
        self.assertEqual(reqs[0]["body"], {"content": "回复三级", "parentId": "c2", "replyCommentId": "c3", "level": 3})

        # Empty content is rejected client-side without network call
        STATE.requests.clear()
        run_action({"a": "comment_do", "sid": "ABC123", "idx": -1, "content": "   ", "back": "rl interact ABC123"})
        self.assertEqual(last_post_requests("POST", "/api/v1/topics/ABC123/replies"), [])
        self.assertIn("评论内容不能为空", dry_log())

        # Deleted comment is rejected client-side
        STATE.requests.clear()
        run_action({"a": "comment_do", "sid": "ABC123", "idx": 5, "content": "hi", "back": "rl interact ABC123"})
        self.assertEqual(last_post_requests("POST", "/api/v1/topics/ABC123/replies"), [])
        self.assertIn("该评论已删除", dry_log())

    def test_comment_do_idempotency_retry(self):
        start = time.time()
        run_action({"a": "comment_do", "sid": "ABC123", "idx": -1, "content": "retry-me", "back": "rl interact ABC123"})
        elapsed = time.time() - start
        reqs = last_post_requests("POST", "/api/v1/topics/ABC123/replies")
        self.assertEqual(len(reqs), 2)
        self.assertEqual(reqs[0]["headers"].get("idempotency-key"), reqs[1]["headers"].get("idempotency-key"))
        self.assertGreaterEqual(elapsed, 0.9)
        self.assertIn("评论已发布", dry_log())

    def test_comment_do_failure_restores_draft(self):
        # Invalid target index → client-side failure, back to interact list
        run_action({"a": "comment_do", "sid": "ABC123", "idx": 99, "content": "draft", "back": "rl interact ABC123"})
        self.assertIn("发布失败", dry_log())
        self.assertIn('search "rl interact ABC123"', dry_log())

        # Force a 400 from API for content "api-fail" isn't in mock; simulate auth missing for 401
        sign_out_all()
        run_action({"a": "comment_do", "sid": "ABC123", "idx": -1, "content": "保留内容", "back": "rl interact ABC123"})
        reqs = last_post_requests("POST", "/api/v1/topics/ABC123/replies")
        # API call happens without token in subprocess → mock returns 401 → error shown, draft restored
        log = dry_log()
        self.assertIn("发布失败", log)
        self.assertIn('search "rl reply ABC123 -1 保留内容"', log)

    def test_reward_do_fixed_and_random(self):
        run_action({"a": "reward_do", "mode": "fixed", "amount": 200, "sid": "ABC123", "idx": 0, "back": "rl interact ABC123"})
        reqs = last_post_requests("POST", "/api/v1/rewards")
        self.assertEqual(len(reqs), 1)
        self.assertEqual(reqs[0]["body"], {"type": "post", "amount": 200, "post_id": "p1", "path": "/post/test-node/ABC123"})
        self.assertTrue(reqs[0]["headers"].get("idempotency-key"))
        self.assertIn("已打赏 200 金币给 @alice", dry_log())
        self.assertIn('search "rl interact ABC123"', dry_log())

        STATE.requests.clear()
        run_action({"a": "reward_do", "mode": "random", "sid": "ABC123", "idx": 2, "back": "rl interact ABC123"})
        reqs = last_post_requests("POST", "/api/v1/rewards")
        self.assertEqual(len(reqs), 1)
        body = reqs[0]["body"]
        self.assertEqual(body["type"], "comment")
        self.assertEqual(body["comment_id"], "c1")
        self.assertEqual(body["path"], "/post/test-node/ABC123?commentId=c1")
        self.assertTrue(100 <= body["amount"] <= 500)
        self.assertIn(f"实际打赏 {body['amount']} 金币给 @bob", dry_log())

        # self reward rejected client-side
        STATE.requests.clear()
        run_action({"a": "reward_do", "mode": "fixed", "amount": 200, "sid": "ABC123", "idx": 6, "back": "rl interact ABC123"})
        self.assertEqual(last_post_requests("POST", "/api/v1/rewards"), [])
        self.assertIn("不能打赏自己的内容", dry_log())

        # out of range rejected client-side
        STATE.requests.clear()
        run_action({"a": "reward_do", "mode": "fixed", "amount": 999, "sid": "ABC123", "idx": 0, "back": "rl interact ABC123"})
        self.assertEqual(last_post_requests("POST", "/api/v1/rewards"), [])
        self.assertIn("打赏金额必须在 100–500 金币之间", dry_log())

    def test_notification_actions(self):
        # Open unread reply notification → mark read + Text View post
        run_action({"a": "notif_open", "id": "n1", "sid": "ABC123", "url": f"{BASE_URL}/post/test-node/ABC123?p=1&commentId=c1", "username": None, "unread": True, "back": "rln"})
        reads = last_post_requests("POST", "/api/v1/me/notifications/read")
        self.assertEqual(reads[0]["body"], {"id": ["n1"]})
        self.assertIn("\ttextview\tpost:ABC123", dry_log())
        n1 = [n for n in STATE.notifications if n["id"] == "n1"][0]
        self.assertTrue(n1["is_read"])

        # Cmd modifier opens browser, still marks read
        STATE.requests.clear()
        run_action({"a": "notif_open", "id": "n2", "sid": None, "url": f"{BASE_URL}/user/dave/about", "username": "dave", "unread": True, "target": "url", "back": "rln"})
        self.assertEqual(last_post_requests("POST", "/api/v1/me/notifications/read")[0]["body"], {"id": ["n2"]})
        self.assertIn(f"\topen\t{BASE_URL}/user/dave/about", dry_log())

        # Follow notification default → opens profile URL in browser
        STATE.notifications[1]["is_read"] = False
        run_action({"a": "notif_open", "id": "n2", "sid": None, "url": None, "username": "dave", "unread": True, "back": "rln"})
        self.assertIn(f"\topen\t{BASE_URL}/user/dave/about", dry_log())

        # Mark single read from list
        STATE.requests.clear()
        run_action({"a": "notif_read", "ids": ["n4"], "back": "rl notif unread"})
        self.assertEqual(last_post_requests("POST", "/api/v1/me/notifications/read")[0]["body"], {"id": ["n4"]})
        self.assertIn('search "rl notif unread"', dry_log())

        # Mark all read → no body
        STATE.requests.clear()
        run_action({"a": "notif_all_read", "back": "rln"})
        reads = last_post_requests("POST", "/api/v1/me/notifications/read")
        self.assertEqual(reads[0]["body"], None)
        self.assertTrue(all(n["is_read"] for n in STATE.notifications))
        self.assertIn("全部通知已标为已读", dry_log())

    def test_preview_comment_action(self):
        run_action({"a": "preview_comment", "sid": "ABC123", "idx": 2, "content": "预览 :doge:"})
        data = json.loads((DATA_DIR / "preview.json").read_text("utf-8"))
        self.assertEqual(data["content"], "预览 :doge:")
        self.assertEqual(data["target_label"], "评论 #1 · @bob")
        self.assertIn("\ttextview\tpreview", dry_log())
        out = run_script("textview.py", "preview")
        rendered = json.loads(out)
        self.assertIn("> 回复 评论 #1 · @bob", rendered["response"])

    def test_logout_action(self):
        run_action({"a": "logout", "back": "rl"})
        self.assertFalse((DATA_DIR / "auth.json").exists())
        self.assertIn("已退出 2Libra 登录", dry_log())
        self.assertIn('search "rl"', dry_log())

    def test_interact_reset(self):
        run_action({"a": "interact_reset", "sid": "ABC123"})
        self.assertIn('search "rl interact ABC123"', dry_log())


# ---------------------------------------------------------------------------
# Auth: refresh + OAuth login flow
# ---------------------------------------------------------------------------


class TestAuth(unittest.TestCase):
    def setUp(self):
        reset_runtime()

    def test_token_refresh_on_expiry(self):
        write_auth(access="old-token", refresh="refresh-1", expires_in=-10)
        data = run_view("", "rln")
        titles = [i["title"] for i in data["items"] if i["valid"] and i["title"].startswith("●")]
        self.assertIn("● bob · 回复", titles)
        token_reqs = last_post_requests("POST", "/api/oauth/token")
        self.assertEqual(len(token_reqs), 1)
        self.assertEqual(token_reqs[0]["body"]["grant_type"], "refresh_token")
        self.assertEqual(token_reqs[0]["body"]["refresh_token"], "refresh-1")
        notif_reqs = [r for r in STATE.requests if r["path"] == "/api/v1/me/notifications"]
        self.assertEqual(notif_reqs[-1]["headers"].get("authorization"), "Bearer refreshed-1")
        saved = json.loads((DATA_DIR / "auth.json").read_text("utf-8"))
        self.assertEqual(saved["access_token"], "refreshed-1")
        self.assertEqual(saved["refresh_token"], "refresh-2")
        self.assertEqual(oct((DATA_DIR / "auth.json").stat().st_mode & 0o777), "0o600")

    def test_invalid_refresh_clears_auth(self):
        write_auth(access="old-token", refresh="bad-refresh", expires_in=-10)
        data = run_view("", "rln")
        titles = [i["title"] for i in data["items"]]
        self.assertEqual(titles[0], "加载失败")
        self.assertIn("重新登录 2Libra…", titles)
        self.assertFalse((DATA_DIR / "auth.json").exists())
        # Next invocation shows the normal signed-out prompt.
        self.assertEqual(run_view("", "rln")["items"][0]["title"], "登录后查看通知")

    def test_401_triggers_refresh_retry(self):
        # Token not locally expired but server rejects it once → refresh and retry
        write_auth(access="expired-token", refresh="refresh-1", expires_in=3600)
        data = run_view("", "rln")
        titles = [i["title"] for i in data["items"] if i["valid"] and i["title"].startswith("●")]
        self.assertIn("● bob · 回复", titles)
        token_reqs = last_post_requests("POST", "/api/oauth/token")
        self.assertEqual(len(token_reqs), 1)
        self.assertEqual(token_reqs[0]["body"]["grant_type"], "refresh_token")
        notif_reqs = [r for r in STATE.requests if r["path"] == "/api/v1/me/notifications"]
        self.assertEqual([r["headers"].get("authorization") for r in notif_reqs], ["Bearer expired-token", "Bearer refreshed-1"])

    def test_oauth_login_flow(self):
        env = CLI_ENV.copy()
        env.pop("RLIBRA_NO_REFILL", None)  # allow login.py to consume login_then.txt (dry_run logs refill)
        then_file = DATA_DIR / "login_then.txt"
        then_file.write_text("rl reply ABC123 2 保留内容", "utf-8")
        proc = subprocess.Popen(
            [PYTHON, str(WORKFLOW_DIR / "login.py")],
            cwd=str(WORKFLOW_DIR),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        url_file = DATA_DIR / "login_url.txt"
        deadline = time.time() + 10
        while not url_file.exists() and time.time() < deadline:
            time.sleep(0.05)
        self.assertTrue(url_file.exists(), "login.py did not write login_url.txt")
        auth_url = url_file.read_text("utf-8")
        parsed = urllib.parse.urlsplit(auth_url)
        params = urllib.parse.parse_qs(parsed.query)
        self.assertEqual(f"{parsed.scheme}://{parsed.netloc}{parsed.path}", f"{BASE_URL}/oauth/authorize")
        self.assertEqual(params["response_type"][0], "code")
        self.assertEqual(params["code_challenge_method"][0], "S256")
        self.assertEqual(params["client_id"][0], "012168bedd6b40e1895800422b07c456")
        self.assertNotIn("client_secret", params)
        self.assertEqual(params["redirect_uri"][0], f"http://127.0.0.1:{urllib.parse.urlsplit(params['redirect_uri'][0]).port}/oauth/callback")
        self.assertIn("write:economy", params["scope"][0])
        STATE.expected_challenge = params["code_challenge"][0]
        state = params["state"][0]
        self.assertGreaterEqual(len(state), 40)
        redirect_uri = params["redirect_uri"][0]

        # Wrong state first → rejected, but keep process waiting? Our server marks done on state mismatch.
        # Instead verify wrong state using a separate direct request is not possible; hit correct callback:
        with direct_open(f"{redirect_uri}?code=test-code&state={urllib.parse.quote(state)}") as resp:
            page = resp.read().decode("utf-8")
            self.assertEqual(resp.status, 200)
            self.assertIn("授权成功", page)

        out, err = proc.communicate(timeout=20)
        self.assertEqual(proc.returncode, 0, err)
        saved = json.loads((DATA_DIR / "auth.json").read_text("utf-8"))
        self.assertEqual(saved["access_token"], "login-access")
        self.assertEqual(saved["refresh_token"], "login-refresh")
        self.assertEqual(saved["user"]["username"], "tester")
        self.assertEqual(oct((DATA_DIR / "auth.json").stat().st_mode & 0o777), "0o600")
        token_req = last_post_requests("POST", "/api/oauth/token")[0]["body"]
        self.assertEqual(token_req["grant_type"], "authorization_code")
        self.assertEqual(token_req["code"], "test-code")
        self.assertEqual(token_req["redirect_uri"], redirect_uri)
        self.assertEqual(token_req["client_id"], "012168bedd6b40e1895800422b07c456")
        self.assertTrue(token_req["code_verifier"])
        status = json.loads((DATA_DIR / "login_status.json").read_text("utf-8"))
        self.assertEqual(status["state"], "success")
        self.assertEqual(status["username"], "tester")
        self.assertFalse(then_file.exists())
        self.assertIn('search "rl reply ABC123 2 保留内容"', dry_log())
        self.assertFalse((DATA_DIR / "login.lock").exists())

    def test_oauth_login_state_mismatch(self):
        env = CLI_ENV.copy()
        env.pop("RLIBRA_NO_REFILL", None)
        proc = subprocess.Popen(
            [PYTHON, str(WORKFLOW_DIR / "login.py")],
            cwd=str(WORKFLOW_DIR),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        url_file = DATA_DIR / "login_url.txt"
        deadline = time.time() + 10
        while not url_file.exists() and time.time() < deadline:
            time.sleep(0.05)
        params = urllib.parse.parse_qs(urllib.parse.urlsplit(url_file.read_text("utf-8")).query)
        redirect_uri = params["redirect_uri"][0]
        try:
            direct_open(f"{redirect_uri}?code=test-code&state=wrong")
            self.fail("expected HTTP 400")
        except urllib.error.HTTPError as error:
            self.assertEqual(error.code, 400)
            body = error.read().decode("utf-8")
            self.assertIn("授权校验失败", body)
        proc.communicate(timeout=20)
        self.assertFalse((DATA_DIR / "auth.json").exists())
        status = json.loads((DATA_DIR / "login_status.json").read_text("utf-8"))
        self.assertEqual(status["state"], "error")
        self.assertIn("state", status["message"])
        self.assertIn("登录失败", dry_log())


# ---------------------------------------------------------------------------
# Workflow package / plist sanity
# ---------------------------------------------------------------------------


class TestWorkflowPackage(unittest.TestCase):
    def test_plist_and_package(self):
        plist_path = WORKFLOW_DIR / "info.plist"
        self.assertTrue(plist_path.exists(), "run build.py first")
        plist = plistlib.loads(plist_path.read_bytes())
        self.assertEqual(plist["bundleid"], "com.rlibra.alfred")
        self.assertEqual(plist["name"], "Rlibra")
        self.assertEqual(plist["version"], "1.0.0")
        self.assertFalse(plist["disabled"])
        by_type = {}
        for obj in plist["objects"]:
            by_type.setdefault(obj["type"], []).append(obj)
        filters = by_type["alfred.workflow.input.scriptfilter"]
        self.assertEqual(sorted(f["config"]["keyword"] for f in filters), ["rl", "rln", "rlu"])
        for f in filters:
            self.assertEqual(f["config"]["argumenttype"], 1)
            self.assertTrue(f["config"]["withspace"])
            self.assertFalse(f["config"]["alfredfiltersresults"])
            dest = plist["connections"][f["uid"]][0]["destinationuid"]
            self.assertEqual(next(o for o in plist["objects"] if o["uid"] == dest)["type"], "alfred.workflow.action.script")
        action = by_type["alfred.workflow.action.script"][0]
        self.assertEqual(action["config"]["script"], '/usr/bin/python3 action.py "$1"')
        trigger = by_type["alfred.workflow.trigger.external"][0]
        self.assertEqual(trigger["config"]["triggerid"], "rlview")
        self.assertTrue(trigger["config"]["availableviaurlhandler"])
        tv = by_type["alfred.workflow.userinterface.text"][0]
        self.assertEqual(tv["config"]["inputfile"], "textview.py")
        self.assertEqual(tv["config"]["inputtype"], 1)
        self.assertEqual(tv["config"]["behaviour"], 2)
        self.assertEqual(plist["connections"][trigger["uid"]][0]["destinationuid"], tv["uid"])
        for key in ("bundleid", "createdby", "description", "readme", "uidata", "variablesdontexport"):
            self.assertIn(key, plist)

        tv_script = WORKFLOW_DIR / "textview.py"
        self.assertTrue(os.access(tv_script, os.X_OK), "textview.py must be executable")
        self.assertTrue(tv_script.read_text("utf-8").startswith("#!/usr/bin/python3"))

        package = ROOT / "Rlibra.alfredworkflow"
        self.assertTrue(package.exists())
        import zipfile

        with zipfile.ZipFile(package) as zf:
            names = set(zf.namelist())
            for required in ("info.plist", "rlibra.py", "action.py", "textview.py", "login.py", "avatar_worker.py", "icon.png", "rlibra_core/views.py", "icons/icon_hot.png"):
                self.assertIn(required, names)
            self.assertFalse(any("__pycache__" in n or n.endswith(".pyc") for n in names))
            info = zf.getinfo("textview.py")
            self.assertEqual((info.external_attr >> 16) & 0o777, 0o755)
            info_plist = plistlib.loads(zf.read("info.plist"))
            self.assertEqual(info_plist["bundleid"], "com.rlibra.alfred")


if __name__ == "__main__":
    unittest.main(verbosity=2)