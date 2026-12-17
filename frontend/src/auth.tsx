import { useEffect, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api, ApiError, clearCSRF } from "./api";
import type { User } from "./types";
import { useAppDispatch, useAppSelector } from "./store/hooks";
import {
  DEFAULT_IDLE_TIMEOUT_MS,
  startActivitySession,
} from "./sessionActivity";
import {
  sessionReceived,
  sessionChecked,
  connectionFailed,
  passwordChangeRequired,
  sessionCleared,
} from "./store/authSlice";

export function AuthProvider({ children }: { children: ReactNode }) {
  const dispatch = useAppDispatch();
  const cache = useQueryClient();
  const user = useAppSelector((state) => state.auth.user);
  useEffect(() => {
    if (!user?.id) return;
    const controller = new AbortController();
    const channel =
      typeof BroadcastChannel === "undefined"
        ? null
        : new BroadcastChannel("scheme-monitoring-activity");
    let lastBroadcast = 0;
    const session = startActivitySession({
      timeoutMs: user.session_idle_timeout_seconds
        ? user.session_idle_timeout_seconds * 1000
        : DEFAULT_IDLE_TIMEOUT_MS,
      keepAlive: () =>
        api("/api/auth/keepalive/", {
          method: "POST",
          body: {},
          signal: controller.signal,
        }),
      onIdle: () => {
        channel?.postMessage({ type: "idle-logout" });
        // Clear protected screens immediately, even if the network is offline.
        window.dispatchEvent(new Event("auth:expired"));
        void api("/api/auth/logout/", { method: "POST", body: {} }).catch(
          () => {},
        );
      },
    });
    const activity = (event: Event) => {
      if (!event.isTrusted) return;
      const at = Date.now();
      if (session.activity(at) && at - lastBroadcast >= 1000) {
        lastBroadcast = at;
        channel?.postMessage({ type: "activity", at });
      }
    };
    const check = () => session.check();
    if (channel)
      channel.onmessage = ({ data }) => {
        if (data?.type === "activity" && typeof data.at === "number")
          session.activity(data.at);
        if (data?.type === "idle-logout")
          window.dispatchEvent(new Event("auth:expired"));
      };
    const events = [
      "pointerdown",
      "pointermove",
      "keydown",
      "input",
      "scroll",
      "touchstart",
    ];
    events.forEach((name) =>
      window.addEventListener(name, activity, { passive: true, capture: true }),
    );
    window.addEventListener("focus", check);
    document.addEventListener("visibilitychange", check);
    return () => {
      session.stop();
      controller.abort();
      channel?.close();
      events.forEach((name) =>
        window.removeEventListener(name, activity, true),
      );
      window.removeEventListener("focus", check);
      document.removeEventListener("visibilitychange", check);
    };
  }, [user?.id, user?.session_idle_timeout_seconds]);
  useEffect(() => {
    const controller = new AbortController();
    api<User>("/api/auth/about/", { signal: controller.signal })
      .then((user) => {
        if (!controller.signal.aborted) dispatch(sessionReceived(user));
      })
      .catch((error) => {
        if (
          (error as Error).name !== "AbortError" &&
          (!(error instanceof ApiError) || ![401, 403].includes(error.status))
        )
          dispatch(connectionFailed((error as Error).message));
      })
      .finally(() => {
        if (!controller.signal.aborted) dispatch(sessionChecked());
      });
    const expired = () => {
      dispatch(sessionCleared());
      clearCSRF();
      void cache.cancelQueries();
      cache.clear();
    };
    const required = () => dispatch(passwordChangeRequired());
    window.addEventListener("auth:expired", expired);
    window.addEventListener("auth:password-required", required);
    return () => {
      controller.abort();
      window.removeEventListener("auth:expired", expired);
      window.removeEventListener("auth:password-required", required);
    };
  }, [cache, dispatch]);
  return <>{children}</>;
}

// Existing page components subscribe to Redux through this shared hook.
// Passwords are passed directly to the API, never dispatched or persisted.
export function useAuth() {
  const { user, loading, connectionError } = useAppSelector(
    (state) => state.auth,
  );
  const dispatch = useAppDispatch();
  const cache = useQueryClient();
  async function refresh() {
    const result = await api<User>("/api/auth/about/");
    dispatch(sessionReceived(result));
    return result;
  }
  async function login(username: string, password: string) {
    await cache.cancelQueries();
    cache.clear();
    await api("/api/auth/login/", {
      method: "POST",
      body: { username, password },
    });
    await refresh();
  }
  async function logout() {
    await api("/api/auth/logout/", { method: "POST", body: {} });
    await cache.cancelQueries();
    cache.clear();
    clearCSRF();
    dispatch(sessionCleared());
  }
  async function changePassword(
    current: string,
    next: string,
    confirm: string,
  ) {
    await api("/api/auth/change-password/", {
      method: "POST",
      body: {
        current_password: current,
        new_password: next,
        confirm_password: confirm,
      },
    });
    await refresh();
    await cache.invalidateQueries();
  }
  return {
    user,
    loading,
    connectionError,
    login,
    logout,
    refresh,
    changePassword,
  };
}
