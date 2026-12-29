"""Formatting, markdown and emoji helpers (ported from src/lib/format.ts + emojis.ts)."""
from __future__ import annotations

import re
import urllib.parse
from datetime import datetime, timedelta
from typing import Any, Callable, Iterable, Optional

from .constants import SITE_URL

ANONYMOUS = "匿名"
ANONYMOUS_USERNAMES = {"Anonymous", "anonymous", "匿名", "deleted_user"}
UNKNOWN = "未知"
NONE = "暂无"
UNTITLED = "（无标题）"
UNKNOWN_NODE = "未知节点"
DELETED_COMMENT = "该评论已删除"
EMPTY_COMMENT = "（无内容）"
COMMENT_PAGE_SIZE = 30

EMOJI_SHORTCODE_RE = re.compile(
    r":((?=[A-Za-z0-9_-]*(?:[A-Za-z]|[0-9]{3}))[A-Za-z0-9_-]+(?:[ \t]+[A-Za-z0-9_-]+){0,3}):"
)
MENTION_RE = re.compile(
    r"(^|[\s([{（【「『《，。！？；：、,;:!?>])(@[A-Za-z0-9_-]{3,36})(?![A-Za-z0-9_@-])"
)
PROTECTED_MARKDOWN_RE = re.compile(
    r"```[\s\S]*?```|~~~[\s\S]*?~~~|`+[^`\n]*`+|!?\[[^\]]*\]\((?:[^()\n]|\([^()\n]*\))*\)|https?://\S+|<[^>\n]+>"
)
MARKDOWN_IMAGE_RE = re.compile(
    r"!\[([^\]]*)\]\(((?!data:)[^)\s]+)(\s+(?:\"[^\"]*\"|'[^']*'))?\)"
)
CODE_FENCE_LINE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
MD_IMAGE_SCAN_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\)")
HTML_TAG_RE = re.compile(r"<[^>]+>")
ABOUT_STRIP_LINE_RE = re.compile(
    r"^\s*\[(?:carousel|hero|collapse|radial-progress|progress|text-rotate):.*\]\s*$",
    re.MULTILINE,
)


# ---------------------------------------------------------------------------
# Basic formats
# ---------------------------------------------------------------------------


def post_path(post: dict) -> str:
    node = post.get("node") if isinstance(post, dict) else None
    slug = node.get("slug") if isinstance(node, dict) else None
    short_id = (post.get("short_id") or "") if isinstance(post, dict) else ""
    if not isinstance(slug, str) or not slug.strip() or not short_id:
        return ""
    return f"/post/{urllib.parse.quote(str(slug), safe='')}/{urllib.parse.quote(str(short_id), safe='')}"


def post_url(post: dict) -> str:
    path = post_path(post)
    return f"{SITE_URL}{path}" if path else SITE_URL


def profile_url(username: str) -> str:
    if not username:
        return SITE_URL
    return f"{SITE_URL}/user/{urllib.parse.quote(str(username), safe='')}/about"


def _parse_datetime(value: Any) -> Optional[datetime]:
    if not value or not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    try:
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        parsed = datetime.fromisoformat(text)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=datetime.now().astimezone().tzinfo)
        return parsed.astimezone()
    except ValueError:
        return None


def format_date_only(value: Any) -> str:
    if not value:
        return UNKNOWN
    parsed = _parse_datetime(value)
    if parsed is None:
        return str(value)
    return parsed.strftime("%Y-%m-%d")


def format_datetime(value: Any) -> str:
    if not value:
        return UNKNOWN
    parsed = _parse_datetime(value)
    if parsed is None:
        return str(value)
    return parsed.strftime("%Y-%m-%d %H:%M")


def format_relative_time(value: Any, now: Optional[datetime] = None) -> str:
    if not value:
        return UNKNOWN
    parsed = _parse_datetime(value)
    if parsed is None:
        return str(value)
    if now is None:
        now = datetime.now().astimezone()
    elif now.tzinfo is None:
        now = now.astimezone()
    diff_ms = (now - parsed).total_seconds() * 1000.0
    if diff_ms <= 0:
        return parsed.strftime("%Y-%m-%d") if diff_ms <= -86_400_000 else "刚刚"
    diff_seconds = int(diff_ms // 1000)
    if diff_seconds < 60:
        return "几秒前"
    yesterday = now - timedelta(days=1)
    if (parsed.year, parsed.month, parsed.day) == (yesterday.year, yesterday.month, yesterday.day):
        return "昨天 " + parsed.strftime("%H:%M")
    diff_minutes = diff_seconds // 60
    if diff_minutes < 60:
        return f"{max(1, diff_minutes)} 分钟前"
    diff_hours = diff_seconds // 3600
    if diff_hours < 24:
        return f"{diff_hours} 小时前"
    diff_days = diff_seconds // 86400
    if diff_days < 30:
        return f"{diff_days} 天前"
    diff_months = diff_days // 30
    if diff_months < 12:
        return f"{diff_months} 个月前"
    return parsed.strftime("%Y-%m-%d")


def author_role_tag(role: Optional[str]) -> Optional[str]:
    if role == "admin":
        return "Admin"
    if role == "guardian":
        return "Guardian"
    return None


def author_label(author: Optional[dict], include_level: bool = False) -> str:
    if not isinstance(author, dict) or not author.get("username"):
        return ANONYMOUS
    parts = [str(author.get("username"))]
    if include_level and isinstance(author.get("level"), (int, float)) and not isinstance(author.get("level"), bool):
        parts.append(f"Lv.{int(author['level'])}")
    return " · ".join(parts)


def post_type_label(post_type: Optional[str]) -> str:
    if post_type in ("default", "normal"):
        return "普通帖"
    if post_type == "anonymous":
        return "匿名帖"
    if post_type == "moment":
        return "动态"
    return post_type or UNKNOWN


def access_guard_label(guard: Any) -> str:
    if not isinstance(guard, dict):
        return "内容不可用"
    guard_type = guard.get("type")
    if guard_type == "login":
        return "登录后可见"
    if guard_type == "level":
        level = guard.get("level")
        if isinstance(level, (int, float)) and not isinstance(level, bool):
            return f"需要等级 {int(level)}"
        return "等级不足"
    if guard_type == "attribute":
        return "账号属性不满足访问条件"
    if guard_type == "guardian":
        return "仅守护者可见"
    return "内容不可用"


def access_guard_passed(guard: Any) -> bool:
    if not isinstance(guard, dict):
        return True
    if guard.get("type") in (None, "", "none"):
        return True
    passed = guard.get("passed")
    return passed is not False


def format_number(value: Any) -> str:
    try:
        return f"{int(value):,}"
    except (TypeError, ValueError):
        return str(value)


# ---------------------------------------------------------------------------
# Comment helpers
# ---------------------------------------------------------------------------


def comment_located_floor(comment: dict) -> int:
    current: Any = comment
    seen: set = set()
    while isinstance(current, dict) and id(current) not in seen:
        seen.add(id(current))
        located = current.get("located_floor")
        if isinstance(located, (int, float)) and not isinstance(located, bool) and located >= 0:
            return int(located)
        floor = current.get("floor")
        if isinstance(floor, (int, float)) and not isinstance(floor, bool) and floor >= 0:
            return int(floor)
        current = current.get("parent")
    return 0


def comment_flat_floor(comment: dict) -> Optional[int]:
    flat = comment.get("flat_floor")
    if isinstance(flat, (int, float)) and not isinstance(flat, bool) and flat >= 1:
        return int(flat)
    fallback = comment_located_floor(comment)
    return fallback if fallback >= 1 else None


def comment_interaction_path(
    base_path: str,
    comment_id: str,
    located_floor: int,
    flat_floor: Optional[int] = None,
) -> str:
    if not base_path:
        return ""
    params = [("commentId", comment_id)]
    located_page = -(-max(int(located_floor or 0), 1) // COMMENT_PAGE_SIZE)
    flat_page = -(-max(int(flat_floor if flat_floor is not None else located_floor or 0), 1) // COMMENT_PAGE_SIZE)
    if located_page > 1 or flat_page > 1:
        params.append(("p", f"{located_page}_{flat_page}"))
    return f"{base_path}?{urllib.parse.urlencode(params)}"


def comment_floor_label(floor_path: Optional[str]) -> str:
    return floor_path or "?"


def comment_reactions(comment: dict) -> list:
    reactions = comment.get("reactions_summary")
    if isinstance(reactions, list):
        return reactions
    reactions = comment.get("reactions")
    return reactions if isinstance(reactions, list) else []


def comment_preview(comment: dict, lookup: Optional[dict] = None) -> str:
    if comment.get("is_deleted"):
        return DELETED_COMMENT
    raw = comment.get("content") or ""
    text = MD_IMAGE_SCAN_RE.sub("[图片]", str(raw))
    text = re.sub(r"[#>*_`~]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    text = replace_emoji_shortcodes(text, lookup or {})
    if not text:
        return EMPTY_COMMENT
    return text[:89] + "…" if len(text) > 90 else text


def reaction_summary(reactions: Any) -> str:
    if not isinstance(reactions, list) or not reactions:
        return "暂无"
    parts = []
    for reaction in reactions:
        if not isinstance(reaction, dict):
            continue
        emoji = reaction.get("emoji") or "•"
        count = reaction.get("count")
        if isinstance(count, (int, float)) and not isinstance(count, bool):
            parts.append(f"{emoji} {int(count)}")
        else:
            parts.append(str(emoji))
    return " · ".join(parts) if parts else "暂无"


def render_reaction_pills(reactions: Any) -> str:
    if not isinstance(reactions, list) or not reactions:
        return ""
    parts = []
    for reaction in reactions:
        if not isinstance(reaction, dict):
            continue
        emoji = reaction.get("emoji") or "•"
        count = reaction.get("count")
        if isinstance(count, (int, float)) and not isinstance(count, bool):
            parts.append(f"`{emoji} {int(count)}`")
        else:
            parts.append(f"`{emoji}`")
    return " ".join(parts)


def comment_role_tags(comment: dict, post_author_id: Optional[str] = None) -> list:
    author = comment.get("author")
    if not isinstance(author, dict) or comment.get("is_deleted") or comment.get("alias_id"):
        return []
    tags = []
    if post_author_id and author.get("id") == post_author_id:
        tags.append("OP")
    role_tag = author_role_tag(author.get("role"))
    if role_tag:
        tags.append(role_tag)
    return tags


# ---------------------------------------------------------------------------
# Emoji shortcodes
# ---------------------------------------------------------------------------


def normalize_emoji_key(value: str) -> str:
    text = value or ""
    if text.startswith(":"):
        text = text[1:]
    if text.endswith(":"):
        text = text[:-1]
    text = text.strip().lower()
    return re.sub(r"[\s-]+", "_", text)


def create_emoji_lookup(emojis: Iterable[dict]) -> dict:
    lookup: dict = {}
    for emoji in emojis or []:
        if not isinstance(emoji, dict):
            continue
        key = normalize_emoji_key(str(emoji.get("code") or ""))
        if key:
            lookup[key] = emoji
    return lookup


def replace_emoji_shortcodes(
    text: str,
    lookup: dict,
    replacer: Optional[Callable[[Optional[dict], str, str], str]] = None,
) -> str:
    if not text:
        return text

    def _replace(match: re.Match) -> str:
        shortcode = match.group(1)
        emoji = lookup.get(normalize_emoji_key(shortcode))
        if replacer is not None:
            return replacer(emoji, shortcode, match.group(0))
        return f"[{shortcode.replace('_', ' ')}]"

    return EMOJI_SHORTCODE_RE.sub(_replace, text)


def find_emoji_matches(text: str, lookup: dict) -> list:
    """Return distinct Emoji dicts referenced by shortcodes in *text*."""
    found = []
    seen = set()
    for match in EMOJI_SHORTCODE_RE.finditer(text or ""):
        key = normalize_emoji_key(match.group(1))
        if key in seen:
            continue
        emoji = lookup.get(key)
        if emoji and isinstance(emoji, dict) and emoji.get("img_url"):
            seen.add(key)
            found.append(emoji)
    return found


# ---------------------------------------------------------------------------
# Markdown rendering
# ---------------------------------------------------------------------------


CODE_SEGMENT_RE = re.compile(r"```[\s\S]*?```|~~~[\s\S]*?~~~|`+[^`\n]*`+")


def _protect_markdown(markdown: str):
    protected: list = []

    def _protect(match: re.Match) -> str:
        protected.append(match.group(0))
        return f"\uE000{len(protected) - 1}\uE001"

    return PROTECTED_MARKDOWN_RE.sub(_protect, markdown), protected


def _restore_markdown(text: str, protected: list) -> str:
    return re.sub(
        r"\uE000(\d+)\uE001",
        lambda m: protected[int(m.group(1))] if int(m.group(1)) < len(protected) else "",
        text,
    )


def _link_mention_match(match: re.Match) -> str:
    prefix, mention = match.group(1), match.group(2)
    username = mention[1:]
    return f"{prefix}[{mention}]({SITE_URL}/user/{urllib.parse.quote(username, safe='')}/about)"


def link_mentions(markdown: str) -> str:
    with_placeholders, protected = _protect_markdown(markdown)
    linked = MENTION_RE.sub(_link_mention_match, with_placeholders)
    return _restore_markdown(linked, protected)


def render_mention(username: Optional[str]) -> str:
    if not username or username in ANONYMOUS_USERNAMES:
        return f"**@{username or ANONYMOUS}**"
    return f"[@{username}]({SITE_URL}/user/{urllib.parse.quote(username, safe='')}/about)"


def close_open_code_fence(markdown: str) -> str:
    open_fence: Optional[tuple] = None
    for line in re.split(r"\r?\n", markdown):
        match = CODE_FENCE_LINE_RE.match(line)
        if not match:
            continue
        marker, info = match.group(1), match.group(2)
        character = marker[0]
        if open_fence is None:
            if character == "`" and "`" in info:
                continue
            open_fence = (character, len(marker))
            continue
        if character == open_fence[0] and len(marker) >= open_fence[1] and not info.strip():
            open_fence = None
    if open_fence is None:
        return markdown
    separator = "" if markdown.endswith("\n") else "\n"
    return f"{markdown}{separator}{open_fence[0] * open_fence[1]}"


def scan_content_image_urls(markdown: str) -> list:
    urls = []
    seen = set()
    for match in MD_IMAGE_SCAN_RE.finditer(markdown or ""):
        url = match.group(2)
        if not url.startswith(("http://", "https://")):
            continue
        if url in seen:
            continue
        seen.add(url)
        urls.append(url)
    return urls


def render_markdown(
    content: str,
    lookup: Optional[dict] = None,
    emoji_image: Optional[Callable[[dict], Optional[str]]] = None,
    image_resolver: Optional[Callable[[str], Optional[str]]] = None,
) -> str:
    """Render 2Libra markdown for Alfred Text View.

    - Mentions become links.
    - Emoji shortcodes become local images when *emoji_image* resolves them.
    - Content images are resolved to local scaled copies via *image_resolver*;
      when a download fails they degrade to a normal link.
    """
    if not content:
        return content
    lookup = lookup or {}

    # 1. Protect code spans/fences so their content is left untouched.
    code_segments: list = []

    def _protect_code(match: re.Match) -> str:
        code_segments.append(match.group(0))
        return f"\uE100{len(code_segments) - 1}\uE101"

    working = CODE_SEGMENT_RE.sub(_protect_code, content)

    # 2. Resolve content images outside code.
    if image_resolver is not None:
        def _image_repl(match: re.Match) -> str:
            alt, url, title = match.group(1), match.group(2), match.group(3) or ""
            if not url.startswith(("http://", "https://")):
                return match.group(0)
            path = image_resolver(url)
            if path:
                return f"![{alt}]({path}{title})"
            label = alt.strip() or "图片"
            return f"[🖼 {label}]({url})"

        working = MARKDOWN_IMAGE_RE.sub(_image_repl, working)

    # 3. Protect links/URLs/HTML (and resolved images) from mention/emoji rewrites.
    with_placeholders, protected = _protect_markdown(working)
    linked = MENTION_RE.sub(_link_mention_match, with_placeholders)

    def _emoji_repl(emoji: Optional[dict], _shortcode: str, match: str) -> str:
        if not emoji:
            return match
        if emoji_image is None:
            return match
        path = emoji_image(emoji)
        if not path:
            return match
        alt = re.sub(r"[\[\]]", "", str(emoji.get("name") or ""))
        return f"![{alt}]({path})"

    with_emojis = replace_emoji_shortcodes(linked, lookup, _emoji_repl)
    restored = _restore_markdown(with_emojis, protected)
    restored = re.sub(
        r"\uE100(\d+)\uE101",
        lambda m: code_segments[int(m.group(1))] if int(m.group(1)) < len(code_segments) else "",
        restored,
    )
    return close_open_code_fence(restored)


def plain_text_preview(markdown: str, limit: int = 120) -> str:
    """Turn a markdown snippet into compact one-line plain text for list subtitles."""
    if not markdown:
        return ""
    text = MD_IMAGE_SCAN_RE.sub(" [图片] ", str(markdown))
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[#>*_`~]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if limit and len(text) > limit:
        return text[: limit - 1] + "…"
    return text


def escape_markdown_text(value: str) -> str:
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|>])", r"\\\1", value or "")


def clean_about_markdown(about: Optional[dict]) -> tuple:
    """Return (markdown, is_public, updated_at) for a user's about page."""
    if not isinstance(about, dict):
        return "", True, None
    content = str(about.get("content") or "")
    achievements = about.get("achievement_count") if isinstance(about.get("achievement_count"), dict) else {}

    def _achievement(match: re.Match) -> str:
        key = (match.group(1) or "").strip()
        value = achievements.get(key)
        if value is None:
            value = achievements.get(key.lower())
        if value is None:
            for candidate, candidate_value in achievements.items():
                if str(candidate).lower() == key.lower():
                    value = candidate_value
                    break
        if value is None:
            return "0"
        return escape_markdown_text(str(value))

    content = re.sub(r"\{\{\s*([^{}]+?)\s*\}\}", _achievement, content)
    content = HTML_TAG_RE.sub("", content)
    content = ABOUT_STRIP_LINE_RE.sub("", content)
    content = re.sub(r"\n{3,}", "\n\n", content).strip()
    return content, bool(about.get("is_public", True)), about.get("updated_at")


def combine_emoji_lookup(emojis: list, emoji_map: Any) -> dict:
    """Original lookup plus the per-user about-page emojiMap ({code: url})."""
    lookup = create_emoji_lookup(emojis)
    if isinstance(emoji_map, dict):
        for code, url in emoji_map.items():
            if not isinstance(url, str) or not url:
                continue
            key = normalize_emoji_key(str(code))
            if not key:
                continue
            existing = lookup.get(key)
            if isinstance(existing, dict) and existing.get("img_url"):
                continue
            lookup[key] = {
                "code": str(code) if str(code).startswith(":") else f":{code}:",
                "name": key.replace("_", " "),
                "img_url": url,
            }
    return lookup