import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api, ApiError, clearCSRF } from "./api";
import type { User } from "./types";

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  connectionError: string;
  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refresh: () => Promise<User>;
  changePassword: (
    current: string,
    next: string,
    confirm: string,
  ) => Promise<void>;
}
const AuthContext = createContext<AuthContextValue | null>(null);
export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [connectionError, setConnectionError] = useState("");
  const cache = useQueryClient();
  async function refresh() {
    const result = await api<User>("/api/auth/about/");
    setUser(result);
    return result;
  }
  useEffect(() => {
    const controller = new AbortController();
    api<User>("/api/auth/about/", { signal: controller.signal })
      .then(setUser)
      .catch((error) => {
        if (
          (error as Error).name !== "AbortError" &&
          (!(error instanceof ApiError) || ![401, 403].includes(error.status))
        )
          setConnectionError((error as Error).message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    const expired = () => {
      setUser(null);
      clearCSRF();
      void cache.cancelQueries();
      cache.clear();
    };
    const required = () =>
      setUser((current) =>
        current ? { ...current, must_change_password: true } : current,
      );
    window.addEventListener("auth:expired", expired);
    window.addEventListener("auth:password-required", required);
    return () => {
      controller.abort();
      window.removeEventListener("auth:expired", expired);
      window.removeEventListener("auth:password-required", required);
    };
  }, [cache]);
  async function login(username: string, password: string) {
    await cache.cancelQueries();
    cache.clear();
    await api("/api/auth/login/", {
      method: "POST",
      body: { username, password },
    });
    await refresh();
    setConnectionError("");
  }
  async function logout() {
    await api("/api/auth/logout/", { method: "POST", body: {} });
    await cache.cancelQueries();
    cache.clear();
    clearCSRF();
    setUser(null);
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
  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        connectionError,
        login,
        logout,
        refresh,
        changePassword,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}
export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error("AuthProvider is missing");
  return value;
}
