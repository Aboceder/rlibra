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
import { useEffect, useMemo, useState } from "react";

import {
  type Emoji,
  type PostDetail as PostDetailData,
  type PostSummary,
  describeError,
  getPost,
} from "../lib/api";
import { SITE_URL } from "../lib/constants";
import { loadEmojis } from "../lib/emojis";
import {
  accessGuardLabel,
  authorLabel,
  authorRoleTag,
  formatDate,
  postTypeLabel,
  postUrl,
  PRO_ICON_URL,
  renderReactionBar,
  renderMarkdown,
} from "../lib/format";
import { AboutView } from "./about";
import { CommentListView } from "./comment-list";

interface PostDetailViewProps {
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

当前为匿名只读模式，无法绕过该访问限制。${attribution}`;
  }

  const content = post.content?.trim();
  const body = content ? renderMarkdown(content, emojis) : "_这篇帖子没有正文_";
  const reactions = `\n\n${renderReactionBar(post.reactions_summary)}`;
  return `# ${title}\n\n${body}${reactions}${attribution}`;
}

export function PostDetailView({ shortId, summary }: PostDetailViewProps) {
  const [post, setPost] = useState<PostDetailData>();
  const [emojis, setEmojis] = useState<Emoji[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string>();
  const [reloadKey, setReloadKey] = useState(0);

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
    </Detail.Metadata>
  ) : undefined;

  const refresh = () => setReloadKey((value) => value + 1);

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
                  shortId={shortId}
                  postUrl={url}
                  commentCount={commentCount}
                  postAuthorId={postAuthorId}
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
