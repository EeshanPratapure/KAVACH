"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import type { CurrentUser } from "@/lib/types";
import { api, ApiError, UNAUTHORIZED_EVENT } from "@/services/api";

/**
 * Who is signed in. The session itself is an httpOnly cookie set by the backend — this context only
 * holds the profile returned by /api/auth/me so the UI can show the right navigation.
 */
export type AuthStatus = "loading" | "signed-in" | "signed-out" | "unreachable";

interface AuthState {
  status: AuthStatus;
  user?: CurrentUser;
  /** True when a previously valid session stopped working (expired or revoked). */
  expired: boolean;
  signIn: (username: string, password: string) => Promise<CurrentUser>;
  signOut: () => Promise<void>;
  retry: () => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [user, setUser] = useState<CurrentUser>();
  const [expired, setExpired] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    api.me().then(
      (session) => {
        if (!active) return;
        setUser(session.user);
        setStatus("signed-in");
      },
      (err: unknown) => {
        if (!active) return;
        setUser(undefined);
        setStatus(err instanceof ApiError && err.status === 401 ? "signed-out" : "unreachable");
      },
    );
    return () => {
      active = false;
    };
  }, [attempt]);

  // Any API call answering 401 means the session ended: go back to sign-in.
  useEffect(() => {
    const onUnauthorized = () => {
      setUser((current) => {
        if (current) setExpired(true);
        return undefined;
      });
      setStatus("signed-out");
    };
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
  }, []);

  const signIn = useCallback(async (username: string, password: string) => {
    const session = await api.login(username, password);
    setUser(session.user);
    setExpired(false);
    setStatus("signed-in");
    return session.user;
  }, []);

  const signOut = useCallback(async () => {
    try {
      await api.logout();
    } finally {
      setUser(undefined);
      setExpired(false);
      setStatus("signed-out");
    }
  }, []);

  const retry = useCallback(() => {
    setStatus("loading");
    setAttempt((n) => n + 1);
  }, []);

  const value = useMemo(
    () => ({ status, user, expired, signIn, signOut, retry }),
    [status, user, expired, signIn, signOut, retry],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}

/** The signed-in user. Only call inside pages rendered behind the auth gate. */
export function useUser(): CurrentUser {
  const { user } = useAuth();
  if (!user) throw new Error("useUser called without a signed-in user");
  return user;
}
