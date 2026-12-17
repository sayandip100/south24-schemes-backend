import { useEffect, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api, ApiError, clearCSRF } from "./api";
import type { User } from "./types";
import { useAppDispatch, useAppSelector } from "./store/hooks";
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
