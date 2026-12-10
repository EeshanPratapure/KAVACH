"use client";

import { ArrowLeft, CheckCircle2, ChevronDown, Eye, FileLock2, Gavel, Loader2, ShieldCheck, XCircle } from "lucide-react";
import Link from "next/link";
import { useCallback, useMemo, useState } from "react";

import { ApiErrorState } from "@/components/kavach/api-error";
import { HashDisplay } from "@/components/kavach/hash-display";
import { FadeIn } from "@/components/kavach/motion";
import { PageHeader } from "@/components/kavach/page-header";
import { SectionCard } from "@/components/kavach/section-card";
import { CardSkeleton, Facts } from "@/components/portals/shared";
import { DifficultyLabel } from "@/components/questions/badges";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { useApi } from "@/hooks/use-api";
import { formatDate, formatNumber, formatTime, relativeTime } from "@/lib/format";
import type { ApprovalRoundInfo, Decision, PaperItem, ReviewPackage } from "@/lib/types";
import { cn } from "@/lib/utils";
import { api } from "@/services/api";

import { ApprovalMeter, DecisionBadge, DecisionList, RoundStatusBadge, VerifyPanel } from "./shared";

const LETTERS = "ABCD";
const MIN_REJECT = 10;

function Questions({ pkg }: { pkg: ReviewPackage }) {
  const sections = useMemo(() => {
    const out: { name: string; items: PaperItem[] }[] = [];
    for (const it of pkg.items) {
      const last = out.at(-1);
      if (last && last.items[0].topic.id === it.topic.id) last.items.push(it);
      else out.push({ name: it.topic.name, items: [it] });
    }
    return out;
  }, [pkg.items]);

  return (
    <div className="flex flex-col">
      {sections.map((sec, i) => (
        <section key={sec.items[0].topic.id} className="border-t border-border first:border-t-0">
          <h3 className="flex items-baseline justify-between gap-2 bg-white/[0.015] px-5 py-2.5 text-[13px] font-medium text-foreground">
            <span>Section {i + 1} · {sec.name}</span>
            <span className="text-xs font-normal text-subtle">Questions {sec.items[0].position}–{sec.items.at(-1)!.position}</span>
          </h3>
          <ol className="divide-y divide-border">
            {sec.items.map((it) => (
              <li key={it.position} className="flex gap-3 px-5 py-3">
                <span className="w-7 shrink-0 pt-0.5 text-right font-mono text-xs tabular-nums text-subtle">{it.position}</span>
                <div className="min-w-0 flex-1">
                  <p className="text-[13px] leading-relaxed text-foreground">{it.text}</p>
                  <ul className="mt-2 grid grid-cols-1 gap-1.5 sm:grid-cols-2">
                    {it.options.map((o, j) => (
                      <li key={j} className={cn("flex items-start gap-2 rounded-md px-2.5 py-1.5 text-[13px] ring-1",
                        j === it.correct_index ? "bg-success/[0.07] text-foreground ring-success/25" : "text-muted-foreground ring-border")}>
                        <span className="font-mono text-xs text-subtle">{LETTERS[j]}</span>
                        <span className="min-w-0 flex-1">{o}</span>
                        {j === it.correct_index && <span className="inline-flex items-center gap-1 text-[11px] text-success"><CheckCircle2 className="size-3" aria-hidden /> Key</span>}
                      </li>
                    ))}
                  </ul>
                  <p className="mt-1.5 flex flex-wrap items-center gap-x-3 text-[11px] text-subtle">
                    <span className="font-mono">{it.code}</span> <DifficultyLabel difficulty={it.difficulty} />
                    {it.explanation && <span className="text-muted-foreground">Explanation: {it.explanation}</span>}
                  </p>
                </div>
              </li>
            ))}
          </ol>
        </section>
      ))}
    </div>
  );
}

function Centres({ pkg }: { pkg: ReviewPackage }) {
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const rows = pkg.variants.filter((v) => !q || `${v.code} ${v.centre.code} ${v.centre.name} ${v.centre.city}`.toLowerCase().includes(q.toLowerCase()));
  return (
    <div className="flex flex-col gap-3">
      <button type="button" onClick={() => setOpen((v) => !v)} aria-expanded={open} className="flex items-center gap-1.5 self-start text-xs text-muted-foreground hover:text-foreground">
        {open ? "Hide" : "Show"} the {formatNumber(pkg.variants.length)} centre variants
        <ChevronDown className={cn("size-3.5 transition-transform", open && "rotate-180")} aria-hidden />
      </button>
      {open && (
        <>
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search centre or Paper ID…" aria-label="Search centres" className="sm:w-72" />
          <ul className="max-h-64 divide-y divide-border overflow-y-auto rounded-lg ring-1 ring-border">
            {rows.slice(0, 200).map((v) => (
              <li key={v.code} className="flex flex-wrap items-center gap-x-3 px-3 py-2 text-xs">
                <span className="font-mono text-foreground">{v.code}</span>
                <span className="font-mono text-subtle">{v.centre.code}</span>
                <span className="text-muted-foreground">{v.centre.name}, {v.centre.city}</span>
                <span className={v.centre.mode === "online" ? "text-[var(--viz-online)]" : "text-[var(--viz-offline)]"}>{v.centre.mode}</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

function DecisionForm({ pkg, onDone }: { pkg: ReviewPackage; onDone: (message: string) => void }) {
  const [decision, setDecision] = useState<Decision | null>(null);
  const [comment, setComment] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const tooShort = decision === "reject" && comment.trim().length < MIN_REJECT;

  const submit = async () => {
    if (!decision) return;
    setBusy(true);
    setError("");
    try {
      const r = await api.decideRound(pkg.round.id, {
        decision, comment: comment.trim(), package_sha256: pkg.round.package_sha256, review_token: pkg.review_token,
      });
      onDone(r.message);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col gap-4">
      <div role="radiogroup" aria-label="Your decision" className="grid grid-cols-2 gap-2">
        {([["approve", "Approve", CheckCircle2, "ring-success/40 bg-success/[0.07] text-success"],
           ["reject", "Reject", XCircle, "ring-danger/40 bg-danger/[0.07] text-danger"]] as const).map(([value, label, Icon, active]) => (
          <button key={value} type="button" role="radio" aria-checked={decision === value} onClick={() => setDecision(value)}
            className={cn("flex items-center justify-center gap-2 rounded-lg px-3 py-2.5 text-sm font-medium ring-1 transition-colors",
              decision === value ? active : "text-muted-foreground ring-border hover:bg-white/[0.03]")}>
            <Icon className="size-4" aria-hidden /> {label}
          </button>
        ))}
      </div>
      <div className="flex flex-col gap-1.5">
        <label htmlFor="decision-comment" className="text-xs text-muted-foreground">
          Comment {decision === "reject" ? "(required — tell the Exam Controller what to fix)" : "(optional)"}
        </label>
        <Textarea id="decision-comment" value={comment} onChange={(e) => setComment(e.target.value)} maxLength={2000} rows={3}
          placeholder={decision === "reject" ? "e.g. Question 12 has two correct options." : "e.g. All 90 questions checked."} />
        {tooShort && <p className="text-[11px] text-warning">At least {MIN_REJECT} characters.</p>}
      </div>
      <label className="flex items-start gap-2.5 text-[13px] text-muted-foreground">
        <Checkbox checked={confirmed} onCheckedChange={(v) => setConfirmed(v === true)} className="mt-0.5"
          aria-label="I reviewed this exact package hash" />
        <span>I reviewed package <span className="font-mono text-foreground">{pkg.round.package_sha256.slice(0, 12)}…</span> and my
          decision applies to exactly this hash.</span>
      </label>
      {error && <p role="alert" className="rounded-lg bg-danger/10 px-3 py-2 text-sm text-danger ring-1 ring-danger/25">{error}</p>}
      <Button onClick={() => void submit()} disabled={busy || !decision || !confirmed || tooShort}
        variant={decision === "reject" ? "destructive" : "default"}>
        {busy ? <Loader2 className="animate-spin" /> : <Gavel />} Sign and submit {decision ? (decision === "approve" ? "approval" : "rejection") : "decision"}
      </Button>
      <p className="text-[11px] text-subtle">
        Your decision is signed with your Ed25519 key on the server and can&apos;t be changed afterwards. This review session
        expires at {formatTime(pkg.token_expires_at)}.
      </p>
    </div>
  );
}

function RoundSummary({ round }: { round: ApprovalRoundInfo }) {
  return (
    <Facts items={[
      ["Exam", <span key="e">{round.exam_name} <span className="font-mono text-xs text-subtle">{round.exam_code}</span></span>],
      ["Exam date", `${formatDate(round.exam_date)}, ${formatTime(round.exam_date)}`],
      ["Paper ID", <span key="p" className="font-mono">{round.paper_code}</span>],
      ["Centres", `${formatNumber(round.centres)} (${formatNumber(round.online)} online, ${formatNumber(round.offline)} offline)`],
      ["Round", <span key="r" className="font-mono">{round.code}</span>],
      ["Submitted", `${round.submitted_by}, ${relativeTime(round.submitted_at)}`],
      ["Paper SHA-256", <HashDisplay key="h1" value={round.paper_sha256} head={10} tail={8} />],
      ["Package SHA-256", <HashDisplay key="h2" value={round.package_sha256} head={10} tail={8} />],
    ]} />
  );
}

/** A trustee's view of one approval round: open the paper (one-time token), inspect it, decide. */
export function TrusteeRound({ roundId }: { roundId: number }) {
  const fetcher = useCallback(() => api.approvalRound(roundId), [roundId]);
  const state = useApi(fetcher);
  const [pkg, setPkg] = useState<ReviewPackage | null>(null);
  const [opening, setOpening] = useState(false);
  const [openError, setOpenError] = useState("");
  const [done, setDone] = useState("");

  const round = pkg && !done ? pkg.round : state.data;

  const open = async () => {
    setOpening(true);
    setOpenError("");
    try {
      setPkg(await api.reviewRound(roundId));
    } catch (e) {
      setOpenError(e instanceof Error ? e.message : String(e));
      void state.refresh();
    } finally {
      setOpening(false);
    }
  };

  const back = <Button variant="ghost" nativeButton={false} render={<Link href="/trustee" />}><ArrowLeft /> Trustee Desk</Button>;

  if (state.error && !state.data) {
    return <div className="flex flex-col gap-6">{back}<ApiErrorState error={state.error} onRetry={() => void state.refresh()} /></div>;
  }
  if (!round) return <CardSkeleton rows={8} />;

  return (
    <div className="flex flex-col gap-8">
      <PageHeader eyebrow={`Approval round ${round.code}`} title={round.exam_name} icon={FileLock2}
        description="Review the full examination paper and its centre package, then approve or reject this exact hash."
        actions={back} />

      {done && (
        <p role="status" className="flex items-center gap-2 rounded-lg bg-success/10 px-4 py-2.5 text-sm text-success ring-1 ring-success/20">
          <ShieldCheck className="size-4 shrink-0" aria-hidden /> {done}
        </p>
      )}

      <FadeIn className="grid grid-cols-1 gap-4 lg:grid-cols-[1fr_22rem]">
        <SectionCard title="Package under review" action={<RoundStatusBadge status={round.status} />}>
          <RoundSummary round={round} />
          {pkg && !done && <div className="mt-5"><Centres pkg={pkg} /></div>}
        </SectionCard>

        <SectionCard title="Your decision" className="lg:sticky lg:top-20 lg:self-start">
          {pkg && !done ? (
            <DecisionForm pkg={pkg} onDone={(m) => { setDone(m); setPkg(null); void state.refresh(); }} />
          ) : round.can_decide ? (
            <div className="flex flex-col gap-3">
              <p className="text-sm text-muted-foreground">
                Opening the paper is logged in the audit trail and starts a one-time review session for your decision.
              </p>
              {openError && <p role="alert" className="text-sm text-danger">{openError}</p>}
              <Button onClick={() => void open()} disabled={opening}>
                {opening ? <Loader2 className="animate-spin" /> : <Eye />} Open paper for review
              </Button>
            </div>
          ) : (
            <div className="flex flex-col gap-3 text-sm">
              <p className="flex items-center gap-2 text-muted-foreground">You: <DecisionBadge decision={round.my_decision} /></p>
              {round.status === "open" && round.my_decision && (
                <p className="text-muted-foreground">Waiting for the other trustees. You&apos;ll see every decision when the round closes.</p>
              )}
              {round.status !== "open" && round.closed_reason && <p className="text-muted-foreground">{round.closed_reason}</p>}
              {openError && <p role="alert" className="text-danger">{openError}</p>}
            </div>
          )}
        </SectionCard>
      </FadeIn>

      {pkg && !done && (
        <>
          {pkg.instructions && (
            <SectionCard title="Candidate instructions" description={`${pkg.duration_minutes} minutes · ${pkg.items.length} questions`}>
              <p className="text-sm whitespace-pre-line text-muted-foreground">{pkg.instructions}</p>
            </SectionCard>
          )}
          <SectionCard title="Master paper" description="Every question with its options and answer key, in section order." bodyClassName="p-0">
            <Questions pkg={pkg} />
          </SectionCard>
        </>
      )}

      {round.status !== "open" && round.decisions && (
        <SectionCard title="Trustee decisions" action={<ApprovalMeter round={round} className="items-end" />}>
          <div className="flex flex-col gap-5">
            <DecisionList round={round} />
            <VerifyPanel roundId={round.id} />
          </div>
        </SectionCard>
      )}
    </div>
  );
}
