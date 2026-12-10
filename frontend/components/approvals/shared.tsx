"use client";

import { Ban, CheckCircle2, CircleDashed, Clock3, Loader2, ShieldAlert, ShieldCheck, Undo2, XCircle } from "lucide-react";
import { useState } from "react";

import { HashDisplay } from "@/components/kavach/hash-display";
import { StatusBadge } from "@/components/kavach/status-badge";
import { Button } from "@/components/ui/button";
import { useApi } from "@/hooks/use-api";
import { initials, relativeTime } from "@/lib/format";
import type { ApprovalRoundInfo, Decision, DecisionInfo, RoundStatus, VerifyReport } from "@/lib/types";
import { cn } from "@/lib/utils";
import { api } from "@/services/api";

/** Round lifecycle — icon + label, never colour alone. */
export function RoundStatusBadge({ status }: { status: RoundStatus }) {
  switch (status) {
    case "open":
      return <StatusBadge tone="warning" icon={<Clock3 />}>Awaiting trustees</StatusBadge>;
    case "approved":
      return <StatusBadge tone="success" icon={<CheckCircle2 />}>Approved</StatusBadge>;
    case "rejected":
      return <StatusBadge tone="danger" icon={<XCircle />}>Rejected</StatusBadge>;
    case "withdrawn":
      return <StatusBadge tone="neutral" icon={<Undo2 />}>Withdrawn</StatusBadge>;
    case "invalidated":
      return <StatusBadge tone="danger" icon={<Ban />}>Voided — paper changed</StatusBadge>;
  }
}

export function DecisionBadge({ decision }: { decision: Decision | null }) {
  if (decision === "approve") return <StatusBadge tone="success" icon={<CheckCircle2 />}>Approved</StatusBadge>;
  if (decision === "reject") return <StatusBadge tone="danger" icon={<XCircle />}>Rejected</StatusBadge>;
  return <StatusBadge tone="neutral" icon={<CircleDashed />}>No decision</StatusBadge>;
}

/** "2 / 3" with one segment per required approval. Hidden counts (trustee, open round) show a note. */
export function ApprovalMeter({ round, className }: { round: ApprovalRoundInfo; className?: string }) {
  if (round.approvals === null) {
    return (
      <p className={cn("text-xs text-muted-foreground", className)}>
        Other trustees&apos; decisions stay hidden until the round closes, so each trustee decides independently.
      </p>
    );
  }
  const got = Math.min(round.approvals, round.required);
  return (
    <div className={cn("flex flex-col gap-2", className)}>
      <div className="flex items-baseline gap-2">
        <span className="text-2xl font-semibold tracking-tight text-foreground tabular-nums">
          {round.approvals}/{round.required}
        </span>
        <span className="text-xs text-muted-foreground">
          approvals needed from {round.total_trustees} trustees
          {round.rejections ? ` · ${round.rejections} rejection` : ""}
        </span>
      </div>
      <div className="flex w-full max-w-60 gap-1.5" role="img" aria-label={`${round.approvals} of ${round.required} approvals`}>
        {Array.from({ length: round.required }, (_, i) => (
          <span key={i} className={cn("h-2 flex-1 rounded-full", i < got ? "bg-success" : "bg-white/[0.08]")} />
        ))}
      </div>
    </div>
  );
}

function SignatureState({ d }: { d: DecisionInfo }) {
  return d.signature_valid ? (
    <span className="inline-flex items-center gap-1 text-[11px] text-success">
      <ShieldCheck className="size-3.5" aria-hidden /> Ed25519 signature valid
    </span>
  ) : (
    <span className="inline-flex items-center gap-1 text-[11px] text-danger" title={d.problems.join("; ")}>
      <ShieldAlert className="size-3.5" aria-hidden /> Invalid: {d.problems.join("; ")}
    </span>
  );
}

/** Every trustee with their decision in this round (read-only). Trustees who haven't decided show as waiting. */
export function DecisionList({ round }: { round: ApprovalRoundInfo }) {
  const keys = useApi(api.trusteeKeys);
  if (round.decisions === null) return null;
  const byCode = new Map(round.decisions.map((d) => [d.trustee.code, d]));
  const roster = keys.data?.map((k) => k.trustee) ?? round.decisions.map((d) => d.trustee);
  const waitingLabel = round.status === "open" ? "Awaiting decision" : "Did not decide";

  return (
    <ul className="divide-y divide-border">
      {roster.map((t) => {
        const d = byCode.get(t.code);
        return (
          <li key={t.code} className="flex gap-3 py-3 first:pt-0 last:pb-0">
            <span className="inline-flex size-8 shrink-0 items-center justify-center rounded-full bg-surface-raised text-[11px] font-semibold text-muted-foreground ring-1 ring-border">
              {initials(t.name)}
            </span>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                <span className="text-[13px] font-medium text-foreground">{t.name}</span>
                <span className="font-mono text-[11px] text-subtle">{t.code}</span>
                {d ? <DecisionBadge decision={d.decision} /> : (
                  <span className="inline-flex items-center gap-1 text-[11px] text-subtle"><CircleDashed className="size-3" aria-hidden /> {waitingLabel}</span>
                )}
              </div>
              {d && (
                <div className="mt-1 flex flex-col gap-1">
                  {d.comment && <p className="text-[13px] text-muted-foreground">“{d.comment}”</p>}
                  <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-subtle">
                    <span>{relativeTime(d.decided_at)}</span>
                    <SignatureState d={d} />
                    <span className="font-mono">key {d.key_id}</span>
                  </p>
                </div>
              )}
            </div>
          </li>
        );
      })}
    </ul>
  );
}

/** Re-runs the backend check: package hash unchanged, every signature valid, distinct approvals counted. */
export function VerifyPanel({ roundId }: { roundId: number }) {
  const [report, setReport] = useState<VerifyReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const run = async () => {
    setBusy(true);
    setError("");
    try {
      setReport(await api.verifyRound(roundId));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const ok = report && report.package_ok && report.paper_ok && report.all_signatures_valid;
  return (
    <div className="flex flex-col gap-3">
      <Button size="sm" variant="outline" className="self-start" onClick={() => void run()} disabled={busy}>
        {busy ? <Loader2 className="animate-spin" /> : <ShieldCheck />} Verify signatures and hash
      </Button>
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      {report && (
        <div role="status" className={cn("rounded-lg p-3 text-[13px] ring-1", ok ? "bg-success/[0.06] ring-success/20" : "bg-danger/[0.06] ring-danger/25")}>
          <p className={cn("flex items-center gap-1.5 font-medium", ok ? "text-success" : "text-danger")}>
            {ok ? <ShieldCheck className="size-4" aria-hidden /> : <ShieldAlert className="size-4" aria-hidden />}
            {ok ? "Verified" : "Verification found problems"} · {report.valid_approvals} valid approval
            {report.valid_approvals === 1 ? "" : "s"} of {report.required} needed
          </p>
          <ul className="mt-2 flex flex-col gap-1 text-xs text-muted-foreground">
            <li>Package hash unchanged since submission: <b className={report.package_ok ? "text-success" : "text-danger"}>{report.package_ok ? "yes" : "no"}</b></li>
            <li>Paper content matches its finalised hash: <b className={report.paper_ok ? "text-success" : "text-danger"}>{report.paper_ok ? "yes" : "no"}</b></li>
            {report.decisions.map((c) => (
              <li key={c.decision_id}>
                {c.trustee} ({c.decision}): {c.valid ? <span className="text-success">signature valid</span>
                  : <span className="text-danger">{c.problems.join("; ")}</span>}
              </li>
            ))}
          </ul>
          {!report.package_ok && (
            <div className="mt-2"><HashDisplay label="Current package" value={report.current_package_sha256} head={10} tail={8} /></div>
          )}
        </div>
      )}
    </div>
  );
}
