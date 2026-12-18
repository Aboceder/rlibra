import { request as httpsRequest } from "node:https";

import { detectProxyUrl, requestViaProxy } from "./proxy";

const API_BASE = "https://2libra.com/api/v1";
const REQUEST_TIMEOUT_MS = 10_000;
const RETRY_DELAY_MS = 300;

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

interface ApiEnvelope<T> {
  c: number;
  m?: string;
  d: T;
  t?: number;
  code?: string;
  field?: string;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code?: string;
  readonly field?: string;
  readonly retryViaProxy: boolean;

  constructor(
    message: string,
    status: number,
    code?: string,
    field?: string,
    retryViaProxy = false,
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.field = field;
    this.retryViaProxy = retryViaProxy;
  }
}

function isEnvelope<T>(value: unknown): value is ApiEnvelope<T> {
  return (
    typeof value === "object" && value !== null && "c" in value && "d" in value
  );
}

interface DirectResponse {
  status: number;
  contentType: string;
  body: string;
}

function createAbortError(): Error {
  const error = new Error("请求已取消");
  error.name = "AbortError";
  return error;
}

function isAbortError(error: unknown): boolean {
  return error instanceof Error && error.name === "AbortError";
}

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function requestOnce(
  url: string,
  signal?: AbortSignal,
): Promise<DirectResponse> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(createAbortError());
      return;
    }

    let settled = false;

    const cleanup = () => {
      signal?.removeEventListener("abort", onAbort);
    };
    const finish = (callback: () => void) => {
      if (settled) return;
      settled = true;
      cleanup();
      callback();
    };
    const fail = (error: unknown) => finish(() => reject(error));

    const req = httpsRequest(
      url,
      {
        method: "GET",
        headers: {
          Accept: "application/json",
          "User-Agent": "ThreadReader/1.0",
        },
      },
      (response) => {
        const chunks: Buffer[] = [];
        response.on("data", (chunk: Buffer | string) => {
          chunks.push(typeof chunk === "string" ? Buffer.from(chunk) : chunk);
        });
        response.on("aborted", () => fail(new Error("响应被中断")));
        response.on("error", fail);
        response.on("end", () => {
          finish(() =>
            resolve({
              status: response.statusCode ?? 0,
              contentType: String(response.headers["content-type"] ?? ""),
              body: Buffer.concat(chunks).toString("utf8"),
            }),
          );
        });
      },
    );

    function onAbort() {
      req.destroy(createAbortError());
    }

    req.on("error", fail);
    signal?.addEventListener("abort", onAbort, { once: true });
    if (signal?.aborted) onAbort();

    req.setTimeout(REQUEST_TIMEOUT_MS, () => {
      const error = new Error("请求超时");
      error.name = "TimeoutError";
      req.destroy(error);
    });

    req.end();
  });
}

function parseResponse<T>(response: DirectResponse): ApiEnvelope<T> {
  let payload: unknown;

  try {
    payload = JSON.parse(response.body);
  } catch {
    if (response.contentType.includes("text/html")) {
      throw new ApiError(
        `2Libra 返回了 HTML 页面（HTTP ${response.status}），请关闭代理或稍后重试`,
        response.status,
        undefined,
        undefined,
        true,
      );
    }
    if (!response.body.trim()) {
      throw new ApiError(
        `服务端返回了空响应（HTTP ${response.status}）`,
        response.status,
        undefined,
        undefined,
        true,
      );
    }
    throw new ApiError(
      `服务端返回了无法解析的响应（HTTP ${response.status}）`,
      response.status,
      undefined,
      undefined,
      true,
    );
  }

  if (!isEnvelope<T>(payload)) {
    throw new ApiError(
      "响应格式不符合 2Libra API 约定",
      response.status,
      undefined,
      undefined,
      true,
    );
  }

  return payload;
}

type Transport = "direct" | "proxy";

let preferredTransport: Transport | undefined;

function isHardApiError(error: unknown): boolean {
  if (!(error instanceof ApiError)) return false;
  if (error.retryViaProxy) return false;
  if (error.code) return error.status < 500;
  return error.status >= 400 && error.status < 500;
}

async function requestWithTransport<T>(
  url: string,
  transport: Transport,
  proxyUrl: string | undefined,
  signal?: AbortSignal,
): Promise<T> {
  const response =
    transport === "proxy" && proxyUrl
      ? await requestViaProxy(url, proxyUrl, signal)
      : await requestOnce(url, signal);
  const payload = parseResponse<T>(response);

  if (response.status < 200 || response.status >= 300 || payload.c !== 0) {
    throw new ApiError(
      payload.m || `请求失败（HTTP ${response.status}）`,
      response.status,
      payload.code,
      payload.field,
    );
  }

  return payload.d;
}

async function request<T>(path: string, signal?: AbortSignal): Promise<T> {
  const url = `${API_BASE}${path}`;
  const proxyUrl = detectProxyUrl();
  const primary: Transport =
    preferredTransport === "proxy" && proxyUrl ? "proxy" : "direct";
  const transports: Transport[] =
    primary === "proxy"
      ? ["proxy", "direct"]
      : proxyUrl
        ? ["direct", "proxy"]
        : ["direct"];
  let lastError: unknown;

  for (const transport of transports) {
    const attempts = transport === "direct" ? 2 : 1;

    for (let attempt = 0; attempt < attempts; attempt++) {
      try {
        const result = await requestWithTransport<T>(
          url,
          transport,
          proxyUrl,
          signal,
        );
        preferredTransport = transport;
        return result;
      } catch (error) {
        if (signal?.aborted || isAbortError(error)) throw error;
        lastError = error;

        if (isHardApiError(error)) throw error;
        if (error instanceof ApiError && error.retryViaProxy) break;
        if (
          proxyUrl &&
          transport === "direct" &&
          error instanceof Error &&
          error.name === "TimeoutError"
        ) {
          break;
        }
        if (attempt < attempts - 1) await delay(RETRY_DELAY_MS);
      }
    }
  }

  if (lastError instanceof ApiError) throw lastError;
  if (lastError instanceof Error && lastError.name === "TimeoutError") {
    throw new ApiError(
      proxyUrl
        ? "直连和代理请求均超时，请检查网络后重试"
        : "请求超时，请稍后重试",
      0,
    );
  }
  throw new ApiError(
    proxyUrl
      ? "直连和代理请求均失败，请检查网络或代理设置"
      : "网络请求失败，请检查网络连接后重试",
    0,
  );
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
    signal,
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
    signal,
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
    signal,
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
    signal,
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
    signal,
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
  const emojis = await request<Emoji[] | null>("/emojis", signal);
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
    ].filter(Boolean);
    return details.length
      ? `${error.message}（${details.join("，")}）`
      : error.message;
  }
  if (error instanceof Error) return error.message;
  return "发生未知错误";
}
