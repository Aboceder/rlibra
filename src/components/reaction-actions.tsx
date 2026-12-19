import { Action, ActionPanel, Alert, confirmAlert, Icon } from "@raycast/api";

import { getReactionCost, type ReactionTarget } from "../lib/reactions";

interface ReactionActionsProps {
  emojis: string[];
  isActive: (emoji: string) => boolean;
  getTitle?: (emoji: string) => string;
  onSelect: (emoji: string) => void | Promise<void>;
}

interface ConfirmReactionOptions {
  active: boolean;
  emoji: string;
  isSelf?: boolean;
  target: ReactionTarget;
  targetLabel: string;
}

export async function confirmReactionAction({
  active,
  emoji,
  isSelf = false,
  target,
  targetLabel,
}: ConfirmReactionOptions): Promise<boolean> {
  if (active) {
    return confirmAlert({
      title: "取消表态",
      message: `确认取消对${targetLabel}的 ${emoji} 表态吗？`,
      primaryAction: {
        title: "取消表态",
        style: Alert.ActionStyle.Destructive,
      },
      dismissAction: {
        title: "保留表态",
        style: Alert.ActionStyle.Cancel,
      },
    });
  }

  const cost = getReactionCost(target, emoji, isSelf);
  const rewardNote = cost.special
    ? cost.authorReward > 0
      ? `内容作者将获得 ${cost.authorReward} 金币。`
      : "给自己的内容发送表态不会获得作者收益。"
    : "普通表情不会给内容作者带来金币收益。";

  return confirmAlert({
    title: "确认表态",
    message: `确认向${targetLabel}发送 ${emoji} 表态吗？\n\n本次将消耗 ${cost.coins} 金币。${rewardNote}\n\n金币支出不可撤销。`,
    primaryAction: {
      title: `消耗 ${cost.coins} 金币`,
      style: Alert.ActionStyle.Destructive,
    },
    dismissAction: {
      title: "暂不表态",
      style: Alert.ActionStyle.Cancel,
    },
  });
}

export function ReactionActions({
  emojis,
  isActive,
  getTitle,
  onSelect,
}: ReactionActionsProps) {
  if (emojis.length === 0) return null;

  return (
    <ActionPanel.Submenu title="表态" icon={Icon.Emoji}>
      {emojis.map((emoji) => (
        <Action
          key={emoji}
          title={
            getTitle?.(emoji) ??
            (isActive(emoji) ? `${emoji}（已表态）` : emoji)
          }
          onAction={() => onSelect(emoji)}
        />
      ))}
    </ActionPanel.Submenu>
  );
}
