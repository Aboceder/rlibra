import { showToast, Toast } from "@raycast/api";
import { useCallback, useEffect, useState } from "react";

import {
  type CurrentUser,
  AuthExpiredError,
  getCurrentUser,
  login as loginWith2Libra,
  logout as logoutFrom2Libra,
  subscribeAuthChange,
} from "./auth";

export interface AuthState {
  user?: CurrentUser;
  isChecking: boolean;
  isLoggingIn: boolean;
  login: () => Promise<void>;
  logout: () => Promise<void>;
}

export function useAuth(): AuthState {
  const [user, setUser] = useState<CurrentUser>();
  const [isChecking, setIsChecking] = useState(true);
  const [isLoggingIn, setIsLoggingIn] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const unsubscribe = subscribeAuthChange((nextUser) => {
      if (!cancelled) setUser(nextUser);
    });

    getCurrentUser()
      .then((me) => {
        if (!cancelled) setUser(me);
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        if (error instanceof AuthExpiredError) {
          setUser(undefined);
          void showToast({
            style: Toast.Style.Failure,
            title: "登录已过期",
            message: "请重新登录 2Libra",
          });
          return;
        }
        void showToast({
          style: Toast.Style.Failure,
          title: "检查登录状态失败",
          message: error instanceof Error ? error.message : "请稍后重试",
        });
      })
      .finally(() => {
        if (!cancelled) setIsChecking(false);
      });

    return () => {
      cancelled = true;
      unsubscribe();
    };
  }, []);

  const login = useCallback(async () => {
    if (isLoggingIn || isChecking) return;

    setIsLoggingIn(true);
    const toast = await showToast({
      style: Toast.Style.Animated,
      title: "等待 2Libra 授权",
      message: "请在浏览器中完成登录",
    });

    try {
      const me = await loginWith2Libra();
      setUser(me);
      toast.style = Toast.Style.Success;
      toast.title = me.username;
      toast.message = undefined;
    } catch (error) {
      toast.style = Toast.Style.Failure;
      toast.title = "登录失败";
      toast.message = error instanceof Error ? error.message : "请稍后重试";
    } finally {
      setIsLoggingIn(false);
    }
  }, [isChecking, isLoggingIn]);

  const logout = useCallback(async () => {
    try {
      await logoutFrom2Libra();
      setUser(undefined);
      await showToast({ style: Toast.Style.Success, title: "已退出登录" });
    } catch (error) {
      await showToast({
        style: Toast.Style.Failure,
        title: "退出登录失败",
        message: error instanceof Error ? error.message : "请稍后重试",
      });
    }
  }, []);

  return { user, isChecking, isLoggingIn, login, logout };
}
