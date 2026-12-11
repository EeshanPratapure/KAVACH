"use client";

import { Check, Clock3, Minus, X } from "lucide-react";
import Link from "next/link";

import { HashDisplay } from "@/components/kavach/hash-display";
import { SectionCard } from "@/components/kavach/section-card";
import { SourceBadge } from "@/components/kavach/source-badge";
import { StatusBadge, type Tone } from "@/components/kavach/status-badge";
import { Stagger, StaggerItem } from "@/components/kavach/motion";
import { initials, relativeTime } from "@/lib/format";
import type { CommandCentreData, ExamSession, TrusteeDecision } from "@/lib/types";
import { cn } from "@/lib/utils";

const DECISION: Record<TrusteeDecision, { label: string; tone: Tone; icon: typeof Check; verb: string }> = {
  approved: { label: "Approved", tone: "success", icon: Check, verb: "Approved" },
  pending: { label: "Awaiting decision", tone: "warning", icon: Clock3, verb: "Notified" },
  rejected: { label: "Rejected", tone: "danger", icon: X, verb: "Rejected" },
  idle: { label: "No decision", tone: "neutral", icon: Minus, verb: "" },
};

export function TrusteeApprovals({
  trustees,
  approvals,
  exam,
}: {
  trustees: CommandCentreData["trustees"];
  approvals: CommandCentreData["approvals"];
  exam: ExamSession | null;
}) {
  const remaining = Math.max(0, approvals.required - approvals.received);
  const inRound = trustees.some((t) => t.decision !== "idle");

  return (
    <SectionCard
      title="Trustee approvals"
      description={`${inRound && exam?.paperCode ? `${exam.paperCode} · ` : ""}release requires ${approvals.required} of ${approvals.total} distinct trustees`}
      action={<SourceBadge source="live" compact note="Signed decisions from the newest examination's approval round." />}
    >
      <div className="flex flex-col gap-6">
        {/* Approval progress: one slot per required approval */}
        <div className="flex flex-col gap-4 rounded-lg bg-white/[0.02] p-4 ring-1 ring-border sm:flex-row sm:items-center sm:justify-between">
          <div className="flex flex-col gap-2.5">
            <div className="flex items-baseline gap-2">
              <span className="text-3xl font-semibold tracking-tight text-foreground">{approvals.received}</span>
              <span className="text-sm text-muted-foreground">of {approvals.required} required approvals</span>
            </div>
            <div className="flex w-56 gap-1.5" role="img" aria-label={`${approvals.received} of ${approvals.required} approvals received`}>
              {Array.from({ length: approvals.required }, (_, i) => (
                <span key={i} className={cn("h-2 flex-1 rounded-full", i < approvals.received ? "bg-success" : "bg-white/[0.08]")} />
              ))}
            </div>
            <span className="text-xs text-subtle">
              {!inRound
                ? "No paper has been submitted for trustee approval"
                : remaining > 0
                  ? `${remaining} more approval${remaining > 1 ? "s" : ""} needed · ${approvals.pending} trustees pending`
                  : "Threshold met — paper can be released"}
            </span>
          </div>
          {inRound && exam?.paperHash && (
            <div className="flex flex-col gap-1.5 sm:items-end">
              <span className="text-[11px] text-subtle">Approvals are bound to this package hash</span>
              <HashDisplay label="SHA-256" value={exam.paperHash} head={8} tail={6} />
            </div>
          )}
        </div>

        <Stagger className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-5" stagger={0.04}>
          {trustees.map((t) => {
            const d = DECISION[t.decision];
            const Icon = d.icon;
            return (
              <StaggerItem key={t.code}>
                <Link
                  href="/approvals"
                  className="group flex h-full flex-col gap-3 rounded-lg bg-white/[0.02] p-3.5 ring-1 ring-border outline-none transition-colors hover:bg-white/[0.04] hover:ring-border-strong focus-visible:ring-2 focus-visible:ring-ring"
                >
                  <div className="flex items-center justify-between">
                    <span className="relative inline-flex size-9 items-center justify-center rounded-full bg-surface-raised text-xs font-semibold text-muted-foreground ring-1 ring-border-strong">
                      {initials(t.name)}
                      <span
                        className={cn(
                          "absolute -right-0.5 -bottom-0.5 inline-flex size-4 items-center justify-center rounded-full ring-2 ring-card",
                          t.decision === "approved" && "bg-success text-[#0b0c10]",
                          t.decision === "pending" && "bg-warning text-[#0b0c10]",
                          t.decision === "rejected" && "bg-danger text-white",
                        )}
                      >
                        <Icon className="size-2.5" strokeWidth={3} />
                      </span>
                    </span>
                    <span className="font-mono text-[11px] text-subtle">{t.code}</span>
                  </div>
                  <div className="min-w-0">
                    <div className="truncate text-[13px] font-medium text-foreground">{t.name}</div>
                    <div className="truncate text-[11px] text-subtle">{t.designation}</div>
                  </div>
                  <div className="mt-auto flex flex-col items-start gap-1.5">
                    <StatusBadge tone={d.tone} className="h-5 px-2 text-[11px]">
                      {d.label}
                    </StatusBadge>
                    {d.verb && (
                      <span className="text-[11px] text-subtle">
                        {d.verb} {relativeTime(t.at)}
                      </span>
                    )}
                  </div>
                </Link>
              </StaggerItem>
            );
          })}
        </Stagger>
      </div>
    </SectionCard>
  );
}
