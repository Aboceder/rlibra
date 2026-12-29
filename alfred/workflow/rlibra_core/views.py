"""Script Filter JSON views for `rl`, `rln` and `rlu`."""
from __future__ import annotations

import json
import time
from typing import Any, Optional

from . import api, auth, cache, images, notifications as notif_helpers, paths, reactions, rewards, service, text, util
from .constants import (
    DAILY_APP_SPEND_LIMIT,
    DAILY_USER_SPEND_LIMIT,
    LOGIN_TIMEOUT_SECONDS,
    MAX_COMMENT_LENGTH,
    MAX_FEED_PAGES,
    MAX_NOTIF_KEYWORD_LENGTH,
    MAX_NOTIF_PAGES,
    MAX_REWARD,
    MAX_SEARCH_PAGES,
    MAX_SEARCH_QUERY_LENGTH,
    MIN_REWARD,
    NOTIFICATION_TYPES,
    SITE_URL,
    TTL_PAGING,
)

CHANNELS = {
    "new": {"channel": "latest", "title": "最新帖子", "icon": "icon_new.png", "query": "rl new"},
    "hot": {"channel": "hot24", "title": "今日热议", "icon": "icon_hot.png", "query": "rl hot"},
    "week": {"channel": "hot7d", "title": "近期热议", "icon": "icon_week.png", "query": "rl week"},
}
NOTIF_FILTERS = set(["all", "unread"] + NOTIFICATION_TYPES)


# ---------------------------------------------------------------------------
# Item helpers
# ---------------------------------------------------------------------------


def _arg(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False)


def _item(
    title: str,
    subtitle: str = "",
    arg: Optional[dict] = None,
    valid: bool = True,
    icon: Optional[str] = None,
    mods: Optional[dict] = None,
    copy: Optional[str] = None,
    largetype: Optional[str] = None,
) -> dict:
    item: dict = {
        "title": title,
        "subtitle": subtitle,
        "valid": bool(valid and arg is not None),
    }
    if arg is not None and item["valid"]:
        item["arg"] = _arg(arg)
    if icon:
        item["icon"] = {"path": paths.icon_path(icon)}
    if mods:
        item["mods"] = mods
    if copy is not None or largetype is not None:
        text_block = {}
        if copy is not None:
            text_block["copy"] = copy
        if largetype is not None:
            text_block["largetype"] = largetype
        item["text"] = text_block
    return item


def _mod(payload: dict, subtitle: str = "") -> dict:
    return {"arg": _arg(payload), "subtitle": subtitle, "valid": True}


def _hint(title: str, subtitle: str = "", icon: str = "icon_info.png") -> dict:
    return _item(title, subtitle, valid=False, icon=icon)


def _refill_item(title: str, subtitle: str, query: str, icon: Optional[str] = None) -> dict:
    return _item(title, subtitle, {"a": "refill", "q": query}, icon=icon)


def _login_action(then: str) -> dict:
    return {"a": "login", "then": then}


def _login_item(title: str, subtitle: str, then: str, icon: str = "icon_login.png") -> dict:
    return _item(title, subtitle, _login_action(then), icon=icon)


def _back_interact_item(sid: str) -> dict:
    return _refill_item("返回互动列表", "不执行其他操作，回到帖子与评论列表", f"rl interact {sid}", "icon_back.png")


def _avatar_icon(url: Optional[str], fallback: str) -> str:
    cached = images.avatar_cached(url, 64)
    return cached if cached else fallback


def _prefetch(urls: list) -> None:
    try:
        images.prefetch_avatars([u for u in urls if isinstance(u, str)], 64)
    except Exception:
        pass


def _login_waiting() -> bool:
    lock = paths.DATA_DIR / "login.lock"
    try:
        return lock.exists() and time.time() - lock.stat().st_mtime < LOGIN_TIMEOUT_SECONDS + 20
    except OSError:
        return False


def _error_title(error: Exception) -> str:
    if isinstance(error, auth.AuthExpiredError):
        return "登录已过期"
    message = api.describe_error(error)
    return message


def _error_items(error: Exception, retry_action: Optional[dict] = None, retry_subtitle: str = "重新加载", extra: Optional[list] = None) -> list:
    items = [_hint("加载失败", api.describe_error(error), "icon_warning.png")]
    if isinstance(error, auth.AuthExpiredError):
        items.append(_login_item("重新登录 2Libra…", "登录过期，请重新授权", retry_action.get("back", "rl") if retry_action else "rl"))
    if retry_action:
        items.append(_item("重试", retry_subtitle, retry_action, icon="icon_refresh.png"))
    if extra:
        items.extend(extra)
    return items


def _json_output(items: list) -> dict:
    return {"skipknowledge": True, "items": items}


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def render(mode: str, query: str) -> dict:
    query = query or ""
    if mode == "rln":
        return _json_output(build_notifications(query, force_unread=False, mode="rln"))
    if mode == "rlu":
        return _json_output(build_notifications(query, force_unread=True, mode="rlu"))
    if mode != "rl":
        return _json_output(build_menu())
    return _json_output(dispatch_rl(query))


def dispatch_rl(query: str) -> list:
    raw = query or ""
    stripped = raw.strip()
    if not stripped:
        return build_menu()

    parts = stripped.split(None, 1)
    command = parts[0]
    rest = parts[1] if len(parts) > 1 else ""

    if stripped in ("new", "hot", "week"):
        return build_feed(stripped)
    if stripped == "help":
        return [_item("打开 Rlibra 帮助", "命令速查、快捷键与金币规则", {"a": "view", "v": "help"}, icon="icon_help.png")]
    if stripped in ("me", "profile"):
        return [_item("查看个人信息", "六维属性、简介与社区数据（需要登录）", {"a": "view", "v": "profile"}, icon="icon_profile.png")]
    if stripped == "login":
        return build_login()
    if stripped == "logout":
        return build_logout()
    if stripped == "unread":
        return build_notifications("", force_unread=True, mode="rlu")

    if command == "search":
        return build_search(rest.strip())
    if command == "interact":
        return build_interact(rest.strip())
    if command == "reply":
        return build_reply(rest)
    if command == "react":
        return build_react(rest)
    if command == "confirm-react":
        return build_confirm_react(rest)
    if command == "reward":
        return build_reward(rest)
    if command == "confirm-reward":
        return build_confirm_reward(rest)
    if command == "notif":
        return build_notifications(rest, force_unread=False, mode="rln")
    if command == "emoji":
        return build_emoji(rest.strip())

    if len(stripped) > MAX_SEARCH_QUERY_LENGTH:
        return [
            _hint("搜索词过长", f"搜索最多支持 {MAX_SEARCH_QUERY_LENGTH} 个字符，请缩短关键词。", "icon_warning.png"),
            _refill_item("返回主菜单", "清除当前输入并显示 Rlibra 菜单", "rl", "icon_back.png"),
        ]
    return build_search(stripped)


# ---------------------------------------------------------------------------
# Main menu
# ---------------------------------------------------------------------------


def build_menu() -> list:
    signed_in = auth.has_auth()
    user = auth.user_snapshot() if signed_in else None
    username = user.get("username") if user else None
    unread = None
    unread_error = None
    if signed_in:
        try:
            unread = service.get_unread_count_cached()
        except Exception as error:
            unread_error = api.describe_error(error)

    items = [
        _item("最新帖子", "按发布时间浏览 2Libra 最新公开帖子", {"a": "refill", "q": "rl new"}, icon="icon_new.png"),
        _item("今日热议", "过去 24 小时的热门帖子", {"a": "refill", "q": "rl hot"}, icon="icon_hot.png"),
        _item("近期热议", "近 7 日的热门帖子", {"a": "refill", "q": "rl week"}, icon="icon_week.png"),
    ]
    notif_subtitle = "查看全部通知、按类型筛选或搜索通知"
    if unread is not None and unread > 0:
        notif_subtitle = f"通知中心 · {unread} 条未读"
    elif unread_error:
        notif_subtitle = f"通知中心 · 未读数获取失败：{unread_error}"
    items.append(_item("通知中心", notif_subtitle, {"a": "refill", "q": "rl notif"}, icon="icon_notifications.png" if not unread else "icon_unread.png"))
    items.append(_item("未读通知", "只看未读通知（对应 Raycast 版未读通知小组件）", {"a": "refill", "q": "rlu"}, icon="icon_unread.png"))

    if signed_in:
        profile_subtitle = f"@{username} · 六维属性、简介与社区数据" if username else "六维属性、简介与社区数据"
        items.append(_item("个人信息", profile_subtitle, {"a": "view", "v": "profile"}, icon="icon_profile.png"))
    else:
        if _login_waiting():
            items.append(_hint("等待浏览器授权…", "请在浏览器中完成 2Libra 授权；成功后会自动通知并回到主菜单。", "icon_login.png"))
            items.append(_login_item("重新打开登录流程", "如果浏览器页面已关闭，可重新发起授权", "rl"))
        else:
            items.append(_login_item("登录 2Libra…", "在浏览器中完成 OAuth 2.0 PKCE 授权", "rl"))

    items.append(_item("帮助与命令", "全部命令、快捷键说明与金币规则", {"a": "view", "v": "help"}, icon="icon_help.png"))
    if signed_in:
        items.append(_item("退出登录", "删除本地保存的 2Libra 令牌并清除账号缓存", {"a": "logout", "back": "rl"}, icon="icon_logout.png"))
    items.append(_item("在浏览器打开 2Libra", SITE_URL, {"a": "open", "url": SITE_URL}, icon="icon_external.png"))

    items.append(_hint("搜索全站帖子", "直接输入至少 2 个字符（如 rl Alfred）；也可用 rl search 关键词。输入 rl emoji 查看表情短码。"))
    return items


# ---------------------------------------------------------------------------
# Feed / search
# ---------------------------------------------------------------------------


def _post_item(post: dict, back: str) -> dict:
    sid = post.get("short_id")
    title_text = (post.get("title") or "").strip() or text.UNTITLED
    title = ("📌 " if post.get("is_pinned") else "") + title_text
    node = post.get("node") if isinstance(post.get("node"), dict) else {}
    author = post.get("author") if isinstance(post.get("author"), dict) else None
    parts = [node.get("name") or text.UNKNOWN_NODE, text.author_label(author), text.format_relative_time(post.get("created_at"))]
    comment_count = post.get("comment_count")
    if isinstance(comment_count, (int, float)) and not isinstance(comment_count, bool):
        parts.append(f"💬 {int(comment_count)}")
    views = post.get("views")
    if isinstance(views, (int, float)) and not isinstance(views, bool) and views > 0:
        parts.append(f"👁 {text.format_number(int(views))}")
    subtype = " · ".join(str(part) for part in parts if part)
    url = text.post_url(post)
    icon = _avatar_icon(author.get("avatar_url") if author else None, "icon_post.png")
    arg = {"a": "read", "sid": sid}
    mods = {
        "cmd": _mod({"a": "open", "url": url}, "在浏览器打开 2Libra"),
        "alt": _mod({"a": "refill", "q": f"rl interact {sid}"}, "互动列表：回复、表态、打赏"),
        "ctrl": _mod({"a": "refill", "q": f"rl react {sid} 0"}, "给帖子表态（需确认金币）"),
        "shift": _mod({"a": "refill", "q": f"rl reward {sid} 0"}, "打赏帖子（100–500 金币）"),
    }
    return _item(title, subtype, arg, icon=icon, mods=mods, copy=url, largetype=title_text)


def _feed_error_items(error: Exception, back: str, scope_key: str) -> list:
    refresh = {"a": "page_reset", "scope": "feed", "key": scope_key, "back": back}
    extra = [_refill_item("返回主菜单", "清除输入并显示 Rlibra 菜单", "rl", "icon_back.png")]
    return _error_items(error, refresh, "清除缓存并重新加载第 1 页", extra)


def build_feed(cmd: str) -> list:
    conf = CHANNELS[cmd]
    channel = conf["channel"]
    back = conf["query"]
    page = cache.get_page("feed", channel)
    posts = []
    seen = set()
    total = None
    total_pages = 1
    page_error = None
    loaded_page = 1

    try:
        first = service.get_feed_page(channel, 1)
    except Exception as error:
        return _feed_error_items(error, back, channel)

    total_pages = max(1, int(first.get("total_pages") or 1))
    total = first.get("total")
    page = min(max(1, page), total_pages, MAX_FEED_PAGES)

    def collect(data: dict) -> None:
        for post in data.get("posts") or []:
            if not isinstance(post, dict) or not post.get("short_id"):
                continue
            sid = post.get("short_id")
            if sid in seen:
                continue
            seen.add(sid)
            posts.append(post)

    collect(first)
    for next_page in range(2, page + 1):
        try:
            data = service.get_feed_page(channel, next_page)
        except Exception as error:
            page_error = error
            break
        collect(data)
        total_pages = max(total_pages, int(data.get("total_pages") or total_pages))
        loaded_page = next_page

    if loaded_page != page:
        cache.set_page("feed", channel, loaded_page)
        page = loaded_page

    items = []
    avatar_urls = []
    for post in posts:
        author = post.get("author") if isinstance(post.get("author"), dict) else None
        if author and author.get("avatar_url"):
            avatar_urls.append(author.get("avatar_url"))
        items.append(_post_item(post, back))
    _prefetch(avatar_urls)

    if page_error is not None:
        items.append(_hint("部分内容加载失败", api.describe_error(page_error), "icon_warning.png"))
    if not posts:
        items.append(_hint("暂无帖子", "该频道目前没有可显示的公开帖子。", "icon_post.png"))

    max_page = min(total_pages, MAX_FEED_PAGES)
    if page < max_page and page_error is None:
        subtitle = f"加载第 {page + 1}/{max_page} 页"
        if isinstance(total, (int, float)) and total:
            subtitle += f" · 已显示 {len(posts)} / {int(total)} 条"
        items.append(_item(
            "加载更多…",
            subtitle,
            {"a": "page_more", "scope": "feed", "key": channel, "back": back},
            icon="icon_more.png",
        ))
    elif page >= MAX_FEED_PAGES and total_pages > MAX_FEED_PAGES:
        items.append(_hint("已加载前 10 页", "为避免列表过长，每个频道最多加载 10 页；可用搜索查找更早的帖子。", "icon_info.png"))
    elif total_pages > 1 and page == total_pages:
        items.append(_hint("已加载全部", f"共 {len(posts)} 条帖子。", "icon_info.png"))

    items.append(_item("刷新列表", "清除当前频道的分页与缓存，从第 1 页重新加载", {"a": "page_reset", "scope": "feed", "key": channel, "back": back}, icon="icon_refresh.png"))
    return items


def _search_hint(query: str) -> list:
    items = [
        _hint("请输入至少 2 个字符", "2Libra 全站搜索要求关键词至少 2 个字符。", "icon_search.png"),
        _refill_item("返回主菜单", "清除当前输入并显示 Rlibra 菜单", "rl", "icon_back.png"),
    ]
    return items


def build_search(query: str) -> list:
    q = (query or "").strip()
    if len(q) < 2:
        return _search_hint(q)
    if len(q) > MAX_SEARCH_QUERY_LENGTH:
        return [_hint("搜索词过长", f"搜索最多支持 {MAX_SEARCH_QUERY_LENGTH} 个字符。", "icon_warning.png"), _refill_item("返回主菜单", "清除输入并显示 Rlibra 菜单", "rl", "icon_back.png")]
    back = f"rl {q}"
    cache_key = q
    page = min(max(1, cache.get_page("search", cache_key)), MAX_SEARCH_PAGES)
    posts = []
    seen = set()
    total = None
    total_pages = 1
    page_error = None
    loaded_page = 1

    try:
        first = service.get_search_page(q, 1)
    except Exception as error:
        extra = [_refill_item("返回主菜单", "清除输入并显示 Rlibra 菜单", "rl", "icon_back.png")]
        return _error_items(error, {"a": "page_reset", "scope": "search", "key": cache_key, "back": back}, "清除缓存并重新搜索", extra)

    total_pages = max(1, int(first.get("total_pages") or 1))
    total = first.get("total")
    page = min(page, total_pages, MAX_SEARCH_PAGES)

    def collect(data: dict) -> None:
        for post in data.get("posts") or []:
            if not isinstance(post, dict) or not post.get("short_id"):
                continue
            sid = post.get("short_id")
            if sid in seen:
                continue
            seen.add(sid)
            posts.append(post)

    collect(first)
    for next_page in range(2, page + 1):
        try:
            data = service.get_search_page(q, next_page)
        except Exception as error:
            page_error = error
            break
        collect(data)
        loaded_page = next_page

    if loaded_page != page:
        cache.set_page("search", cache_key, loaded_page)
        page = loaded_page

    items = []
    avatar_urls = []
    for post in posts:
        author = post.get("author") if isinstance(post.get("author"), dict) else None
        if author and author.get("avatar_url"):
            avatar_urls.append(author.get("avatar_url"))
        items.append(_post_item(post, back))
    _prefetch(avatar_urls)

    if page_error is not None:
        items.append(_hint("部分内容加载失败", api.describe_error(page_error), "icon_warning.png"))
    if not posts:
        items.append(_hint("没有匹配的帖子", f"未找到与“{q}”相关的公开帖子。", "icon_search.png"))

    max_page = min(total_pages, MAX_SEARCH_PAGES)
    if page < max_page and page_error is None:
        subtitle = f"加载第 {page + 1}/{max_page} 页"
        if isinstance(total, (int, float)) and total:
            subtitle += f" · 已显示 {len(posts)} / {int(total)} 条"
        items.append(_item(
            "加载更多…",
            subtitle,
            {"a": "page_more", "scope": "search", "key": cache_key, "back": back},
            icon="icon_more.png",
        ))
    elif page >= MAX_SEARCH_PAGES and total_pages > MAX_SEARCH_PAGES:
        items.append(_hint("已显示前 100 条结果", "搜索最多加载 5 页；请尝试更精确的关键词。", "icon_info.png"))
    elif total_pages > 1 and page == total_pages and posts:
        items.append(_hint("已加载全部结果", f"共 {len(posts)} 条帖子。", "icon_info.png"))

    items.append(_item("重新搜索", "清除搜索缓存并重新加载第 1 页", {"a": "page_reset", "scope": "search", "key": cache_key, "back": back}, icon="icon_refresh.png"))
    return items


# ---------------------------------------------------------------------------
# Interaction list
# ---------------------------------------------------------------------------


def _interact_item_error(sid: str, error: Exception) -> list:
    return [
        _hint("互动列表加载失败", api.describe_error(error), "icon_warning.png"),
        _item("重试", "重新加载帖子与评论", {"a": "interact_reset", "sid": sid}, icon="icon_refresh.png"),
        _refill_item("返回主菜单", "清除输入并显示 Rlibra 菜单", "rl", "icon_back.png"),
    ]


def _interact_usage() -> list:
    return [
        _hint("用法：rl interact <帖子 short_id>", "在帖子列表中选中帖子后按 ⌥↩ 进入互动列表。", "icon_info.png"),
        _refill_item("返回主菜单", "显示 Rlibra 主菜单", "rl", "icon_back.png"),
    ]


def build_interact(sid: str) -> list:
    sid = (sid or "").strip()
    if not sid:
        return _interact_usage()
    try:
        context = service.get_interact_cached(sid)
    except Exception as error:
        return _interact_item_error(sid, error)

    post = context.get("post") or {}
    targets = context.get("targets") or []
    lookup = service.get_emoji_lookup()
    signed_in = auth.has_auth()
    user_id = service.ensure_user_id() if signed_in else None
    post_author = post.get("author") if isinstance(post.get("author"), dict) else None
    post_author_id = post_author.get("id") if post_author else None
    can_write = service.can_write_post(post)
    back = f"rl interact {sid}"

    items = []
    avatar_urls = []

    # --- Post target (index 0) ---
    if targets:
        title_text = (post.get("title") or "").strip() or text.UNTITLED
        title = ("📌 " if post.get("is_pinned") else "") + title_text
        parts = ["帖子", text.author_label(post_author), text.format_relative_time(post.get("created_at"))]
        summary = text.reaction_summary(post.get("reactions_summary") if isinstance(post.get("reactions_summary"), list) else post.get("reactions"))
        if summary != "暂无":
            parts.append(summary)
        existing_reward = rewards.find_reward_by_user(post.get("rewards"), user_id) if user_id else None
        if existing_reward:
            amount = existing_reward.get("amount")
            parts.append(f"已打赏 {int(amount)} 金币" if isinstance(amount, (int, float)) else "已打赏")
        if post_author and post_author.get("avatar_url"):
            avatar_urls.append(post_author.get("avatar_url"))

        if can_write:
            if signed_in:
                default_arg = {"a": "refill", "q": f"rl reply {sid} -1"}
            else:
                default_arg = _login_action(f"rl reply {sid} -1")
        else:
            default_arg = {"a": "read", "sid": sid}

        mods = {"cmd": _mod({"a": "read", "sid": sid}, "查看帖子详情")}
        if service.can_react_post(post, True):
            react_action = {"a": "refill", "q": f"rl react {sid} 0"} if signed_in else _login_action(f"rl react {sid} 0")
            mods["alt"] = _mod(react_action, "给帖子表态（需确认金币）")
        if text.access_guard_passed(post.get("access_guard")):
            reward_action = {"a": "refill", "q": f"rl reward {sid} 0"} if signed_in else _login_action(f"rl reward {sid} 0")
            mods["ctrl"] = _mod(reward_action, "打赏帖子（100–500 金币）")
        post_url = text.post_url(post)
        mods["shift"] = _mod({"a": "copy", "text": post_url, "notify": "已复制帖子链接"}, "复制帖子链接")

        items.append(_item(
            title,
            " · ".join(str(p) for p in parts if p),
            default_arg,
            icon=_avatar_icon(post_author.get("avatar_url") if post_author else None, "icon_post.png"),
            mods=mods,
            copy=post_url,
            largetype=title_text,
        ))

    # --- Comment targets ---
    for target in targets[1:]:
        comment = {
            "content": target.get("content"),
            "is_deleted": target.get("isDeleted"),
            "author": target.get("author"),
            "alias_id": target.get("aliasId"),
        }
        tags = text.comment_role_tags(comment, post_author_id)
        label = f"{target.get('floorPath') or '?'} · {text.author_label(target.get('author'), True)}"
        if tags:
            label += f" [{' / '.join(tags)}]"
        title = ("📌 " if target.get("isPinned") else "") + label
        preview = text.comment_preview(comment, lookup)
        subtitle_parts = [preview]
        summary = text.reaction_summary(target.get("reactionsSummary"))
        if summary != "暂无":
            subtitle_parts.append(summary)
        existing_reward = rewards.find_reward_by_user(target.get("rewards"), user_id) if user_id else None
        if existing_reward:
            amount = existing_reward.get("amount")
            subtitle_parts.append(f"已打赏 {int(amount)} 金币" if isinstance(amount, (int, float)) else "已打赏")
        subtitle = " · ".join(subtitle_parts)

        author = target.get("author") if isinstance(target.get("author"), dict) else None
        if author and author.get("avatar_url"):
            avatar_urls.append(author.get("avatar_url"))

        can_reply_comment = can_write and not target.get("isDeleted")
        if can_reply_comment:
            if signed_in:
                default_arg = {"a": "refill", "q": f"rl reply {sid} {target.get('idx')}"}
            else:
                default_arg = _login_action(f"rl reply {sid} {target.get('idx')}")
        elif not target.get("isDeleted") and target.get("content"):
            default_arg = {"a": "copy", "text": target.get("content"), "notify": "已复制评论内容"}
        else:
            default_arg = {"a": "read", "sid": sid}

        mods = {}
        if service.can_react_comment(post, target, True):
            react_action = {"a": "refill", "q": f"rl react {sid} {target.get('idx')}"} if signed_in else _login_action(f"rl react {sid} {target.get('idx')}")
            mods["alt"] = _mod(react_action, "给评论表态（需确认金币）")
        if not target.get("isDeleted") and author and author.get("id"):
            reward_action = {"a": "refill", "q": f"rl reward {sid} {target.get('idx')}"} if signed_in else _login_action(f"rl reward {sid} {target.get('idx')}")
            mods["ctrl"] = _mod(reward_action, "打赏评论（100–500 金币）")
        if not target.get("isDeleted") and target.get("content"):
            mods["cmd"] = _mod({"a": "copy", "text": target.get("content"), "notify": "已复制评论内容"}, "复制评论内容")
        mods["shift"] = _mod({"a": "read", "sid": sid}, "查看帖子详情（包含评论区）")

        icon = "icon_comment.png"
        if not target.get("isDeleted") and author:
            icon = _avatar_icon(author.get("avatar_url"), "icon_comment.png")
        items.append(_item(
            title,
            subtitle,
            default_arg,
            icon=icon,
            mods=mods,
            copy=str(target.get("content") or preview) if not target.get("isDeleted") else preview,
            largetype=preview,
        ))

    _prefetch(avatar_urls)

    comments_error = context.get("comments_error")
    if context.get("comments_blocked"):
        items.append(_hint("评论不可见", text.access_guard_label(post.get("access_guard")), "icon_warning.png"))
    elif comments_error:
        items.append(_hint("评论加载失败", comments_error, "icon_warning.png"))
        items.append(_item("重试加载评论", "重新获取帖子与评论列表", {"a": "interact_reset", "sid": sid}, icon="icon_refresh.png"))
    elif len(targets) <= 1:
        items.append(_hint("暂无评论", "还没有评论，按 ↩ 写下第一条回复吧。", "icon_comment.png"))
    if context.get("comments_truncated"):
        items.append(_hint("评论较多", f"仅加载了前 {len(targets) - 1} 条评论，更早的评论请到浏览器查看。", "icon_info.png"))

    items.append(_refill_item("刷新互动列表", "重新加载帖子详情与全部评论", f"rl interact {sid}", "icon_refresh.png"))
    return items


# ---------------------------------------------------------------------------
# Reply composer
# ---------------------------------------------------------------------------

REPLY_USAGE = "用法：rl reply <short_id> <评论下标> [内容]（帖子下标为 -1）"


def _parse_sid_idx(rest: str) -> tuple:
    parts = (rest or "").strip().split(None, 2)
    if len(parts) < 2:
        return None, None, ""
    sid = parts[0]
    try:
        idx = int(parts[1])
    except (TypeError, ValueError):
        return sid, None, parts[2] if len(parts) > 2 else ""
    content = parts[2] if len(parts) > 2 else ""
    return sid, idx, content


def _decode_content(raw: str) -> str:
    return (raw or "").replace("\\n", "\n")


def _encode_query_content(content: str) -> str:
    return (content or "").replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\\n")


def _reply_query(sid: str, idx: int, content: str = "") -> str:
    base = f"rl reply {sid} {idx}"
    if content:
        return f"{base} {_encode_query_content(content)}"
    return base


def build_reply(rest: str) -> list:
    sid, idx, raw_content = _parse_sid_idx(rest)
    if not sid or idx is None:
        return [_hint("回复格式不正确", REPLY_USAGE, "icon_info.png"), _refill_item("返回主菜单", "显示 Rlibra 主菜单", "rl", "icon_back.png")]
    try:
        context = service.get_interact_cached(sid)
    except Exception as error:
        return _interact_item_error(sid, error)
    target = service.get_target(context, 0 if idx == -1 else idx)
    if target is None:
        return [_hint("找不到互动目标", "评论下标无效，请重新进入互动列表。", "icon_warning.png"), _back_interact_item(sid)]

    post = context.get("post") or {}
    content = _decode_content(raw_content)
    back_to_interact = f"rl interact {sid}"
    back_to_self = _reply_query(sid, idx, content)

    if not service.can_write_post(post):
        reason = "评论已关闭。" if post.get("comments_closed") else f"无法评论：{text.access_guard_label(post.get('access_guard'))}"
        return [_hint("无法发表评论", reason, "icon_warning.png"), _back_interact_item(sid)]
    if target.get("kind") == "comment" and target.get("isDeleted"):
        return [_hint("无法回复该评论", "该评论已删除。", "icon_warning.png"), _back_interact_item(sid)]

    target_label = service.reply_target_label(target)
    is_post = target.get("kind") == "post"
    length = len(content)

    if not auth.has_auth():
        items = [
            _login_item("登录后发表评论", f"目标：{target_label}" + (f" · 已输入 {length} 字，登录后保留内容" if content else ""), back_to_self),
            _hint("需要登录 2Libra", "登录成功后将自动回到当前输入内容。", "icon_info.png"),
            _refill_item("取消并返回互动列表", "不保留输入内容", back_to_interact, "icon_back.png"),
        ]
        return items

    items = []
    if not content.strip():
        items.append(_hint("输入评论内容…", "在命令后输入正文 · 支持 Markdown 与 :emoji: 短码 · 用 \\n 表示换行", "icon_comment.png"))
    elif length > MAX_COMMENT_LENGTH:
        items.append(_hint("评论内容过长", f"当前 {length} 字，最多 {MAX_COMMENT_LENGTH} 字（超出 {length - MAX_COMMENT_LENGTH} 字）。", "icon_warning.png"))
    else:
        submit_title = "发表评论" if is_post else f"回复 {target_label}"
        items.append(_item(
            submit_title,
            f"按 Enter 发布 · {length}/{MAX_COMMENT_LENGTH} 字 · 目标：{target_label}",
            {"a": "comment_do", "sid": sid, "idx": idx, "content": content, "back": back_to_interact},
            icon="icon_check.png",
            copy=content,
        ))
        items.append(_item(
            "预览 Markdown",
            "在 Alfred 文本视图中预览最终渲染效果（含表情图片）",
            {"a": "preview_comment", "sid": sid, "idx": idx, "content": content},
            icon="icon_post.png",
        ))

    items.append(_hint(f"回复目标：{target_label}", "支持 Markdown、@提及 与 2Libra 表情短码（rl emoji 可查）；字面 \\n 会转换为换行。", "icon_info.png"))
    items.append(_refill_item("取消并返回互动列表", "放弃当前输入", back_to_interact, "icon_back.png"))
    return items


# ---------------------------------------------------------------------------
# Reactions
# ---------------------------------------------------------------------------


def _split_sid_idx_emoji(rest: str) -> tuple:
    parts = (rest or "").strip().split(None, 2)
    if len(parts) < 3:
        return None, None, ""
    try:
        idx = int(parts[1])
    except (TypeError, ValueError):
        return parts[0], None, ""
    return parts[0], idx, parts[2].strip()


def _target_state(context: dict, target: dict) -> dict:
    """Return kind/emojis/is_active helpers for a target."""
    post = context.get("post") or {}
    if target.get("kind") == "post":
        summary = post.get("reactions_summary") if isinstance(post.get("reactions_summary"), list) else post.get("reactions")
        return {
            "kind": "post",
            "emojis": service.post_recommended_emojis(post),
            "my": post.get("my_reactions"),
            "summary": summary,
            "author_id": (post.get("author") or {}).get("id") if isinstance(post.get("author"), dict) else None,
        }
    return {
        "kind": "comment",
        "emojis": service.comment_recommended_emojis(post, target),
        "my": target.get("myReactions"),
        "summary": target.get("reactionsSummary"),
        "author_id": (target.get("author") or {}).get("id") if isinstance(target.get("author"), dict) else None,
    }


def _react_usage() -> list:
    return [
        _hint("用量：rl react <short_id> <目标下标>", "在互动列表中按 ⌥↩ 选择表态，或直接使用命令。", "icon_info.png"),
        _refill_item("返回主菜单", "显示 Rlibra 主菜单", "rl", "icon_back.png"),
    ]


def build_react(rest: str) -> list:
    parts = (rest or "").strip().split(None, 2)
    if len(parts) < 2:
        return _react_usage()
    sid = parts[0]
    try:
        idx = int(parts[1])
    except (TypeError, ValueError):
        return _react_usage()
    try:
        context = service.get_interact_cached(sid)
    except Exception as error:
        return _interact_item_error(sid, error)
    target = service.get_target(context, idx)
    if target is None:
        return [_hint("找不到互动目标", "请重新进入互动列表。", "icon_warning.png"), _back_interact_item(sid)]

    post = context.get("post") or {}
    label = service.target_display_label(context, target)
    signed_in = auth.has_auth()
    back = f"rl interact {sid}"

    if not signed_in:
        return [
            _login_item("登录后表态", f"目标：{label}", f"rl react {sid} {idx}"),
            _hint("表态会消耗金币", "登录后先选择表情，再在确认页确认金币消耗。", "icon_info.png"),
            _refill_item("返回互动列表", "不进行表态", back, "icon_back.png"),
        ]

    if target.get("kind") == "post":
        allowed = service.can_react_post(post, True)
    else:
        allowed = service.can_react_comment(post, target, True)
    if not allowed:
        return [_hint("无法对该内容表态", "该内容不支持表态、已被删除，或当前账号无权访问。", "icon_warning.png"), _back_interact_item(sid)]

    user_id = service.ensure_user_id()
    state = _target_state(context, target)
    is_self = bool(user_id and state["author_id"] == user_id)
    items = []
    for emoji in state["emojis"]:
        active = reactions.has_my_reaction(state["my"], state["summary"], emoji)
        cost = reactions.get_reaction_cost(state["kind"], emoji, is_self)
        title = reactions.reaction_action_title(state["kind"], emoji, active, is_self)
        if active:
            note = "再次选择将撤回该表态（不退回此前消耗的金币）"
        elif cost["authorReward"] > 0:
            note = f"确认后作者将获得 {cost['authorReward']} 金币"
        elif is_self:
            note = "给自己的内容表态不产生作者奖励"
        else:
            note = "普通表态不产生作者奖励"
        items.append(_item(
            title,
            f"目标：{label} · {note}",
            {"a": "refill", "q": f"rl confirm-react {sid} {idx} {emoji}"},
            icon="icon_heart.png",
            copy=emoji,
        ))
    items.append(_refill_item("取消", "返回互动列表", back, "icon_cancel.png"))
    items.append(_hint("选择表情后还会进入确认页", "确认页会显示金币消耗与是否撤回，确认前不会提交。", "icon_info.png"))
    return items


def _confirm_react_usage() -> list:
    return [
        _hint("用法：rl confirm-react <short_id> <下标> <emoji>", "通常从表态列表进入，无需手动输入。", "icon_info.png"),
        _refill_item("返回主菜单", "显示 Rlibra 主菜单", "rl", "icon_back.png"),
    ]


def build_confirm_react(rest: str) -> list:
    sid, idx, emoji = _split_sid_idx_emoji(rest)
    if not sid or idx is None or not emoji:
        return _confirm_react_usage()
    try:
        context = service.get_interact_cached(sid)
    except Exception as error:
        return _interact_item_error(sid, error)
    target = service.get_target(context, idx)
    if target is None:
        return [_hint("找不到互动目标", "请重新进入互动列表。", "icon_warning.png"), _back_interact_item(sid)]
    if not auth.has_auth():
        return [
            _login_item("登录后表态", "登录已过期或尚未登录", f"rl confirm-react {sid} {idx} {emoji}"),
            _back_interact_item(sid),
        ]
    post = context.get("post") or {}
    if target.get("kind") == "post":
        allowed = service.can_react_post(post, True)
    else:
        allowed = service.can_react_comment(post, target, True)
    if not allowed:
        return [_hint("无法对该内容表态", "该内容不支持表态、已被删除，或当前账号无权访问。", "icon_warning.png"), _back_interact_item(sid)]

    user_id = service.ensure_user_id()
    state = _target_state(context, target)
    is_self = bool(user_id and state["author_id"] == user_id)
    active = reactions.has_my_reaction(state["my"], state["summary"], emoji)
    cost = reactions.get_reaction_cost(state["kind"], emoji, is_self)
    label = service.target_display_label(context, target)
    back_to_pick = f"rl react {sid} {idx}"

    if active:
        title = f"确认撤回表态 {emoji}"
        subtitle = f"目标：{label}"
    else:
        title = f"确认表态 {emoji} · 花费 {cost['coins']} 金币"
        subtitle = f"目标：{label}"

    items = [
        _item(
            title,
            subtitle,
            {"a": "react_do", "sid": sid, "idx": idx, "emoji": emoji, "back": f"rl interact {sid}"},
            icon="icon_check.png",
        ),
        _refill_item("取消", "返回表态选择列表", back_to_pick, "icon_cancel.png"),
    ]
    items.append(_hint(f"目标：{label}", "表态将提交到 2Libra 并立即生效。" if active else "确认后才会扣除金币并提交表态。", "icon_info.png"))
    if active:
        items.append(_hint("撤回说明", "撤回表态不会退回此前表态消耗的金币（如适用）。", "icon_info.png"))
    else:
        if cost["special"]:
            if cost["authorReward"] > 0:
                cost_text = f"特殊表态消耗 {cost['coins']} 金币，作者将获得 {cost['authorReward']} 金币。"
            elif is_self:
                cost_text = f"特殊表态消耗 {cost['coins']} 金币；给自己的内容表态不产生作者奖励。"
            else:
                cost_text = f"特殊表态消耗 {cost['coins']} 金币。"
        else:
            cost_text = f"普通表态消耗 {cost['coins']} 金币，不产生作者奖励。"
        items.append(_hint("费用与奖励", cost_text + "金币支出不可撤销，最终以 2Libra 校验为准。", "icon_info.png"))
    return items


# ---------------------------------------------------------------------------
# Rewards
# ---------------------------------------------------------------------------

REWARD_USAGE = "用法：rl reward <short_id> <下标> [100–500 金币]"


def _reward_precheck(sid: str, idx: int) -> tuple:
    """Returns (context, target, error_items or None)."""
    if not sid or idx is None:
        return None, None, [_hint("打赏命令格式不正确", REWARD_USAGE, "icon_info.png"), _refill_item("返回主菜单", "显示 Rlibra 主菜单", "rl", "icon_back.png")]
    try:
        context = service.get_interact_cached(sid)
    except Exception as error:
        return None, None, _interact_item_error(sid, error)
    target = service.get_target(context, idx)
    if target is None:
        return None, None, [_hint("找不到打赏目标", "请重新进入互动列表。", "icon_warning.png"), _back_interact_item(sid)]
    return context, target, None


def _reward_eligibility(sid: str, context: dict, target: dict) -> tuple:
    """Returns (info, error_items). info has kind/label/path/rewards/author_id/is_self/existing/user_id."""
    post = context.get("post") or {}
    back = _back_interact_item(sid)
    kind = target.get("kind")
    if kind == "post":
        if not text.access_guard_passed(post.get("access_guard")):
            return None, [_hint("无法打赏该帖子", f"访问受限：{text.access_guard_label(post.get('access_guard'))}", "icon_warning.png"), back]
        author = post.get("author") if isinstance(post.get("author"), dict) else None
        rewards_list = post.get("rewards") if isinstance(post.get("rewards"), list) else []
        path = text.post_path(post) or None
        label = service.target_display_label(context, target)
        author_id = author.get("id") if author else None
    else:
        if target.get("isDeleted"):
            return None, [_hint("无法打赏该评论", "该评论已删除。", "icon_warning.png"), back]
        author = target.get("author") if isinstance(target.get("author"), dict) else None
        if not author or not author.get("id"):
            return None, [_hint("无法打赏该评论", "作者信息不可用。", "icon_warning.png"), back]
        rewards_list = target.get("rewards") if isinstance(target.get("rewards"), list) else []
        path = service.comment_reaction_path(post, target) or None
        label = service.target_display_label(context, target)
        author_id = author.get("id")
    if not author_id:
        return None, [_hint("无法打赏", "作者信息不可用。", "icon_warning.png"), back]

    user_id = service.ensure_user_id()
    is_self = bool(user_id and author_id == user_id)
    if is_self:
        return None, [_hint("不能打赏自己的内容", "2Libra 不支持打赏自己的帖子或评论。", "icon_warning.png"), back]
    existing = rewards.find_reward_by_user(rewards_list, user_id) if user_id else None
    if existing:
        return None, [_hint("已经打赏过该内容", "每位用户对同一内容只能打赏一次。", "icon_warning.png"), back]
    return {
        "kind": kind,
        "label": label,
        "path": path,
        "author_id": author_id,
        "is_self": is_self,
        "existing": existing,
        "user_id": user_id,
        "rewards": rewards_list,
    }, None


def _parse_reward_args(rest: str) -> tuple:
    parts = (rest or "").strip().split(None, 2)
    if len(parts) < 2:
        return None, None, ""
    sid = parts[0]
    try:
        idx = int(parts[1])
    except (TypeError, ValueError):
        return sid, None, ""
    return sid, idx, parts[2].strip() if len(parts) > 2 else ""


def build_reward(rest: str) -> list:
    sid, idx, amount_raw = _parse_reward_args(rest)
    context, target, error_items = _reward_precheck(sid, idx)
    if error_items is not None:
        return error_items
    back = f"rl interact {sid}"

    if not auth.has_auth():
        return [
            _login_item("登录后打赏", f"目标：{service.target_display_label(context, target)}", f"rl reward {sid} {idx}" + (f" {amount_raw}" if amount_raw else "")),
            _hint("打赏会消耗金币", "登录后可查看当前金币余额，并选择固定金额或随机金额打赏。", "icon_info.png"),
            _refill_item("返回互动列表", "不进行打赏", back, "icon_back.png"),
        ]

    info, error_items = _reward_eligibility(sid, context, target)
    if error_items is not None:
        return error_items

    amount, amount_error = rewards.parse_reward_amount(amount_raw)
    balance = None
    balance_error = None
    try:
        balance = service.get_balance_cached()
    except Exception as error:
        balance_error = api.describe_error(error)

    items = []
    target_line = f"打赏目标：{info['label']}"

    if amount is not None:
        if balance is None:
            items.append(_hint("无法确认余额", f"请稍后重试：{balance_error or '余额获取失败'}", "icon_warning.png"))
        elif amount > balance:
            items.append(_hint("余额不足", f"需要 {amount} 金币，当前余额 {balance} 金币。", "icon_warning.png"))
        else:
            items.append(_item(
                f"打赏 {amount} 金币 → 下一步确认",
                f"{target_line} · 当前余额 {balance} 金币 · 下一步还会再次确认",
                {"a": "refill", "q": f"rl confirm-reward {sid} {idx} {amount}"},
                icon="icon_gift.png",
            ))
    elif amount_error:
        items.append(_hint("金额无效", f"{amount_error} 例如：rl reward {sid} {idx} 200", "icon_warning.png"))
    else:
        items.append(_hint("输入打赏金额（100–500 金币）", f"在当前命令后输入整数金额，例如：rl reward {sid} {idx} 200", "icon_gift.png"))

    random_available = balance is not None and balance >= MIN_REWARD
    if random_available:
        items.append(_item(
            "随机金额（100–500）— 立即打赏",
            f"{target_line} · 提交时随机选择金额并立即打赏，不走确认页，成功后通知实际金额",
            {"a": "reward_do", "mode": "random", "sid": sid, "idx": idx, "back": back},
            icon="icon_gift.png",
        ))
    else:
        items.append(_hint("随机金额（100–500）暂不可用", "无法获取足够余额时不能打赏。" + (f" {balance_error}" if balance_error else ""), "icon_gift.png"))

    items.append(_refill_item("取消", "返回互动列表", back, "icon_cancel.png"))

    items.append(_hint(target_line, f"当前余额：{balance} 金币" if balance is not None else f"余额获取失败：{balance_error or '未知错误'}", "icon_info.png"))
    if balance_error and balance is not None:
        items.append(_hint("余额刷新失败", f"显示的是缓存余额：{balance_error}", "icon_info.png"))
    items.append(_hint(
        "打赏规则",
        f"单次 {MIN_REWARD}–{MAX_REWARD} 金币；每日上限：用户 {DAILY_USER_SPEND_LIMIT:,} 金币、应用 {DAILY_APP_SPEND_LIMIT:,} 金币。同一内容仅可打赏一次，不能打赏自己的内容。",
        "icon_info.png",
    ))
    items.append(_hint("确认与不可撤销", "固定金额会进入确认页并再次显示目标与金额；金币支出不可撤销，最终以 2Libra 校验为准。", "icon_info.png"))
    return items


def build_confirm_reward(rest: str) -> list:
    sid, idx, amount_raw = _parse_reward_args(rest)
    context, target, error_items = _reward_precheck(sid, idx)
    if error_items is not None:
        return error_items
    back_to_form = f"rl reward {sid} {idx}"

    if not auth.has_auth():
        return [
            _login_item("登录后打赏", "登录已过期或尚未登录", back_to_form + (f" {amount_raw}" if amount_raw else "")),
            _back_interact_item(sid),
        ]
    info, error_items = _reward_eligibility(sid, context, target)
    if error_items is not None:
        return error_items

    amount, amount_error = rewards.parse_reward_amount(amount_raw)
    if amount is None:
        return [
            _hint("金额无效", amount_error or f"请输入 {MIN_REWARD}–{MAX_REWARD} 的整数金额。", "icon_warning.png"),
            _refill_item("返回修改金额", "回到打赏表单重新输入", back_to_form, "icon_back.png"),
        ]

    balance = None
    balance_error = None
    try:
        balance = service.get_balance_cached()
    except Exception as error:
        balance_error = api.describe_error(error)
    if balance is None:
        return [
            _hint("无法确认余额", f"请稍后重试：{balance_error or '余额获取失败'}", "icon_warning.png"),
            _refill_item("返回修改金额", "回到打赏表单", back_to_form, "icon_back.png"),
            _back_interact_item(sid),
        ]

    items = []
    if amount > balance:
        items.append(_hint("余额不足", f"需要 {amount} 金币，当前余额 {balance} 金币。", "icon_warning.png"))
        items.append(_refill_item("返回修改金额", "重新输入打赏金额", back_to_form, "icon_back.png"))
    else:
        items.append(_item(
            f"确认打赏 {amount} 金币",
            f"目标：{info['label']} · 当前余额 {balance} 金币 · 打赏后约剩 {balance - amount} 金币",
            {"a": "reward_do", "mode": "fixed", "amount": amount, "sid": sid, "idx": idx, "back": f"rl interact {sid}"},
            icon="icon_check.png",
        ))
        items.append(_refill_item("取消并返回修改金额", "不提交打赏，回到打赏表单", back_to_form, "icon_back.png"))
    items.append(_hint(f"目标：{info['label']}", f"金额：{amount} 金币 · 确认后立即向 2Libra 提交打赏。", "icon_info.png"))
    items.append(_hint("不可撤销", "金币支出不可撤销；每人每日上限 3,000 金币，应用每日上限 20,000 金币。", "icon_info.png"))
    return items


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------


def _notif_from_query(query: str, force_unread: bool) -> tuple:
    raw = (query or "").strip()
    if force_unread:
        return "unread", raw
    if not raw:
        return "all", ""
    parts = raw.split(None, 1)
    head = parts[0].lower()
    if head in NOTIF_FILTERS:
        return head, (parts[1].strip() if len(parts) > 1 else "")
    return "all", raw


def _notif_filter_label(notif_filter: str) -> str:
    if notif_filter == "all":
        return "全部通知"
    if notif_filter == "unread":
        return "未读通知"
    return notif_helpers.type_label(notif_filter)


def _notification_item(item: dict, lookup: dict, back_query: str, unread_count: Optional[int]) -> dict:
    notif_id = item.get("id")
    is_unread = not item.get("is_read", True)
    base_title = notif_helpers.notification_title(item)
    title = ("● " if is_unread else "") + base_title
    summary = notif_helpers.notification_summary(item, lookup) or "（无摘要）"
    time_label = text.format_relative_time(item.get("created_at"))
    subtitle = f"{summary} · {time_label}"

    target = notif_helpers.notification_target(item)
    action = {
        "a": "notif_open",
        "id": notif_id,
        "sid": target.get("shortId"),
        "url": target.get("url"),
        "username": target.get("username"),
        "unread": bool(is_unread),
        "back": back_query,
    }
    icon_name = notif_helpers.type_icon(item.get("type"))
    avatar_url = notif_helpers.notification_avatar_url(item)
    icon = _avatar_icon(avatar_url, icon_name)

    mods = {}
    if target.get("url"):
        mods["cmd"] = _mod({**action, "target": "url"}, "在浏览器打开通知目标")
    if is_unread and notif_id:
        mods["alt"] = _mod({"a": "notif_read", "ids": [notif_id], "back": back_query}, "标为已读")
    copy_value = target.get("url") or ""
    if copy_value:
        mods["ctrl"] = _mod({"a": "copy", "text": copy_value, "notify": "已复制链接"}, "复制链接")
    return _item(title, subtitle, action, icon=icon, mods=mods, copy=copy_value or base_title, largetype=summary)


def build_notifications(query: str, force_unread: bool, mode: str = "rln") -> list:
    notif_filter, keyword = _notif_from_query(query, force_unread)
    keyword = keyword.strip()
    back_query = mode + ((" " + query.strip()) if query.strip() else "")
    if not auth.has_auth():
        items = [
            _login_item("登录后查看通知", "需要登录 2Libra 才能读取通知、未读数并标记已读", mode),
            _hint("通知中心", "登录后可查看回复、提及、表态、打赏、系统通知等 14 类通知。", "icon_notifications.png"),
            _refill_item("返回主菜单", "显示 Rlibra 主菜单", "rl", "icon_back.png"),
        ]
        return items
    if len(keyword) > MAX_NOTIF_KEYWORD_LENGTH:
        return [
            _hint("搜索词过长", f"通知搜索最多支持 {MAX_NOTIF_KEYWORD_LENGTH} 个字符（当前 {len(keyword)} 字符）。", "icon_warning.png"),
            _refill_item("返回主菜单", "显示 Rlibra 主菜单", "rl", "icon_back.png"),
        ]

    page_key = f"{notif_filter}:{service.sha1(keyword)}"
    page = min(max(1, cache.get_page("notif", page_key)), MAX_NOTIF_PAGES)
    try:
        lookup = service.get_emoji_lookup()
    except Exception:
        lookup = {}

    items_all = []
    seen = set()
    total = None
    total_pages = 1
    page_error = None
    loaded_page = 1

    try:
        first = service.get_notifications_page(notif_filter, keyword, 1)
    except Exception as error:
        extra = [_refill_item("返回主菜单", "显示 Rlibra 主菜单", "rl", "icon_back.png")]
        return _error_items(error, {"a": "page_reset", "scope": "notif", "key": page_key, "back": back_query}, "清除缓存并重新加载通知", extra)

    total_pages = max(1, int(first.get("total_pages") or 1))
    total = first.get("total")
    page = min(page, total_pages, MAX_NOTIF_PAGES)

    def collect(data: dict) -> None:
        for item in data.get("list") or []:
            if not isinstance(item, dict):
                continue
            nid = item.get("id")
            if nid in seen:
                continue
            seen.add(nid)
            items_all.append(item)

    collect(first)
    for next_page in range(2, page + 1):
        try:
            data = service.get_notifications_page(notif_filter, keyword, next_page)
        except Exception as error:
            page_error = error
            break
        collect(data)
        loaded_page = next_page
    if loaded_page != page:
        cache.set_page("notif", page_key, loaded_page)
        page = loaded_page

    unread_count = None
    try:
        unread_count = service.get_unread_count_cached()
    except Exception:
        unread_count = None

    items = []
    avatar_urls = []
    for item in items_all:
        avatar_url = notif_helpers.notification_avatar_url(item)
        if avatar_url:
            avatar_urls.append(avatar_url)
        items.append(_notification_item(item, lookup, back_query, unread_count))
    _prefetch(avatar_urls)

    if page_error is not None:
        items.append(_hint("部分通知加载失败", api.describe_error(page_error), "icon_warning.png"))
    if not items_all:
        if keyword:
            items.append(_hint("没有匹配的通知", f"未找到与“{keyword}”相关的 {_notif_filter_label(notif_filter)}。", "icon_notifications.png"))
        elif notif_filter == "unread":
            items.append(_hint("没有未读通知", "你已经看完了所有通知。", "icon_unread.png"))
        else:
            items.append(_hint("暂无通知", "当前筛选条件下没有可显示的通知。", "icon_notifications.png"))

    summary_parts = [f"筛选：{_notif_filter_label(notif_filter)}"]
    if keyword:
        summary_parts.append(f"关键词：{keyword}")
    if isinstance(total, (int, float)):
        summary_parts.append(f"共 {int(total)} 条")
    if unread_count is not None:
        summary_parts.append(f"未读 {unread_count} 条")
    items.append(_hint("当前列表", " · ".join(summary_parts) + f" · 第 {page}/{max(1, min(total_pages, MAX_NOTIF_PAGES))} 页", "icon_info.png"))

    if page < min(total_pages, MAX_NOTIF_PAGES) and page_error is None:
        items.append(_item(
            "加载更多通知…",
            f"加载第 {page + 1}/{min(total_pages, MAX_NOTIF_PAGES)} 页",
            {"a": "page_more", "scope": "notif", "key": page_key, "back": back_query},
            icon="icon_more.png",
        ))

    if unread_count is None and items_all:
        unread_in_list = sum(1 for item in items_all if not item.get("is_read", True))
        if unread_in_list > 0:
            items.append(_item("全部标为已读", f"将全部未读通知标为已读（当前列表中有 {unread_in_list} 条未读）", {"a": "notif_all_read", "back": back_query}, icon="icon_check.png"))
    elif unread_count and unread_count > 0:
        items.append(_item("全部标为已读", f"当前共有 {unread_count} 条未读通知", {"a": "notif_all_read", "back": back_query}, icon="icon_check.png"))

    if not force_unread:
        if notif_filter == "all" and not keyword:
            items.append(_refill_item("只看未读通知", "切换到未读筛选（等同于 rl unread）", "rl unread", "icon_unread.png"))
        elif notif_filter == "unread" and not keyword:
            items.append(_refill_item("查看全部通知", "取消未读筛选", "rl notif", "icon_notifications.png"))
        else:
            target_q = "rln " + (keyword if keyword else "")
            items.append(_refill_item("清除筛选", "返回全部通知", "rln" if not keyword else f"rln {keyword}", "icon_notifications.png"))
    else:
        if keyword:
            items.append(_refill_item("清除关键词", "返回全部未读通知", "rlu", "icon_notifications.png"))
        items.append(_refill_item("查看全部通知", "取消未读筛选", "rl notif", "icon_notifications.png"))

    items.append(_item("刷新通知", "清除通知缓存并重新加载第 1 页", {"a": "page_reset", "scope": "notif", "key": page_key, "back": back_query}, icon="icon_refresh.png"))
    return items


# ---------------------------------------------------------------------------
# Emoji picker
# ---------------------------------------------------------------------------


def build_emoji(query: str) -> list:
    q = (query or "").strip().lower()
    try:
        emojis = service.get_emojis_cached()
    except Exception as error:
        return _error_items(error, {"a": "refill", "q": "rl emoji"}, "重新加载表情列表", [_refill_item("返回主菜单", "显示 Rlibra 主菜单", "rl", "icon_back.png")])

    matched = []
    for emoji in emojis:
        if not isinstance(emoji, dict) or not emoji.get("code"):
            continue
        if q:
            haystack_parts = [
                str(emoji.get("code") or ""),
                str(emoji.get("name") or ""),
                " ".join(str(x) for x in emoji.get("names") or [] if isinstance(x, str)),
                " ".join(str(x) for x in emoji.get("keywords") or [] if isinstance(x, str)),
            ]
            if q not in " ".join(haystack_parts).lower():
                continue
        matched.append(emoji)
        if len(matched) >= 60:
            break

    if not matched:
        return [
            _hint("没有匹配的表情", f"未找到包含“{q}”的 2Libra 表情短码。", "icon_emoji.png"),
            _refill_item("查看全部表情", "显示常用的 2Libra 表情短码", "rl emoji", "icon_emoji.png"),
        ]

    image_paths = {}
    try:
        image_paths = images.ensure_emoji_images(matched[:40], 64)
    except Exception:
        image_paths = {}

    items = []
    for emoji in matched[:40]:
        code = str(emoji.get("code"))
        name = str(emoji.get("name") or "").strip()
        names = [str(x) for x in (emoji.get("names") or []) if isinstance(x, str)]
        keywords = [str(x) for x in (emoji.get("keywords") or []) if isinstance(x, str)]
        subtitle = " · ".join(part for part in [name] + names[1:4] + keywords[:4] if part)
        icon = image_paths.get(code)
        icon_arg = icon if icon else paths.icon_path("icon_emoji.png")
        item = _item(
            f"{code}  {name}".strip(),
            subtitle or "2Libra 表情",
            {"a": "copy", "text": code, "notify": f"已复制表情短码 {code}"},
            icon=None,
            copy=code,
        )
        item["icon"] = {"path": icon_arg}
        items.append(item)
    items.append(_hint("按 Enter 复制表情短码", "把短码粘贴到评论内容中使用，例如 :sigh: 。预览和发布时会自动替换为 2Libra 表情。", "icon_info.png"))
    return items


# ---------------------------------------------------------------------------
# Login / logout helper pages
# ---------------------------------------------------------------------------


def build_login() -> list:
    if auth.has_auth():
        user = auth.user_snapshot() or {}
        username = user.get("username") or "已登录账号"
        items = [
            _hint(f"当前已登录：@{username}", "如需切换账号，请先退出登录后再重新登录。", "icon_login.png"),
            _item("查看个人信息", "六维属性、简介与社区数据", {"a": "view", "v": "profile"}, icon="icon_profile.png"),
            _item("退出登录", "删除本地令牌并清除账号缓存", {"a": "logout", "back": "rl"}, icon="icon_logout.png"),
        ]
        return items
    if _login_waiting():
        return [
            _hint("正在等待浏览器授权…", "请在弹出的浏览器页面中完成 2Libra 授权；成功后会自动通知。", "icon_login.png"),
            _login_item("重新开始登录", "如果浏览器页面已关闭，可重新发起授权流程", "rl"),
            _refill_item("返回主菜单", "显示 Rlibra 主菜单", "rl", "icon_back.png"),
        ]
    items = [
        _login_item("登录 2Libra…", "在浏览器打开 2Libra 授权页面（OAuth 2.0 PKCE + 本机回环回调）", "rl"),
        _hint("授权说明", "不会索取密码，也不需要 client_secret；令牌仅保存在本机 Alfred 工作流数据目录（权限 0600）。", "icon_info.png"),
        _refill_item("返回主菜单", "显示 Rlibra 主菜单", "rl", "icon_back.png"),
    ]
    return items


def build_logout() -> list:
    if not auth.has_auth():
        return [
            _hint("当前未登录", "无需退出登录。", "icon_logout.png"),
            _login_item("登录 2Libra…", "在浏览器中完成授权", "rl"),
            _refill_item("返回主菜单", "显示 Rlibra 主菜单", "rl", "icon_back.png"),
        ]
    user = auth.user_snapshot() or {}
    username = user.get("username") or "当前账号"
    return [
        _item("退出 2Libra 登录", f"将退出 @{username}，删除本地令牌并清除账号缓存", {"a": "logout", "back": "rl"}, icon="icon_logout.png"),
        _refill_item("取消", "保留登录状态并返回主菜单", "rl", "icon_cancel.png"),
    ]