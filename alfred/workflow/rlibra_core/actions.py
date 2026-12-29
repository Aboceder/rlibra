"""Action dispatcher implementation for every Script Filter item argument."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import uuid
from typing import Optional

from . import api, auth, cache, paths, reactions, rewards, service, util, views
from .constants import (
    MAX_COMMENT_LENGTH,
    MAX_REWARD,
    MIN_REWARD,
    SITE_URL,
)

IDEM_FILE = paths.data_file("idem.json")
PREVIEW_FILE = paths.data_file("preview.json")
LOGIN_THEN_FILE = paths.data_file("login_then.txt")


# ---------------------------------------------------------------------------
# Idempotency keys (kept on disk so a retried action reuses the same key)
# ---------------------------------------------------------------------------


def _load_idem() -> dict:
    data = cache.read_json(IDEM_FILE, {})
    return data if isinstance(data, dict) else {}


def _save_idem(data: dict) -> None:
    try:
        cache.write_json_atomic(IDEM_FILE, data)
    except OSError:
        pass


def get_idem_key(fingerprint: str) -> str:
    now = time.time()
    data = _load_idem()
    # prune old entries (older than 1 hour)
    for fp in list(data.keys()):
        entry = data.get(fp)
        if not isinstance(entry, dict) or now - float(entry.get("ts") or 0) > 3600:
            data.pop(fp, None)
    entry = data.get(fingerprint)
    if isinstance(entry, dict) and entry.get("key") and now - float(entry.get("ts") or 0) < 600:
        data[fingerprint] = {"key": entry["key"], "ts": entry.get("ts") or now}
        _save_idem(data)
        return entry["key"]
    key = uuid.uuid4().hex
    data[fingerprint] = {"key": key, "ts": now}
    _save_idem(data)
    return key


def clear_idem_key(fingerprint: str) -> None:
    data = _load_idem()
    if fingerprint in data:
        data.pop(fingerprint, None)
        _save_idem(data)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def perform(payload: dict) -> None:
    if not isinstance(payload, dict):
        util.notify("Rlibra", "无效的操作参数")
        return
    action = payload.get("a")
    handler = HANDLERS.get(action or "")
    if handler is None:
        util.notify("Rlibra", f"未知操作：{action}")
        return
    handler(payload)


# ---------------------------------------------------------------------------
# Simple navigation / clipboard actions
# ---------------------------------------------------------------------------


def _handle_refill(payload: dict) -> None:
    util.refill(str(payload.get("q") or "rl"))


def _handle_open(payload: dict) -> None:
    if not util.open_url(str(payload.get("url") or "")):
        util.notify("Rlibra", "无法打开链接")


def _handle_copy(payload: dict) -> None:
    value = str(payload.get("text") or "")
    if util.copy_to_clipboard(value):
        util.notify("Rlibra", str(payload.get("notify") or "已复制到剪贴板"))
    else:
        util.notify("Rlibra", "复制到剪贴板失败")


def _handle_read(payload: dict) -> None:
    sid = str(payload.get("sid") or "").strip()
    if sid:
        util.trigger_textview(f"post:{sid}")


def _handle_view(payload: dict) -> None:
    view = str(payload.get("v") or "").strip()
    if view in ("profile", "help", "preview"):
        util.trigger_textview(view)


def _handle_interact(payload: dict) -> None:
    sid = str(payload.get("sid") or "").strip()
    if sid:
        util.refill(f"rl interact {sid}")


def _handle_interact_reset(payload: dict) -> None:
    sid = str(payload.get("sid") or "").strip()
    if not sid:
        return
    service.invalidate_post_data(sid)
    util.refill(f"rl interact {sid}")


def _handle_page_more(payload: dict) -> None:
    scope = str(payload.get("scope") or "")
    key = str(payload.get("key") or "")
    back = str(payload.get("back") or "")
    if scope and key:
        cache.bump_page(scope, key)
    if back:
        util.refill(back)


def _handle_page_reset(payload: dict) -> None:
    scope = str(payload.get("scope") or "")
    key = str(payload.get("key") or "")
    back = str(payload.get("back") or "")
    if scope and key:
        cache.reset_page(scope, key)
    if scope == "feed":
        service.invalidate_feed(key)
    elif scope == "search":
        service.invalidate_search(key)
    elif scope == "notif":
        service.invalidate_notifications()
    if back:
        util.refill(back)


# ---------------------------------------------------------------------------
# Login / logout
# ---------------------------------------------------------------------------


def _handle_login(payload: dict) -> None:
    then = str(payload.get("then") or "")
    try:
        if then:
            LOGIN_THEN_FILE.write_text(then, encoding="utf-8")
        else:
            try:
                LOGIN_THEN_FILE.unlink()
            except OSError:
                pass
    except OSError:
        pass
    if util.dry_run():
        util._dry_log("login", then)
        return
    env = os.environ.copy()
    env["RLIBRA_DATA_DIR"] = str(paths.DATA_DIR)
    env["RLIBRA_CACHE_DIR"] = str(paths.CACHE_DIR)
    try:
        subprocess.Popen(
            [sys.executable or "/usr/bin/python3", str(paths.WORKFLOW_DIR / "login.py")],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=env,
            start_new_session=True,
            close_fds=True,
        )
    except Exception as error:
        util.notify("登录启动失败", str(error))


def _handle_logout(payload: dict) -> None:
    auth.clear_auth()
    service.invalidate_notifications()
    service.invalidate_profile()
    try:
        LOGIN_THEN_FILE.unlink()
    except OSError:
        pass
    util.notify("Rlibra", "已退出 2Libra 登录", "本地令牌与账号缓存已清除")
    back = str(payload.get("back") or "")
    if back:
        util.refill(back)


# ---------------------------------------------------------------------------
# Reactions
# ---------------------------------------------------------------------------


def _handle_react_do(payload: dict) -> None:
    sid = str(payload.get("sid") or "").strip()
    emoji = str(payload.get("emoji") or "")
    back = str(payload.get("back") or f"rl interact {sid}")
    try:
        idx = int(payload.get("idx"))
    except (TypeError, ValueError):
        util.notify("表态失败", "无效的互动目标下标")
        return
    if not sid or not emoji:
        util.notify("表态失败", "缺少帖子或表情参数")
        return

    try:
        context = service.get_interact_cached(sid)
        target = service.get_target(context, idx)
        if target is None:
            raise api.ApiError("找不到互动目标，请重新进入互动列表。", 400)
        post = context.get("post") or {}
        if target.get("kind") == "post":
            if not service.can_react_post(post, True):
                raise api.ApiError("无法对该帖子表态。", 400)
            summary = post.get("reactions_summary") if isinstance(post.get("reactions_summary"), list) else post.get("reactions")
            was_active = reactions.has_my_reaction(post.get("my_reactions"), summary, emoji)
            result = api.react_to_topic(str(post.get("short_id") or sid), service.build_topic_reaction_payload(post, emoji))
        else:
            if not service.can_react_comment(post, target, True):
                raise api.ApiError("无法对该评论表态。", 400)
            was_active = reactions.has_my_reaction(target.get("myReactions"), target.get("reactionsSummary"), emoji)
            result = api.react_to_reply(str(target.get("id")), service.build_reply_reaction_payload(post, target, emoji))
    except Exception as error:
        util.notify("表态失败", api.describe_error(error))
        return

    active = reactions.resolve_reaction_active(result, not was_active)
    service.invalidate_post_data(sid)
    util.notify("Rlibra 表态", f"{'已表态' if active else '已撤回表态'} {emoji}")
    util.refill(back)


# ---------------------------------------------------------------------------
# Comments / replies
# ---------------------------------------------------------------------------


def _comment_fingerprint(sid: str, target: dict, content: str, fields: dict) -> str:
    target_id = str(target.get("id") or "post")
    fields_hash = service.sha1(json.dumps(fields, sort_keys=True, ensure_ascii=False))
    return f"comment:{sid}:{target_id}:{service.sha1(content)}:{fields_hash}"


def _handle_comment_do(payload: dict) -> None:
    sid = str(payload.get("sid") or "").strip()
    content = str(payload.get("content") or "")
    back = str(payload.get("back") or f"rl interact {sid}")
    try:
        idx = int(payload.get("idx"))
    except (TypeError, ValueError):
        util.notify("发布失败", "无效的回复目标下标")
        return
    if not sid:
        util.notify("发布失败", "缺少帖子参数")
        return
    if not content.strip():
        util.notify("发布失败", "评论内容不能为空")
        util.refill(views._reply_query(sid, idx, content))
        return
    if len(content) > MAX_COMMENT_LENGTH:
        util.notify("发布失败", f"评论内容不能超过 {MAX_COMMENT_LENGTH} 字")
        util.refill(views._reply_query(sid, idx, content))
        return

    try:
        context = service.get_interact_cached(sid)
        target = service.get_target(context, 0 if idx == -1 else idx)
        if target is None:
            raise api.ApiError("找不到回复目标，请重新进入互动列表。", 400)
        post = context.get("post") or {}
        if not service.can_write_post(post):
            raise api.ApiError("评论已关闭或当前账号无权评论。", 400)
        if target.get("kind") == "comment" and target.get("isDeleted"):
            raise api.ApiError("该评论已删除，无法回复。", 400)
        fields = service.build_reply_fields(target)
        request_payload = {"content": content, **fields}
    except Exception as error:
        util.notify("发布失败", api.describe_error(error))
        util.refill(f"rl interact {sid}")
        return

    fingerprint = _comment_fingerprint(sid, target, content, fields)
    key = get_idem_key(fingerprint)
    try:
        try:
            api.create_comment(sid, request_payload, key)
        except api.ApiError as error:
            if error.code == "idempotency_in_progress":
                time.sleep(1.0)
                api.create_comment(sid, request_payload, key)
            else:
                raise
    except Exception as error:
        if isinstance(error, api.ApiError) and 400 <= error.status < 500 and error.code != "idempotency_in_progress":
            clear_idem_key(fingerprint)
        util.notify("发布失败", api.describe_error(error))
        util.refill(views._reply_query(sid, idx, content))
        return

    clear_idem_key(fingerprint)
    service.invalidate_post_data(sid)
    if target.get("kind") == "post":
        util.notify("Rlibra", "评论已发布")
    else:
        util.notify("Rlibra", "回复已发布", service.reply_target_label(target))
    util.refill(back)


# ---------------------------------------------------------------------------
# Rewards
# ---------------------------------------------------------------------------


def _target_author_name(context: dict, target: dict) -> str:
    if target.get("kind") == "post":
        author = (context.get("post") or {}).get("author")
    else:
        author = target.get("author")
    if isinstance(author, dict) and author.get("username"):
        return str(author["username"])
    return "作者"


def _handle_reward_do(payload: dict) -> None:
    sid = str(payload.get("sid") or "").strip()
    back = str(payload.get("back") or f"rl interact {sid}")
    mode = str(payload.get("mode") or "fixed")
    try:
        idx = int(payload.get("idx"))
    except (TypeError, ValueError):
        util.notify("打赏失败", "无效的打赏目标下标")
        return
    if not sid:
        util.notify("打赏失败", "缺少帖子参数")
        return

    try:
        context = service.get_interact_cached(sid)
        target = service.get_target(context, idx)
        if target is None:
            raise api.ApiError("找不到打赏目标，请重新进入互动列表。", 400)
        info, error_items = views._reward_eligibility(sid, context, target)
        if error_items:
            first = error_items[0]
            message = first.get("title") or "无法打赏"
            subtitle = first.get("subtitle") or ""
            raise api.ApiError(f"{message}{('：' + subtitle) if subtitle else ''}", 400)
    except Exception as error:
        util.notify("打赏失败", api.describe_error(error))
        util.refill(f"rl interact {sid}")
        return

    if mode == "random":
        amount = rewards.pick_random_reward_amount()
    else:
        try:
            amount = int(payload.get("amount"))
        except (TypeError, ValueError):
            amount = 0
        if amount < MIN_REWARD or amount > MAX_REWARD:
            util.notify("打赏失败", f"打赏金额必须在 {MIN_REWARD}–{MAX_REWARD} 金币之间")
            util.refill(f"rl reward {sid} {idx}")
            return

    target_payload = {
        "kind": info["kind"],
        "id": target.get("id"),
        "path": info.get("path"),
    }
    request_payload = rewards.build_reward_payload(target_payload, amount)
    fingerprint = f"reward:{info['kind']}:{target.get('id')}:{amount}:{info.get('path') or ''}"
    key = get_idem_key(fingerprint)
    try:
        try:
            api.send_reward(request_payload, key)
        except api.ApiError as error:
            if error.code == "idempotency_in_progress":
                time.sleep(1.0)
                api.send_reward(request_payload, key)
            else:
                raise
    except Exception as error:
        if isinstance(error, api.ApiError) and 400 <= error.status < 500 and error.code != "idempotency_in_progress":
            clear_idem_key(fingerprint)
        util.notify("打赏失败", api.describe_error(error))
        if mode == "fixed":
            util.refill(f"rl reward {sid} {idx} {amount}")
        else:
            util.refill(f"rl reward {sid} {idx}")
        return

    clear_idem_key(fingerprint)
    service.invalidate_post_data(sid)
    cache.delete_cache("balance")
    author_name = _target_author_name(context, target)
    if mode == "random":
        util.notify("Rlibra 随机打赏成功", f"实际打赏 {amount} 金币给 @{author_name}")
    else:
        util.notify("Rlibra 打赏成功", f"已打赏 {amount} 金币给 @{author_name}")
    util.refill(back)


# ---------------------------------------------------------------------------
# Comment preview
# ---------------------------------------------------------------------------


def _handle_preview_comment(payload: dict) -> None:
    sid = str(payload.get("sid") or "").strip()
    content = str(payload.get("content") or "")
    try:
        idx = int(payload.get("idx"))
    except (TypeError, ValueError):
        idx = -1
    target_label = ""
    try:
        context = service.get_interact_cached(sid)
        target = service.get_target(context, 0 if idx == -1 else idx)
        if target is not None and target.get("kind") == "comment":
            target_label = service.reply_target_label(target)
    except Exception:
        target_label = ""
    try:
        cache.write_json_atomic(PREVIEW_FILE, {"content": content, "target_label": target_label, "ts": time.time()})
    except OSError as error:
        util.notify("预览失败", str(error))
        return
    util.trigger_textview("preview")


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------


def _mark_read_best_effort(ids: Optional[list]) -> None:
    try:
        api.mark_notifications_read(ids)
    except Exception as error:
        paths.log_error(f"mark_notifications_read failed: {api.describe_error(error)}")


def _handle_notif_open(payload: dict) -> None:
    notif_id = payload.get("id")
    unread = bool(payload.get("unread"))
    if unread and notif_id is not None:
        _mark_read_best_effort([notif_id])
        service.invalidate_notifications()
    target_mode = str(payload.get("target") or "auto")
    url = payload.get("url")
    sid = payload.get("sid")
    username = payload.get("username")

    if target_mode == "url":
        util.open_url(str(url or SITE_URL))
        return
    if sid:
        util.trigger_textview(f"post:{sid}")
        return
    if username:
        util.open_url(util.profile_url(str(username)))
        return
    if url:
        util.open_url(str(url))
        return
    back = str(payload.get("back") or "")
    if back:
        util.refill(back)
    else:
        util.notify("Rlibra", "该通知没有可打开的目标")


def _handle_notif_read(payload: dict) -> None:
    ids = payload.get("ids")
    back = str(payload.get("back") or "rln")
    if not isinstance(ids, list):
        ids = [ids] if ids is not None else []
    ids = [x for x in ids if x is not None]
    if not ids:
        return
    try:
        api.mark_notifications_read(ids)
        service.invalidate_notifications()
        util.notify("Rlibra", "已标为已读")
    except Exception as error:
        util.notify("标记失败", api.describe_error(error))
    util.refill(back)


def _handle_notif_all_read(payload: dict) -> None:
    back = str(payload.get("back") or "rln")
    try:
        api.mark_notifications_read(None)
        service.invalidate_notifications()
        util.notify("Rlibra", "全部通知已标为已读")
    except Exception as error:
        util.notify("标记失败", api.describe_error(error))
    util.refill(back)


HANDLERS = {
    "refill": _handle_refill,
    "open": _handle_open,
    "copy": _handle_copy,
    "read": _handle_read,
    "view": _handle_view,
    "interact": _handle_interact,
    "interact_reset": _handle_interact_reset,
    "page_more": _handle_page_more,
    "page_reset": _handle_page_reset,
    "login": _handle_login,
    "logout": _handle_logout,
    "react_do": _handle_react_do,
    "comment_do": _handle_comment_do,
    "reward_do": _handle_reward_do,
    "preview_comment": _handle_preview_comment,
    "notif_open": _handle_notif_open,
    "notif_read": _handle_notif_read,
    "notif_all_read": _handle_notif_all_read,
}