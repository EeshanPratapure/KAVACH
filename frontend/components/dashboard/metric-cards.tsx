"use client";

import { Building2, KeyRound, Library, Users, Wifi, WifiOff } from "lucide-react";

import { Stagger, StaggerItem } from "@/components/kavach/motion";
import { StatCard } from "@/components/kavach/stat-card";
import { formatNumber } from "@/lib/format";
import type { DashboardSummary } from "@/lib/types";

import { Meter } from "./chart-kit";

export function MetricCards({ summary, loading }: { summary?: DashboardSummary; loading: boolean }) {
  const c = summary?.centres;
  const q = summary?.questions;
  const rules = summary?.rules;
  const setters = summary?.setters ?? [];
  const settersComplete = setters.filter((s) => s.submitted >= s.quota).length;

  return (
    <Stagger className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6">
      <StaggerItem>
        <StatCard
          label="Examination centres"
          icon={Building2}
          loading={loading}
          value={c?.total}
          hint="Sample centre records — not live sites"
          footer={
            c && (
              <div className="flex h-1.5 gap-0.5" role="img" aria-label={`${c.online} online, ${c.offline} offline`}>
                <div className="rounded-full bg-viz-online" style={{ width: `${(c.online / c.total) * 100}%` }} />
                <div className="rounded-full bg-viz-offline" style={{ width: `${(c.offline / c.total) * 100}%` }} />
              </div>
            )
          }
        />
      </StaggerItem>
      <StaggerItem>
        <StatCard
          label="Online centres"
          icon={Wifi}
          loading={loading}
          value={c?.online}
          hint={c && `${Math.round((c.online / c.total) * 100)}% of network · live delivery`}
          footer={c && <Meter percent={(c.online / c.total) * 100} color="var(--viz-online)" />}
        />
      </StaggerItem>
      <StaggerItem>
        <StatCard
          label="Offline centres"
          icon={WifiOff}
          loading={loading}
          value={c?.offline}
          hint="Encrypted packages, local verification"
          footer={c && <Meter percent={(c.offline / c.total) * 100} color="var(--viz-offline)" />}
        />
      </StaggerItem>
      <StaggerItem>
        <StatCard
          label="Question bank target"
          icon={Library}
          loading={loading}
          value={q?.target}
          hint={q && (q.sample_approved
            ? `${formatNumber(q.approved)} approved · ${formatNumber(q.sample_approved)} synthetic, seed-approved`
            : `${formatNumber(q.total)} received · ${formatNumber(q.approved)} approved`)}
          footer={q && <Meter percent={(q.approved / q.target) * 100} />}
        />
      </StaggerItem>
      <StaggerItem>
        <StatCard
          label="Question setters"
          icon={Users}
          loading={loading}
          value={summary ? setters.length : undefined}
          hint={rules && `${rules.questions_per_setter} questions each · ${settersComplete} complete`}
          footer={summary && <Meter percent={setters.length ? (settersComplete / setters.length) * 100 : 0} />}
        />
      </StaggerItem>
      <StaggerItem>
        <StatCard
          label="Trustee approval rule"
          icon={KeyRound}
          loading={loading}
          display={
            rules && (
              <>
                {rules.min_trustee_approvals}
                <span className="text-lg font-medium text-subtle"> of {rules.total_trustees}</span>
              </>
            )
          }
          hint="Distinct approvals to release a paper"
          footer={
            rules && (
              <div className="flex gap-1" role="img" aria-label={`${rules.min_trustee_approvals} of ${rules.total_trustees} required`}>
                {Array.from({ length: rules.total_trustees }, (_, i) => (
                  <span
                    key={i}
                    className={`h-1.5 flex-1 rounded-full ${i < rules.min_trustee_approvals ? "bg-primary" : "bg-white/[0.08]"}`}
                  />
                ))}
              </div>
            )
          }
        />
      </StaggerItem>
    </Stagger>
  );
}
