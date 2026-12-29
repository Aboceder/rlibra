"""Content builders for Alfred's Text View (Markdown detail renderer)."""
from __future__ import annotations

import re
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Optional

from . import api, auth, cache, comments as comments_mod, images, paths, reactions, rewards, service, text
from .constants import ORIGINAL_PROJECT_URL, SITE_URL, WORKFLOW_NAME, WORKFLOW_VERSION
from .text import _parse_datetime

MARKDOWN_BLOCK_START = re.compile(
    r"^(?:#{1,6}(?:\s|$)|[-*+]\s|\d+\.\s|>|```|~~~|(?:\*{3,}|_{3,}|-{3,})(?:\s|$))"
)
ATTRIBUTE_SERIES = [
    ("财富", "karma_attr"),
    ("经验", "experience_attr"),
    ("魅力", "charm_attr"),
    ("幸运", "luck_attr"),
    ("勤奋", "diligence_attr"),
    ("技艺", "craft_attr"),
]


def _behaviour(scroll: str = "start") -> dict:
    return {"response": "replace", "scroll": scroll}


def _result(markdown: str, footer: str, scroll: str = "start") -> dict:
    return {
        "response": markdown,
        "footer": footer,
        "behaviour": _behaviour(scroll),
    }


def error_view(message: str, title: str = "加载失败") -> dict:
    body = f"# {title}\n\n{message}\n\n---\n\n_按 Esc 关闭窗口，返回 Alfred 后可以重新尝试。_"
    return _result(body, f"{WORKFLOW_NAME} for Alfred · 出错")


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _prepare_emoji_paths(lookup: dict, contents: list):
    found = []
    seen = set()
    for content in contents:
        for emoji in text.find_emoji_matches(content or "", lookup):
            code = text.normalize_emoji_key(str(emoji.get("code") or ""))
            if code in seen:
                continue
            seen.add(code)
            found.append(emoji)
    paths_by_code: dict = {}
    if found:
        try:
            raw_map = images.ensure_emoji_images(found, 24)
            paths_by_code = {text.normalize_emoji_key(code): path for code, path in raw_map.items()}
        except Exception:
            paths_by_code = {}

    def emoji_image(emoji: dict) -> Optional[str]:
        return paths_by_code.get(text.normalize_emoji_key(str(emoji.get("code") or "")))

    return emoji_image


def _prepare_image_paths(contents: list):
    urls = []
    seen = set()
    for content in contents:
        for url in text.scan_content_image_urls(content or ""):
            if url not in seen:
                seen.add(url)
                urls.append(url)
    path_map = {}
    if urls:
        try:
            path_map = images.ensure_content_images(urls[:30])
        except Exception:
            path_map = {}

    def image_resolver(url: str) -> Optional[str]:
        return path_map.get(url)

    return image_resolver


def _prepare_assets(lookup: dict, contents: list, avatar_urls: list) -> tuple:
    """Download emoji images, content images and avatars concurrently."""
    with ThreadPoolExecutor(max_workers=3) as pool:
        emoji_future = pool.submit(_prepare_emoji_paths, lookup, contents)
        image_future = pool.submit(_prepare_image_paths, contents)
        avatar_future = pool.submit(images.ensure_avatars, avatar_urls, 40) if avatar_urls else None
        emoji_image = emoji_future.result()
        image_resolver = image_future.result()
        avatar_sources = {}
        if avatar_future is not None:
            try:
                avatar_sources = avatar_future.result()
            except Exception:
                avatar_sources = {}
    return emoji_image, image_resolver, avatar_sources


def _reward_line(rewards_list: Any) -> str:
    if not isinstance(rewards_list, list):
        return ""
    visible = []
    for reward in rewards_list:
        if not isinstance(reward, dict):
            continue
        if reward.get("user") or isinstance(reward.get("amount"), (int, float)):
            visible.append(reward)
    if not visible:
        return ""
    total = 0
    parts = []
    for reward in visible:
        user = reward.get("user") if isinstance(reward.get("user"), dict) else {}
        username = user.get("username") or text.ANONYMOUS
        amount = reward.get("amount")
        if isinstance(amount, (int, float)) and not isinstance(amount, bool):
            total += int(amount)
            parts.append(f"@{username} +{int(amount)}")
        else:
            parts.append(f"@{username}")
    shown = " · ".join(parts[:20])
    if len(parts) > 20:
        shown += f" 等 {len(parts)} 人"
    if total > 0:
        return f"🎁 已打赏 {text.format_number(total)} 金币：{shown}"
    return f"🎁 打赏：{shown}"


def _quote_block(markdown: str) -> str:
    return "\n".join(("> " + line) if line.strip() else ">" for line in markdown.split("\n"))


# ---------------------------------------------------------------------------
# Post detail
# ---------------------------------------------------------------------------


def _render_comment_tree(
    node: dict,
    lookup: dict,
    emoji_image,
    image_resolver,
    avatar_sources: dict,
    post_author_id: Optional[str],
    parent_author: Optional[str] = None,
) -> str:
    comment = node["comment"]
    depth = node["depth"]
    floor_path = node["floorPath"]
    is_pinned = node["isPinned"]
    is_deleted = bool(comment.get("is_deleted"))
    show_identity = not is_deleted and not comment.get("alias_id")
    author = comment.get("author") if isinstance(comment.get("author"), dict) else {}
    username = author.get("username") or text.ANONYMOUS

    avatar_url = author.get("avatar_url")
    avatar_path = avatar_sources.get(avatar_url) if avatar_url else None
    avatar_block = f"![avatar]({avatar_path})\n\n" if avatar_path else ""
    avatar_prefix = "" if avatar_path else "👤 "
    name_md = f"**{username}**"
    if show_identity and author.get("is_pro"):
        name_md += " ✨Pro"

    meta_parts = []
    tags = text.comment_role_tags(comment, post_author_id)
    identity_labels = list(tags)
    level = author.get("level")
    if isinstance(level, (int, float)) and not isinstance(level, bool):
        identity_labels.append(f"Lv.{int(level)}")
    if identity_labels:
        meta_parts.append(" · ".join(identity_labels))
    meta_parts.append(text.format_relative_time(comment.get("created_at")))
    header = f"{avatar_prefix}{('📌 ' if is_pinned else '')}{name_md} ｜ {' ｜ '.join(meta_parts)}"
    if depth == 0:
        top_floor = (floor_path.split(".")[0] if floor_path else "") or "?"
        header += f" ｜ #{top_floor}"

    raw_content = (comment.get("content") or "").strip()
    has_content_mention = raw_content.startswith("@")
    reply_target = ""
    if depth > 0 and (is_deleted or not has_content_mention):
        parent = comment.get("parent") if isinstance(comment.get("parent"), dict) else {}
        parent_author_info = parent.get("author") if isinstance(parent.get("author"), dict) else {}
        target_name = parent_author or parent_author_info.get("username")
        reply_target = text.render_mention(target_name)

    if is_deleted:
        body = f"{reply_target}\n\n**该评论已删除**" if reply_target else "**该评论已删除**"
    else:
        if raw_content:
            rendered = text.render_markdown(raw_content, lookup, emoji_image, image_resolver)
        else:
            rendered = "_这条评论没有内容_"
        if reply_target:
            if MARKDOWN_BLOCK_START.match(rendered.lstrip()):
                body = f"{reply_target}\n\n{rendered}"
            else:
                body = f"{reply_target} {rendered}"
        else:
            body = rendered

    if not is_deleted:
        reaction_bar = text.render_reaction_pills(text.comment_reactions(comment))
        reward_bar = _reward_line(comment.get("rewards"))
        interaction = "  ".join(part for part in (reaction_bar, reward_bar) if part)
        if interaction:
            body += f"\n\n{interaction}"

    block = f"{avatar_block}{header}\n\n{body}"
    children = []
    for child in node.get("children") or []:
        rendered_child = _render_comment_tree(
            child,
            lookup,
            emoji_image,
            image_resolver,
            avatar_sources,
            post_author_id,
            author.get("username"),
        )
        if rendered_child:
            children.append(rendered_child)
    if children:
        joined = "\n\n".join(children)
        block += "\n\n" + (_quote_block(joined) if depth < 2 else joined)
    return block


def post_view(short_id: str) -> dict:
    short_id = (short_id or "").strip()
    if not short_id:
        return error_view("缺少帖子 short_id。")
    try:
        post = service.get_post_cached(short_id)
    except Exception as error:
        return error_view(api.describe_error(error))

    title = (post.get("title") or "").strip() or text.UNTITLED
    url = text.post_url(post)
    author = post.get("author") if isinstance(post.get("author"), dict) else {}
    username = author.get("username") or text.ANONYMOUS
    node = post.get("node") if isinstance(post.get("node"), dict) else {}
    node_name = node.get("name") or text.UNKNOWN_NODE
    guard = post.get("access_guard")

    footer = f"{WORKFLOW_NAME} for Alfred · Esc 关闭 · 在 rl 结果按 ⌥↩ 进入互动（回复 / 表态 / 打赏）"

    if not text.access_guard_passed(guard):
        guard_label = text.access_guard_label(guard)
        body = (
            f"# {title}\n\n"
            f"**@{username}** ｜ {text.format_relative_time(post.get('created_at'))} ｜ 📂 {node_name}\n\n"
            f"> 🔒 **访问受限：{guard_label}**\n>\n"
            f"> 当前账号不满足 2Libra 的访问限制，无法显示帖子正文与评论。\n\n"
            f"---\n\n_内容由 2Libra 用户创作，版权归原作者所有 · [在 2Libra 查看原文]({url})_"
        )
        return _result(body, footer)

    # Comments (comments errors are non-fatal)
    comments_error = None
    items: list = []
    pinned: list = []
    truncated = False
    try:
        state = service.get_comments_cached(short_id)
        items = state.get("items") or []
        pinned = state.get("pinned") or []
        truncated = bool(state.get("truncated"))
    except Exception as error:
        comments_error = api.describe_error(error)

    tree = comments_mod.build_comment_display_tree(items, pinned) if (items or pinned) else []
    flat = comments_mod.flatten_display_tree(tree)

    try:
        emojis = service.get_emojis_cached()
        lookup = text.create_emoji_lookup(emojis)
    except Exception:
        lookup = {}

    contents = [post.get("content") or ""]
    contents.extend((entry["comment"].get("content") or "") for entry in flat)
    avatar_urls = []
    if author.get("avatar_url"):
        avatar_urls.append(author["avatar_url"])
    avatar_urls.extend(comments_mod.collect_comment_avatar_urls(items, pinned))
    emoji_image, image_resolver, avatar_sources = _prepare_assets(lookup, contents, avatar_urls)

    avatar_path = avatar_sources.get(author.get("avatar_url")) if author.get("avatar_url") else None
    avatar_prefix = "" if avatar_path else "👤 "
    name_md = f"**{username}**"
    if author.get("is_pro"):
        name_md += " ✨Pro"

    identity_labels = []
    if post.get("is_anonymous_author"):
        identity_labels.append("匿名发布")
    role_tag = text.author_role_tag(author.get("role"))
    if role_tag:
        identity_labels.append(role_tag)
    level = author.get("level")
    if isinstance(level, (int, float)) and not isinstance(level, bool):
        identity_labels.append(f"Lv.{int(level)}")

    meta = []
    if identity_labels:
        meta.append(" · ".join(identity_labels))
    meta.append(text.format_relative_time(post.get("created_at")))
    meta.append(f"📂 {node_name}")
    type_label = text.post_type_label(post.get("type"))
    if type_label and type_label != "普通帖":
        meta.append(type_label)

    lines = [f"# {title}", ""]
    if avatar_path:
        lines.extend([f"![avatar]({avatar_path})", ""])
    lines.extend([f"{avatar_prefix}{name_md} ｜ {' ｜ '.join(meta)}", ""])

    stats = []
    comment_count = post.get("comment_count")
    if isinstance(comment_count, (int, float)) and not isinstance(comment_count, bool):
        stats.append(f"💬 {int(comment_count)} 条评论")
    views = post.get("views")
    if isinstance(views, (int, float)) and not isinstance(views, bool):
        stats.append(f"👁 {text.format_number(int(views))} 次浏览")
    tags = post.get("tags")
    if isinstance(tags, list):
        tag_names = []
        for tag in tags:
            if isinstance(tag, dict) and tag.get("name"):
                tag_names.append(str(tag["name"]).strip())
        if tag_names:
            stats.append(" ".join(f"`#{name}`" for name in tag_names if name))
    if stats:
        lines.append(" ｜ ".join(stats))
        lines.append("")

    raw_content = (post.get("content") or "").strip()
    if raw_content:
        lines.append(text.render_markdown(raw_content, lookup, emoji_image, image_resolver))
    else:
        lines.append("_该帖子没有正文。_")

    reaction_bar = text.render_reaction_pills(
        post.get("reactions_summary") if isinstance(post.get("reactions_summary"), list) else post.get("reactions")
    )
    reward_bar = _reward_line(post.get("rewards"))
    interaction_parts = [part for part in (reaction_bar, reward_bar) if part]
    if interaction_parts:
        lines.extend(["", "  ".join(interaction_parts)])

    lines.extend(["", "---", ""])
    heading = "## 评论"
    if isinstance(comment_count, (int, float)) and not isinstance(comment_count, bool):
        heading += f"（{int(comment_count)}）"
    if post.get("comments_closed"):
        heading += " · 评论已关闭"
    lines.append(heading)
    lines.append("")

    if comments_error:
        lines.append(f"> ⚠️ **评论加载失败**：{comments_error}")
    elif not tree:
        lines.append("_暂无评论_")
    else:
        sections = []
        for root in tree:
            rendered = _render_comment_tree(
                root,
                lookup,
                emoji_image,
                image_resolver,
                avatar_sources,
                author.get("id"),
            )
            if rendered:
                sections.append(rendered)
        lines.append("\n\n---\n\n".join(sections) if sections else "_暂无评论_")
        if truncated:
            lines.extend(["", "> ℹ️ 评论较多，仅显示了前 %d 条；更早的评论请到 2Libra 网页查看。" % len(flat)])

    lines.extend([
        "",
        "---",
        "",
        f"_内容由 2Libra 用户创作，版权归原作者所有 · [在 2Libra 查看原文]({url})_",
    ])
    return _result("\n".join(lines), footer)


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------


def _attribute_table(attributes: Any) -> str:
    if not isinstance(attributes, dict):
        return "_暂无属性数据_"
    rows = []
    for label, key in ATTRIBUTE_SERIES:
        value = attributes.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            display = str(int(value)) if float(value).is_integer() else str(value)
        else:
            display = str(value) if value not in (None, "") else "—"
        rows.append(f"- **{label}：** {display}")
    return "\n".join(rows)


def profile_view() -> dict:
    footer = f"{WORKFLOW_NAME} for Alfred · Esc 关闭 · 登录令牌仅保存在本机"
    if not auth.has_auth():
        return _result(
            "# 个人信息\n\n"
            "请先登录 2Libra 后再查看个人信息。\n\n"
            "- 返回 Alfred 输入 `rl login` 或 `rl` 后选择“登录 2Libra…”\n"
            "- 授权在浏览器中完成（OAuth 2.0 PKCE），无需密码\n\n"
            "---\n\n_登录后可查看六维属性、个人简介与社区数据。_",
            footer,
        )
    try:
        user = service.get_me_cached(force=True)
    except Exception as error:
        return error_view(api.describe_error(error), "个人信息加载失败")

    username = str(user.get("username") or "")
    about = None
    about_error = None
    try:
        about = service.get_about_cached(username)
    except Exception as error:
        about_error = api.describe_error(error)
    balance = None
    try:
        balance = service.get_balance_cached(force=True)
    except Exception:
        balance = None

    try:
        emojis = service.get_emojis_cached()
    except Exception:
        emojis = []
    emoji_map = about.get("emojiMap") if isinstance(about, dict) and isinstance(about.get("emojiMap"), dict) else {}
    lookup = text.combine_emoji_lookup(emojis, emoji_map)

    about_md, about_public, about_updated = text.clean_about_markdown(about) if about else ("", True, None)
    contents = [about_md]
    avatar_url = user.get("avatar_url")
    avatar_urls = [avatar_url] if avatar_url else []
    emoji_image, image_resolver, avatar_sources = _prepare_assets(lookup, contents, avatar_urls)
    avatar_path = avatar_sources.get(avatar_url)
    avatar_prefix = "" if avatar_path else "👤 "

    display_name = user.get("display_name") or username
    name_md = f"**@{username}**"
    if user.get("is_pro"):
        name_md += " ✨Pro"
    identity_labels = []
    role_tag = text.author_role_tag(user.get("role"))
    if role_tag:
        identity_labels.append(role_tag)
    level = user.get("level")
    if isinstance(level, (int, float)) and not isinstance(level, bool):
        identity_labels.append(f"Lv.{int(level)}")

    lines = [f"# {display_name}", ""]
    if avatar_path:
        lines.extend([f"![avatar]({avatar_path})", ""])
    header = f"{avatar_prefix}{name_md}"
    if identity_labels:
        header += " ｜ " + " · ".join(identity_labels)
    lines.append(header)
    lines.append("")

    basic = []
    if user.get("user_number") not in (None, ""):
        basic.append(f"UID {user.get('user_number')}")
    basic.append(f"注册于 {text.format_date_only(user.get('created_at'))}")
    if isinstance(user.get("follower_count"), (int, float)):
        basic.append(f"{int(user['follower_count'])} 粉丝")
    if isinstance(user.get("following_count"), (int, float)):
        basic.append(f"关注 {int(user['following_count'])}")
    lines.append(" · ".join(basic))
    lines.append("")

    details = []
    if display_name and display_name != username:
        details.append(f"- **显示名称：** {display_name}")
    if isinstance(user.get("post_count"), (int, float)):
        details.append(f"- **帖子：** {int(user['post_count'])}")
    if isinstance(user.get("comment_count"), (int, float)):
        details.append(f"- **评论：** {int(user['comment_count'])}")
    if balance is not None:
        details.append(f"- **金币余额：** {text.format_number(balance)} 金币")
    if isinstance(user.get("home_view"), (int, float)):
        details.append(f"- **主页访问：** {text.format_number(int(user['home_view']))}")
    if details:
        lines.extend(details)
        lines.append("")

    lines.extend(["## 个人简介", ""])
    if about_error:
        lines.extend([f"> ⚠️ 简介加载失败：{about_error}", ""])
    elif about_md:
        if not about_public:
            lines.extend(["_（该简介仅社区成员可见）_", ""])
        lines.append(text.render_markdown(about_md, lookup, emoji_image, image_resolver))
        if about_updated:
            lines.extend(["", f"_更新于 {text.format_datetime(about_updated)}_"])
        lines.append("")
    else:
        lines.extend(["_暂无个人简介_", ""])

    lines.extend(["## 社区数据", ""])
    data_parts = []
    if isinstance(user.get("post_count"), (int, float)):
        data_parts.append(f"帖子 {int(user['post_count'])}")
    if isinstance(user.get("comment_count"), (int, float)):
        data_parts.append(f"评论 {int(user['comment_count'])}")
    if isinstance(user.get("following_count"), (int, float)):
        data_parts.append(f"关注 {int(user['following_count'])}")
    if isinstance(user.get("follower_count"), (int, float)):
        data_parts.append(f"粉丝 {int(user['follower_count'])}")
    if balance is not None:
        data_parts.append(f"金币 {text.format_number(balance)}")
    if isinstance(user.get("home_view"), (int, float)):
        data_parts.append(f"主页访问 {text.format_number(int(user['home_view']))}")
    lines.append(" · ".join(data_parts) if data_parts else "_暂无数据_")
    lines.append("")

    lines.extend(["## 六维属性", "", _attribute_table(user.get("user_attributes")), ""])
    lines.extend([
        "---",
        "",
        f"[在 2Libra 查看个人主页]({text.profile_url(username)})",
    ])
    return _result("\n".join(lines), footer)


# ---------------------------------------------------------------------------
# Help
# ---------------------------------------------------------------------------


HELP_MARKDOWN = f"""# {WORKFLOW_NAME} for Alfred

非官方 2Libra 客户端 Alfred Workflow，功能对齐 Raycast 扩展 [Rlibra]({ORIGINAL_PROJECT_URL})。匿名可浏览帖子、搜索与阅读评论；登录后支持通知中心、评论与回复、表态、打赏和个人信息。

## 主入口

- `rl` — 主菜单：最新帖子、今日热议、近期热议、通知、未读通知、个人信息 / 登录、帮助、退出登录、浏览器打开
- `rl 关键词` — 直接搜索全站帖子（至少 2 个字符；最多 100 字符）
- `rl search 关键词` — 强制搜索（关键词与保留词冲突时使用）
- `rl new` / `rl hot` / `rl week` — 最新帖子 / 今日热议（24h）/ 近期热议（7 天）
- `rl notif [筛选] [关键词]` — 通知中心；筛选可为 `all`、`unread` 或通知类型（如 `reply`、`mention`、`reaction`、`get_reward`），关键词最多 50 字符
- `rln [筛选] [关键词]` — 直接打开通知中心（同 `rl notif`）
- `rlu [关键词]` — 只看未读通知（对应 Raycast 版的未读通知小组件）
- `rl emoji [关键词]` — 搜索 2Libra 表情短码，按 Enter 复制
- `rl me` / `rl profile` — 查看个人信息（六维属性、简介、社区数据）
- `rl help` — 打开本帮助
- `rl login` / `rl logout` — 登录 / 退出登录

## 列表操作与快捷键

**帖子列表（最新 / 热议 / 搜索结果）**

- `↩ 阅读`：在 Alfred 文本视图中阅读帖子正文与层级评论
- `⌘↩`：在浏览器打开 2Libra 原帖
- `⌥↩`：进入互动列表（回复、表态、打赏）
- `⌃↩`：给帖子表态
- `⇧↩`：打赏帖子
- 每页 20 条，选择“加载更多…”继续翻页；“刷新列表”清除缓存并回到第 1 页

**互动列表** — `rl interact <short_id>`

- 帖子项：`↩` 写评论（未登录时先登录）；`⌥↩` 表态；`⌃↩` 打赏；`⌘↩` 查看详情；`⇧↩` 复制链接
- 评论项：`↩` 回复评论（未登录时先登录）；`⌥↩` 表态；`⌃↩` 打赏；`⌘↩` 复制评论内容；`⇧↩` 查看详情

**通知列表**

- `↩` 打开通知（自动标为已读；有帖子时在 Alfred 内阅读，否则用浏览器打开）
- `⌘↩`：始终在浏览器打开通知目标
- `⌥↩`：仅标为已读
- `⌃↩`：复制链接
- 底部提供“全部标为已读”、“加载更多通知…”、“刷新通知”以及未读/全部切换

**表情列表**

- `↩`：复制表情短码（如 `:sigh:`）到剪贴板

## 互动命令

- `rl interact <sid>` — 互动列表（帖子 = 下标 0，评论 = 展开后下标 1..N）
- `rl reply <sid> <idx> [内容]` — 写评论/回复。`idx=-1` 为帖子顶层评论；正文中用字面 `\\n` 表示换行
- `rl react <sid> <idx>` — 选择表态表情
- `rl confirm-react <sid> <idx> <emoji>` — 表态确认页（显示金币消耗与作者奖励）
- `rl reward <sid> <idx> [金额]` — 打赏表单：输入 100–500 的整数金额；也可选择随机金额
- `rl confirm-reward <sid> <idx> <金额>` — 固定金额打赏确认页

互动命令通常不需要手动输入：在列表中使用快捷键进入即可。命令形式便于“登录后回到原操作”和保留已输入的评论内容。

## 金币规则

- 特殊表态（👍 / ❤）：帖子 45 金币（作者 +24），评论 35 金币（作者 +16）；给自己的内容表态不产生作者奖励
- 其他表态：20 金币，无作者奖励
- 所有表态都先进入确认页；撤回表态不退回此前消耗的金币
- 打赏：每次 100–500 金币；每日上限：用户 3,000 金币，应用 20,000 金币
- 同一内容每个用户只能打赏一次，不能打赏自己的内容
- 固定金额打赏需要确认；随机金额（100–500）在提交时立即打赏并通知实际金额
- 金币支出不可撤销，最终以 2Libra 服务端校验为准

## 登录与隐私

- 使用 2Libra 官方 OAuth 2.0 授权码 + PKCE（S256）流程，本机临时回环地址接收回调，不使用 `client_secret`
- 令牌保存在 Alfred Workflow Data 目录的 `auth.json`（权限 0600），不会上传到其他位置
- 登录在后台进程完成；成功后弹出系统通知并回到你进入登录前的操作
- 可在 `rl logout` 或主菜单“退出登录”中清除本地令牌；也可在 2Libra 的已授权应用页面撤销访问

## 说明

- 搜索匿名限制 5 次/分钟，登录后 20 次/分钟
- 支持系统代理环境变量（`HTTPS_PROXY` 等）与 macOS 系统代理设置；直连失败会自动尝试代理
- 帖子详情中的头像、表情与内容图片会下载并缓存到本机；首次打开详情可能需要稍等片刻
- 评论列表按 2Libra 的置顶与楼层规则展开；评论超过 20 页时仅加载前 20 页（约 2000 条）
- 本 Workflow 独立开发，与 2Libra 官方无关；内容版权归原作者所有

---

_{WORKFLOW_NAME} for Alfred v{WORKFLOW_VERSION} · 参考项目：[Aboceder/rlibra]({ORIGINAL_PROJECT_URL})（MIT）_
"""


def help_view() -> dict:
    return _result(HELP_MARKDOWN, f"{WORKFLOW_NAME} for Alfred v{WORKFLOW_VERSION} · Esc 关闭")


# ---------------------------------------------------------------------------
# Comment preview
# ---------------------------------------------------------------------------


def preview_view() -> dict:
    data = cache.read_json(paths.data_file("preview.json"))
    if not isinstance(data, dict):
        return error_view("没有可预览的评论内容。请回到 Alfred 重新进入评论输入页。", "无法预览")
    content = str(data.get("content") or "")
    target_label = str(data.get("target_label") or "")
    try:
        lookup = service.get_emoji_lookup()
    except Exception:
        lookup = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        emoji_future = pool.submit(_prepare_emoji_paths, lookup, [content])
        image_future = pool.submit(_prepare_image_paths, [content])
        emoji_image = emoji_future.result()
        image_resolver = image_future.result()
    lines = ["# 评论预览", ""]
    if target_label:
        lines.extend([f"> 回复 {target_label}", ""])
    if content.strip():
        lines.append(text.render_markdown(content, lookup, emoji_image, image_resolver))
    else:
        lines.append("_没有可预览的内容_")
    lines.extend(["", "---", "", "_按 Esc 关闭预览；返回 Alfred 结果中的评论输入项按 Enter 发布。_"])
    return _result("\n".join(lines), f"{WORKFLOW_NAME} for Alfred · 评论预览 · Esc 关闭")


# ---------------------------------------------------------------------------
# Dispatcher
# ---------------------------------------------------------------------------


def render_request(request: str) -> dict:
    req = (request or "").strip()
    if req.startswith("post:"):
        return post_view(req[5:].strip())
    if req == "profile":
        return profile_view()
    if req == "help":
        return help_view()
    if req == "preview":
        return preview_view()
    return error_view(f"未知的请求：{req or '（空）'}")