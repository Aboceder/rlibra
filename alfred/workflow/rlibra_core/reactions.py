"""Reaction cost rules and emoji state helpers (ported from src/lib/reactions.ts)."""
from __future__ import annotations

from typing import Any, Optional

DEFAULT_EMOJIS = ["👍", "❤️"]
SPECIAL_COINS = {"post": 45, "comment": 35}
SPECIAL_AUTHOR_REWARD = {"post": 24, "comment": 16}
STANDARD_COST = 20


def _reaction_emoji(item: Any) -> Optional[str]:
    if isinstance(item, str):
        return item or None
    if isinstance(item, dict):
        emoji = item.get("emoji")
        if isinstance(emoji, str) and emoji:
            return emoji
    return None


def is_special_reaction(emoji: str) -> bool:
    base = (emoji or "").replace("\ufe0f", "")
    return base in ("👍", "❤")


def get_reaction_cost(target: str, emoji: str, is_self: bool = False) -> dict:
    if not is_special_reaction(emoji):
        return {"coins": STANDARD_COST, "authorReward": 0, "special": False}
    coins = SPECIAL_COINS.get(target, 35)
    author_reward = 0 if is_self else SPECIAL_AUTHOR_REWARD.get(target, 16)
    return {"coins": coins, "authorReward": author_reward, "special": True}


def reaction_action_title(target: str, emoji: str, active: bool, is_self: bool = False) -> str:
    if active:
        return f"{emoji} 已表态，选择以撤回"
    cost = get_reaction_cost(target, emoji, is_self)
    reward = f"，作者 +{cost['authorReward']}" if cost["authorReward"] > 0 else ""
    return f"{emoji} 花费 {cost['coins']} 金币{reward}"


def resolve_reaction_active(result: Any, fallback: bool) -> bool:
    if not isinstance(result, dict):
        return fallback
    for key in ("reacted", "active", "added"):
        if isinstance(result.get(key), bool):
            return result[key]
    result_type = result.get("type")
    if isinstance(result_type, str):
        value = result_type.strip().lower()
        if value in ("add", "added", "create", "created", "active", "react", "reacted"):
            return True
        if value in (
            "remove",
            "removed",
            "delete",
            "deleted",
            "cancel",
            "cancelled",
            "canceled",
            "inactive",
            "unreact",
            "unreacted",
        ):
            return False
    return fallback


def reaction_emoji_values(reactions: Any) -> list:
    if not isinstance(reactions, list):
        return []
    values = []
    for reaction in reactions:
        emoji = _reaction_emoji(reaction)
        if emoji:
            values.append(emoji)
    return values


def has_my_reaction(my_reactions: Any, summary: Any, emoji: str) -> bool:
    if emoji in reaction_emoji_values(my_reactions):
        return True
    if isinstance(summary, list):
        for reaction in summary:
            if isinstance(reaction, dict) and reaction.get("emoji") == emoji and reaction.get("mine") is True:
                return True
    return False


def recommended_emojis(*lists: Any) -> list:
    seen = set()
    result = []
    for values in lists:
        if not isinstance(values, list):
            continue
        for raw in values:
            if not isinstance(raw, str):
                continue
            emoji = raw.strip()
            if not emoji or len(emoji) > 16 or emoji in seen:
                continue
            seen.add(emoji)
            result.append(emoji)
    return result if result else list(DEFAULT_EMOJIS)


def toggle_reaction_state(summary: Any, my_reactions: Any, emoji: str) -> dict:
    was_active = has_my_reaction(my_reactions, summary, emoji)
    current_summary = list(summary) if isinstance(summary, list) else []
    current_my = list(my_reactions) if isinstance(my_reactions, list) else []

    if was_active:
        next_summary = []
        for reaction in current_summary:
            if not isinstance(reaction, dict) or reaction.get("emoji") != emoji:
                next_summary.append(reaction)
                continue
            count = reaction.get("count")
            count = count if isinstance(count, (int, float)) and not isinstance(count, bool) else 1
            if count > 1:
                updated = dict(reaction)
                updated["count"] = count - 1
                updated["mine"] = False
                next_summary.append(updated)
        next_my = [item for item in current_my if _reaction_emoji(item) != emoji]
        return {"active": False, "summary": next_summary, "myReactions": next_my}

    found = False
    next_summary = []
    for reaction in current_summary:
        if not isinstance(reaction, dict) or reaction.get("emoji") != emoji:
            next_summary.append(reaction)
            continue
        found = True
        updated = dict(reaction)
        count = updated.get("count")
        updated["count"] = (count if isinstance(count, (int, float)) and not isinstance(count, bool) else 0) + 1
        updated["mine"] = True
        next_summary.append(updated)
    if not found:
        next_summary.append({"emoji": emoji, "count": 1, "mine": True})
    return {"active": True, "summary": next_summary, "myReactions": current_my + [emoji]}