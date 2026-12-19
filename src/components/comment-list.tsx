import {
  Action,
  ActionPanel,
  Detail,
  Icon,
  Keyboard,
  showToast,
  Toast,
} from "@raycast/api";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import {
  type CommentItem,
  type Emoji,
  describeError,
  getReplies,
} from "../lib/api";
import { getCachedAvatar, loadCircularAvatars } from "../lib/avatars";
import { loadEmojis } from "../lib/emojis";
import {
  authorLabel,
  commentDepthPrefix,
  commentFloorLabel,
  commentReactions,
  commentRoleTags,
  formatDate,
  renderMention,
  renderAvatar,
  renderAuthorMarkdown,
  renderMarkdown,
  renderReactionBar,
} from "../lib/format";
import type { AuthState } from "../lib/use-auth";
import { UI } from "../lib/strings";
import { CommentInteractionsView } from "./comment-interactions";
import { FullscreenLoadingView } from "./fullscreen-loading";

const PAGE_LIMIT = 100;
const MAX_VISIBLE_LEVELS = 3;
const MARKDOWN_BLOCK_START =
  /^(?:#{1,6}(?:\s|$)|[-*+]\s|\d+\.\s|>|```|~~~|(?:\*{3,}|_{3,}|-{3,})(?:\s|$))/;

interface CommentListProps {
  auth: AuthState;
  shortId: string;
  postUrl: string;
  postPath: string;
  commentCount?: number;
  nodeEmojis: string[];
  nodeId?: string;
  postAuthorId?: string;
}

export interface FlattenedComment {
  comment: CommentItem;
  depth: number;
  isPinned: boolean;
}

interface CommentsState {
  items: CommentItem[];
  pinned: CommentItem[];
}

function flattenComments(
  items: CommentItem[],
  pinned: CommentItem[],
): FlattenedComment[] {
  const result: FlattenedComment[] = [];
  const seen = new Set<string>();

  const walk = (comment: CommentItem, depth: number, isPinned: boolean) => {
    if (!comment?.id || seen.has(comment.id)) return;
    seen.add(comment.id);
    result.push({ comment, depth, isPinned });
    for (const child of comment.children ?? []) {
      walk(child, depth + 1, isPinned);
    }
  };

  for (const comment of pinned) walk(comment, 0, true);
  for (const comment of items) walk(comment, 0, false);
  return result;
}

function mergeComments(
  previous: CommentItem[],
  next: CommentItem[],
): CommentItem[] {
  const seen = new Set(previous.map((comment) => comment.id));
  return [...previous, ...next.filter((comment) => !seen.has(comment.id))];
}

function collectAvatarUrls(state: CommentsState): string[] {
  const urls = new Set<string>();
  const seen = new Set<string>();

  const walk = (comment: CommentItem) => {
    if (!comment?.id || seen.has(comment.id)) return;
    seen.add(comment.id);
    if (comment.author?.avatar_url) urls.add(comment.author.avatar_url);
    for (const child of comment.children ?? []) walk(child);
  };

  for (const comment of [...state.pinned, ...state.items]) walk(comment);
  return [...urls];
}

async function fetchAllReplies(
  shortId: string,
  signal?: AbortSignal,
): Promise<CommentsState> {
  const first = await getReplies(shortId, 1, PAGE_LIMIT, signal);
  let items = first.items ?? [];
  let pinned = first.pinned_comments ?? first.pinned ?? [];
  let page = first.page ?? 1;
  let totalPages = first.total_pages ?? 1;

  while (page < totalPages) {
    const nextPage = page + 1;
    const result = await getReplies(shortId, nextPage, PAGE_LIMIT, signal);
    if (!result.items?.length) break;

    items = mergeComments(items, result.items);
    pinned = mergeComments(
      pinned,
      result.pinned_comments ?? result.pinned ?? [],
    );

    const returnedPage = result.page ?? nextPage;
    if (returnedPage <= page) break;
    page = returnedPage;
    totalPages = result.total_pages ?? totalPages;
  }

  return { items, pinned };
}

function quoteBlock(markdown: string): string {
  return markdown
    .split("\n")
    .map((line) => (line.trim().length > 0 ? `> ${line}` : ">"))
    .join("\n");
}

function renderCommentTree(
  comment: CommentItem,
  depth: number,
  isPinned: boolean,
  emojis: Emoji[],
  avatarSources: Record<string, string>,
  seen: Set<string>,
  postAuthorId?: string,
  parentAuthor?: string,
): { markdown: string; count: number } {
  if (!comment?.id || seen.has(comment.id)) {
    return { markdown: "", count: 0 };
  }
  seen.add(comment.id);

  const showIdentity = !comment.is_deleted && !comment.alias_id;
  const author = renderAuthorMarkdown(comment.author, {
    includeLevel: true,
    tags: commentRoleTags(comment, postAuthorId),
    showIcons: showIdentity,
  });
  const floor = depth === 0 ? ` · ${commentFloorLabel(comment)}` : "";
  const avatarUrl = comment.author?.avatar_url;
  const avatarSource = avatarUrl ? avatarSources[avatarUrl] : undefined;
  const header = `${renderAvatar(comment.author, 20, avatarSource)} ${isPinned ? "📌 " : ""}${author} _${formatDate(comment.created_at)}_${floor}`;
  const content = comment.content?.trim();
  const hasContentMention = Boolean(content?.startsWith("@"));
  const replyTarget =
    depth > 0 && (comment.is_deleted || !hasContentMention)
      ? renderMention(parentAuthor ?? comment.parent?.author?.username)
      : "";

  let body: string;
  if (comment.is_deleted) {
    body = replyTarget
      ? `${replyTarget}\n\n${UI.comments.deletedBold}`
      : UI.comments.deletedBold;
  } else {
    const renderedContent = content
      ? renderMarkdown(content, emojis)
      : UI.comments.emptyMarkdown;
    const replyPrefix = replyTarget
      ? MARKDOWN_BLOCK_START.test(renderedContent.trimStart())
        ? `${replyTarget}\n\n`
        : `${replyTarget} `
      : "";
    body = `${replyPrefix}${renderedContent}`;
  }

  if (!comment.is_deleted) {
    body += `\n\n${renderReactionBar(commentReactions(comment))}`;
  }

  let block = `${header}\n\n${body}`;
  let count = 1;

  const children = (comment.children ?? [])
    .map((child) =>
      renderCommentTree(
        child,
        depth + 1,
        false,
        emojis,
        avatarSources,
        seen,
        postAuthorId,
        comment.author?.username,
      ),
    )
    .filter((result) => result.markdown);

  for (const child of children) {
    count += child.count;
  }

  if (children.length > 0) {
    const childrenMarkdown = children
      .map((child) => child.markdown)
      .join("\n\n");
    block += `\n\n${
      depth < MAX_VISIBLE_LEVELS - 1
        ? quoteBlock(childrenMarkdown)
        : childrenMarkdown
    }`;
  }

  return { markdown: block, count };
}

function buildCommentsMarkdown(
  items: CommentItem[],
  pinned: CommentItem[],
  emojis: Emoji[],
  avatarSources: Record<string, string>,
  postUrl: string,
  postAuthorId?: string,
): string {
  const attribution = UI.comments.attribution(postUrl);
  const seen = new Set<string>();
  const sections: string[] = [];
  let total = 0;

  for (const comment of pinned) {
    const result = renderCommentTree(
      comment,
      0,
      true,
      emojis,
      avatarSources,
      seen,
      postAuthorId,
    );
    if (result.markdown) {
      sections.push(result.markdown);
      total += result.count;
    }
  }

  for (const comment of items) {
    const result = renderCommentTree(
      comment,
      0,
      false,
      emojis,
      avatarSources,
      seen,
      postAuthorId,
    );
    if (result.markdown) {
      sections.push(result.markdown);
      total += result.count;
    }
  }

  if (total === 0) {
    return `${UI.comments.noneMarkdown}\n\n---\n\n${attribution}`;
  }

  return `${UI.comments.totalHeading(total)}\n\n${sections.join("\n\n---\n\n")}\n\n---\n\n${attribution}`;
}

function buildCommentsPlainText(
  flattened: FlattenedComment[],
  postAuthorId?: string,
): string {
  return flattened
    .map(({ comment, depth, isPinned }) => {
      const tags = commentRoleTags(comment, postAuthorId);
      const tagText = tags.length > 0 ? ` [${tags.join(" / ")}]` : "";
      const header = `${isPinned ? UI.comments.pinnedPrefix : ""}${commentDepthPrefix(depth)}${commentFloorLabel(comment)} ${authorLabel(comment.author, true)}${tagText}`;
      const content = comment.is_deleted
        ? UI.common.deletedComment
        : comment.content?.trim() || UI.common.emptyComment;
      return `${header}\n${content}`;
    })
    .join("\n\n");
}

export function CommentListView({
  auth,
  shortId,
  postUrl,
  postPath,
  commentCount,
  nodeEmojis,
  nodeId,
  postAuthorId,
}: CommentListProps) {
  const [comments, setComments] = useState<CommentsState>({
    items: [],
    pinned: [],
  });
  const [avatarSources, setAvatarSources] = useState<Record<string, string>>(
    {},
  );
  const [emojis, setEmojis] = useState<Emoji[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string>();
  const [reloadKey, setReloadKey] = useState(0);
  const latestRequest = useRef(0);
  const commentsRef = useRef(comments);

  useEffect(() => {
    commentsRef.current = comments;
  }, [comments]);

  useEffect(() => {
    const controller = new AbortController();
    loadEmojis(controller.signal)
      .then(setEmojis)
      .catch(() => {
        // Keep raw emoji shortcodes if the emoji mapping fails to load.
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    const requestId = ++latestRequest.current;

    setIsLoading(true);
    setError(undefined);

    fetchAllReplies(shortId, controller.signal)
      .then((result) => {
        if (requestId !== latestRequest.current) return;
        setComments(result);
      })
      .catch((reason: unknown) => {
        if (controller.signal.aborted || requestId !== latestRequest.current) {
          return;
        }
        const message = describeError(reason);
        const hasExistingComments =
          commentsRef.current.items.length > 0 ||
          commentsRef.current.pinned.length > 0;
        if (hasExistingComments) {
          void showToast({
            style: Toast.Style.Failure,
            title: UI.comments.refreshFailed,
            message,
          });
          return;
        }
        setError(message);
      })
      .finally(() => {
        if (requestId === latestRequest.current) setIsLoading(false);
      });

    return () => controller.abort();
  }, [shortId, reloadKey]);

  useEffect(() => {
    const urls = collectAvatarUrls(comments);
    if (urls.length === 0) return;

    const controller = new AbortController();
    let cancelled = false;
    loadCircularAvatars(urls, controller.signal)
      .then((loaded) => {
        if (cancelled || Object.keys(loaded).length === 0) return;
        setAvatarSources((previous) => ({ ...previous, ...loaded }));
      })
      .catch(() => {
        // Keep initial-based fallback avatars if avatar loading fails.
      });

    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [comments]);

  const refresh = useCallback(() => {
    setReloadKey((value) => value + 1);
  }, []);

  const reloadLatestComments = useCallback(async () => {
    const result = await fetchAllReplies(shortId);
    setComments(result);
    return flattenComments(result.items, result.pinned);
  }, [shortId]);

  const flattened = useMemo(
    () => flattenComments(comments.items, comments.pinned),
    [comments.items, comments.pinned],
  );

  const resolvedAvatarSources = useMemo(() => {
    const result: Record<string, string> = {};
    for (const url of collectAvatarUrls(comments)) {
      const source = avatarSources[url] ?? getCachedAvatar(url);
      if (source) result[url] = source;
    }
    return result;
  }, [avatarSources, comments]);

  const markdown = useMemo(() => {
    if (error) return UI.comments.loadFailed(error);
    return buildCommentsMarkdown(
      comments.items,
      comments.pinned,
      emojis,
      resolvedAvatarSources,
      postUrl,
      postAuthorId,
    );
  }, [
    comments.items,
    comments.pinned,
    emojis,
    error,
    postAuthorId,
    postUrl,
    resolvedAvatarSources,
  ]);

  const navigationTitle = UI.comments.navigationTitle(commentCount);

  const plainText = useMemo(
    () => buildCommentsPlainText(flattened, postAuthorId),
    [flattened, postAuthorId],
  );

  if (isLoading && flattened.length === 0) {
    return (
      <FullscreenLoadingView
        navigationTitle={navigationTitle}
        title={UI.comments.loading}
      />
    );
  }

  return (
    <Detail
      isLoading={isLoading}
      navigationTitle={navigationTitle}
      markdown={markdown}
      actions={
        <ActionPanel>
          {error ? (
            <Action
              title={UI.common.retry}
              icon={Icon.ArrowClockwise}
              shortcut={Keyboard.Shortcut.Common.Refresh}
              onAction={refresh}
            />
          ) : (
            <Action
              title={UI.common.refresh}
              icon={Icon.ArrowClockwise}
              shortcut={Keyboard.Shortcut.Common.Refresh}
              onAction={refresh}
            />
          )}
          {auth.user && flattened.length > 0 ? (
            <Action.Push
              title={UI.comments.reactOrReward}
              icon={Icon.Emoji}
              target={
                <CommentInteractionsView
                  auth={auth}
                  comments={flattened}
                  nodeEmojis={nodeEmojis}
                  nodeId={nodeId}
                  postAuthorId={postAuthorId}
                  postPath={postPath}
                  onChanged={reloadLatestComments}
                />
              }
            />
          ) : null}
          {flattened.length > 0 ? (
            <Action.CopyToClipboard
              title={UI.comments.copyAll}
              content={plainText}
              icon={Icon.CopyClipboard}
            />
          ) : null}
          <Action.OpenInBrowser
            title={UI.comments.openPost}
            url={postUrl}
            icon={Icon.Globe}
          />
        </ActionPanel>
      }
    />
  );
}
