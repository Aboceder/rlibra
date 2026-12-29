English | [简体中文](README.zh-CN.md)

# Rlibra for Alfred

An unofficial [2Libra](https://2libra.com) client packaged as an **Alfred 5 Workflow**, with feature parity with the [Aboceder/rlibra](https://github.com/Aboceder/rlibra) Raycast extension.

Implemented with the Python standard library only. It relies on the macOS-provided `/usr/bin/python3`, `sips`, and `osascript`, with no third-party packages to install.

## Features

- **Anonymous browsing**: latest posts, hot today, and hot this week, with pagination, refresh, and background avatar prefetching
- **Full-site search**: `rl <query>` (at least 2 characters)
- **Interaction list**: posts plus threaded comments (pinned comments, floor numbers, OP / Admin / Guardian badges, deleted state, reaction summaries, and rewarded markers)
- **Unified post/comment Markdown view**: nested quotes, @mentions, local `:emoji:` images, pre-scaled content images, avatars, and reward/reaction summaries
- **Comments and replies**: Markdown support, literal `\n` line breaks, Markdown preview, and automatic `level`, `parentId`, and `replyCommentId` calculation from the thread
- **Reactions**: suggested emoji per post/comment, coin cost and author reward shown before an explicit confirmation
- **Rewards**: 100–500 coins; fixed amounts require confirmation, random amounts submit immediately and report the actual amount; blocks self-rewards and duplicate rewards
- **Notification center**: `rln` for all notifications and `rlu` for unread only; Chinese labels for 14 notification types; filtering, keyword search, mark one/all as read, and pagination
- **Profile**: avatar, bio (with custom tags and template variables cleaned), community stats, and six attributes (wealth / experience / charm / luck / diligence / skill)
- **Sign-in**: 2Libra OAuth 2.0 Authorization Code + PKCE (loopback `127.0.0.1`, no client secret); tokens are stored with `0600` permissions in Alfred Workflow Data and refreshed automatically
- **Proxy support**: reads environment variables and macOS system proxy settings, with configurable fallback
- **Idempotency and safeguards**: comments, reactions, and rewards use `Idempotency-Key`; coin-spending actions require confirmation and explain that they cannot be undone

## Installation

### Option 1: Double-click the workflow package

Double-click [`Rlibra.alfredworkflow`](Rlibra.alfredworkflow) and Alfred will import a workflow named **Rlibra**.

### Option 2: Install from the command line

```bash
git clone https://github.com/Aboceder/rlibra.git
cd rlibra/alfred
/usr/bin/python3 build.py --install --restart
```

The script regenerates `workflow/info.plist`, builds `Rlibra.alfredworkflow`, copies the workflow into the active Alfred preferences directory, and restarts Alfred. Fixed UUIDs are used so reinstalling updates the existing workflow in place.

> Make sure Alfred 5 → Preferences → Workflows → Rlibra is enabled. Allow any macOS prompts for Python or automation (controlling Alfred / the browser) on first use.

## Quick reference

| Input | Action |
| --- | --- |
| `rl` | Main menu: New / Hot Today / Hot This Week / Notifications / Unread / Profile or Sign In / Help / Sign Out / Open 2Libra |
| `rl new` | Latest posts (with Load More… / Refresh) |
| `rl hot` | Hot today |
| `rl week` | Hot this week |
| `rl <query>` or `rl search <query>` | Full-site search (2–100 characters) |
| `rl interact <short_id>` | Post + comment interaction list |
| `rl reply <short_id> <index> [content]` | Comment on a post (index `-1`) or reply to a comment (index from the interaction list) |
| `rl react <short_id> <index>` | Choose a reaction emoji (post index `0`, comment index from the interaction list) |
| `rl confirm-react <short_id> <index> <emoji>` | Reaction confirmation page |
| `rl reward <short_id> <index> [amount]` | Reward form / fixed-amount confirmation / random amount (100–500) |
| `rl confirm-reward <short_id> <index> <amount>` | Fixed-amount reward confirmation page |
| `rl notif [filter] [query]` / `rln ...` | Notification center (filter: `all` / `unread` / English notification type) |
| `rlu [query]` | Unread notifications only (mirrors the Raycast unread widget) |
| `rl emoji [query]` | Search 2Libra emoji shortcodes and copy one |
| `rl me` / `rl profile` | View profile |
| `rl login` / `rl logout` | Sign in / sign out |
| `rl help` | Open full help in an Alfred Text View |

### Shortcuts

- **Post list**: `↩` Read · `⌘↩` Open in browser · `⌥↩` Interaction list · `⌃↩` React · `⇧↩` Reward
- **Interaction list – post**: `↩` Comment · `⌘↩` View details · `⌥↩` React · `⌃↩` Reward · `⇧↩` Copy link
- **Interaction list – comment**: `↩` Reply · `⌥↩` React · `⌃↩` Reward · `⌘↩` Copy content · `⇧↩` View details
- **Notification list**: `↩` Open and mark as read · `⌘↩` Open in browser · `⌥↩` Mark as read only · `⌃↩` Copy link
- **Forms**: `Esc` closes; type `rl` again to return to the main menu

## Sign-in flow

1. Run `rl login` (or any action that requires sign-in; you will be guided through login first).
2. The workflow starts `login.py` in the background, generates PKCE `code_verifier` / `code_challenge` and `state`, and opens the 2Libra authorization page in the default browser.
3. After authorization, the browser calls back to `http://127.0.0.1:<random port>/oauth/callback`; the workflow exchanges the code for tokens and fetches the current user.
4. On success it returns to the command that triggered login (for example, an already typed reply is preserved). Press `Esc` to cancel waiting.

Tokens are stored at `~/Library/Application Support/Alfred/Workflow Data/com.rlibra.alfred/auth.json` (mode `0600`). Caches live under `~/Library/Caches/com.runningwithcrayons.Alfred/Workflow Data/com.rlibra.alfred/`. `rl logout` clears local tokens and caches immediately.

## Coins and interaction rules

- **Reactions** (deducted from your coin balance, non-refundable): special emoji `👍` / `❤️` cost 45 coins on a post (author +24) and 35 coins on a comment (author +16); other emoji cost 20 coins (no author reward). Reacting to your own content gives no author reward.
- **Rewards**: 100–500 coins per action. Fixed amounts require a confirmation page; random amounts are chosen with a secure random number generator between 100 and 500 and submitted immediately, then the actual amount is reported. Daily caps: 3,000 coins per user and 20,000 per app. Each target can only be rewarded once, and you cannot reward your own content.
- **Comments / replies**: up to 20,000 characters; literal `\n` is converted to a newline; nesting follows `level = min(depth + 1, 3)`.
- Write actions use `Idempotency-Key` so retrying the same request after a timeout does not double-charge or double-post.

## Data and cache locations

| Purpose | Path |
| --- | --- |
| Tokens, state, error log, idempotency keys | `~/Library/Application Support/Alfred/Workflow Data/com.rlibra.alfred/` |
| API / image / emoji / avatar cache | `~/Library/Caches/com.runningwithcrayons.Alfred/Workflow Data/com.rlibra.alfred/` |

Override locations or point at a test environment with these environment variables:

- `RLIBRA_DATA_DIR`, `RLIBRA_CACHE_DIR`
- `RLIBRA_SITE_URL`, `RLIBRA_API_BASE`, `RLIBRA_OAUTH_AUTHORIZE_URL`, `RLIBRA_OAUTH_TOKEN_URL`
- `RLIBRA_NO_PROXY=1` forces direct connections; `HTTPS_PROXY` / `HTTP_PROXY` / `ALL_PROXY` configure a proxy
- `RLIBRA_DRY_RUN=1` logs instead of actually opening / copying / refilling (for tests)
- `RLIBRA_NO_BROWSER=1`, `RLIBRA_NO_REFILL=1` (for tests / login debugging)

## Development and tests

```bash
# Regenerate info.plist and build the workflow package
/usr/bin/python3 build.py

# Run automated tests (48 cases: pure helpers, comments, CLI views, Text Views, actions, OAuth / refresh, packaging)
/usr/bin/python3 tests/test_workflow.py -v

# Regenerate icons (macOS + Swift/AppKit; optional, uses ../assets/icon.png from the repository root)
/usr/bin/python3 scripts/make_icons.py --force
```

Tests use a local mock 2Libra API only; they never touch a real account or spend coins.

### Project layout

```text
alfred/
├── Rlibra.alfredworkflow       # Ready-to-install workflow package
├── build.py                    # Generates info.plist / packages / --install / --restart
├── README.md                   # English README
├── README.zh-CN.md             # Chinese README
├── LICENSE
├── scripts/make_icons.py       # Generates workflow/icon.png and icons/*.png via render_icons.swift
├── scripts/render_icons.swift  # AppKit icon renderer
├── tests/test_workflow.py      # 48 unit + mock end-to-end tests
└── workflow/
    ├── info.plist
    ├── icon.png / icons/
    ├── rlibra.py               # Script Filter entry point (rl / rln / rlu)
    ├── action.py               # Unified JSON action dispatcher
    ├── textview.py             # Alfred Text View data source
    ├── login.py                # OAuth PKCE loopback login
    ├── avatar_worker.py        # Background avatar prefetch
    └── rlibra_core/            # Domain modules (api / auth / service / views / textviews / text / comments ...)
```

## Credits and disclaimer

- Features and interaction design are based on [Aboceder/rlibra](https://github.com/Aboceder/rlibra) (MIT License). This is an independent Alfred implementation and is not affiliated with its author.
- 2Libra content and emoji belong to 2Libra and their original authors. This is an unofficial client using the public 2Libra API and OAuth 2.0 PKCE.

MIT License. See [LICENSE](LICENSE).