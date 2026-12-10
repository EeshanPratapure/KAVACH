"use client";

import { AlertTriangle, ArrowRight, CalendarClock, CheckCircle2, FileStack, Fingerprint, Lock, Plus, ShieldCheck } from "lucide-react";
import Link from "next/link";

import { ApiErrorState } from "@/components/kavach/api-error";
import { EmptyState } from "@/components/kavach/empty-state";
import { FadeIn } from "@/components/kavach/motion";
import { PageHeader } from "@/components/kavach/page-header";
import { SectionCard } from "@/components/kavach/section-card";
import { StatCard } from "@/components/kavach/stat-card";
import { Button } from "@/components/ui/button";
import { useApi } from "@/hooks/use-api";
import { formatDate, formatNumber, formatTime } from "@/lib/format";
import type { ExamInfo } from "@/lib/types";
import { api } from "@/services/api";

import { CardSkeleton } from "../portals/shared";
import { PaperStatusBadge } from "./status";

function ExamRow({ exam }: { exam: ExamInfo }) {
  const p = exam.paper;
  return (
    <li>
      <Link href={`/papers/${exam.id}`}
        className="group grid grid-cols-1 gap-3 px-5 py-4 transition-colors hover:bg-white/[0.02] sm:grid-cols-[1fr_auto] sm:items-center">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-xs text-subtle">{exam.code}</span>
            <PaperStatusBadge status={p?.status ?? null} />
          </div>
          <p className="mt-1 truncate text-sm font-medium text-foreground">{exam.name}</p>
          <p className="mt-0.5 text-xs text-muted-foreground">
            {formatDate(exam.exam_date)}, {formatTime(exam.exam_date)} · {exam.duration_minutes} min ·{" "}
            {formatNumber(exam.centres)} centres ({formatNumber(exam.online)} online, {formatNumber(exam.offline)} offline)
          </p>
        </div>
        <div className="flex items-center gap-4 text-xs text-muted-foreground">
          {p ? (
            <span className="tabular-nums">{p.code} · v{p.version}{p.variants ? ` · ${formatNumber(p.variants)} variants` : ""}</span>
          ) : (
            <span>No paper yet</span>
          )}
          <ArrowRight className="size-4 text-subtle transition-transform group-hover:translate-x-0.5" aria-hidden />
        </div>
      </Link>
    </li>
  );
}

export function PapersHome() {
  const exams = useApi(api.exams);
  const readiness = useApi(api.readiness);
  const list = exams.data ?? [];
  const finalised = list.filter((e) => e.paper && e.paper.status !== "draft").length;
  const variants = list.reduce((n, e) => n + (e.paper?.variants ?? 0), 0);

  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        eyebrow="Exam Controller"
        title="Paper Generator"
        icon={FileStack}
        description="Configure an examination, generate a rule-checked 90-question paper, then lock it and create a unique variant for every centre."
        actions={
          <Button nativeButton={false} render={<Link href="/papers/new" />}>
            <Plus /> New exam
          </Button>
        }
      />

      <FadeIn className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Exams configured" value={exams.data ? list.length : undefined} icon={CalendarClock} loading={!exams.data} />
        <StatCard label="Papers finalised" value={exams.data ? finalised : undefined} icon={Lock} loading={!exams.data}
          hint="Content locked, SHA-256 fixed" />
        <StatCard label="Centre variants" value={exams.data ? variants : undefined} icon={Fingerprint} loading={!exams.data}
          hint="Each with encrypted Paper DNA" />
        <StatCard label="Bank readiness" display={readiness.data ? (readiness.data.ready ? "Ready" : "Short") : undefined}
          icon={ShieldCheck} loading={!readiness.data}
          hint={readiness.data ? `${formatNumber(readiness.data.eligible)} eligible questions` : undefined} />
      </FadeIn>

      {readiness.data && !readiness.data.ready && (
        <p className="flex items-start gap-2 rounded-lg bg-warning/10 px-4 py-3 text-sm text-warning ring-1 ring-warning/20">
          <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
          The question bank can&apos;t supply a valid paper yet: {readiness.data.issues.join(" · ")}
        </p>
      )}

      <SectionCard title="Examinations" description="Newest exam date first." bodyClassName="p-0">
        {exams.error && !exams.data ? (
          <div className="p-5"><ApiErrorState error={exams.error} onRetry={() => void exams.refresh()} /></div>
        ) : !exams.data ? (
          <div className="p-5"><CardSkeleton rows={4} /></div>
        ) : list.length === 0 ? (
          <div className="p-5">
            <EmptyState icon={FileStack} title="No examinations yet"
              description="Create an exam to choose its date, duration, topic order and centres. Then generate its paper."
              action={<Button nativeButton={false} render={<Link href="/papers/new" />}><Plus /> New exam</Button>} />
          </div>
        ) : (
          <ul className="divide-y divide-border">{list.map((e) => <ExamRow key={e.id} exam={e} />)}</ul>
        )}
      </SectionCard>

      <SectionCard title="How a paper is built" description="Every rule is enforced and re-checked by the backend.">
        <ol className="grid grid-cols-1 gap-4 text-sm md:grid-cols-3">
          {[
            ["Configure", "Name, date, duration, the order of the 10 topic sections, and the centres that sit the exam."],
            ["Generate & review", "90 approved questions: 9 per topic, 3 easy / 3 medium / 3 hard each, at most 6 per setter, no duplicates. Replace any question; every rule still holds."],
            ["Finalise", "Locks the content and fixes its SHA-256. Each centre gets its own question and option order; the mapping is stored encrypted for leak investigation."],
          ].map(([title, text], i) => (
            <li key={title} className="flex gap-3">
              <span className="inline-flex size-6 shrink-0 items-center justify-center rounded-full bg-primary/10 text-xs font-medium text-primary ring-1 ring-primary/25">{i + 1}</span>
              <div>
                <p className="font-medium text-foreground">{title}</p>
                <p className="mt-0.5 text-muted-foreground">{text}</p>
              </div>
            </li>
          ))}
        </ol>
        <p className="mt-4 flex items-center gap-1.5 text-xs text-subtle">
          <CheckCircle2 className="size-3.5 text-success" aria-hidden /> Then submit it for trustee approval: 3 of 5 signed approvals release it.
        </p>
      </SectionCard>
    </div>
  );
}
