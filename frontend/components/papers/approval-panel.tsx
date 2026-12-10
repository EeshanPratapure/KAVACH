"use client";

import { ChevronDown, Gavel, Loader2, Send, ShieldCheck, Truck, Undo2, XCircle } from "lucide-react";
import { useCallback, useState } from "react";

import { ApprovalMeter, DecisionList, RoundStatusBadge, VerifyPanel } from "@/components/approvals/shared";
import { ApiErrorState } from "@/components/kavach/api-error";
import { HashDisplay } from "@/components/kavach/hash-display";
import { SectionCard } from "@/components/kavach/section-card";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";
import { useApi } from "@/hooks/use-api";
import { formatDate, formatTime, relativeTime } from "@/lib/format";
import type { ApprovalRoundInfo } from "@/lib/types";
import { cn } from "@/lib/utils";
import { api } from "@/services/api";

import { CardSkeleton } from "../portals/shared";

function RoundHistory({ round }: { round: ApprovalRoundInfo }) {
  const [open, setOpen] = useState(false);
  return (
    <li className="py-3 first:pt-0 last:pb-0">
      <button type="button" onClick={() => setOpen((v) => !v)} aria-expanded={open}
        className="flex w-full flex-wrap items-center gap-x-3 gap-y-1 text-left">
        <span className="font-mono text-xs text-foreground">{round.code}</span>
        <RoundStatusBadge status={round.status} />
        <span className="text-xs text-subtle">
          {round.approvals ?? 0}/{round.required} approvals · submitted {formatDate(round.submitted_at)}, {formatTime(round.submitted_at)}
        </span>
        <ChevronDown className={cn("ml-auto size-4 text-subtle transition-transform", open && "rotate-180")} aria-hidden />
      </button>
      {open && (
        <div className="mt-3 flex flex-col gap-4 rounded-lg bg-white/[0.02] p-4 ring-1 ring-border">
          {round.closed_reason && <p className="text-[13px] text-muted-foreground">{round.closed_reason}</p>}
          <HashDisplay label="Package SHA-256" value={round.package_sha256} />
          <DecisionList round={round} />
          <VerifyPanel roundId={round.id} />
        </div>
      )}
    </li>
  );
}

/** Exam Controller: submit a finalised paper, follow its 3-of-5 progress, see each decision (read-only). */
export function ApprovalPanel({ examId, onChanged }: { examId: number; onChanged: (note: string) => void }) {
  const fetcher = useCallback(() => api.approvalStatus(examId), [examId]);
  const state = useApi(fetcher, { refreshInterval: 15_000 });
  const [dialog, setDialog] = useState<"submit" | "withdraw" | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const act = async (kind: "submit" | "withdraw") => {
    setBusy(true);
    setError("");
    try {
      if (kind === "submit") await api.submitForApproval(examId);
      else await api.withdrawApproval(examId, reason);
      setDialog(null);
      setReason("");
      await state.refresh();
      onChanged(kind === "submit"
        ? "Submitted for trustee approval. All five trustees were notified."
        : "Approval round withdrawn. The paper is finalised again and can be reopened.");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const s = state.data;
  const cur = s?.current ?? null;
  const last = s?.rounds[0];
  const history = s ? s.rounds.filter((r) => r.id !== cur?.id) : [];

  return (
    <SectionCard
      title="Trustee approval"
      description="At least 3 of the 5 trustees must approve this exact package. Any rejection or change stops release."
      action={<Gavel className="size-4 text-subtle" aria-hidden />}
    >
      {state.error && !s ? (
        <ApiErrorState error={state.error} onRetry={() => void state.refresh()} />
      ) : !s ? (
        <CardSkeleton rows={4} />
      ) : (
        <div className="flex flex-col gap-5">
          {s.eligible_for_distribution && (
            <p role="status" className="flex items-start gap-2 rounded-lg bg-success/10 px-4 py-3 text-sm text-success ring-1 ring-success/20">
              <Truck className="mt-0.5 size-4 shrink-0" aria-hidden />
              Approved by {last?.approvals} trustees with valid signatures — eligible for Centre Distribution (Phase 7).
            </p>
          )}
          {!cur && last?.status === "rejected" && (
            <div role="alert" className="rounded-lg bg-danger/[0.07] px-4 py-3 text-sm ring-1 ring-danger/25">
              <p className="flex items-center gap-2 font-medium text-danger"><XCircle className="size-4" aria-hidden /> Release stopped: a trustee rejected round {last.code}</p>
              <p className="mt-1 text-muted-foreground">{last.closed_reason}</p>
              <p className="mt-1 text-xs text-subtle">Reopen the paper to fix it, then finalise and submit again — or resubmit unchanged.</p>
            </div>
          )}
          {!cur && last?.status === "invalidated" && (
            <p role="alert" className="rounded-lg bg-danger/[0.07] px-4 py-3 text-sm text-danger ring-1 ring-danger/25">
              Round {last.code} was voided because the paper changed after submission. Its approvals no longer count.
            </p>
          )}

          {cur ? (
            <div className="flex flex-col gap-5">
              <div className="flex flex-col gap-4 rounded-lg bg-white/[0.02] p-4 ring-1 ring-border sm:flex-row sm:items-start sm:justify-between">
                <div className="flex flex-col gap-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs text-foreground">{cur.code}</span>
                    <RoundStatusBadge status={cur.status} />
                  </div>
                  <ApprovalMeter round={cur} />
                  <p className="text-xs text-subtle">Submitted by {cur.submitted_by} {relativeTime(cur.submitted_at)}</p>
                </div>
                <div className="flex flex-col gap-2 sm:items-end">
                  <HashDisplay label="Package SHA-256" value={cur.package_sha256} head={8} tail={6} />
                  <Button size="sm" variant="ghost" onClick={() => setDialog("withdraw")} disabled={busy}>
                    <Undo2 /> Withdraw
                  </Button>
                </div>
              </div>
              <div>
                <p className="mb-3 text-xs font-medium text-subtle">Trustee decisions (read-only)</p>
                <DecisionList round={cur} />
              </div>
            </div>
          ) : s.can_submit ? (
            <div className="flex flex-col items-start gap-3 rounded-lg bg-white/[0.02] p-4 ring-1 ring-border">
              <p className="text-sm text-muted-foreground">
                The paper is locked. Submitting fixes the SHA-256 of the whole package — paper, exam details and every
                centre variant — and asks the 5 trustees to review it in their portal.
              </p>
              <Button onClick={() => setDialog("submit")} disabled={busy}><Send /> Submit for trustee approval</Button>
            </div>
          ) : null}

          {error && <p role="alert" className="text-sm text-danger">{error}</p>}

          {history.length > 0 && (
            <div>
              <p className="mb-3 text-xs font-medium text-subtle">Approval history</p>
              <ul className="divide-y divide-border">{history.map((r) => <RoundHistory key={r.id} round={r} />)}</ul>
            </div>
          )}
          {cur && (
            <p className="flex items-center gap-1.5 text-xs text-subtle">
              <ShieldCheck className="size-3.5" aria-hidden /> Each decision is signed with the trustee&apos;s Ed25519 key and
              re-verified before the paper is marked approved.
            </p>
          )}
        </div>
      )}

      <Dialog open={dialog !== null} onOpenChange={(o) => { if (!o && !busy) setDialog(null); }}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>{dialog === "submit" ? "Submit for trustee approval?" : "Withdraw this approval round?"}</DialogTitle>
            <DialogDescription render={<div />}>
              {dialog === "submit" ? (
                <p>The paper stays locked while trustees review it. You can&apos;t approve it yourself. The trustees are
                  notified by WhatsApp (or a labelled simulation if Twilio isn&apos;t configured); they decide only in the portal.</p>
              ) : (
                <p>Decisions already made in this round stop counting. The trustees are told no action is needed.</p>
              )}
            </DialogDescription>
          </DialogHeader>
          {dialog === "withdraw" && (
            <Textarea value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Reason (optional)" aria-label="Reason" maxLength={500} />
          )}
          {error && <p role="alert" className="text-sm text-danger">{error}</p>}
          <DialogFooter>
            <Button variant="ghost" onClick={() => setDialog(null)} disabled={busy}>Cancel</Button>
            <Button variant={dialog === "withdraw" ? "destructive" : "default"} onClick={() => void act(dialog!)} disabled={busy}>
              {busy && <Loader2 className="animate-spin" />} {dialog === "submit" ? "Submit" : "Withdraw"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </SectionCard>
  );
}
