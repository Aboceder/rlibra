"""Comment tree building and pagination (ported from src/components/comment-content.ts)."""
from __future__ import annotations

import math
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Optional

from . import api
from .constants import MAX_REPLY_PAGES
from .text import _parse_datetime

PAGE_LIMIT = 100


def _positive_floor(value: Any) -> Optional[int]:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 1 else None
    if isinstance(value, float) and value.is_integer():
        return int(value) if value >= 1 else None
    return None


def comment_floor_number(comment: dict) -> Optional[int]:
    floor = _positive_floor(comment.get("floor"))
    if floor is not None:
        return floor
    return _positive_floor(comment.get("flat_floor"))


def _comment_timestamp(comment: dict) -> float:
    parsed = _parse_datetime(comment.get("created_at"))
    return parsed.timestamp() if parsed is not None else math.inf


def _compare_child(a: dict, b: dict) -> int:
    a_floor = _positive_floor(a["comment"].get("flat_floor"))
    if a_floor is None:
        a_floor = _positive_floor(a["comment"].get("floor"))
    b_floor = _positive_floor(b["comment"].get("flat_floor"))
    if b_floor is None:
        b_floor = _positive_floor(b["comment"].get("floor"))
    if a_floor is not None or b_floor is not None:
        if a_floor is None:
            return 1
        if b_floor is None:
            return -1
        if a_floor != b_floor:
            return a_floor - b_floor
    a_ts = _comment_timestamp(a["comment"])
    b_ts = _comment_timestamp(b["comment"])
    if a_ts != b_ts:
        return -1 if a_ts < b_ts else 1
    return a["order"] - b["order"]


def _compare_root(a: dict, b: dict) -> int:
    if a["isPinned"] != b["isPinned"]:
        return -1 if a["isPinned"] else 1
    a_floor = comment_floor_number(a["comment"])
    b_floor = comment_floor_number(b["comment"])
    if a_floor is not None or b_floor is not None:
        if a_floor is None:
            return 1
        if b_floor is None:
            return -1
        if a_floor != b_floor:
            return a_floor - b_floor
    a_ts = _comment_timestamp(a["comment"])
    b_ts = _comment_timestamp(b["comment"])
    if a_ts != b_ts:
        return -1 if a_ts < b_ts else 1
    return a["order"] - b["order"]


def _freeze_sorted(entries: list, compare: Callable) -> list:
    # Python's sort is stable, but we still need deterministic fallbacks; wrap with cmp via functools.
    from functools import cmp_to_key

    return sorted(entries, key=cmp_to_key(compare))


def build_comment_display_tree(items: list, pinned: list) -> list:
    root_entries = []
    root_ids = set()

    def add_roots(comments: Any, is_pinned: bool) -> None:
        if not isinstance(comments, list):
            return
        for order, comment in enumerate(comments):
            if not isinstance(comment, dict) or not comment.get("id"):
                continue
            if comment["id"] in root_ids:
                continue
            root_ids.add(comment["id"])
            root_entries.append({"comment": comment, "isPinned": is_pinned, "order": order})

    add_roots(pinned, True)
    add_roots(items, False)
    root_entries = _freeze_sorted(root_entries, _compare_root)

    used_root_numbers = set()
    for entry in root_entries:
        floor_number = comment_floor_number(entry["comment"])
        if floor_number is not None:
            used_root_numbers.add(floor_number)

    fallback_state = {"next": 1}

    def next_fallback_root_number() -> int:
        while fallback_state["next"] in used_root_numbers:
            fallback_state["next"] += 1
        number = fallback_state["next"]
        used_root_numbers.add(number)
        fallback_state["next"] += 1
        return number

    seen = set()

    def build_node(comment: dict, depth: int, floor_path: str, is_pinned: bool, parent_reply_id: Optional[str] = None) -> Optional[dict]:
        cid = comment.get("id")
        if not cid or cid in seen:
            return None
        seen.add(cid)
        reply_parent_id = (parent_reply_id if parent_reply_id is not None else cid) if depth >= 2 else cid
        node = {
            "comment": comment,
            "depth": depth,
            "floorPath": floor_path,
            "isPinned": is_pinned,
            "replyParentId": reply_parent_id,
            "children": [],
        }
        child_entries = []
        children = comment.get("children")
        if isinstance(children, list):
            for order, child in enumerate(children):
                if isinstance(child, dict) and child.get("id"):
                    child_entries.append({"comment": child, "order": order})
        child_entries = _freeze_sorted(child_entries, _compare_child)
        for entry in child_entries:
            child = entry["comment"]
            child_path = f"{floor_path}.{len(node['children']) + 1}"
            inherited = cid if depth == 1 else node["replyParentId"]
            child_node = build_node(child, depth + 1, child_path, False, inherited)
            if child_node is not None:
                node["children"].append(child_node)
        return node

    roots = []
    for entry in root_entries:
        floor_number = comment_floor_number(entry["comment"])
        if floor_number is None:
            floor_number = next_fallback_root_number()
        node = build_node(entry["comment"], 0, str(floor_number), entry["isPinned"])
        if node is not None:
            roots.append(node)
    return roots


def flatten_display_tree(nodes: list) -> list:
    result = []

    def walk(node: dict) -> None:
        result.append(
            {
                "comment": node["comment"],
                "depth": node["depth"],
                "floorPath": node["floorPath"],
                "isPinned": node["isPinned"],
                "replyParentId": node["replyParentId"],
            }
        )
        for child in node["children"]:
            walk(child)

    for node in nodes:
        walk(node)
    return result


def merge_comments(previous: list, next_items: list) -> list:
    seen = {comment.get("id") for comment in previous if isinstance(comment, dict)}
    merged = list(previous)
    for comment in next_items:
        if not isinstance(comment, dict):
            continue
        if comment.get("id") in seen:
            continue
        seen.add(comment.get("id"))
        merged.append(comment)
    return merged


def collect_comment_avatar_urls(items: list, pinned: list) -> list:
    from .constants import PRO_ICON_URL

    urls = set()
    seen = set()

    def walk(comment: Any) -> None:
        if not isinstance(comment, dict) or not comment.get("id") or comment["id"] in seen:
            return
        seen.add(comment["id"])
        author = comment.get("author")
        if isinstance(author, dict):
            if author.get("avatar_url"):
                urls.add(author["avatar_url"])
            if author.get("is_pro"):
                urls.add(PRO_ICON_URL)
        rewards = comment.get("rewards")
        if isinstance(rewards, list):
            for reward in rewards:
                user = reward.get("user") if isinstance(reward, dict) else None
                if isinstance(user, dict) and user.get("avatar_url"):
                    urls.add(user["avatar_url"])
        children = comment.get("children")
        if isinstance(children, list):
            for child in children:
                walk(child)

    for comment in list(pinned or []) + list(items or []):
        walk(comment)
    return list(urls)


def fetch_all_replies(
    short_id: str,
    fetcher: Optional[Callable[[str, int, int], dict]] = None,
    max_pages: int = MAX_REPLY_PAGES,
) -> dict:
    """Fetch every comment page (limit 100). Returns {items, pinned, truncated}."""
    if fetcher is None:
        fetcher = api.get_replies
    first = fetcher(short_id, 1, PAGE_LIMIT)
    items = list(first.get("items") or [])
    pinned = list(first.get("pinned_comments") or first.get("pinned") or [])
    page = int(first.get("page") or 1)
    total_pages = int(first.get("total_pages") or 1)
    fetched_pages = 1
    truncated = False

    while page < total_pages:
        if fetched_pages >= max_pages:
            truncated = True
            break
        next_page = page + 1
        result = fetcher(short_id, next_page, PAGE_LIMIT)
        next_items = result.get("items") or []
        if not next_items:
            break
        items = merge_comments(items, next_items)
        pinned = merge_comments(pinned, result.get("pinned_comments") or result.get("pinned") or [])
        fetched_pages += 1
        returned_page = int(result.get("page") or next_page)
        if returned_page <= page:
            break
        page = returned_page
        total_pages = int(result.get("total_pages") or total_pages)

    return {"items": items, "pinned": pinned, "truncated": truncated}


def fetch_all_replies_parallel(short_id: str, fetcher: Optional[Callable[[str, int, int], dict]] = None, max_pages: int = MAX_REPLY_PAGES) -> dict:
    """Like fetch_all_replies but fetches remaining pages concurrently after page 1."""
    if fetcher is None:
        fetcher = api.get_replies
    first = fetcher(short_id, 1, PAGE_LIMIT)
    items = list(first.get("items") or [])
    pinned = list(first.get("pinned_comments") or first.get("pinned") or [])
    page = int(first.get("page") or 1)
    total_pages = int(first.get("total_pages") or 1)
    if total_pages <= page:
        return {"items": items, "pinned": pinned, "truncated": False}
    last_page = min(total_pages, max(1, max_pages))
    truncated = total_pages > max_pages
    pages = list(range(page + 1, last_page + 1))
    if pages:
        with ThreadPoolExecutor(max_workers=min(4, len(pages))) as pool:
            results = list(pool.map(lambda p: fetcher(short_id, p, PAGE_LIMIT), pages))
        for result in results:
            items = merge_comments(items, result.get("items") or [])
            pinned = merge_comments(pinned, result.get("pinned_comments") or result.get("pinned") or [])
    return {"items": items, "pinned": pinned, "truncated": truncated}