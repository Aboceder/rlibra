import {
  AuthExpiredError,
  getValidAccessToken,
  logout,
  refreshAccessToken,
} from "./auth";
import { ApiError, parseEnvelope } from "./envelope";
import { isAbortError, requestHttp } from "./http";

export { ApiError } from "./envelope";

const API_BASE = "https://2libra.com/api/v1";

export type HotPeriod = "24h" | "7d";

export interface BadgeInfo {
  id?: string;
  code?: string;
  name?: string;
  description?: string;
  icon_url?: string;
  icon_url_large?: string;
}

export interface EquippedBadge {
  id?: string;
  user_id?: string;
  badge_id?: string;
  badge?: BadgeInfo;
  equipped_at?: string;
  status?: { text?: string; updated_at?: number } | null;
}

export interface PostAuthor {
  id: string;
  username: string;
  avatar_url: string | null;
  level?: number;
  is_pro?: boolean;
  role?: string;
  equipped_badges?: EquippedBadge[];
}

export interface PostNode {
  id: string;
  slug: string;
  name: string;
}

export interface PostTag {
  name: string;
}

export interface PostSummary {
  id: string;
  short_id: string;
  title: string;
  type?: string;
  is_pinned?: boolean;
  comment_count: number;
  views?: number;
  created_at: string;
  updated_at?: string;
  author: PostAuthor | null;
  node: PostNode;
  tags?: PostTag[];
}

export interface AccessGuard {
  type: "login" | "level" | "attribute" | "guardian" | string;
  level?: number;
  attr?: string;
  passed: boolean;
}

export interface PostDetail extends PostSummary {
  content: string;
  content_html?: string;
  comments_closed?: boolean;
  access_guard?: AccessGuard | null;
  postscripts?: unknown[];
  reactions_summary?: CommentReaction[];
}

export interface PostsPage {
  posts: PostSummary[];
  total: number;
  page: number;
  limit: number;
  total_pages: number;
}

export interface CommentAuthor {
  id: string;
  username: string;
  avatar_url?: string | null;
  level?: number;
  is_pro?: boolean;
  role?: string;
  equipped_badges?: EquippedBadge[];
}

export interface CommentReaction {
  emoji?: string;
  count?: number;
  mine?: boolean;
}

export interface CommentParent {
  id: string;
  content?: string;
  author?: CommentAuthor | null;
  floor?: number | null;
  flat_floor?: number | null;
  is_deleted?: boolean;
}

export interface CommentItem {
  id: string;
  content: string;
  author: CommentAuthor | null;
  alias_id?: string | null;
  parent_id?: string | null;
  parent?: CommentParent | null;
  children?: CommentItem[] | null;
  floor?: number | null;
  flat_floor?: number | null;
  is_deleted?: boolean;
  bookmark_count?: number;
  created_at: string;
  updated_at?: string;
  status?: string;
  reactions?: CommentReaction[];
  reactions_summary?: CommentReaction[];
  my_bookmarked?: boolean;
  violation_pending?: boolean;
}

export interface RepliesPage {
  items: CommentItem[];
  pinned_comments?: CommentItem[];
  pinned?: CommentItem[];
  pinned_comment_ids?: string[];
  total: number;
  page: number;
  limit: number;
  total_pages: number;
}

export interface Emoji {
  id: string;
  code: string;
  name: string;
  img_url: string;
  names?: string[];
  keywords?: string[];
}

type AuthMode = "none" | "optional" | "required";

interface RequestOptions {
  signal?: AbortSignal;
  auth?: AuthMode;
}

async function fetchApi<T>(
  url: string,
  signal: AbortSignal | undefined,
  token?: string,
): Promise<T> {
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = `Bearer ${token}`;

  return requestHttp<T>(url, { method: "GET", headers, signal }, (response) =>
    parseEnvelope<T>(response),
  );
}

async function request<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const url = `${API_BASE}${path}`;
  const authMode = options.auth ?? "optional";
  let token: string | undefined;

  if (authMode !== "none") {
    token = await getValidAccessToken();
  }

  if (authMode === "required" && !token) {
    throw new ApiError("请先登录 2Libra", 401, "unauthorized");
  }

  try {
    return await fetchApi<T>(url, options.signal, token);
  } catch (error) {
    if (options.signal?.aborted || isAbortError(error)) throw error;
    if (!token) throw error;

    if (error instanceof ApiError && error.status === 401) {
      const refreshedToken = await refreshAccessToken();

      try {
        return await fetchApi<T>(url, options.signal, refreshedToken);
      } catch (retryError) {
        if (retryError instanceof ApiError && retryError.status === 401) {
          await logout();
          throw new AuthExpiredError();
        }
        if (
          retryError instanceof ApiError &&
          retryError.status === 403 &&
          retryError.code === "insufficient_scope" &&
          authMode === "optional"
        ) {
          return fetchApi<T>(url, options.signal);
        }
        throw retryError;
      }
    }

    if (
      error instanceof ApiError &&
      error.status === 403 &&
      error.code === "insufficient_scope" &&
      authMode === "optional"
    ) {
      return fetchApi<T>(url, options.signal);
    }

    throw error;
  }
}

export async function getLatestPosts(
  page = 1,
  limit = 20,
  signal?: AbortSignal,
): Promise<PostsPage> {
  const params = new URLSearchParams({
    page: String(page),
    limit: String(limit),
  });
  const result = await request<PostsPage | null>(
    `/topics/latest?${params.toString()}`,
    { signal },
  );
  if (!result || !Array.isArray(result.posts)) {
    throw new ApiError("帖子列表响应格式不符合预期", 0);
  }
  return result;
}

export async function getHotPosts(
  page = 1,
  limit = 20,
  period: HotPeriod = "24h",
  signal?: AbortSignal,
): Promise<PostsPage> {
  const params = new URLSearchParams({
    page: String(page),
    limit: String(limit),
    period,
  });
  const result = await request<PostsPage | null>(
    `/topics/hot?${params.toString()}`,
    { signal },
  );
  if (!result || !Array.isArray(result.posts)) {
    throw new ApiError("帖子列表响应格式不符合预期", 0);
  }
  return result;
}

export async function searchPosts(
  query: string,
  page = 1,
  limit = 20,
  signal?: AbortSignal,
): Promise<PostsPage> {
  const params = new URLSearchParams({
    q: query,
    type: "posts",
    page: String(page),
    limit: String(limit),
  });
  const result = await request<PostsPage | null>(
    `/search?${params.toString()}`,
    { signal },
  );
  if (!result || !Array.isArray(result.posts)) {
    throw new ApiError("搜索结果响应格式不符合预期", 0);
  }
  return result;
}

export async function getPost(
  shortId: string,
  signal?: AbortSignal,
): Promise<PostDetail> {
  const post = await request<PostDetail | null>(
    `/topics/${encodeURIComponent(shortId)}`,
    { signal },
  );
  if (!post) {
    throw new ApiError("帖子不存在或不可见", 404, "not_found");
  }
  return post;
}

export async function getReplies(
  shortId: string,
  page = 1,
  limit = 30,
  signal?: AbortSignal,
): Promise<RepliesPage> {
  const params = new URLSearchParams({
    page: String(page),
    limit: String(limit),
  });
  const result = await request<RepliesPage | null>(
    `/topics/${encodeURIComponent(shortId)}/replies?${params.toString()}`,
    { signal },
  );
  if (!result) {
    throw new ApiError("评论不存在或当前不可见", 404, "not_found");
  }
  if (!Array.isArray(result.items)) {
    throw new ApiError("评论响应格式不符合预期", 0);
  }
  return result;
}

export async function getEmojis(signal?: AbortSignal): Promise<Emoji[]> {
  const emojis = await request<Emoji[] | null>("/emojis", {
    signal,
    auth: "none",
  });
  if (!Array.isArray(emojis)) {
    throw new ApiError("表情映射响应格式不符合预期", 0);
  }
  return emojis;
}

export function describeError(error: unknown): string {
  if (error instanceof ApiError) {
    const details = [
      error.code,
      error.field ? `field=${error.field}` : undefined,
      error.requiredScope?.length
        ? `required_scope=${error.requiredScope.join(",")}`
        : undefined,
    ].filter(Boolean);
    return details.length
      ? `${error.message}（${details.join("，")}）`
      : error.message;
  }
  if (error instanceof Error) return error.message;
  return "发生未知错误";
}
