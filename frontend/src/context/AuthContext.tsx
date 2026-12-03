import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { onRefresh, refreshSession, setAccessToken, setSessionExpiredHandler } from "@/services/api";
import { authApi } from "@/services/endpoints";
import type { TokenResponse, User } from "@/services/types";

type Status = "loading" | "authenticated" | "anonymous";

interface AuthContextValue {
  status: Status;
  user: User | null;
  login: (email: string, password: string) => Promise<User>;
  register: (data: Parameters<typeof authApi.register>[0]) => Promise<User>;
  /** Start a session from tokens returned by another flow (e.g. college sign-up). */
  signIn: (data: TokenResponse) => User;
  logout: () => Promise<void>;
  reloadUser: () => Promise<void>;
  /** Locally mark onboarding finished (batched with navigation so route guards don't bounce). */
  markOnboarded: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<Status>("loading");
  const [user, setUser] = useState<User | null>(null);
  const queryClient = useQueryClient();

  const accept = useCallback((data: TokenResponse) => {
    setAccessToken(data.access_token);
    setUser(data.user);
    setStatus("authenticated");
    return data.user;
  }, []);

  useEffect(() => {
    // Restore the session from the httpOnly refresh cookie.
    let cancelled = false;
    refreshSession().then((token) => {
      if (cancelled) return;
      if (!token) setStatus("anonymous");
    });
    const unsubscribe = onRefresh((data) => {
      setUser(data.user as User);
      setStatus("authenticated");
    });
    setSessionExpiredHandler(() => {
      setAccessToken(null);
      setUser(null);
      setStatus("anonymous");
      queryClient.clear();
    });
    return () => {
      cancelled = true;
      unsubscribe();
    };
  }, [queryClient]);

  const login = useCallback(async (email: string, password: string) => accept(await authApi.login(email, password)), [accept]);
  const register = useCallback(async (data: Parameters<typeof authApi.register>[0]) => accept(await authApi.register(data)), [accept]);

  const logout = useCallback(async () => {
    try {
      await authApi.logout();
    } finally {
      setAccessToken(null);
      setUser(null);
      setStatus("anonymous");
      queryClient.clear();
    }
  }, [queryClient]);

  const reloadUser = useCallback(async () => {
    setUser(await authApi.me());
  }, []);

  const markOnboarded = useCallback(() => setUser((u) => (u ? { ...u, needs_onboarding: false } : u)), []);

  const value = useMemo(
    () => ({ status, user, login, register, signIn: accept, logout, reloadUser, markOnboarded }),
    [status, user, login, register, accept, logout, reloadUser, markOnboarded],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside <AuthProvider>");
  return context;
}

export const FIRST_REVEAL_KEY = "kairos:first-reveal";

/** Where a student who just finished onboarding should land (the first-prediction reveal, once). */
export function postOnboardingPath(): string {
  try {
    return sessionStorage.getItem(FIRST_REVEAL_KEY) ? "/app/insight?reveal=1" : "/app";
  } catch {
    return "/app";
  }
}

export function homePathFor(user: User | null): string {
  if (!user) return "/login";
  if (user.role === "faculty") return "/faculty";
  if (user.role === "admin") return "/admin";
  return user.needs_onboarding ? "/onboarding" : "/app";
}
