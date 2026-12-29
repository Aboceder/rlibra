"""Notification title / summary / target / icon helpers (ported from src/lib/notifications.ts)."""
from __future__ import annotations

import re
import urllib.parse
from typing import Any, Optional

from .constants import SITE_URL
from .text import replace_emoji_shortcodes

TYPE_META = {
    "reply": ("回复", "icon_reply.png"),
    "reply_mention": ("回复提及", "icon_at.png"),
    "mention": ("提及", "icon_at.png"),
    "reaction": ("表态", "icon_heart.png"),
    "favorite": ("收藏", "icon_star.png"),
    "comment_pin": ("评论置顶", "icon_pin.png"),
    "follow": ("新关注", "icon_follow.png"),
    "badge_unlocked": ("解锁徽章", "icon_badge.png"),
    "level_up": ("等级提升", "icon_level.png"),
    "attribute_up": ("属性提升", "icon_attr.png"),
    "get_reward": ("收到打赏", "icon_gift.png"),
    "pandora": ("潘多拉", "icon_box.png"),
    "content_check": ("内容检查", "icon_shield.png"),
    "content_check_placeholder": ("内容检查", "icon_shield.png"),
    "system": ("系统通知", "icon_system.png"),
}
FALLBACK_META = ("通知", "icon_bell.png")
SILENT_TYPES = {"system", "badge_unlocked", "level_up", "attribute_up", "pandora", "content_check"}


def type_meta(notif_type: Optional[str]) -> tuple:
    return TYPE_META.get(notif_type or "", FALLBACK_META)


def type_label(notif_type: Optional[str]) -> str:
    return type_meta(notif_type)[0]


def type_icon(notif_type: Optional[str]) -> str:
    return type_meta(notif_type)[1]


def string_value(value: Any) -> Optional[str]:
    if not isinstance(value, str):
        return None
    trimmed = value.strip()
    return trimmed or None


def number_value(value: Any) -> Optional[float]:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return None
    return None


def _plain_text(value: Any, lookup: dict) -> Optional[str]:
    text = string_value(value)
    if not text:
        return None
    cleaned = re.sub(r"!\[[^\]]*\]\([^)]*\)", "[图片]", text)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", cleaned)
    cleaned = re.sub(r"[#>*_`~]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    cleaned = replace_emoji_shortcodes(cleaned, lookup)
    if not cleaned:
        return None
    return cleaned[:179] + "…" if len(cleaned) > 180 else cleaned


def notification_sender(item: dict) -> Optional[str]:
    payload = item.get("payload") if isinstance(item.get("payload"), dict) else {}
    from_user = item.get("from_user") if isinstance(item.get("from_user"), dict) else {}
    if item.get("type") == "follow":
        return (
            string_value(payload.get("followerUsername"))
            or string_value(payload.get("follower_username"))
            or string_value(from_user.get("username"))
        )
    return string_value(payload.get("alias_name")) or string_value(from_user.get("username"))


def notification_avatar_url(item: dict) -> Optional[str]:
    payload = item.get("payload") if isinstance(item.get("payload"), dict) else {}
    from_user = item.get("from_user") if isinstance(item.get("from_user"), dict) else {}
    return string_value(payload.get("alias_avatar_url")) or string_value(from_user.get("avatar_url"))


def _reactions_summary(reactions: Any, lookup: dict) -> Optional[str]:
    if not isinstance(reactions, dict):
        return None
    entries = []
    for emoji, count in reactions.items():
        value = number_value(count)
        if value is None or value <= 0:
            continue
        entries.append(f"{replace_emoji_shortcodes(str(emoji), lookup)} {int(value)}")
        if len(entries) >= 4:
            break
    return " · ".join(entries) if entries else None


def _coins_signed(amount: float) -> str:
    value = int(amount) if float(amount).is_integer() else amount
    return f"+{value} 金币" if amount > 0 else f"{value} 金币"


def notification_summary(item: dict, lookup: Optional[dict] = None) -> Optional[str]:
    lookup = lookup or {}
    payload = item.get("payload") if isinstance(item.get("payload"), dict) else {}
    comment_text = _plain_text(payload.get("commentText"), lookup)
    post_title = (
        _plain_text(payload.get("postTitle"), lookup)
        or _plain_text(payload.get("articleTitle"), lookup)
        or _plain_text(payload.get("contentTitle"), lookup)
    )
    message = _plain_text(payload.get("error"), lookup) or _plain_text(payload.get("message"), lookup)
    event = ": ".join(
        part for part in (string_value(payload.get("event_name")), string_value(payload.get("event_title"))) if part
    )
    reward_amount = number_value(payload.get("amount"))
    coins = number_value(payload.get("coins"))
    notif_type = item.get("type")

    def join(parts) -> str:
        return " · ".join(str(part) for part in parts if part)

    if notif_type in ("reply", "reply_mention", "mention"):
        return join([comment_text, post_title]) or post_title
    if notif_type == "comment_pin":
        return join([
            comment_text,
            post_title,
            _coins_signed(coins) if coins is not None and coins != 0 else None,
        ]) or post_title
    if notif_type == "reaction":
        target = (comment_text or post_title) if payload.get("reactionType") == "comment" else (post_title or comment_text)
        return join([_reactions_summary(payload.get("reactions"), lookup), target])
    if notif_type == "favorite":
        return post_title
    if notif_type == "follow":
        return "关注了你"
    if notif_type == "get_reward":
        reward_type = payload.get("rewardType") or ""
        target = (comment_text or post_title) if isinstance(reward_type, str) and re.search(r"comment", reward_type, re.I) else (post_title or comment_text)
        return join([_coins_signed(reward_amount) if reward_amount is not None else None, target])
    if notif_type == "badge_unlocked":
        return _plain_text(payload.get("badge_name"), lookup)
    if notif_type in ("level_up", "attribute_up"):
        return message
    if notif_type == "content_check":
        target = (comment_text or post_title) if payload.get("contentType") == "comment" else (post_title or comment_text)
        return join([target, message])
    if notif_type == "system":
        return join([message, post_title])
    if notif_type == "pandora":
        return message or event or None
    return message or comment_text or post_title


def notification_title(item: dict) -> str:
    label = type_label(item.get("type"))
    if item.get("type") in SILENT_TYPES:
        return label
    sender = notification_sender(item)
    return f"{sender} · {label}" if sender else label


def _absolute_url(value: str) -> str:
    if re.match(r"^https?://", value, re.I):
        return value
    return f"{SITE_URL}{value if value.startswith('/') else '/' + value}"


def is_site_url(value: str) -> bool:
    try:
        parsed = urllib.parse.urlsplit(value)
        base = urllib.parse.urlsplit(SITE_URL)
        if parsed.scheme and parsed.scheme in ("http", "https"):
            return f"{parsed.scheme}://{parsed.netloc}" == f"{base.scheme}://{base.netloc}"
        return True
    except Exception:
        return False


def parse_short_id(path: str) -> Optional[str]:
    try:
        absolute = urllib.parse.urljoin(SITE_URL + "/", path)
        parsed = urllib.parse.urlsplit(absolute)
        base = urllib.parse.urlsplit(SITE_URL)
        if parsed.netloc != base.netloc:
            return None
        match = re.match(r"^/post/[^/]+/([^/?#]+)", parsed.path)
        return urllib.parse.unquote(match.group(1)) if match else None
    except Exception:
        return None


def notification_target(item: dict) -> dict:
    payload = item.get("payload") if isinstance(item.get("payload"), dict) else {}
    from_user = item.get("from_user") if isinstance(item.get("from_user"), dict) else {}
    explicit_path = (
        string_value(payload.get("path"))
        or string_value(item.get("path"))
        or string_value(payload.get("articleLink"))
    )
    post_short_id = string_value(payload.get("postShortId")) or string_value(payload.get("post_short_id"))
    post_slug = string_value(payload.get("postSlug"))
    if (
        not post_short_id
        and post_slug
        and item.get("type") in ("favorite", "system")
        and "竞猜" in (string_value(payload.get("postTitle")) or "")
    ):
        post_short_id = post_slug
    node_slug = string_value(payload.get("postNodeSlug")) or string_value(payload.get("node_slug"))
    comment_id = (
        string_value(payload.get("commentId"))
        or string_value(payload.get("comment_id"))
        or string_value(item.get("related_id"))
        or string_value(payload.get("related_id"))
    )
    follower_username = None
    if item.get("type") == "follow":
        follower_username = (
            string_value(payload.get("followerUsername"))
            or string_value(payload.get("follower_username"))
            or string_value(from_user.get("username"))
        )

    url = _absolute_url(explicit_path) if explicit_path else None
    if url and comment_id and is_site_url(url) and not re.search(r"[?&]commentId=", url):
        url = f"{url}{'&' if '?' in url else '?'}commentId={urllib.parse.quote(comment_id, safe='')}"
    if not url and post_short_id:
        path = f"/post/{urllib.parse.quote(node_slug or '_', safe='')}/{urllib.parse.quote(post_short_id, safe='')}"
        url = f"{SITE_URL}{path}" + (f"?commentId={urllib.parse.quote(comment_id, safe='')}" if comment_id else "")
    if not url and item.get("type") == "system" and payload.get("rssFeedId"):
        url = f"{SITE_URL}/blog/my"
    if not url and follower_username:
        url = f"{SITE_URL}/user/{urllib.parse.quote(follower_username, safe='')}/about"
    if not url:
        feed_url = string_value(payload.get("feedUrl"))
        if feed_url and re.match(r"^https?://", feed_url, re.I):
            url = feed_url

    short_id = post_short_id or (parse_short_id(url) if url else None)
    return {"shortId": short_id, "url": url, "username": follower_username}


def notification_keywords(item: dict, lookup: Optional[dict] = None) -> list:
    sender = notification_sender(item)
    summary = notification_summary(item, lookup)
    label = type_label(item.get("type"))
    return [value for value in (sender, summary, label, item.get("type")) if value]