import type {
  AccessGuard,
  CommentItem,
  CommentReaction,
  Emoji,
  PostAuthor,
  PostSummary,
} from "./api";

type AuthorLike = Pick<PostAuthor, "username"> & {
  is_pro?: boolean;
  level?: number;
};

export function postUrl(post: Pick<PostSummary, "short_id" | "node">): string {
  const slug = post.node?.slug;
  if (!slug) return "https://2libra.com";
  return `https://2libra.com/post/${encodeURIComponent(slug)}/${encodeURIComponent(post.short_id)}`;
}

export function authorLabel(
  author: AuthorLike | null | undefined,
  includeLevel = false,
): string {
  if (!author || !author.username) return "匿名";
  const parts = [author.username];
  if (author.is_pro) parts.push("PRO");
  if (includeLevel && typeof author.level === "number") {
    parts.push(`Lv.${author.level}`);
  }
  return parts.join(" · ");
}

export function formatDate(value: string | undefined): string {
  if (!value) return "未知";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("zh-CN", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

export function postTypeLabel(type: string | undefined): string {
  switch (type) {
    case "normal":
      return "普通";
    case "anonymous":
      return "匿名";
    case "moment":
      return "动态";
    default:
      return type || "未知";
  }
}

export function accessGuardLabel(guard: AccessGuard): string {
  switch (guard.type) {
    case "login":
      return "需要登录后查看";
    case "level":
      return typeof guard.level === "number"
        ? `需要等级 ${guard.level}`
        : "等级不足";
    case "attribute":
      return "当前账号不满足访问条件";
    case "guardian":
      return "仅守护者可见";
    default:
      return "当前无法查看正文";
  }
}

const EMOJI_SIZE = 20;
const CONTENT_IMAGE_WIDTH = 400;
const MARKDOWN_IMAGE_PATTERN =
  /!\[([^\]]*)\]\(((?!data:)[^)\s]+)(\s+(?:"[^"]*"|'[^']*'))?\)/g;

function appendRaycastImageSize(
  url: string,
  width: number,
  height?: number,
): string {
  const hashIndex = url.indexOf("#");
  const base = hashIndex >= 0 ? url.slice(0, hashIndex) : url;
  const hash = hashIndex >= 0 ? url.slice(hashIndex) : "";
  if (/[?&]raycast-(?:width|height)=/.test(base)) return url;

  const separator = base.includes("?") ? "&" : "?";
  const heightParam =
    typeof height === "number" ? `&raycast-height=${height}` : "";
  return `${base}${separator}raycast-width=${width}${heightParam}${hash}`;
}

export function renderMarkdown(content: string, emojis: Emoji[]): string {
  if (!content) return content;

  const emojiByCode = new Map(emojis.map((emoji) => [emoji.code, emoji]));
  const withEmojis =
    emojiByCode.size === 0
      ? content
      : content.replace(/:([^\s:]+):/g, (match) => {
          const emoji = emojiByCode.get(match);
          if (!emoji) return match;
          const alt = emoji.name.replace(/[[\]]/g, "");
          const url = appendRaycastImageSize(
            emoji.img_url,
            EMOJI_SIZE,
            EMOJI_SIZE,
          );
          return `![${alt}](${url})`;
        });

  return withEmojis.replace(
    MARKDOWN_IMAGE_PATTERN,
    (match, alt: string, url: string, title = "") => {
      const sizedUrl = appendRaycastImageSize(url, CONTENT_IMAGE_WIDTH);
      if (sizedUrl === url) return match;
      return `![${alt}](${sizedUrl}${title})`;
    },
  );
}

export function commentReactions(comment: CommentItem) {
  return comment.reactions_summary ?? comment.reactions ?? [];
}

export function commentFloorLabel(comment: CommentItem): string {
  const floor = comment.floor ?? comment.flat_floor;
  return typeof floor === "number" ? `${floor}楼` : "楼层未知";
}

export function commentDepthPrefix(depth: number): string {
  if (depth <= 0) return "";
  const capped = Math.min(depth, 4);
  const extra = depth > capped ? `+${depth - capped} ` : "";
  return `${"↳ ".repeat(capped)}${extra}`;
}

export function commentPreview(comment: CommentItem): string {
  if (comment.is_deleted) return "该评论已删除";

  const text = (comment.content ?? "")
    .replace(/!\[[^\]]*\]\([^)]*\)/g, "[图片]")
    .replace(/[#>*_`~]/g, " ")
    .replace(/\s+/g, " ")
    .trim();

  if (!text) return "（空评论）";
  return text.length > 90 ? `${text.slice(0, 89)}…` : text;
}

export function commentParentPreview(comment: CommentItem): string | undefined {
  const parent = comment.parent;
  if (!parent) return undefined;

  const author = parent.author?.username ?? "匿名";
  if (parent.is_deleted) return `${author}：该评论已删除`;

  const text = (parent.content ?? "").replace(/\s+/g, " ").trim();
  if (!text) return author;
  return `${author}：${text.length > 48 ? `${text.slice(0, 47)}…` : text}`;
}

export function commentReactionSummary(comment: CommentItem): string {
  const reactions = commentReactions(comment);
  if (reactions.length === 0) return "无";

  return reactions
    .map((reaction) => {
      const count =
        typeof reaction.count === "number" ? ` ${reaction.count}` : "";
      return `${reaction.emoji ?? "•"}${count}`;
    })
    .join(" · ");
}

const HTML_ESCAPES: Record<string, string> = {
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
  "'": "&#39;",
};

const AVATAR_COLORS = [
  "#59c7bb",
  "#2e8c82",
  "#e57373",
  "#f06292",
  "#ba68c8",
  "#9575cd",
  "#7986cb",
  "#64b5f6",
  "#4fc3f7",
  "#4db6ac",
  "#81c784",
  "#ffb74d",
  "#ff8a65",
  "#a1887f",
];

export function escapeHtml(value: string): string {
  return value.replace(
    /[&<>"']/g,
    (character) => HTML_ESCAPES[character] ?? character,
  );
}

function hashString(value: string): number {
  let hash = 0;
  for (let index = 0; index < value.length; index++) {
    hash = (hash * 31 + value.charCodeAt(index)) >>> 0;
  }
  return hash;
}

function fallbackAvatarUrl(username: string): string {
  const initial = Array.from(username.trim())[0]?.toUpperCase() ?? "?";
  const color =
    AVATAR_COLORS[hashString(username || "anonymous") % AVATAR_COLORS.length];
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24"><circle cx="12" cy="12" r="12" fill="${color}"/><text x="12" y="16.5" text-anchor="middle" font-family="-apple-system,BlinkMacSystemFont,sans-serif" font-size="12" font-weight="600" fill="#fff">${escapeHtml(initial)}</text></svg>`;
  return `data:image/svg+xml,${encodeURIComponent(svg)}`;
}

export function renderAvatar(
  author: { username?: string; avatar_url?: string | null } | null | undefined,
  size = 20,
): string {
  if (!author) return "👤";

  const source = author.avatar_url || fallbackAvatarUrl(author.username ?? "");
  return `<img src="${escapeHtml(source)}" width="${size}" height="${size}" alt="" align="absmiddle" style="width:${size}px;height:${size}px;border-radius:50%;object-fit:cover;" />`;
}

export function renderReactionPills(
  reactions: CommentReaction[] | null | undefined,
): string {
  if (!reactions?.length) return "";

  return reactions
    .map((reaction) => {
      const emoji = reaction.emoji ?? "•";
      const count =
        typeof reaction.count === "number" ? ` ${reaction.count}` : "";
      return `\`${emoji}${count}\``;
    })
    .join(" ");
}

export function renderReactionBar(
  reactions: CommentReaction[] | null | undefined,
): string {
  const pills = renderReactionPills(reactions);
  return `☺ ${pills || "`表态`"}`;
}
