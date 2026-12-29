"""Cached data access + interaction context shared by views, actions and text views."""
from __future__ import annotations

import hashlib
import time
from typing import Any, Optional

from . import api, auth, cache, comments as comments_mod, images, reactions, text
from .constants import (
    FEED_PAGE_SIZE,
    MAX_REPLY_PAGES,
    NOTIF_PAGE_SIZE,
    SEARCH_PAGE_SIZE,
    TTL_BALANCE,
    TTL_EMOJI,
    TTL_FEED,
    TTL_INTERACT,
    TTL_NOTIF,
    TTL_POST,
    TTL_PROFILE,
    TTL_REPLIES,
    TTL_SEARCH,
    TTL_UNREAD,
)


def sha1(text_value: str) -> str:
    return hashlib.sha1(text_value.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Emojis
# ---------------------------------------------------------------------------


def get_emojis_cached() -> list:
    return cache.get_cached("emojis", TTL_EMOJI, api.get_emojis, stale_ok=True)


def get_emoji_lookup() -> dict:
    try:
        return text.create_emoji_lookup(get_emojis_cached())
    except Exception:
        return {}


# ---------------------------------------------------------------------------
# Posts / comments
# ---------------------------------------------------------------------------


def get_post_cached(short_id: str, force: bool = False) -> dict:
    if force:
        cache.delete_cache(f"post_{short_id}")
    return cache.get_cached(f"post_{short_id}", TTL_POST, lambda: api.get_post(short_id))


def get_comments_cached(short_id: str, force: bool = False) -> dict:
    if force:
        cache.delete_cache(f"comments_{short_id}")
    return cache.get_cached(
        f"comments_{short_id}",
        TTL_REPLIES,
        lambda: comments_mod.fetch_all_replies_parallel(short_id, max_pages=MAX_REPLY_PAGES),
    )


def invalidate_post_data(short_id: str) -> None:
    for name in (f"post_{short_id}", f"comments_{short_id}", f"interact_{short_id}"):
        cache.delete_cache(name)


def invalidate_interact(short_id: str) -> None:
    cache.delete_cache(f"interact_{short_id}")


def _compact_comment_target(post: dict, entry: dict, idx: int) -> dict:
    comment = entry["comment"]
    author = comment.get("author") if isinstance(comment.get("author"), dict) else None
    parent = comment.get("parent") if isinstance(comment.get("parent"), dict) else None
    parent_id = comment.get("parent_id") or (parent.get("id") if parent else None)
    return {
        "idx": idx,
        "kind": "comment",
        "id": comment.get("id"),
        "sid": post.get("short_id"),
        "author": author,
        "created_at": comment.get("created_at"),
        "depth": entry.get("depth"),
        "floorPath": entry.get("floorPath"),
        "isPinned": bool(entry.get("isPinned")),
        "replyParentId": entry.get("replyParentId"),
        "parentId": parent_id,
        "locatedFloor": text.comment_located_floor(comment),
        "flatFloor": text.comment_flat_floor(comment),
        "content": comment.get("content") or "",
        "isDeleted": bool(comment.get("is_deleted")),
        "reactionsSummary": text.comment_reactions(comment),
        "myReactions": comment.get("my_reactions") if isinstance(comment.get("my_reactions"), list) else [],
        "rewards": comment.get("rewards") if isinstance(comment.get("rewards"), list) else [],
        "aliasId": comment.get("alias_id"),
    }


def _build_interact_context(short_id: str) -> dict:
    post = get_post_cached(short_id)
    post_author = post.get("author") if isinstance(post.get("author"), dict) else None
    post_target = {
        "idx": 0,
        "kind": "post",
        "id": post.get("id"),
        "sid": post.get("short_id") or short_id,
        "title": post.get("title") or "",
        "author": post_author,
        "created_at": post.get("created_at"),
        "depth": 0,
        "floorPath": None,
        "isPinned": bool(post.get("is_pinned")),
        "replyParentId": None,
        "content": post.get("content") or "",
        "isDeleted": False,
    }
    targets = [post_target]
    comments_error = None
    truncated = False
    blocked = not text.access_guard_passed(post.get("access_guard"))
    if not blocked:
        try:
            state = get_comments_cached(short_id)
            tree = comments_mod.build_comment_display_tree(state.get("items") or [], state.get("pinned") or [])
            flat = comments_mod.flatten_display_tree(tree)
            truncated = bool(state.get("truncated"))
            for index, entry in enumerate(flat, start=1):
                targets.append(_compact_comment_target(post, entry, index))
        except Exception as error:
            comments_error = api.describe_error(error)
    return {
        "sid": post.get("short_id") or short_id,
        "post": post,
        "targets": targets,
        "comments_error": comments_error,
        "comments_truncated": truncated,
        "comments_blocked": blocked,
    }


def get_interact_cached(short_id: str, force: bool = False) -> dict:
    if force:
        invalidate_interact(short_id)
    return cache.get_cached(
        f"interact_{short_id}",
        TTL_INTERACT,
        lambda: _build_interact_context(short_id),
    )


def get_target(context: dict, idx: int) -> Optional[dict]:
    targets = context.get("targets") or []
    if idx < 0 or idx >= len(targets):
        return None
    return targets[idx]


# ---------------------------------------------------------------------------
# Feeds / search
# ---------------------------------------------------------------------------


def _feed_loader(channel: str, page: int):
    def loader():
        if channel == "latest":
            return api.get_latest_posts(page, FEED_PAGE_SIZE)
        if channel == "hot24":
            return api.get_hot_posts(page, FEED_PAGE_SIZE, "24h")
        if channel == "hot7d":
            return api.get_hot_posts(page, FEED_PAGE_SIZE, "7d")
        raise ValueError(f"unknown channel: {channel}")

    return loader


def get_feed_page(channel: str, page: int, force: bool = False) -> dict:
    if force:
        cache.delete_cache(f"feed_{channel}_p{page}")
    return cache.get_cached(f"feed_{channel}_p{page}", TTL_FEED, _feed_loader(channel, page))


def invalidate_feed(channel: str) -> None:
    cache.delete_cache_prefix(f"feed_{channel}_p")


def get_search_page(query: str, page: int, force: bool = False) -> dict:
    key = sha1(query)
    if force:
        cache.delete_cache(f"search_{key}_p{page}")
    return cache.get_cached(
        f"search_{key}_p{page}",
        TTL_SEARCH,
        lambda: api.search_posts(query, page, SEARCH_PAGE_SIZE),
    )


def search_cache_key(query: str) -> str:
    return sha1(query)


def invalidate_search(query: str) -> None:
    cache.delete_cache_prefix(f"search_{sha1(query)}_p")


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------


def get_notifications_page(notif_filter: str, keyword: str, page: int, force: bool = False) -> dict:
    key = sha1(f"{notif_filter}\n{keyword}")
    if force:
        cache.delete_cache(f"notif_{key}_p{page}")
    unread_only = notif_filter == "unread"
    notif_type = None if notif_filter in ("all", "unread") else notif_filter
    return cache.get_cached(
        f"notif_{key}_p{page}",
        TTL_NOTIF,
        lambda: api.get_notifications(
            page=page,
            limit=NOTIF_PAGE_SIZE,
            notif_type=notif_type,
            unread_only=unread_only,
            keyword=keyword or None,
        ),
    )


def invalidate_notifications() -> None:
    cache.delete_cache_prefix("notif_")
    cache.delete_cache("unread_count")


def get_unread_count_cached(force: bool = False) -> Optional[int]:
    if not auth.has_auth():
        return None
    if force:
        cache.delete_cache("unread_count")
    return cache.get_cached("unread_count", TTL_UNREAD, api.get_unread_count)


# ---------------------------------------------------------------------------
# Current user / balance / profile
# ---------------------------------------------------------------------------


def get_me_cached(force: bool = False) -> dict:
    if force:
        cache.delete_cache("me")
    user = cache.get_cached("me", TTL_PROFILE, api.get_me, stale_ok=True)
    if isinstance(user, dict) and user.get("username"):
        try:
            auth.update_user_snapshot(user)
        except Exception:
            pass
    return user


def invalidate_me() -> None:
    cache.delete_cache("me")


def get_balance_cached(force: bool = False) -> int:
    if force:
        cache.delete_cache("balance")
    return cache.get_cached("balance", TTL_BALANCE, api.get_coin_balance)


def get_about_cached(username: str, force: bool = False) -> Optional[dict]:
    key = f"about_{sha1(username)}"
    if force:
        cache.delete_cache(key)
    return cache.get_cached(key, TTL_PROFILE, lambda: api.get_user_about(username), stale_ok=False)


def invalidate_profile() -> None:
    cache.delete_cache("me")
    cache.delete_cache("balance")
    cache.delete_cache_prefix("about_")


# ---------------------------------------------------------------------------
# Target helpers used by reaction / reward / comment flows
# ---------------------------------------------------------------------------


def node_emojis(post: dict) -> list:
    node = post.get("node") if isinstance(post.get("node"), dict) else {}
    values = []
    for field in ("main_emojis", "sub_emojis"):
        items = node.get(field)
        if isinstance(items, list):
            for item in items:
                if isinstance(item, str):
                    values.append(item)
    return reactions.recommended_emojis(values)[:16] if values else []


def post_recommended_emojis(post: dict) -> list:
    emojis = node_emojis(post)
    my_values = reactions.reaction_emoji_values(post.get("my_reactions"))
    summary = post.get("reactions_summary")
    if not isinstance(summary, list):
        summary = post.get("reactions")
    summary_values = reactions.reaction_emoji_values(summary)
    if emojis:
        return reactions.recommended_emojis(emojis, my_values, summary_values)
    # Keep the same fallback semantics as the Raycast client (node emoji list is
    # normally non-empty); include any personal/summary emojis first.
    return reactions.recommended_emojis(emojis, my_values, summary_values)


def comment_recommended_emojis(post: dict, target: dict) -> list:
    emojis = node_emojis(post)
    my_values = reactions.reaction_emoji_values(target.get("myReactions"))
    summary_values = reactions.reaction_emoji_values(target.get("reactionsSummary"))
    return reactions.recommended_emojis(emojis, my_values, summary_values)


def comment_reaction_path(post: dict, target: dict) -> str:
    return text.comment_interaction_path(
        text.post_path(post),
        str(target.get("id") or ""),
        int(target.get("locatedFloor") or 0),
        target.get("flatFloor"),
    )


def build_topic_reaction_payload(post: dict, emoji: str) -> dict:
    author = post.get("author") if isinstance(post.get("author"), dict) else {}
    node = post.get("node") if isinstance(post.get("node"), dict) else {}
    return {
        "emoji": emoji,
        "recUserId": author.get("id"),
        "path": text.post_path(post),
        "postTitle": (post.get("title") or "")[:500],
        "nodeId": node.get("id"),
    }


def build_reply_reaction_payload(post: dict, target: dict, emoji: str) -> dict:
    author = target.get("author") if isinstance(target.get("author"), dict) else {}
    node = post.get("node") if isinstance(post.get("node"), dict) else {}
    located_floor = int(target.get("locatedFloor") or 0)
    flat_floor = target.get("flatFloor")
    payload = {
        "emoji": emoji,
        "recUserId": author.get("id"),
        "path": comment_reaction_path(post, target),
        "comment": (target.get("content") or "")[:2000],
        "locatedFloor": located_floor,
        "nodeId": node.get("id"),
    }
    if flat_floor is not None:
        payload["flatFloor"] = int(flat_floor)
    return payload


def can_react_post(post: dict, user: bool = True) -> bool:
    author = post.get("author") if isinstance(post.get("author"), dict) else None
    node = post.get("node") if isinstance(post.get("node"), dict) else {}
    return bool(
        user
        and not post.get("is_anonymous_author")
        and author
        and author.get("id")
        and node.get("id")
        and text.post_path(post)
        and text.access_guard_passed(post.get("access_guard"))
    )


def can_react_comment(post: dict, target: dict, user: bool = True) -> bool:
    author = target.get("author") if isinstance(target.get("author"), dict) else None
    node = post.get("node") if isinstance(post.get("node"), dict) else {}
    return bool(
        user
        and not target.get("isDeleted")
        and author
        and author.get("id")
        and node.get("id")
        and text.post_path(post)
        and len(node_emojis(post)) > 0
    )


def can_write_post(post: dict) -> bool:
    return not post.get("comments_closed") and text.access_guard_passed(post.get("access_guard"))


def target_display_label(context: dict, target: dict, brief: bool = False) -> str:
    post = context.get("post") or {}
    if target.get("kind") == "post":
        title = (post.get("title") or "").strip() or text.UNTITLED
        return f"帖子：{title[:60]}" + ("…" if len(title) > 60 else "")
    author = target.get("author") if isinstance(target.get("author"), dict) else {}
    floor = target.get("floorPath") or "?"
    username = author.get("username") or text.ANONYMOUS
    if brief:
        return f"评论 #{floor} · @{username}"
    preview = text.comment_preview(
        {"content": target.get("content"), "is_deleted": target.get("isDeleted")}, {}
    )
    return f"评论 #{floor} · @{username}（{preview[:36]}{'…' if len(preview) > 36 else ''}）"


def build_reply_fields(target: Optional[dict]) -> dict:
    """Mirror buildReplyFields() from comment-form.tsx."""
    if not target or target.get("kind") != "comment":
        return {"level": 0}
    depth = int(target.get("depth") or 0)
    level = min(depth + 1, 3)
    if depth >= 2:
        parent_id = target.get("replyParentId") or target.get("parentId") or target.get("id")
    else:
        parent_id = target.get("id")
    fields: dict = {}
    if parent_id:
        fields["parentId"] = parent_id
    fields["replyCommentId"] = target.get("id")
    fields["level"] = level
    return fields


def reply_target_label(target: Optional[dict]) -> str:
    if not target or target.get("kind") != "comment":
        return "帖子"
    author = target.get("author") if isinstance(target.get("author"), dict) else {}
    username = author.get("username") or text.ANONYMOUS
    return f"评论 #{target.get('floorPath') or '?'} · @{username}"


def build_reward_target(context: dict, target: dict) -> dict:
    post = context.get("post") or {}
    if target.get("kind") == "post":
        return {
            "kind": "post",
            "id": post.get("id"),
            "label": target_display_label(context, target),
            "path": text.post_path(post) or None,
            "rewards": post.get("rewards") if isinstance(post.get("rewards"), list) else [],
            "authorId": (post.get("author") or {}).get("id") if isinstance(post.get("author"), dict) else None,
        }
    return {
        "kind": "comment",
        "id": target.get("id"),
        "label": target_display_label(context, target),
        "path": comment_reaction_path(post, target) or None,
        "rewards": target.get("rewards") if isinstance(target.get("rewards"), list) else [],
        "authorId": (target.get("author") or {}).get("id") if isinstance(target.get("author"), dict) else None,
    }


def get_user_id() -> Optional[str]:
    snapshot = auth.user_snapshot()
    if snapshot and snapshot.get("id"):
        return snapshot.get("id")
    return None


def ensure_user_id() -> Optional[str]:
    user_id = get_user_id()
    if user_id:
        return user_id
    try:
        me = get_me_cached()
        return me.get("id") if isinstance(me, dict) else None
    except Exception:
        return None