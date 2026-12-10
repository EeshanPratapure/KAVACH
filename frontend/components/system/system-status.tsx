"use client";

import { Activity, Database, Link2, RotateCw, ShieldCheck, Tag } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { useState } from "react";

import { ApiErrorState } from "@/components/kavach/api-error";
import { HashDisplay } from "@/components/kavach/hash-display";
import { FadeIn, Stagger, StaggerItem } from "@/components/kavach/motion";
import { useHealth } from "@/components/kavach/providers";
import { SectionCard } from "@/components/kavach/section-card";
import { StatusBadge, type Tone } from "@/components/kavach/status-badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useApi } from "@/hooks/use-api";
import { api } from "@/services/api";

const RULE_LABELS: Record<string, string> = {
  total_centres: "Examination centres",
  online_centres: "Online centres",
  offline_centres: "Offline centres",
  total_topics: "Topics",
  total_setters: "Question setters",
  questions_per_setter: "Questions per setter",
  total_questions: "Question bank size",
  questions_per_paper: "Questions per paper",
  questions_per_topic_in_paper: "Per topic, per paper",
  max_questions_per_setter_in_paper: "Max per setter, per paper",
  total_trustees: "Trustees",
  min_trustee_approvals: "Distinct approvals required",
};

function HealthTile({
  icon: Icon,
  label,
  value,
  tone,
  detail,
  loading,
}: {
  icon: LucideIcon;
  label: string;
  value: string;
  tone: Tone;
  detail?: string;
  loading?: boolean;
}) {
  return (
    <div className="flex flex-col gap-3 rounded-xl bg-card p-5 ring-1 ring-border">
      <div className="flex items-center gap-2 text-[13px] font-medium text-muted-foreground">
        <Icon className="size-3.5 text-subtle" strokeWidth={2} />
        {label}
      </div>
      {loading ? (
        <Skeleton className="h-6 w-28 bg-white/[0.06]" />
      ) : (
        <div className="flex flex-col items-start gap-1.5">
          <StatusBadge tone={tone} dot>
            {value}
          </StatusBadge>
          {detail && <span className="text-xs text-subtle">{detail}</span>}
        </div>
      )}
    </div>
  );
}

function formatTime(iso: string) {
  return new Date(iso).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
}

export function SystemStatus() {
  const { health, state, refresh: refreshHealth } = useHealth();
  const { data, error, loading, refresh } = useApi(api.overview);
  const [refreshing, setRefreshing] = useState(false);

  async function refreshAll() {
    setRefreshing(true);
    await Promise.all([refreshHealth(), refresh()]);
    setRefreshing(false);
  }

  const checking = state === "checking";
  const apiTone: Tone = state === "connected" ? "success" : state === "degraded" ? "warning" : checking ? "neutral" : "danger";

  return (
    <div className="flex flex-col gap-6">
      <div className="flex justify-end">
        <Button variant="outline" size="sm" onClick={refreshAll} disabled={refreshing}>
          <RotateCw className={refreshing ? "animate-spin" : undefined} /> Refresh
        </Button>
      </div>

      <Stagger className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StaggerItem>
          <HealthTile
            icon={Activity}
            label="API server"
            loading={checking}
            tone={apiTone}
            value={state === "offline" ? "Unreachable" : state === "degraded" ? "Degraded" : "Operational"}
            detail={health ? `${health.app} responding` : undefined}
          />
        </StaggerItem>
        <StaggerItem>
          <HealthTile
            icon={Database}
            label="Database"
            loading={checking}
            tone={health?.database === "connected" ? "success" : "danger"}
            value={health?.database === "connected" ? "SQLite connected" : "Not connected"}
            detail={data ? `${data.questions.total.toLocaleString("en-IN")} questions stored` : undefined}
          />
        </StaggerItem>
        <StaggerItem>
          <HealthTile
            icon={Link2}
            label="Audit hash chain"
            loading={checking}
            tone={health?.audit_chain_intact ? "success" : "danger"}
            value={health?.audit_chain_intact ? "Intact" : "Broken or unavailable"}
            detail={data ? `${data.audit_entries} entries verified` : undefined}
          />
        </StaggerItem>
        <StaggerItem>
          <HealthTile
            icon={Tag}
            label="API version"
            loading={checking}
            tone="info"
            value={health ? `v${health.version}` : "—"}
            detail={health ? `Checked ${new Date(health.time).toLocaleTimeString("en-IN")}` : undefined}
          />
        </StaggerItem>
      </Stagger>

      {error && !data ? (
        <ApiErrorState error={error} onRetry={refreshAll} />
      ) : (
        <FadeIn delay={0.15} className="grid gap-4 lg:grid-cols-[1fr_1.35fr]">
          <SectionCard title="Domain rules" description="Enforced by the backend in every module.">
            {loading || !data ? (
              <div className="flex flex-col gap-3">
                {Array.from({ length: 6 }, (_, i) => (
                  <Skeleton key={i} className="h-5 bg-white/[0.05]" />
                ))}
              </div>
            ) : (
              <dl className="grid grid-cols-1 gap-x-6 sm:grid-cols-2 lg:grid-cols-1 xl:grid-cols-2">
                {Object.entries(data.rules).map(([key, value]) => (
                  <div key={key} className="flex items-baseline justify-between gap-3 border-b border-border py-2.5">
                    <dt className="text-[13px] text-muted-foreground">{RULE_LABELS[key] ?? key}</dt>
                    <dd className="font-mono text-[13px] text-foreground tabular-nums">{value.toLocaleString("en-IN")}</dd>
                  </div>
                ))}
              </dl>
            )}
          </SectionCard>

          <SectionCard
            title="Recent audit entries"
            description="Each entry stores the SHA-256 of the one before it."
            bodyClassName="p-0"
            action={
              <StatusBadge tone="success" icon={<ShieldCheck />}>
                Tamper-evident
              </StatusBadge>
            }
          >
            {loading || !data ? (
              <div className="flex flex-col gap-3 p-5">
                {Array.from({ length: 5 }, (_, i) => (
                  <Skeleton key={i} className="h-9 bg-white/[0.05]" />
                ))}
              </div>
            ) : (
              <ul className="divide-y divide-border">
                {data.recent_audit.map((entry) => (
                  <li key={entry.id} className="flex flex-col gap-2 px-5 py-3.5 sm:flex-row sm:items-center sm:justify-between">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="truncate text-sm font-medium text-foreground">{entry.action}</span>
                        <StatusBadge className="h-5 px-2 text-[11px]">{entry.category}</StatusBadge>
                      </div>
                      <div className="mt-0.5 text-xs text-subtle">
                        {entry.actor} · {formatTime(entry.timestamp)}
                      </div>
                    </div>
                    <HashDisplay value={entry.entry_hash} head={8} tail={6} />
                  </li>
                ))}
              </ul>
            )}
          </SectionCard>
        </FadeIn>
      )}
    </div>
  );
}
