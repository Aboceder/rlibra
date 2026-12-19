import {
  Action,
  ActionPanel,
  Detail,
  Icon,
  Keyboard,
  showToast,
  Toast,
} from "@raycast/api";
import { useEffect, useMemo, useRef, useState } from "react";

import { getCachedAvatar, loadCircularAvatars } from "../lib/avatars";
import {
  type Emoji,
  type PostDetail as PostDetailData,
  type PostSummary,
  type RewardRecord,
  describeActionError,
  describeError,
  getPost,
  reactToTopic,
} from "../lib/api";
import { SITE_URL } from "../lib/constants";
import { loadEmojis } from "../lib/emojis";
import {
  accessGuardLabel,
  authorRoleTag,
  formatRelativeTime,
  postPath,
  postTypeLabel,
  postUrl,
  PRO_ICON_URL,
  renderAvatar,
  renderAuthorMarkdown,
  renderReactionBar,
  renderRewardBar,
  renderTagRow,
  renderMarkdown,
} from "../lib/format";
import {
  hasMyReaction,
  reactionEmojiValues,
  reactionActionTitle,
  recommendedEmojis,
  resolveReactionActive,
  toggleReactionState,
} from "../lib/reactions";
import { findRewardByUser } from "../lib/rewards";
import { UI } from "../lib/strings";
import type { AuthState } from "../lib/use-auth";
import { AboutView } from "./about";
import { CommentListView } from "./comment-list";
import { FullscreenLoadingView } from "./fullscreen-loading";
import { confirmReactionAction, ReactionActions } from "./reaction-actions";
import { RewardForm } from "./reward-form";

interface PostDetailViewProps {
  auth: AuthState;
  shortId: string;
  summary?: PostSummary;
}

function isAbortError(error: unknown): boolean {
  return (
    error instanceof Error &&
    (error.name === "AbortError" || error.name === "TimeoutError")
  );
}

function buildMarkdown(
  post: PostDetailData,
  emojis: Emoji[],
  avatarSources: Record<string, string>,
): string {
  const title = post.title?.trim() || UI.common.untitled;
  const attribution = UI.post.attribution(postUrl(post));

  if (post.access_guard && post.access_guard.passed === false) {
    const heading =
      post.access_guard.type === "guardian" && !post.title?.trim()
        ? UI.post.guardianOnlyHeading
        : title;
    return `# ${heading}

> ${accessGuardLabel(post.access_guard)}

${UI.post.accessDenied}${attribution}`;
  }

  const roleTag = authorRoleTag(post.author?.role);
  const showIdentity = !post.is_anonymous_author;
  const author = renderAuthorMarkdown(post.author, {
    includeLevel: showIdentity,
    tags: showIdentity && roleTag ? [roleTag] : [],
    showIcons: showIdentity,
  });
  const avatarUrl = post.author?.avatar_url;
  const avatarSource = avatarUrl
    ? (avatarSources[avatarUrl] ?? getCachedAvatar(avatarUrl))
    : undefined;
  const proSource =
    avatarSources[PRO_ICON_URL] ?? getCachedAvatar(PRO_ICON_URL);
  const avatar = renderAvatar(
    post.author,
    20,
    avatarSource,
    showIdentity,
    proSource,
  );
  const metadataParts = [
    formatRelativeTime(post.created_at),
    UI.post.commentsCount(post.comment_count ?? 0),
    UI.post.viewsCount(post.views ?? 0),
  ];
  if (post.node?.name) metadataParts.push(post.node.name);
  if (post.type && post.type !== "normal" && post.type !== "default") {
    metadataParts.push(postTypeLabel(post.type));
  }
  const header = `${avatar} ${author} ｜ ${metadataParts.join(" ｜ ")}`;
  const content = post.content?.trim();
  const body = content ? renderMarkdown(content, emojis) : UI.post.emptyContent;
  const reactionPills = renderReactionBar(post.reactions_summary);
  const rewardBar = renderRewardBar(post.rewards, avatarSources);
  const tagRow = renderTagRow((post.tags ?? []).map((tag) => tag.name));
  const bottomRow = [reactionPills, rewardBar, tagRow]
    .filter(Boolean)
    .join(" ");
  const bottom = bottomRow ? `\n\n${bottomRow}` : "";
  return `# ${title}\n\n${header}\n\n${body}${bottom}${attribution}`;
}

export function PostDetailView({
  auth,
  shortId,
  summary,
}: PostDetailViewProps) {
  const [post, setPost] = useState<PostDetailData>();
  const [emojis, setEmojis] = useState<Emoji[]>([]);
  const [avatarSources, setAvatarSources] = useState<Record<string, string>>(
    {},
  );
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string>();
  const [reloadKey, setReloadKey] = useState(0);
  const actionLock = useRef(false);

  useEffect(() => {
    const controller = new AbortController();
    setIsLoading(true);
    setError(undefined);

    Promise.allSettled([
      getPost(shortId, controller.signal),
      loadEmojis(controller.signal),
    ])
      .then(([detailResult, emojiResult]) => {
        if (controller.signal.aborted) return;

        if (detailResult.status === "rejected") {
          setPost(undefined);
          setError(describeError(detailResult.reason));
          return;
        }

        setPost(detailResult.value);
        if (emojiResult.status === "fulfilled") {
          setEmojis(emojiResult.value);
        } else if (!isAbortError(emojiResult.reason)) {
          void showToast({
            style: Toast.Style.Failure,
            title: UI.post.emojiLoadFailedTitle,
            message: UI.post.emojiLoadFailedMessage,
          });
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setIsLoading(false);
      });

    return () => controller.abort();
  }, [shortId, reloadKey]);

  useEffect(() => {
    const urls = [
      post?.author?.avatar_url,
      post?.author?.is_pro ? PRO_ICON_URL : undefined,
      ...(post?.rewards ?? []).map((reward) => reward.user?.avatar_url),
    ].filter((url): url is string => Boolean(url));
    if (urls.length === 0) return;

    const controller = new AbortController();
    let cancelled = false;
    loadCircularAvatars(urls, controller.signal)
      .then((loaded) => {
        if (cancelled || Object.keys(loaded).length === 0) return;
        setAvatarSources((previous) => ({ ...previous, ...loaded }));
      })
      .catch(() => {
        // Keep the avatar fallback if image loading fails.
      });

    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [post?.author?.avatar_url, post?.author?.is_pro, post?.rewards]);

  const title =
    post?.title?.trim() || summary?.title?.trim() || UI.post.detailsTitle;
  const hasTitle = Boolean(post?.title?.trim() || summary?.title?.trim());
  const url = post ? postUrl(post) : summary ? postUrl(summary) : SITE_URL;
  const commentCount = post?.comment_count ?? summary?.comment_count ?? 0;
  const postAuthorId = post?.author?.id ?? summary?.author?.id;
  const commentsBlocked = Boolean(
    post?.access_guard && post.access_guard.passed === false,
  );
  const basePost = post ?? summary;
  const path = basePost ? postPath(basePost) : "";
  const postTargetLabel = post
    ? UI.post.targetLabel(post.title.trim() || post.short_id)
    : "";
  const isSelf = Boolean(auth.user && post?.author?.id === auth.user.id);
  const isAnonymousAuthor = Boolean(post?.is_anonymous_author);
  const existingReward = auth.user
    ? findRewardByUser(post?.rewards, auth.user.id)
    : undefined;
  const nodeEmojis = useMemo(
    () => recommendedEmojis(post?.node.main_emojis, post?.node.sub_emojis),
    [post?.node.main_emojis, post?.node.sub_emojis],
  );
  const availablePostEmojis = useMemo(
    () =>
      recommendedEmojis(
        post?.node.main_emojis,
        post?.node.sub_emojis,
        reactionEmojiValues(post?.reactions_summary),
        reactionEmojiValues(post?.my_reactions),
      ),
    [
      post?.my_reactions,
      post?.node.main_emojis,
      post?.node.sub_emojis,
      post?.reactions_summary,
    ],
  );
  const canInteract = Boolean(
    auth.user &&
    post &&
    !commentsBlocked &&
    post.access_guard?.passed !== false,
  );
  const canReact = Boolean(
    canInteract &&
    !isAnonymousAuthor &&
    post?.author?.id &&
    post.node?.id &&
    path,
  );

  const markdown = useMemo(() => {
    if (error) return UI.post.loadFailed(error);
    if (!post) return UI.post.loading;
    return buildMarkdown(post, emojis, avatarSources);
  }, [avatarSources, emojis, error, post]);

  const refresh = () => setReloadKey((value) => value + 1);

  const handleRewarded = (record: RewardRecord | null): void => {
    if (record && auth.user) {
      const localRecord: RewardRecord = {
        ...record,
        user_id: record.user_id ?? auth.user.id,
      };
      setPost((previous) => {
        if (
          !previous ||
          findRewardByUser(previous.rewards, auth.user?.id) !== undefined
        ) {
          return previous;
        }
        return {
          ...previous,
          rewards: [...(previous.rewards ?? []), localRecord],
        };
      });
    }
    refresh();
  };

  const handleReact = async (emoji: string): Promise<void> => {
    if (!post?.author?.id || !post.node?.id || !path || actionLock.current) {
      return;
    }

    const wasActive = hasMyReaction(
      post.my_reactions,
      post.reactions_summary,
      emoji,
    );
    actionLock.current = true;

    try {
      const confirmed = await confirmReactionAction({
        active: wasActive,
        emoji,
        isSelf,
        target: "post",
        targetLabel: postTargetLabel,
      });
      if (!confirmed) return;

      const toast = await showToast({
        style: Toast.Style.Animated,
        title: UI.reactions.adding,
        message: emoji,
      });

      try {
        const result = await reactToTopic(shortId, {
          emoji,
          recUserId: post.author.id,
          path,
          postTitle: (post.title ?? "").slice(0, 500),
          nodeId: post.node.id,
        });
        const active = resolveReactionActive(result, !wasActive);
        setPost((previous) => {
          if (!previous) return previous;
          if (
            hasMyReaction(
              previous.my_reactions,
              previous.reactions_summary,
              emoji,
            ) === active
          ) {
            return previous;
          }
          const toggled = toggleReactionState(
            previous.reactions_summary,
            previous.my_reactions,
            emoji,
          );
          return {
            ...previous,
            reactions_summary: toggled.summary,
            my_reactions: toggled.myReactions,
          };
        });
        toast.style = Toast.Style.Success;
        toast.title = active
          ? UI.reactions.added(emoji)
          : UI.reactions.removed(emoji);
        toast.message = undefined;
      } catch (error) {
        toast.style = Toast.Style.Failure;
        toast.title = UI.reactions.failed;
        toast.message = describeActionError(error);
        setReloadKey((value) => value + 1);
      }
    } finally {
      actionLock.current = false;
    }
  };

  if (isLoading && !post && !error) {
    return (
      <FullscreenLoadingView navigationTitle={title} title={UI.post.loading} />
    );
  }

  return (
    <Detail
      isLoading={isLoading}
      navigationTitle={title}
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
          ) : null}
          {!commentsBlocked ? (
            <Action.Push
              title={UI.post.viewComments(commentCount)}
              icon={Icon.SpeechBubble}
              target={
                <CommentListView
                  auth={auth}
                  shortId={shortId}
                  postUrl={url}
                  postPath={path}
                  commentCount={commentCount}
                  nodeEmojis={nodeEmojis}
                  nodeId={basePost?.node.id}
                  postAuthorId={postAuthorId}
                />
              }
            />
          ) : null}
          {post && canReact ? (
            <ReactionActions
              emojis={availablePostEmojis}
              isActive={(emoji) =>
                hasMyReaction(post.my_reactions, post.reactions_summary, emoji)
              }
              getTitle={(emoji) =>
                reactionActionTitle(
                  "post",
                  emoji,
                  hasMyReaction(
                    post.my_reactions,
                    post.reactions_summary,
                    emoji,
                  ),
                  isSelf,
                )
              }
              onSelect={handleReact}
            />
          ) : null}
          {post &&
          canInteract &&
          !isSelf &&
          !isAnonymousAuthor &&
          !existingReward ? (
            <Action.Push
              title={UI.post.reward}
              icon={Icon.Gift}
              target={
                <RewardForm
                  target={{
                    type: "post",
                    id: post.id,
                    label: postTargetLabel,
                  }}
                  path={path || undefined}
                  isSelf={isSelf || isAnonymousAuthor}
                  existingReward={existingReward}
                  onRewarded={handleRewarded}
                />
              }
            />
          ) : null}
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
          {hasTitle ? (
            <Action.CopyToClipboard
              title={UI.post.copyTitle}
              content={title}
              icon={Icon.CopyClipboard}
            />
          ) : null}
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
        </ActionPanel>
      }
    />
  );
}
