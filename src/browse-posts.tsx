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
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { AboutView } from "./components/about";
import { PostDetailView } from "./components/post-detail";
import { ProfileView } from "./components/profile";
import {
  type PostSummary,
  type PostsPage,
  describeError,
  getHotPosts,
  getLatestPosts,
  searchPosts,
} from "./lib/api";
import { getCachedAvatar, loadCircularAvatars } from "./lib/avatars";
import { SITE_URL } from "./lib/constants";
import { authorLabel, formatRelativeTime, postUrl } from "./lib/format";
import { UI } from "./lib/strings";
import { type AuthState, useAuth } from "./lib/use-auth";

type Feed = "latest" | "hot-24h" | "hot-7d";

const PAGE_SIZE = 20;
const SEARCH_PAGE_SIZE = 50;
const SEARCH_DEBOUNCE_MS = 500;
const TABULAR_DIGIT_ZERO = 0x1d7e2;
const COUNT_PADDING = "\u2002";

const FEED_OPTIONS: Array<{
  value: Feed;
  title: string;
  icon: Icon;
}> = [
  { value: "latest", title: UI.browse.feedLatest, icon: Icon.Clock },
  { value: "hot-24h", title: UI.browse.feedHot24h, icon: Icon.Globe },
  { value: "hot-7d", title: UI.browse.feedHot7d, icon: Icon.Globe },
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

function postIcon(post: PostSummary, avatarSources: Record<string, string>) {
  const avatarUrl = post.author?.avatar_url;
  if (!avatarUrl) return post.author ? Icon.Person : Icon.EyeDisabled;
  const source = avatarSources[avatarUrl] ?? getCachedAvatar(avatarUrl);
  return {
    source: source ?? avatarUrl,
    mask: Image.Mask.Circle,
    fallback: Icon.Person,
  };
}

function postSubtitle(post: PostSummary): string {
  return [
    authorLabel(post.author),
    post.node?.name ?? UI.common.unknownNode,
    formatRelativeTime(post.created_at),
  ].join(" · ");
}

function toTabularDigits(value: string): string {
  return value.replace(/\d/g, (digit) =>
    String.fromCodePoint(TABULAR_DIGIT_ZERO + Number(digit)),
  );
}

function formatCount(value: number, width: number): string {
  const count = Math.max(0, Math.trunc(value));
  return toTabularDigits(String(count).padEnd(width, COUNT_PADDING));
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
  const [avatarSources, setAvatarSources] = useState<Record<string, string>>(
    {},
  );

  const avatarUrls = useMemo(
    () => [
      ...new Set(
        posts
          .map((post) => post.author?.avatar_url)
          .filter((url): url is string => Boolean(url)),
      ),
    ],
    [posts],
  );

  const countColumnWidth = useMemo(() => {
    const maxCount = posts.reduce(
      (maximum, post) =>
        Math.max(maximum, post.comment_count ?? 0, post.views ?? 0),
      0,
    );
    return Math.max(3, String(maxCount).length);
  }, [posts]);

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

  useEffect(() => {
    if (avatarUrls.length === 0) return;

    const controller = new AbortController();
    let cancelled = false;
    loadCircularAvatars(avatarUrls, controller.signal)
      .then((loaded) => {
        if (cancelled || Object.keys(loaded).length === 0) return;
        setAvatarSources((previous) => ({ ...previous, ...loaded }));
      })
      .catch(() => undefined);

    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [avatarUrls]);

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
          title: UI.browse.loadMoreFailed,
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
  const listIsLoading = isShortQuery ? false : isLoading || isSearchPending;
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
      searchBarPlaceholder={UI.browse.searchPlaceholder}
      searchBarAccessory={
        isFeedMode ? (
          <List.Dropdown
            tooltip={UI.browse.sortTooltip}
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
          title={UI.browse.queryTooShortTitle}
          description={UI.browse.queryTooShortDescription}
        />
      ) : listIsLoading && visiblePosts.length === 0 ? (
        <List.EmptyView
          icon={Icon.Clock}
          title={isFeedMode ? UI.browse.loadingFeed : UI.browse.loadingSearch}
        />
      ) : visibleError ? (
        <List.EmptyView
          icon={Icon.XMarkCircle}
          title={UI.browse.loadFailed}
          description={visibleError}
          actions={
            <ActionPanel>
              <Action
                title={UI.common.retry}
                icon={Icon.ArrowClockwise}
                shortcut={Keyboard.Shortcut.Common.Refresh}
                onAction={refresh}
              />
              <Action.OpenInBrowser
                title={UI.common.openOn2Libra}
                url={SITE_URL}
                icon={Icon.Globe}
              />
              <Action.Push
                title={UI.common.about}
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
          title={isFeedMode ? UI.browse.noPosts : UI.browse.noSearchResults}
          description={
            isFeedMode
              ? UI.browse.noPostsDescription
              : UI.browse.noSearchResultsDescription(inputQuery)
          }
          actions={
            <ActionPanel>
              <Action
                title={UI.common.refresh}
                icon={Icon.ArrowClockwise}
                shortcut={Keyboard.Shortcut.Common.Refresh}
                onAction={refresh}
              />
              <Action.Push
                title={UI.common.about}
                icon={Icon.Info}
                target={<AboutView />}
              />
              <AccountSection auth={auth} />
            </ActionPanel>
          }
        />
      ) : (
        <>
          {visiblePosts.map((post, postIndex) => (
            <List.Item
              key={post.short_id}
              id={post.short_id}
              icon={postIcon(post, avatarSources)}
              title={post.title?.trim() || UI.common.untitled}
              subtitle={postSubtitle(post)}
              keywords={postKeywords(post)}
              accessories={[
                ...(post.is_pinned
                  ? [{ icon: Icon.Pin, tooltip: UI.common.pinned }]
                  : []),
                {
                  icon: Icon.SpeechBubble,
                  text: formatCount(post.comment_count ?? 0, countColumnWidth),
                  tooltip: UI.common.comments,
                },
                ...(typeof post.views === "number"
                  ? [
                      {
                        icon: Icon.Eye,
                        text: formatCount(post.views, countColumnWidth),
                        tooltip: UI.common.views,
                      },
                    ]
                  : []),
              ]}
              actions={
                <PostActions
                  post={post}
                  posts={visiblePosts}
                  postIndex={postIndex}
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
              title={UI.browse.loadingMore}
            />
          ) : null}
        </>
      )}
    </List>
  );
}

function PostActions({
  post,
  posts,
  postIndex,
  hasMore,
  onLoadMore,
  onRefresh,
  auth,
}: {
  post: PostSummary;
  posts: PostSummary[];
  postIndex: number;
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
          title={UI.browse.viewDetails}
          icon={Icon.Eye}
          target={
            <PostDetailView
              auth={auth}
              shortId={post.short_id}
              summary={post}
              posts={posts}
              postIndex={postIndex}
            />
          }
        />
        <Action.OpenInBrowser
          title={UI.common.openOn2Libra}
          url={url}
          icon={Icon.Globe}
        />
        <Action.CopyToClipboard
          title={UI.common.copyLink}
          content={url}
          icon={Icon.Link}
        />
      </ActionPanel.Section>
      <ActionPanel.Section>
        {hasMore ? (
          <Action
            title={UI.browse.loadMore}
            icon={Icon.ArrowDown}
            onAction={onLoadMore}
          />
        ) : null}
        <Action
          title={UI.common.refresh}
          icon={Icon.ArrowClockwise}
          shortcut={Keyboard.Shortcut.Common.Refresh}
          onAction={onRefresh}
        />
        <Action.Push
          title={UI.common.about}
          icon={Icon.Info}
          target={<AboutView />}
        />
      </ActionPanel.Section>
      <AccountSection auth={auth} />
    </ActionPanel>
  );
}

function AccountSection({ auth }: { auth: AuthState }) {
  const isChecking = auth.isChecking && !auth.user;

  return (
    <ActionPanel.Section title={UI.browse.accountSection}>
      {auth.user ? (
        <>
          <Action.Push
            title={UI.browse.viewProfile}
            icon={Icon.Person}
            target={<ProfileView auth={auth} />}
          />
          <Action.OpenInBrowser
            title={`@${auth.user.username}`}
            url={`${SITE_URL}/user/${encodeURIComponent(auth.user.username)}/about`}
            icon={Icon.Person}
          />
          <Action
            title={UI.browse.signOut}
            icon={{ source: Icon.Logout, tintColor: Color.Red }}
            style={Action.Style.Destructive}
            onAction={auth.logout}
          />
        </>
      ) : (
        <Action
          title={
            auth.isLoggingIn
              ? UI.browse.waitingForAuthorization
              : isChecking
                ? UI.browse.checkingSignIn
                : UI.browse.signIn
          }
          icon={isChecking ? Icon.Clock : Icon.Key}
          onAction={auth.login}
        />
      )}
    </ActionPanel.Section>
  );
}
