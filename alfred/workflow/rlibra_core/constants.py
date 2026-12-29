"""Shared constants for Rlibra for Alfred."""
from __future__ import annotations

import os

BUNDLE_ID = "com.rlibra.alfred"
WORKFLOW_NAME = "Rlibra"
WORKFLOW_VERSION = "1.0.0"

SITE_URL = os.environ.get("RLIBRA_SITE_URL", "https://2libra.com").rstrip("/")
API_BASE = os.environ.get("RLIBRA_API_BASE", f"{SITE_URL}/api/v1").rstrip("/")
OAUTH_AUTHORIZE_URL = os.environ.get("RLIBRA_OAUTH_AUTHORIZE_URL", f"{SITE_URL}/oauth/authorize")
OAUTH_TOKEN_URL = os.environ.get("RLIBRA_OAUTH_TOKEN_URL", f"{SITE_URL}/api/oauth/token")
OAUTH_CLIENT_ID = "012168bedd6b40e1895800422b07c456"
OAUTH_SCOPES = [
    "profile",
    "read",
    "read:me",
    "read:economy",
    "write:comment",
    "interact",
    "write:economy",
]
OAUTH_CALLBACK_PATH = "/oauth/callback"
LOGIN_TIMEOUT_SECONDS = 5 * 60

PRO_ICON_URL = "https://r2.2libra.com/site/pro.png"

USER_AGENT = "Rlibra/1.0"
HTTP_TIMEOUT = 10.0

FEED_PAGE_SIZE = 20
SEARCH_PAGE_SIZE = 20
NOTIF_PAGE_SIZE = 20
MAX_FEED_PAGES = 10
MAX_SEARCH_PAGES = 5
MAX_NOTIF_PAGES = 10
MAX_SEARCH_QUERY_LENGTH = 100
MAX_NOTIF_KEYWORD_LENGTH = 50
MAX_COMMENT_LENGTH = 20000
MAX_REPLY_PAGES = 20

MIN_REWARD = 100
MAX_REWARD = 500
DAILY_USER_SPEND_LIMIT = 3000
DAILY_APP_SPEND_LIMIT = 20000

# Cache TTLs (seconds)
TTL_FEED = 90
TTL_SEARCH = 120
TTL_POST = 75
TTL_REPLIES = 75
TTL_INTERACT = 90
TTL_EMOJI = 24 * 60 * 60
TTL_UNREAD = 20
TTL_NOTIF = 25
TTL_BALANCE = 15
TTL_PROFILE = 120
TTL_PAGING = 10 * 60

NOTIFICATION_TYPES = [
    "reply",
    "reply_mention",
    "mention",
    "reaction",
    "favorite",
    "comment_pin",
    "follow",
    "badge_unlocked",
    "level_up",
    "attribute_up",
    "get_reward",
    "pandora",
    "content_check",
    "system",
]

# The Raycast extension these rules mirror:
# https://github.com/Aboceder/rlibra (MIT)
ORIGINAL_PROJECT_URL = "https://github.com/Aboceder/rlibra"