"use client";

import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Download,
  FileStack,
  Fingerprint,
  KeyRound,
  ListChecks,
  Loader2,
  Lock,
  LockOpen,
  Pencil,
  RefreshCw,
  Sparkles,
  Trash2,
  XCircle,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useState, type ReactNode } from "react";

import { ApiErrorState } from "@/components/kavach/api-error";
import { EmptyState } from "@/components/kavach/empty-state";
import { HashDisplay } from "@/components/kavach/hash-display";
import { FadeIn } from "@/components/kavach/motion";
import { PageHeader } from "@/components/kavach/page-header";
import { SectionCard } from "@/components/kavach/section-card";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { useApi } from "@/hooks/use-api";
import { formatDate, formatNumber, formatTime, relativeTime } from "@/lib/format";
import type { Difficulty, ExamInfo, ExamSetup, PaperInfo, PaperShortage } from "@/lib/types";
import { ApiError, api, downloadFile } from "@/services/api";

import { BarRow, CardSkeleton } from "../portals/shared";
import { ApprovalPanel } from "./approval-panel";
import { ExamForm } from "./exam-form";
import { PaperQuestions } from "./paper-questions";
import { PaperVariants } from "./paper-variants";
import { PaperStatusBadge } from "./status";

const DIFF_COLOR: Record<Difficulty, string> = {
  easy: "var(--viz-easy)",
  medium: "var(--viz-medium)",
  hard: "var(--viz-hard)",
};

function errorText(e: unknown) {
  return e instanceof Error ? e.message : String(e);
}

function DownloadAction({ path, filename, children, variant = "outline" }: {
  path: string; filename: string; children: ReactNode; variant?: "outline" | "ghost";
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return (
    <span className="inline-flex flex-col">
      <Button size="sm" variant={variant} disabled={busy} onClick={async () => {
        setBusy(true);
        setError("");
        try {
          await downloadFile(path, filename);
        } catch (e) {
          setError(errorText(e));
        } finally {
          setBusy(false);
        }
      }}>
        {busy ? <Loader2 className="animate-spin" /> : null}
        {children}
      </Button>
      {error && <span role="alert" className="mt-1 text-[11px] text-danger">{error}</span>}
    </span>
  );
}

function Confirm({ open, title, description, confirmLabel, tone = "default", busy, onConfirm, onClose }: {
  open: boolean; title: string; description: ReactNode; confirmLabel: string; tone?: "default" | "destructive";
  busy: boolean; onConfirm: () => void; onClose: () => void;
}) {
  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o && !busy) onClose(); }}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription render={<div />}>{description}</DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button variant="ghost" onClick={onClose} disabled={busy}>Cancel</Button>
          <Button variant={tone === "destructive" ? "destructive" : "default"} onClick={onConfirm} disabled={busy}>
            {busy && <Loader2 className="animate-spin" />} {confirmLabel}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function ShortagePanel({ shortage }: { shortage: PaperShortage }) {
  return (
    <div role="alert" className="rounded-xl bg-warning/[0.06] p-4 ring-1 ring-warning/25">
      <p className="flex items-start gap-2 text-sm font-medium text-warning">
        <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden /> {shortage.message}
      </p>
      <ul className="mt-3 flex flex-col gap-1.5 pl-6 text-[13px] text-muted-foreground">
        {shortage.shortages.map((s, i) => (
          <li key={i} className="list-disc">
            <span className="font-mono text-xs text-subtle">{s.topic}</span> {s.reason}
          </li>
        ))}
      </ul>
      <Button size="sm" variant="outline" className="mt-3" nativeButton={false} render={<Link href="/questions/review" />}>
        Open review queue
      </Button>
    </div>
  );
}

function Validation({ paper }: { paper: PaperInfo }) {
  return (
    <ul className="flex flex-col gap-3">
      {paper.validation.checks.map((c) => (
        <li key={c.key} className="flex items-start gap-2.5">
          {c.ok ? <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-success" aria-label="Pass" />
            : <XCircle className="mt-0.5 size-4 shrink-0 text-danger" aria-label="Fail" />}
          <div className="min-w-0 text-[13px]">
            <p className="text-foreground">{c.label}</p>
            <p className={c.ok ? "text-xs text-muted-foreground" : "text-xs text-danger"}>{c.detail}</p>
          </div>
        </li>
      ))}
    </ul>
  );
}

function TopicTable({ paper }: { paper: PaperInfo }) {
  return (
    <table className="w-full text-[13px]">
      <thead>
        <tr className="text-[11px] text-subtle">
          <th className="pb-2 text-left font-normal">Topic</th>
          {(["easy", "medium", "hard"] as const).map((d) => (
            <th key={d} className="pb-2 text-right font-normal capitalize">
              <span className="mr-1 inline-block size-2 rounded-full" style={{ background: DIFF_COLOR[d] }} aria-hidden />{d}
            </th>
          ))}
          <th className="pb-2 text-right font-normal">Total</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-border">
        {paper.distribution.topics.map((t) => (
          <tr key={t.topic.id}>
            <td className="py-1.5"><span className="font-mono text-xs text-subtle">{t.topic.code}</span> <span className="text-muted-foreground">{t.topic.name}</span></td>
            <td className="py-1.5 text-right tabular-nums">{t.easy}</td>
            <td className="py-1.5 text-right tabular-nums">{t.medium}</td>
            <td className="py-1.5 text-right tabular-nums">{t.hard}</td>
            <td className="py-1.5 text-right font-medium tabular-nums text-foreground">{t.total}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function SetterBars({ paper }: { paper: PaperInfo }) {
  const [all, setAll] = useState(false);
  const rows = all ? paper.distribution.setters : paper.distribution.setters.slice(0, 8);
  return (
    <div className="flex flex-col gap-3">
      <p className="text-xs text-muted-foreground">
        {paper.distribution.setters.length} setters contribute · limit 6 each.
      </p>
      {rows.map((s) => (
        <BarRow key={s.setter.id} value={s.count} max={6} hint="/ 6"
          label={<><span className="font-mono text-xs text-subtle">{s.setter.code}</span> {s.setter.name}</>}
          color={s.count >= 6 ? "var(--warning)" : "var(--primary)"} />
      ))}
      {paper.distribution.setters.length > 8 && (
        <Button size="sm" variant="ghost" className="self-start" onClick={() => setAll((v) => !v)}>
          {all ? "Show fewer" : `Show all ${paper.distribution.setters.length}`}
        </Button>
      )}
    </div>
  );
}

function DifficultyBars({ paper }: { paper: PaperInfo }) {
  const total = paper.items.length || 1;
  return (
    <div className="flex flex-col gap-3">
      {(["easy", "medium", "hard"] as const).map((d) => (
        <BarRow key={d} label={<span className="capitalize">{d}</span>} value={paper.distribution.difficulty[d] ?? 0}
          max={total} hint={`/ ${total}`} color={DIFF_COLOR[d]} />
      ))}
      <p className="text-xs text-subtle">Target: 3 easy, 3 medium and 3 hard in every topic (30 / 30 / 30).</p>
    </div>
  );
}

type Pending = "generate" | "finalise" | "reopen" | "delete" | null;

export function ExamWorkspace({ examId }: { examId: number }) {
  const router = useRouter();
  const examFetcher = useCallback(() => api.exam(examId), [examId]);
  const paperFetcher = useCallback(
    () => api.paper(examId).catch((e: unknown) => {
      if (e instanceof ApiError && e.status === 404) return null;
      throw e;
    }),
    [examId],
  );
  const exam = useApi(examFetcher);
  const paperState = useApi(paperFetcher);
  const [override, setOverride] = useState<{ paper: PaperInfo | null } | null>(null);
  const [busy, setBusy] = useState<Pending>(null);
  const [confirm, setConfirm] = useState<Pending>(null);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [shortage, setShortage] = useState<PaperShortage | null>(null);
  const [editing, setEditing] = useState(false);
  const setup = useApi(api.examSetup);

  const paper = override ? override.paper : paperState.data;
  const e = exam.data;

  const run = async (kind: Exclude<Pending, null>, action: () => Promise<PaperInfo | null>, done: string) => {
    setBusy(kind);
    setError("");
    setNotice("");
    setShortage(null);
    try {
      const p = await action();
      setOverride({ paper: p });
      setNotice(done);
      void exam.refresh();
    } catch (err) {
      if (err instanceof ApiError && err.data && typeof err.data === "object" && "shortages" in err.data) {
        setShortage(err.data as PaperShortage);
      } else {
        setError(errorText(err));
      }
    } finally {
      setBusy(null);
      setConfirm(null);
    }
  };

  const generate = () => run("generate", () => api.generatePaper(examId),
    paper ? "A new paper was generated. Review it before finalising." : "Paper generated and validated. Review it before finalising.");
  const finalise = () => run("finalise", () => api.finalisePaper(examId),
    `Paper finalised. ${e ? formatNumber(e.centres) : ""} centre variants created with encrypted Paper DNA.`);
  const reopen = () => run("reopen", () => api.reopenPaper(examId), "Paper reopened as a draft. Its centre variants were discarded.");
  const remove = async () => {
    setBusy("delete");
    try {
      await api.deleteExam(examId);
      router.push("/papers");
    } catch (err) {
      setError(errorText(err));
      setBusy(null);
      setConfirm(null);
    }
  };

  if (exam.error && !e) {
    return (
      <div className="flex flex-col gap-6">
        <Button variant="ghost" className="self-start" nativeButton={false} render={<Link href="/papers" />}><ArrowLeft /> All exams</Button>
        <ApiErrorState error={exam.error} onRetry={() => void exam.refresh()} />
      </div>
    );
  }
  if (!e || paperState.loading) return <CardSkeleton rows={10} />;

  const draft = !paper || paper.status === "draft";
  const base = `/api/exams/${examId}/paper`;

  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        eyebrow={`${e.code} · Paper Generator`}
        title={e.name}
        icon={FileStack}
        description={`${formatDate(e.exam_date)}, ${formatTime(e.exam_date)} · ${e.duration_minutes} minutes · ${formatNumber(e.centres)} centres (${formatNumber(e.online)} online, ${formatNumber(e.offline)} offline)`}
        actions={
          <>
            <Button variant="ghost" nativeButton={false} render={<Link href="/papers" />}><ArrowLeft /> All exams</Button>
            {draft && <Button variant="outline" onClick={() => setEditing(true)}><Pencil /> Edit setup</Button>}
            {draft && <Button variant="ghost" onClick={() => setConfirm("delete")} aria-label="Delete exam"><Trash2 /></Button>}
          </>
        }
      />

      {notice && (
        <p role="status" className="flex items-center gap-2 rounded-lg bg-success/10 px-4 py-2.5 text-sm text-success ring-1 ring-success/20">
          <CheckCircle2 className="size-4 shrink-0" aria-hidden /> {notice}
        </p>
      )}
      {error && <p role="alert" className="rounded-lg bg-danger/10 px-4 py-2.5 text-sm text-danger ring-1 ring-danger/25">{error}</p>}
      {shortage && <ShortagePanel shortage={shortage} />}

      {paperState.error && paper === undefined ? (
        <ApiErrorState error={paperState.error} onRetry={() => void paperState.refresh()} />
      ) : !paper ? (
        <SectionCard title="Paper" description="Not generated yet.">
          <EmptyState icon={Sparkles} title="Generate the paper"
            description="KAVACH picks 90 approved questions — 9 per topic, 3 easy / 3 medium / 3 hard, at most 6 per setter, no duplicates — and validates them before saving. If the bank can't meet every rule, nothing is saved and you'll see what's missing."
            action={<Button onClick={() => void generate()} disabled={busy !== null}>
              {busy === "generate" ? <Loader2 className="animate-spin" /> : <Sparkles />} Generate paper
            </Button>} />
        </SectionCard>
      ) : (
        <>
          <FadeIn>
            <section aria-label="Paper status" className="flex flex-col gap-4 rounded-xl bg-card p-5 ring-1 ring-border lg:flex-row lg:items-center lg:justify-between">
              <div className="flex min-w-0 flex-col gap-1.5">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-sm text-foreground">{paper.code}</span>
                  <PaperStatusBadge status={paper.status} />
                  <span className="text-xs text-subtle">version {paper.version}</span>
                  {paper.validation.valid
                    ? <span className="inline-flex items-center gap-1 text-xs text-success"><CheckCircle2 className="size-3.5" aria-hidden /> All rules pass</span>
                    : <span className="inline-flex items-center gap-1 text-xs text-danger"><XCircle className="size-3.5" aria-hidden /> Validation failed</span>}
                </div>
                <p className="text-xs text-muted-foreground">
                  Generated by {paper.generated_by}{paper.generated_at ? ` ${relativeTime(paper.generated_at)}` : ""}
                  {paper.finalised_at ? ` · finalised ${relativeTime(paper.finalised_at)}` : ""}
                </p>
                {paper.sha256 && <HashDisplay value={paper.sha256} label="Paper SHA-256" />}
              </div>
              <div className="flex flex-wrap items-start gap-2">
                <DownloadAction path={`${base}/pdf`} filename={`${paper.code}-master.pdf`}><Download /> Master paper</DownloadAction>
                <DownloadAction path={`${base}/answer-key.pdf`} filename={`${paper.code}-answer-key.pdf`}><KeyRound /> Answer key</DownloadAction>
                {draft ? (
                  <>
                    <Button size="sm" variant="outline" onClick={() => setConfirm("generate")} disabled={busy !== null}>
                      {busy === "generate" ? <Loader2 className="animate-spin" /> : <RefreshCw />} Regenerate
                    </Button>
                    <Button size="sm" onClick={() => setConfirm("finalise")} disabled={busy !== null || !paper.validation.valid}>
                      {busy === "finalise" ? <Loader2 className="animate-spin" /> : <Lock />} Finalise & create variants
                    </Button>
                  </>
                ) : paper.status === "finalised" || paper.status === "rejected" ? (
                  <Button size="sm" variant="outline" onClick={() => setConfirm("reopen")} disabled={busy !== null}>
                    <LockOpen /> Reopen
                  </Button>
                ) : null}
              </div>
            </section>
          </FadeIn>

          {paper.status !== "draft" && (
            <ApprovalPanel examId={examId} onChanged={(note) => {
              setNotice(note);
              setError("");
              setOverride(null);
              void paperState.refresh();
              void exam.refresh();
            }} />
          )}

          <FadeIn delay={0.04} className="grid grid-cols-1 gap-4 xl:grid-cols-3">
            <SectionCard title="Validation" description="Re-checked by the backend from the saved paper."
              action={<ListChecks className="size-4 text-subtle" aria-hidden />}>
              <Validation paper={paper} />
            </SectionCard>
            <SectionCard title="Topics and difficulty" description="9 per topic, 3 of each difficulty.">
              <TopicTable paper={paper} />
            </SectionCard>
            <div className="flex flex-col gap-4">
              <SectionCard title="Difficulty balance"><DifficultyBars paper={paper} /></SectionCard>
              <SectionCard title="Setter distribution"><SetterBars paper={paper} /></SectionCard>
            </div>
          </FadeIn>

          {paper.status !== "draft" && (
            <SectionCard
              title="Centre variants (Paper DNA)"
              description="Same 90 questions and difficulty mix for every centre; questions are shuffled within each section and options shuffled per question. The order mapping is stored encrypted (AES-256-GCM) for leak investigation and is never shown or sent to centres."
              action={<Fingerprint className="size-4 text-subtle" aria-hidden />}
              bodyClassName="px-0 pb-0"
            >
              <PaperVariants examId={examId} />
            </SectionCard>
          )}

          <SectionCard
            title="Questions"
            description={draft ? "Open a question to see its options and answer. Replace keeps every rule." : "Locked — reopen the paper to change questions."}
            bodyClassName="p-0"
          >
            <PaperQuestions examId={examId} paper={paper} topicOrder={e.topic_order}
              onChanged={(p, note) => { setOverride({ paper: p }); setNotice(note); setError(""); }} />
          </SectionCard>
        </>
      )}

      <Confirm open={confirm === "generate"} busy={busy === "generate"} title="Regenerate the paper?" confirmLabel="Regenerate"
        description="All 90 questions are picked again, including any you replaced by hand. The current draft is not kept."
        onConfirm={() => void generate()} onClose={() => setConfirm(null)} />
      <Confirm open={confirm === "finalise"} busy={busy === "finalise"} title="Finalise this paper?" confirmLabel="Finalise"
        description={<>
          <p>This locks the 90 questions, fixes the paper&apos;s SHA-256 and creates {formatNumber(e.centres)} centre variants, each with its own encrypted Paper DNA.</p>
          <p className="mt-2">Next you submit it for trustee approval. Until then you can reopen it; reopening discards the variants.</p>
        </>}
        onConfirm={() => void finalise()} onClose={() => setConfirm(null)} />
      <Confirm open={confirm === "reopen"} busy={busy === "reopen"} title="Reopen as a draft?" confirmLabel="Reopen" tone="destructive"
        description="The centre variants and their Paper DNA are deleted, and the paper hash is cleared. Any PDFs already exported for centres will no longer match."
        onConfirm={() => void reopen()} onClose={() => setConfirm(null)} />
      <Confirm open={confirm === "delete"} busy={busy === "delete"} title="Delete this exam?" confirmLabel="Delete exam" tone="destructive"
        description="The exam and its draft paper are deleted. Questions in the bank are not affected. This can't be undone."
        onConfirm={() => void remove()} onClose={() => setConfirm(null)} />

      <Sheet open={editing} onOpenChange={setEditing}>
        <SheetContent className="w-full gap-0 overflow-y-auto data-[side=right]:w-full data-[side=right]:sm:max-w-3xl">
          <SheetHeader>
            <SheetTitle>Edit exam setup</SheetTitle>
            <SheetDescription>Changing the topic order re-numbers the paper; it doesn&apos;t change which questions are in it.</SheetDescription>
          </SheetHeader>
          <div className="p-4 pt-0">
            {editing && setup.data ? (
              <EditForm exam={e} onDone={(updated) => {
                setEditing(false);
                setNotice(`Saved changes to ${updated.code}.`);
                void exam.refresh();
                setOverride(null);
                void paperState.refresh();
              }} onCancel={() => setEditing(false)} setupData={setup.data} />
            ) : (
              <CardSkeleton rows={6} />
            )}
          </div>
        </SheetContent>
      </Sheet>
    </div>
  );
}

function EditForm({ exam, setupData, onDone, onCancel }: {
  exam: ExamInfo; setupData: ExamSetup;
  onDone: (e: ExamInfo) => void; onCancel: () => void;
}) {
  return (
    <ExamForm setup={setupData} initial={exam} submitLabel="Save changes" onCancel={onCancel}
      onSubmit={async (input) => onDone(await api.updateExam(exam.id, input))} />
  );
}
