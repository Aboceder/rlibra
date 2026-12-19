import {
  Action,
  ActionPanel,
  Color,
  Icon,
  Image,
  Keyboard,
  List,
  showToast,
  Toast,
} from "@raycast/api";
import { useCallback, useEffect, useRef, useState } from "react";

import { AboutView } from "./components/about";
import { PostDetailView } from "./components/post-detail";
import {
  type PostSummary,
  type PostsPage,
  describeError,
  getHotPosts,
  getLatestPosts,
  searchPosts,
} from "./lib/api";
import { SITE_URL } from "./lib/constants";
import { authorLabel, postUrl } from "./lib/format";
import { type AuthState, useAuth } from "./lib/use-auth";

type Feed = "latest" | "hot-24h" | "hot-7d";

const PAGE_SIZE = 20;
const SEARCH_PAGE_SIZE = 50;
const SEARCH_DEBOUNCE_MS = 500;

const FEED_OPTIONS: Array<{
  value: Feed;
  title: string;
  icon: Icon;
}> = [
  { value: "latest", title: "最新", icon: Icon.Clock },
  { value: "hot-24h", title: "24 小时热门", icon: Icon.Globe },
  { value: "hot-7d", title: "7 天热门", icon: Icon.Globe },
];

function isAbortError(error: unknown): boolean {
  return error instanceof Error && error.name === "AbortError";
}

function fetchPage(
  feed: Feed,
  page: number,
  signal?: AbortSignal,
): Promise<PostsPage> {
  if (feed === "latest") {
    return getLatestPosts(page, PAGE_SIZE, signal);
  }
  return getHotPosts(
    page,
    PAGE_SIZE,
    feed === "hot-24h" ? "24h" : "7d",
    signal,
  );
}

function postKeywords(post: PostSummary): string[] {
  return [
    post.author?.username,
    post.node?.name,
    post.node?.slug,
    ...(post.tags ?? []).map((tag) => tag.name),
  ].filter((value): value is string => Boolean(value));
}

function postIcon(post: PostSummary) {
  const avatarUrl = post.author?.avatar_url;
  if (!avatarUrl) return post.author ? Icon.Person : Icon.EyeDisabled;
  return {
    source: avatarUrl,
    mask: Image.Mask.Circle,
    fallback: Icon.Person,
  };
}

export default function BrowsePostsCommand() {
  const auth = useAuth();
  const [feed, setFeed] = useState<Feed>("latest");
  const [searchText, setSearchText] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [posts, setPosts] = useState<PostSummary[]>([]);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [total, setTotal] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [isLoadingMore, setIsLoadingMore] = useState(false);
  const [error, setError] = useState<string>();
  const [reloadKey, setReloadKey] = useState(0);
  const latestRequest = useRef(0);
  const [selectedItemId, setSelectedItemId] = useState<string>();
  const selectedItemIdRef = useRef<string | undefined>(undefined);

  const inputQuery = searchText.trim();
  const isFeedMode = inputQuery.length === 0;
  const isShortQuery = inputQuery.length === 1;
  const isSearchPending =
    inputQuery.length >= 2 && debouncedQuery !== inputQuery;
  const isSearchMode = inputQuery.length >= 2 && debouncedQuery === inputQuery;

  useEffect(() => {
    const query = searchText.trim();
    if (query.length < 2) {
      setDebouncedQuery("");
      return;
    }
    const timer = setTimeout(
      () => setDebouncedQuery(query),
      SEARCH_DEBOUNCE_MS,
    );
    return () => clearTimeout(timer);
  }, [searchText]);

  const loadFirstPage = useCallback(
    (
      request: (signal: AbortSignal) => Promise<PostsPage>,
      controller: AbortController,
      requestId: number,
    ) => {
      selectedItemIdRef.current = undefined;
      setSelectedItemId(undefined);
      setIsLoading(true);
      setIsLoadingMore(false);
      setError(undefined);
      setPosts([]);
      setPage(1);
      setTotalPages(1);
      setTotal(0);

      request(controller.signal)
        .then((result) => {
          if (requestId !== latestRequest.current) return;
          setPosts(result.posts ?? []);
          setPage(result.page ?? 1);
          setTotalPages(result.total_pages ?? 1);
          setTotal(result.total ?? result.posts?.length ?? 0);
        })
        .catch((reason: unknown) => {
          if (
            controller.signal.aborted ||
            requestId !== latestRequest.current
          ) {
            return;
          }
          setError(describeError(reason));
        })
        .finally(() => {
          if (requestId === latestRequest.current) setIsLoading(false);
        });
    },
    [],
  );

  useEffect(() => {
    if (!isFeedMode) return;

    const controller = new AbortController();
    const requestId = ++latestRequest.current;

    loadFirstPage(
      (signal) => fetchPage(feed, 1, signal),
      controller,
      requestId,
    );

    return () => controller.abort();
  }, [feed, isFeedMode, loadFirstPage, reloadKey]);

  useEffect(() => {
    if (!isSearchMode) return;

    const controller = new AbortController();
    const requestId = ++latestRequest.current;

    loadFirstPage(
      (signal) => searchPosts(debouncedQuery, 1, SEARCH_PAGE_SIZE, signal),
      controller,
      requestId,
    );

    return () => controller.abort();
  }, [debouncedQuery, isSearchMode, loadFirstPage, reloadKey]);

  const refresh = useCallback(() => {
    setReloadKey((value) => value + 1);
  }, []);

  const loadMore = useCallback(async () => {
    if (isLoading || isLoadingMore || page >= totalPages) return;
    if (!isFeedMode && !isSearchMode) return;

    const requestId = latestRequest.current;
    const nextPage = page + 1;
    setIsLoadingMore(true);

    try {
      const result = isSearchMode
        ? await searchPosts(debouncedQuery, nextPage, SEARCH_PAGE_SIZE)
        : await fetchPage(feed, nextPage);
      if (requestId !== latestRequest.current) return;

      const nextPosts = result.posts ?? [];
      const existingIds = new Set(posts.map((post) => post.short_id));
      const newPosts = nextPosts.filter(
        (post) => !existingIds.has(post.short_id),
      );

      setPosts((previous) => {
        const seen = new Set(previous.map((post) => post.short_id));
        return [
          ...previous,
          ...nextPosts.filter((post) => !seen.has(post.short_id)),
        ];
      });
      if (selectedItemIdRef.current === "loading-more") {
        const nextSelectedId =
          newPosts[0]?.short_id ?? posts[posts.length - 1]?.short_id;
        selectedItemIdRef.current = nextSelectedId;
        setSelectedItemId(nextSelectedId);
      }
      setPage(result.page ?? nextPage);
      setTotalPages(result.total_pages ?? totalPages);
      setTotal(result.total ?? total);
    } catch (reason) {
      if (requestId !== latestRequest.current) return;
      if (selectedItemIdRef.current === "loading-more") {
        const nextSelectedId = posts[posts.length - 1]?.short_id;
        selectedItemIdRef.current = nextSelectedId;
        setSelectedItemId(nextSelectedId);
      }
      if (!isAbortError(reason)) {
        void showToast({
          style: Toast.Style.Failure,
          title: "加载更多失败",
          message: describeError(reason),
        });
      }
    } finally {
      if (requestId === latestRequest.current) setIsLoadingMore(false);
    }
  }, [
    debouncedQuery,
    feed,
    isFeedMode,
    isLoading,
    isLoadingMore,
    isSearchMode,
    page,
    posts,
    total,
    totalPages,
  ]);

  const hasMore = page < totalPages;
  const visiblePosts = isShortQuery || isSearchPending ? [] : posts;
  const visibleError = isShortQuery || isSearchPending ? undefined : error;
  const listIsLoading = isShortQuery
    ? false
    : isLoading || isLoadingMore || isSearchPending;
  const lastPostId = visiblePosts.at(-1)?.short_id;

  const handleSelectionChange = useCallback(
    (id: string | null) => {
      const nextId = id ?? undefined;
      selectedItemIdRef.current = nextId;
      setSelectedItemId(nextId);
      if (
        nextId &&
        nextId === lastPostId &&
        hasMore &&
        !isLoading &&
        !isLoadingMore
      ) {
        void loadMore();
      }
    },
    [hasMore, isLoading, isLoadingMore, lastPostId, loadMore],
  );

  return (
    <List
      isLoading={listIsLoading}
      filtering={false}
      searchText={searchText}
      onSearchTextChange={setSearchText}
      selectedItemId={selectedItemId}
      onSelectionChange={handleSelectionChange}
      navigationTitle={
        auth.user
          ? auth.user.username
          : isFeedMode
            ? "2Libra 帖子"
            : "2Libra 搜索"
      }
      searchBarPlaceholder="搜索全站帖子（至少 2 个字符）…"
      searchBarAccessory={
        isFeedMode ? (
          <List.Dropdown
            tooltip="帖子排序"
            value={feed}
            onChange={(value) => setFeed(value as Feed)}
          >
            {FEED_OPTIONS.map((option) => (
              <List.Dropdown.Item
                key={option.value}
                value={option.value}
                title={option.title}
                icon={option.icon}
              />
            ))}
          </List.Dropdown>
        ) : null
      }
    >
      {isShortQuery ? (
        <List.EmptyView
          icon={Icon.MagnifyingGlass}
          title="至少输入 2 个字符"
          description="2Libra 全站搜索要求关键词至少 2 个字符"
        />
      ) : listIsLoading && visiblePosts.length === 0 ? (
        <List.EmptyView
          icon={Icon.Clock}
          title={isFeedMode ? "正在加载帖子…" : "正在搜索帖子…"}
        />
      ) : visibleError ? (
        <List.EmptyView
          icon={Icon.XMarkCircle}
          title="加载失败"
          description={visibleError}
          actions={
            <ActionPanel>
              <Action
                title="重试"
                icon={Icon.ArrowClockwise}
                shortcut={Keyboard.Shortcut.Common.Refresh}
                onAction={refresh}
              />
              <Action.OpenInBrowser
                title="打开 2Libra"
                url={SITE_URL}
                icon={Icon.Globe}
              />
              <Action.Push
                title="关于"
                icon={Icon.Info}
                target={<AboutView />}
              />
              <AccountSection auth={auth} />
            </ActionPanel>
          }
        />
      ) : visiblePosts.length === 0 ? (
        <List.EmptyView
          icon={Icon.Document}
          title={isFeedMode ? "暂无帖子" : "没有找到相关帖子"}
          description={
            isFeedMode
              ? "当前排序下没有可显示的公开帖子"
              : `没有找到包含“${inputQuery}”的公开帖子`
          }
          actions={
            <ActionPanel>
              <Action
                title="刷新"
                icon={Icon.ArrowClockwise}
                shortcut={Keyboard.Shortcut.Common.Refresh}
                onAction={refresh}
              />
              <Action.Push
                title="关于"
                icon={Icon.Info}
                target={<AboutView />}
              />
              <AccountSection auth={auth} />
            </ActionPanel>
          }
        />
      ) : (
        <>
          {visiblePosts.map((post) => (
            <List.Item
              key={post.short_id}
              id={post.short_id}
              icon={postIcon(post)}
              title={post.title?.trim() || "（无标题）"}
              subtitle={`${authorLabel(post.author)} · ${post.node?.name ?? "未知节点"}`}
              keywords={postKeywords(post)}
              accessories={[
                ...(post.is_pinned
                  ? [{ icon: Icon.Pin, tooltip: "置顶" }]
                  : []),
                {
                  icon: Icon.SpeechBubble,
                  text: String(post.comment_count ?? 0),
                  tooltip: "评论",
                },
                ...(typeof post.views === "number"
                  ? [
                      {
                        icon: Icon.Eye,
                        text: String(post.views),
                        tooltip: "浏览",
                      },
                    ]
                  : []),
              ]}
              actions={
                <PostActions
                  post={post}
                  hasMore={hasMore}
                  onLoadMore={loadMore}
                  onRefresh={refresh}
                  auth={auth}
                />
              }
            />
          ))}
          {isLoadingMore ? (
            <List.Item
              key="loading-more"
              id="loading-more"
              icon={Icon.CircleProgress}
              title="正在加载更多"
            />
          ) : null}
        </>
      )}
    </List>
  );
}

function PostActions({
  post,
  hasMore,
  onLoadMore,
  onRefresh,
  auth,
}: {
  post: PostSummary;
  hasMore: boolean;
  onLoadMore: () => void;
  onRefresh: () => void;
  auth: AuthState;
}) {
  const url = postUrl(post);

  return (
    <ActionPanel>
      <ActionPanel.Section>
        <Action.Push
          title="查看详情"
          icon={Icon.Eye}
          target={
            <PostDetailView
              auth={auth}
              shortId={post.short_id}
              summary={post}
            />
          }
        />
        <Action.OpenInBrowser
          title="在 2Libra 打开"
          url={url}
          icon={Icon.Globe}
        />
        <Action.CopyToClipboard
          title="复制链接"
          content={url}
          icon={Icon.Link}
        />
      </ActionPanel.Section>
      <ActionPanel.Section>
        {hasMore ? (
          <Action
            title="加载更多"
            icon={Icon.ArrowDown}
            onAction={onLoadMore}
          />
        ) : null}
        <Action
          title="刷新"
          icon={Icon.ArrowClockwise}
          shortcut={Keyboard.Shortcut.Common.Refresh}
          onAction={onRefresh}
        />
        <Action.Push title="关于" icon={Icon.Info} target={<AboutView />} />
      </ActionPanel.Section>
      <AccountSection auth={auth} />
    </ActionPanel>
  );
}

function AccountSection({ auth }: { auth: AuthState }) {
  const isChecking = auth.isChecking && !auth.user;

  return (
    <ActionPanel.Section title="账号">
      {auth.user ? (
        <>
          <Action.OpenInBrowser
            title={`@${auth.user.username}`}
            url={`${SITE_URL}/user/${encodeURIComponent(auth.user.username)}/about`}
            icon={Icon.Person}
          />
          <Action
            title="退出登录"
            icon={{ source: Icon.Logout, tintColor: Color.Red }}
            style={Action.Style.Destructive}
            onAction={auth.logout}
          />
        </>
      ) : (
        <Action
          title={
            auth.isLoggingIn
              ? "等待 2Libra 授权…"
              : isChecking
                ? "正在检查登录状态…"
                : "登录 2Libra"
          }
          icon={isChecking ? Icon.Clock : Icon.Key}
          onAction={auth.login}
        />
      )}
    </ActionPanel.Section>
  );
}
