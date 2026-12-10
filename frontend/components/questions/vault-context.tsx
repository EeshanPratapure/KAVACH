"use client";

import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";

import { useAuth } from "@/components/kavach/auth";
import { useApi } from "@/hooks/use-api";
import { hasPermission } from "@/lib/roles";
import type { QuestionStats, SetterInfo, TopicInfo } from "@/lib/types";
import { api } from "@/services/api";

interface VaultContextValue {
  stats: QuestionStats | undefined;
  statsError: Error | undefined;
  topics: TopicInfo[];
  setters: SetterInfo[];
  referenceError: Error | undefined;
  referenceLoading: boolean;
  /** Increments after every change, so lists know to reload. */
  version: number;
  /** Call after creating, editing, reviewing or deleting questions. */
  changed: () => void;
  /** True for a Question Setter: they see and edit only their own questions. */
  ownOnly: boolean;
}

const VaultContext = createContext<VaultContextValue | null>(null);

export function VaultProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const ownOnly = !hasPermission(user, "questions.read_all");
  const own = user?.setter;
  // Setters may not list other setters; they only ever need themselves in the form.
  const settersFetcher = useMemo(
    () =>
      ownOnly
        ? async (): Promise<SetterInfo[]> =>
            own
              ? [{ id: own.id, code: own.code, name: own.name, institution: own.detail, quota: 75, primary_topic: null,
                   submitted: 0, approved: 0, pending: 0, rejected: 0, draft: 0, by_source: {} }]
              : []
        : api.setters,
    [ownOnly, own],
  );
  const stats = useApi(api.questionStats);
  const topics = useApi(api.topics);
  const setters = useApi(settersFetcher);
  const [version, setVersion] = useState(0);

  const { refresh: refreshStats } = stats;
  const { refresh: refreshTopics } = topics;
  const { refresh: refreshSetters } = setters;
  const changed = useCallback(() => {
    setVersion((v) => v + 1);
    void refreshStats();
    void refreshTopics();
    void refreshSetters();
  }, [refreshStats, refreshTopics, refreshSetters]);

  const value = useMemo<VaultContextValue>(
    () => ({
      stats: stats.data,
      statsError: stats.error,
      topics: topics.data ?? [],
      setters: setters.data ?? [],
      referenceError: topics.error ?? setters.error,
      referenceLoading: topics.loading || setters.loading,
      version,
      changed,
      ownOnly,
    }),
    [stats.data, stats.error, topics.data, topics.error, topics.loading, setters.data, setters.error, setters.loading, version, changed, ownOnly],
  );

  return <VaultContext.Provider value={value}>{children}</VaultContext.Provider>;
}

export function useVault(): VaultContextValue {
  const ctx = useContext(VaultContext);
  if (!ctx) throw new Error("useVault must be used inside <VaultProvider>");
  return ctx;
}
