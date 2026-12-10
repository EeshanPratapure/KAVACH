"use client";

import { MotionConfig } from "framer-motion";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { TooltipProvider } from "@/components/ui/tooltip";
import { useApi } from "@/hooks/use-api";
import type { HealthResponse } from "@/lib/types";
import { api } from "@/services/api";

import { AuthProvider } from "./auth";

/* ---------------- Sidebar state ---------------- */

interface SidebarState {
  collapsed: boolean;
  toggleCollapsed: () => void;
  mobileOpen: boolean;
  setMobileOpen: (open: boolean) => void;
}

const SidebarContext = createContext<SidebarState | null>(null);
const STORAGE_KEY = "kavach.sidebar.collapsed";

function readCollapsed(): boolean {
  try {
    return window.localStorage.getItem(STORAGE_KEY) === "1";
  } catch {
    return false;
  }
}

function SidebarProvider({ children }: { children: ReactNode }) {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  // Restore the saved preference after hydration (localStorage is browser-only).
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- one-time sync from browser storage
    setCollapsed(readCollapsed());
  }, []);

  const toggleCollapsed = useCallback(() => {
    setCollapsed((prev) => {
      const next = !prev;
      try {
        window.localStorage.setItem(STORAGE_KEY, next ? "1" : "0");
      } catch {
        /* storage unavailable — keep in memory only */
      }
      return next;
    });
  }, []);

  // Ctrl/⌘ + B toggles the sidebar.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "b") {
        e.preventDefault();
        toggleCollapsed();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [toggleCollapsed]);

  const value = useMemo(
    () => ({ collapsed, toggleCollapsed, mobileOpen, setMobileOpen }),
    [collapsed, toggleCollapsed, mobileOpen],
  );
  return <SidebarContext.Provider value={value}>{children}</SidebarContext.Provider>;
}

export function useSidebar(): SidebarState {
  const ctx = useContext(SidebarContext);
  if (!ctx) throw new Error("useSidebar must be used inside <AppProviders>");
  return ctx;
}

/* ---------------- Backend health (polled once, shared app-wide) ---------------- */

export type ConnectionState = "checking" | "connected" | "degraded" | "offline";

interface HealthState {
  health?: HealthResponse;
  state: ConnectionState;
  error?: Error;
  refresh: () => Promise<void>;
}

const HealthContext = createContext<HealthState | null>(null);

function HealthProvider({ children }: { children: ReactNode }) {
  const { data, error, loading, refresh } = useApi(api.health, { refreshInterval: 15_000 });
  const state: ConnectionState = loading
    ? "checking"
    : error
      ? "offline"
      : data?.status === "ok"
        ? "connected"
        : "degraded";
  const value = useMemo(() => ({ health: data, state, error, refresh }), [data, state, error, refresh]);
  return <HealthContext.Provider value={value}>{children}</HealthContext.Provider>;
}

export function useHealth(): HealthState {
  const ctx = useContext(HealthContext);
  if (!ctx) throw new Error("useHealth must be used inside <AppProviders>");
  return ctx;
}

/* ---------------- Root provider ---------------- */

export function AppProviders({ children }: { children: ReactNode }) {
  return (
    <MotionConfig reducedMotion="user" transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}>
      <TooltipProvider delay={250}>
        <HealthProvider>
          <AuthProvider>
            <SidebarProvider>{children}</SidebarProvider>
          </AuthProvider>
        </HealthProvider>
      </TooltipProvider>
    </MotionConfig>
  );
}
