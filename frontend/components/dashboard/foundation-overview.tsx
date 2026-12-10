"use client";

import { CircleDashed, Database, KeyRound, Users, Vault } from "lucide-react";

import { ApiErrorState } from "@/components/kavach/api-error";
import { FadeIn, Stagger, StaggerItem } from "@/components/kavach/motion";
import { SectionCard } from "@/components/kavach/section-card";
import { StatCard } from "@/components/kavach/stat-card";
import { StatusBadge } from "@/components/kavach/status-badge";
import { useApi } from "@/hooks/use-api";
import { NAV_SECTIONS } from "@/lib/navigation";
import { api } from "@/services/api";

function SplitBar({ a, b, labelA, labelB }: { a: number; b: number; labelA: string; labelB: string }) {
  const pct = a + b ? (a / (a + b)) * 100 : 0;
  return (
    <div className="flex flex-col gap-2">
      <div className="flex h-1.5 overflow-hidden rounded-full bg-white/[0.05]">
        <div className="h-full bg-primary" style={{ width: `${pct}%` }} />
        <div className="h-full bg-indigo/70" style={{ width: `${100 - pct}%` }} />
      </div>
      <div className="flex justify-between text-[11px] text-subtle">
        <span className="flex items-center gap-1.5">
          <span className="size-1.5 rounded-full bg-primary" />
          {labelA}
        </span>
        <span className="flex items-center gap-1.5">
          <span className="size-1.5 rounded-full bg-indigo/70" />
          {labelB}
        </span>
      </div>
    </div>
  );
}

function Meter({ value, total, label }: { value: number; total: number; label: string }) {
  const pct = total ? (value / total) * 100 : 0;
  return (
    <div className="flex flex-col gap-2">
      <div className="h-1.5 overflow-hidden rounded-full bg-white/[0.05]">
        <div className="h-full rounded-full bg-success" style={{ width: `${pct}%` }} />
      </div>
      <span className="text-[11px] text-subtle">
        {label} · {pct.toFixed(1)}%
      </span>
    </div>
  );
}

export function FoundationOverview() {
  const { data, error, loading, refresh } = useApi(api.overview);
  const commandCentre = NAV_SECTIONS[0].items[0];

  if (error && !data) return <ApiErrorState error={error} onRetry={refresh} />;

  return (
    <div className="flex flex-col gap-6">
      <Stagger className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StaggerItem>
          <StatCard
            label="Examination centres"
            icon={Database}
            loading={loading}
            value={data?.centres.total}
            hint="Registered across India"
            footer={
              data && (
                <SplitBar
                  a={data.centres.online}
                  b={data.centres.offline}
                  labelA={`${data.centres.online} online`}
                  labelB={`${data.centres.offline} offline`}
                />
              )
            }
          />
        </StaggerItem>
        <StaggerItem>
          <StatCard
            label="Question bank"
            icon={Vault}
            loading={loading}
            value={data?.questions.total}
            hint={data && `${data.topics.length} topics · ${data.questions.pending} awaiting review`}
            footer={data && <Meter value={data.questions.approved} total={data.questions.total} label={`${data.questions.approved.toLocaleString("en-IN")} approved`} />}
          />
        </StaggerItem>
        <StaggerItem>
          <StatCard
            label="Question setters"
            icon={Users}
            loading={loading}
            value={data?.setters}
            hint={data && `${data.rules.questions_per_setter} questions each`}
            footer={data && <Meter value={data.questions.total} total={data.setters * data.rules.questions_per_setter} label="Submissions received" />}
          />
        </StaggerItem>
        <StaggerItem>
          <StatCard
            label="Trustees"
            icon={KeyRound}
            loading={loading}
            value={data?.trustees}
            hint={data && `${data.rules.min_trustee_approvals} distinct approvals release a paper`}
            footer={
              data && (
                <div className="flex gap-1.5">
                  {Array.from({ length: data.trustees }, (_, i) => (
                    <span
                      key={i}
                      className={`h-1.5 flex-1 rounded-full ${i < data.rules.min_trustee_approvals ? "bg-primary" : "bg-white/[0.08]"}`}
                    />
                  ))}
                </div>
              )
            }
          />
        </StaggerItem>
      </Stagger>

      <FadeIn delay={0.2}>
        <SectionCard
          title="Full Command Centre"
          description="The live data above comes from the backend. The full dashboard is built in Phase 2."
          action={
            <StatusBadge tone="warning" dot>
              Planned · Phase 2
            </StatusBadge>
          }
        >
          <ul className="grid gap-3 sm:grid-cols-2">
            {commandCentre.capabilities.map((c) => (
              <li key={c} className="flex items-start gap-3 text-sm text-muted-foreground">
                <CircleDashed className="mt-0.5 size-4 shrink-0 text-subtle" strokeWidth={1.8} />
                {c}
              </li>
            ))}
          </ul>
        </SectionCard>
      </FadeIn>
    </div>
  );
}
