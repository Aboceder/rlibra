"""Reward helpers (ported from src/lib/rewards.ts and reward-form.tsx)."""
from __future__ import annotations

import random
from typing import Any, Optional

from .constants import MAX_REWARD, MIN_REWARD


def pick_random_reward_amount() -> int:
    return random.SystemRandom().randint(MIN_REWARD, MAX_REWARD)


def find_reward_by_user(rewards: Any, user_id: Optional[str]) -> Optional[dict]:
    if not user_id or not isinstance(rewards, list):
        return None
    for reward in rewards:
        if not isinstance(reward, dict):
            continue
        user = reward.get("user") if isinstance(reward.get("user"), dict) else {}
        if reward.get("user_id") == user_id or user.get("id") == user_id:
            return reward
    return None


def parse_reward_amount(raw: Any) -> tuple:
    """Return (amount or None, error or None) for a user-entered fixed amount."""
    text = str(raw or "").strip()
    if not text:
        return None, None
    if not text.isdigit():
        return None, f"请输入 {MIN_REWARD}–{MAX_REWARD} 之间的整数。"
    amount = int(text)
    if amount < MIN_REWARD or amount > MAX_REWARD:
        return None, f"打赏金额必须在 {MIN_REWARD}–{MAX_REWARD} 金币之间。"
    return amount, None


def build_reward_payload(target: dict, amount: int) -> dict:
    """target: {'kind': 'post'|'comment', 'id': ..., 'path': optional}"""
    if target.get("kind") == "post":
        payload = {"type": "post", "amount": int(amount), "post_id": target.get("id")}
    else:
        payload = {"type": "comment", "amount": int(amount), "comment_id": target.get("id")}
    if target.get("path"):
        payload["path"] = target["path"]
    return payload