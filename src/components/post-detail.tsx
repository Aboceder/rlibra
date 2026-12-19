import {
  Action,
  ActionPanel,
  Detail,
  Icon,
  Image,
  Keyboard,
  showToast,
  Toast,
} from "@raycast/api";
import { useEffect, useMemo, useRef, useState } from "react";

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
  authorLabel,
  authorRoleTag,
  formatDate,
  postPath,
  postTypeLabel,
  postUrl,
  PRO_ICON_URL,
  renderReactionBar,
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

function buildMarkdown(post: PostDetailData, emojis: Emoji[]): string {
  const title = post.title?.trim() || "（无标题）";
  const attribution = `\n\n---\n\n内容来自 2Libra 用户，版权归原作者所有。原文链接：[在 2Libra 查看](${postUrl(post)})`;

  if (post.access_guard && post.access_guard.passed === false) {
    const heading =
      post.access_guard.type === "guardian" && !post.title?.trim()
        ? "仅守护者可见"
        : title;
    return `# ${heading}

> ${accessGuardLabel(post.access_guard)}

当前访问状态不满足该限制，无法绕过。${attribution}`;
  }

  const content = post.content?.trim();
  const body = content ? renderMarkdown(content, emojis) : "_这篇帖子没有正文_";
  const reactions = `\n\n${renderReactionBar(post.reactions_summary)}`;
  return `# ${title}\n\n${body}${reactions}${attribution}`;
}

export function PostDetailView({
  auth,
  shortId,
  summary,
}: PostDetailViewProps) {
  const [post, setPost] = useState<PostDetailData>();
  const [emojis, setEmojis] = useState<Emoji[]>([]);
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
            title: "表情加载失败",
            message: "正文中的表情短码将原样显示",
          });
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setIsLoading(false);
      });

    return () => controller.abort();
  }, [shortId, reloadKey]);

  const title = post?.title?.trim() || summary?.title?.trim() || "帖子详情";
  const hasTitle = Boolean(post?.title?.trim() || summary?.title?.trim());
  const url = post ? postUrl(post) : summary ? postUrl(summary) : SITE_URL;
  const commentCount = post?.comment_count ?? summary?.comment_count ?? 0;
  const postAuthorId = post?.author?.id ?? summary?.author?.id;
  const commentsBlocked = Boolean(
    post?.access_guard && post.access_guard.passed === false,
  );
  const roleTag = authorRoleTag(post?.author?.role);
  const authorBadges = post?.author?.equipped_badges ?? [];
  const hasAuthorIdentity = Boolean(
    post?.author?.is_pro || authorBadges.length > 0 || roleTag,
  );
  const basePost = post ?? summary;
  const path = basePost ? postPath(basePost) : "";
  const postTargetLabel = post
    ? `帖子《${post.title.trim() || post.short_id}》`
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
    if (error) return `**加载失败**\n\n${error}`;
    if (!post) return "正在加载帖子详情…";
    return buildMarkdown(post, emojis);
  }, [emojis, error, post]);

  const metadata = post ? (
    <Detail.Metadata>
      <Detail.Metadata.Label
        title="作者"
        text={authorLabel(post.author, true)}
        icon={
          post.author?.avatar_url
            ? {
                source: post.author.avatar_url,
                mask: Image.Mask.Circle,
                fallback: Icon.Person,
              }
            : post.author
              ? Icon.Person
              : Icon.EyeDisabled
        }
      />
      {hasAuthorIdentity ? (
        <Detail.Metadata.TagList title="身份标识">
          {post.author?.is_pro ? (
            <Detail.Metadata.TagList.Item
              icon={{
                source: PRO_ICON_URL,
                fallback: Icon.Star,
              }}
            />
          ) : null}
          {authorBadges.map((equipped, index) => {
            const badge = equipped.badge;
            const iconUrl = badge?.icon_url ?? badge?.icon_url_large;
            if (!iconUrl) return null;

            return (
              <Detail.Metadata.TagList.Item
                key={equipped.id ?? `${badge?.code ?? "badge"}-${index}`}
                icon={{
                  source: iconUrl,
                  fallback: Icon.Star,
                }}
                text={badge?.name}
              />
            );
          })}
          {roleTag ? <Detail.Metadata.TagList.Item text={roleTag} /> : null}
        </Detail.Metadata.TagList>
      ) : null}
      <Detail.Metadata.Label
        title="节点"
        text={post.node ? `${post.node.name} (${post.node.slug})` : "未知节点"}
        icon={Icon.Globe}
      />
      {post.tags?.length ? (
        <Detail.Metadata.Label
          title="标签"
          text={post.tags.map((tag) => tag.name).join("、")}
          icon={Icon.Tag}
        />
      ) : null}
      <Detail.Metadata.Label
        title="发布"
        text={formatDate(post.created_at)}
        icon={Icon.Clock}
      />
      <Detail.Metadata.Label
        title="浏览 / 评论"
        text={`${post.views ?? 0} / ${post.comment_count ?? 0}`}
        icon={Icon.Eye}
      />
      <Detail.Metadata.Label
        title="类型"
        text={postTypeLabel(post.type)}
        icon={Icon.Document}
      />
      {post.access_guard && post.access_guard.passed === false ? (
        <Detail.Metadata.Label
          title="访问限制"
          text={accessGuardLabel(post.access_guard)}
          icon={Icon.XMarkCircle}
        />
      ) : null}
      {existingReward ? (
        <Detail.Metadata.Label
          title="我的打赏"
          text={
            existingReward.amount !== undefined
              ? `${existingReward.amount} 金币`
              : "已打赏"
          }
          icon={Icon.Gift}
        />
      ) : null}
    </Detail.Metadata>
  ) : undefined;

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
        title: "正在表态",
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
        toast.title = `${active ? "已表态" : "已取消表态"} ${emoji}`;
        toast.message = undefined;
      } catch (error) {
        toast.style = Toast.Style.Failure;
        toast.title = "表态失败";
        toast.message = describeActionError(error);
        setReloadKey((value) => value + 1);
      }
    } finally {
      actionLock.current = false;
    }
  };

  if (isLoading && !post && !error) {
    return (
      <FullscreenLoadingView
        navigationTitle={title}
        title="正在加载帖子详情…"
      />
    );
  }

  return (
    <Detail
      isLoading={isLoading}
      navigationTitle={title}
      markdown={markdown}
      metadata={metadata}
      actions={
        <ActionPanel>
          {error ? (
            <Action
              title="重试"
              icon={Icon.ArrowClockwise}
              shortcut={Keyboard.Shortcut.Common.Refresh}
              onAction={refresh}
            />
          ) : null}
          {!commentsBlocked ? (
            <Action.Push
              title={
                commentCount > 0 ? `查看评论 (${commentCount})` : "查看评论"
              }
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
              title="打赏"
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
            title="在 2Libra 打开"
            url={url}
            icon={Icon.Globe}
          />
          <Action.CopyToClipboard
            title="复制链接"
            content={url}
            icon={Icon.Link}
          />
          {hasTitle ? (
            <Action.CopyToClipboard
              title="复制标题"
              content={title}
              icon={Icon.CopyClipboard}
            />
          ) : null}
          <Action
            title="刷新"
            icon={Icon.ArrowClockwise}
            shortcut={Keyboard.Shortcut.Common.Refresh}
            onAction={refresh}
          />
          <Action.Push title="关于" icon={Icon.Info} target={<AboutView />} />
        </ActionPanel>
      }
    />
  );
}
