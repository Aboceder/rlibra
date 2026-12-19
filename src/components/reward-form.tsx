import {
  Action,
  ActionPanel,
  Alert,
  confirmAlert,
  Form,
  Icon,
  Keyboard,
  showToast,
  Toast,
  useNavigation,
} from "@raycast/api";
import { randomUUID } from "node:crypto";
import { useEffect, useRef, useState } from "react";

import {
  ApiError,
  describeActionError,
  getCoinBalance,
  type RewardRecord,
  type RewardPayload,
  sendReward,
} from "../lib/api";
import {
  DAILY_APP_SPEND_LIMIT,
  DAILY_USER_SPEND_LIMIT,
  MAX_REWARD,
  MIN_REWARD,
} from "../lib/rewards";

export type RewardTarget =
  | { type: "post"; id: string; label: string }
  | { type: "comment"; id: string; label: string };

interface RewardFormProps {
  target: RewardTarget;
  path?: string;
  isSelf?: boolean;
  existingReward?: RewardRecord;
  onRewarded?: (record: RewardRecord | null) => void | Promise<void>;
  popCount?: number;
}

interface RewardFormValues {
  amount: string;
}

const pendingIdempotencyKeys = new Map<string, string>();

function createIdempotencyKey(): string {
  return randomUUID().replace(/-/g, "");
}

function wait(milliseconds: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, milliseconds));
}

async function sendRewardWithRetry(
  payload: RewardPayload,
  idempotencyKey: string,
): Promise<RewardRecord | null> {
  try {
    return await sendReward(payload, idempotencyKey);
  } catch (error) {
    if (error instanceof ApiError && error.code === "idempotency_in_progress") {
      await wait(1_000);
      return sendReward(payload, idempotencyKey);
    }
    throw error;
  }
}

export function RewardForm({
  target,
  path,
  isSelf = false,
  existingReward,
  onRewarded,
  popCount = 1,
}: RewardFormProps) {
  const { pop } = useNavigation();
  const [amount, setAmount] = useState("");
  const [amountError, setAmountError] = useState<string>();
  const [balance, setBalance] = useState<number>();
  const [balanceError, setBalanceError] = useState<string>();
  const [balanceReloadKey, setBalanceReloadKey] = useState(0);
  const [isBalanceLoading, setIsBalanceLoading] = useState(true);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const actionLock = useRef(false);

  useEffect(() => {
    const controller = new AbortController();
    setIsBalanceLoading(true);
    setBalanceError(undefined);

    getCoinBalance(controller.signal)
      .then((coins) => {
        if (!controller.signal.aborted) setBalance(coins);
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setBalance(undefined);
        setBalanceError(describeActionError(error));
      })
      .finally(() => {
        if (!controller.signal.aborted) setIsBalanceLoading(false);
      });

    return () => controller.abort();
  }, [balanceReloadKey]);

  const handleAmountChange = (value: string) => {
    setAmount(value);
    setAmountError(undefined);
  };

  const handleSubmit = async (values: RewardFormValues): Promise<boolean> => {
    if (actionLock.current) return false;
    if (isSelf) {
      await showToast({
        style: Toast.Style.Failure,
        title: "不能打赏自己的内容",
      });
      return false;
    }
    if (existingReward) {
      await showToast({
        style: Toast.Style.Failure,
        title: "你已经打赏过这份内容",
      });
      return false;
    }

    const rawAmount = String(values.amount ?? "").trim();
    if (!/^\d+$/.test(rawAmount)) {
      setAmountError(`请输入 ${MIN_REWARD}–${MAX_REWARD} 的整数`);
      return false;
    }

    const rewardAmount = Number(rawAmount);
    if (rewardAmount < MIN_REWARD || rewardAmount > MAX_REWARD) {
      setAmountError(`金额范围为 ${MIN_REWARD}–${MAX_REWARD} 金币`);
      return false;
    }

    if (balance === undefined) {
      await showToast({
        style: Toast.Style.Failure,
        title: "暂时无法确认余额",
        message: "请刷新余额后重试",
      });
      return false;
    }

    if (rewardAmount > balance) {
      await showToast({
        style: Toast.Style.Failure,
        title: "金币余额不足",
        message: `当前余额 ${balance} 金币`,
      });
      return false;
    }

    actionLock.current = true;
    try {
      const confirmed = await confirmAlert({
        title: "确认打赏",
        message: `确认向${target.label}打赏 ${rewardAmount} 金币吗？\n\n金币支出不可撤销。`,
        primaryAction: {
          title: `打赏 ${rewardAmount} 金币`,
          style: Alert.ActionStyle.Destructive,
        },
        dismissAction: {
          title: "取消",
          style: Alert.ActionStyle.Cancel,
        },
      });
      if (!confirmed) return false;

      setIsSubmitting(true);
      const toast = await showToast({
        style: Toast.Style.Animated,
        title: "正在打赏",
        message: `${rewardAmount} 金币`,
      });

      const payload: RewardPayload =
        target.type === "post"
          ? {
              type: "post",
              amount: rewardAmount,
              post_id: target.id,
              ...(path ? { path } : {}),
            }
          : {
              type: "comment",
              amount: rewardAmount,
              comment_id: target.id,
              ...(path ? { path } : {}),
            };
      const fingerprint = `${target.type}:${target.id}:${rewardAmount}:${path ?? ""}`;
      const idempotencyKey =
        pendingIdempotencyKeys.get(fingerprint) ?? createIdempotencyKey();
      pendingIdempotencyKeys.set(fingerprint, idempotencyKey);

      let succeeded = false;
      try {
        const record = await sendRewardWithRetry(payload, idempotencyKey);
        pendingIdempotencyKeys.delete(fingerprint);
        void Promise.resolve()
          .then(() => onRewarded?.(record))
          .catch(() => undefined);
        succeeded = true;
        toast.style = Toast.Style.Success;
        toast.title = `已打赏 ${rewardAmount} 金币`;
        toast.message = undefined;
      } catch (error) {
        if (
          error instanceof ApiError &&
          error.status >= 400 &&
          error.status < 500 &&
          error.code !== "idempotency_in_progress"
        ) {
          pendingIdempotencyKeys.delete(fingerprint);
        }
        toast.style = Toast.Style.Failure;
        toast.title = "打赏失败";
        toast.message = describeActionError(error);
      }

      if (succeeded) {
        const viewsToPop = Math.max(1, popCount);
        for (let step = 0; step < viewsToPop; step++) {
          pop();
        }
      }
      return succeeded;
    } finally {
      actionLock.current = false;
      setIsSubmitting(false);
    }
  };

  const balanceText =
    balance !== undefined
      ? `${balance} 金币`
      : (balanceError ?? (isBalanceLoading ? "正在读取余额…" : "未知"));

  return (
    <Form
      isLoading={isBalanceLoading || isSubmitting}
      navigationTitle="打赏"
      actions={
        <ActionPanel>
          <Action.SubmitForm
            title="确认打赏"
            icon={Icon.Gift}
            onSubmit={handleSubmit}
          />
          <Action
            title="刷新余额"
            icon={Icon.ArrowClockwise}
            shortcut={Keyboard.Shortcut.Common.Refresh}
            onAction={() => setBalanceReloadKey((value) => value + 1)}
          />
        </ActionPanel>
      }
    >
      <Form.Description title="打赏对象" text={target.label} />
      <Form.Description title="当前余额" text={balanceText} />
      <Form.TextField
        id="amount"
        title="打赏金额"
        placeholder={`${MIN_REWARD}–${MAX_REWARD}`}
        value={amount}
        error={amountError}
        info="由你填写金额；提交后会再次确认，金币支出不可撤销。"
        onChange={handleAmountChange}
      />
      <Form.Description
        title="限制"
        text={`单次 ${MIN_REWARD}–${MAX_REWARD} 金币；每人每日 ${DAILY_USER_SPEND_LIMIT}、每应用每日 ${DAILY_APP_SPEND_LIMIT}；达到额度后当日不可继续。`}
      />
    </Form>
  );
}
