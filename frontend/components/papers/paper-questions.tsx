"use client";

import { CheckCircle2, ChevronDown, Loader2, Replace, Shuffle } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";

import { DifficultyLabel } from "@/components/questions/badges";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import type { PaperInfo, PaperItem, ReplaceResult, ReplacementCandidate } from "@/lib/types";
import { cn } from "@/lib/utils";
import { api } from "@/services/api";

const LETTERS = "ABCD";

function Options({ options, correct }: { options: string[]; correct: number }) {
  return (
    <ul className="mt-2 grid grid-cols-1 gap-1.5 sm:grid-cols-2">
      {options.map((o, j) => (
        <li key={j} className={cn("flex items-start gap-2 rounded-md px-2.5 py-1.5 text-[13px] ring-1",
          j === correct ? "bg-success/[0.07] text-foreground ring-success/25" : "text-muted-foreground ring-border")}>
          <span className="font-mono text-xs text-subtle">{LETTERS[j]}</span>
          <span className="min-w-0 flex-1">{o}</span>
          {j === correct && (
            <span className="inline-flex items-center gap-1 text-[11px] text-success">
              <CheckCircle2 className="size-3" aria-hidden /> Correct
            </span>
          )}
        </li>
      ))}
    </ul>
  );
}

function QuestionRow({ item, editable, onReplace }: { item: PaperItem; editable: boolean; onReplace: (item: PaperItem) => void }) {
  const [open, setOpen] = useState(false);
  return (
    <li className="px-5 py-3">
      <div className="flex items-start gap-3">
        <span className="w-7 shrink-0 pt-0.5 text-right font-mono text-xs tabular-nums text-subtle">{item.position}</span>
        <button type="button" onClick={() => setOpen((v) => !v)} aria-expanded={open}
          className="min-w-0 flex-1 text-left">
          <p className="text-[13px] leading-relaxed text-foreground">{item.text}</p>
          <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-subtle">
            <span className="font-mono">{item.code}</span>
            <DifficultyLabel difficulty={item.difficulty} />
            <span>{item.setter.code} · {item.setter.name}</span>
            <span className="inline-flex items-center gap-0.5 text-muted-foreground">
              {open ? "Hide" : "Show"} options <ChevronDown className={cn("size-3 transition-transform", open && "rotate-180")} aria-hidden />
            </span>
          </p>
        </button>
        {editable && (
          <Button size="sm" variant="ghost" onClick={() => onReplace(item)} aria-label={`Replace question ${item.position}`}>
            <Replace /> <span className="hidden sm:inline">Replace</span>
          </Button>
        )}
      </div>
      {open && (
        <div className="pl-10">
          <Options options={item.options} correct={item.correct_index} />
          {item.explanation && <p className="mt-2 text-xs text-muted-foreground"><span className="text-subtle">Explanation:</span> {item.explanation}</p>}
        </div>
      )}
    </li>
  );
}

function ReplaceDialog({ examId, item, onClose, onReplaced }: {
  examId: number; item: PaperItem | null; onClose: () => void; onReplaced: (r: ReplaceResult) => void;
}) {
  const [cands, setCands] = useState<ReplacementCandidate[]>();
  const [loadError, setLoadError] = useState("");
  const [choice, setChoice] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const position = item?.position;
  const load = useCallback(() => {
    if (position === undefined) return;
    api.replacementCandidates(examId, position).then(
      (c) => { setCands(c); setLoadError(""); },
      (e: unknown) => setLoadError(e instanceof Error ? e.message : String(e)),
    );
  }, [examId, position]);
  useEffect(() => { load(); }, [load]);

  const submit = async (auto: boolean) => {
    if (!item) return;
    setBusy(true);
    setError("");
    try {
      onReplaced(await api.replaceQuestion(examId, item.position, auto ? undefined : choice ?? undefined));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={!!item} onOpenChange={(o) => { if (!o) onClose(); }}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Replace question {item?.position}</DialogTitle>
          <DialogDescription>
            Only questions that keep every rule are offered: approved, same topic ({item?.topic.name}) and difficulty ({item?.difficulty}),
            not already in the paper, and from a setter who stays within 6 questions. Least-used setters come first.
          </DialogDescription>
        </DialogHeader>
        {item && (
          <div className="rounded-lg bg-white/[0.02] px-3 py-2 text-[13px] ring-1 ring-border">
            <span className="text-[11px] text-subtle">Current · {item.code} · {item.setter.code}</span>
            <p className="mt-0.5 text-muted-foreground">{item.text}</p>
          </div>
        )}
        <div className="max-h-[45vh] overflow-y-auto pr-1">
          {loadError ? (
            <p className="text-sm text-danger" role="alert">{loadError}</p>
          ) : !cands ? (
            <p className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="size-4 animate-spin" aria-hidden /> Finding eligible questions…</p>
          ) : cands.length === 0 ? (
            <p className="text-sm text-warning">No eligible question can replace this one without breaking a rule.</p>
          ) : (
            <ul className="flex flex-col gap-2" role="radiogroup" aria-label="Replacement question">
              {cands.map((c) => (
                <li key={c.question_id}>
                  <button type="button" role="radio" aria-checked={choice === c.question_id} onClick={() => setChoice(c.question_id)}
                    className={cn("w-full rounded-lg px-3 py-2 text-left ring-1 transition-colors",
                      choice === c.question_id ? "bg-primary/[0.07] ring-primary/40" : "ring-border hover:bg-white/[0.02]")}>
                    <p className="text-[13px] text-foreground">{c.text}</p>
                    <p className="mt-1 text-[11px] text-subtle">
                      <span className="font-mono">{c.code}</span> · {c.setter.code} {c.setter.name} · already {c.setter_in_paper} in paper ·
                      answer {LETTERS[c.correct_index]}: {c.options[c.correct_index]}
                    </p>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
        {error && <p className="text-sm text-danger" role="alert">{error}</p>}
        <DialogFooter>
          <Button variant="ghost" onClick={onClose} disabled={busy}>Cancel</Button>
          <Button variant="outline" onClick={() => void submit(true)} disabled={busy || !cands?.length}>
            <Shuffle /> Pick for me
          </Button>
          <Button onClick={() => void submit(false)} disabled={busy || choice === null}>
            {busy && <Loader2 className="animate-spin" />} Replace
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/** The 90 questions grouped by topic section, with controlled replacement while the paper is a draft. */
export function PaperQuestions({ examId, paper, topicOrder, onChanged }: {
  examId: number; paper: PaperInfo; topicOrder: number[]; onChanged: (p: PaperInfo, note: string) => void;
}) {
  const [target, setTarget] = useState<PaperItem | null>(null);
  const editable = paper.status === "draft";
  const sections = useMemo(() => {
    const by = new Map<number, PaperItem[]>();
    for (const it of paper.items) by.set(it.topic.id, [...(by.get(it.topic.id) ?? []), it]);
    return topicOrder.filter((t) => by.has(t)).map((t) => by.get(t)!);
  }, [paper.items, topicOrder]);

  return (
    <>
      <div className="flex flex-col">
        {sections.map((items, i) => (
          <section key={items[0].topic.id} aria-labelledby={`sec-${items[0].topic.id}`} className="border-t border-border first:border-t-0">
            <h3 id={`sec-${items[0].topic.id}`} className="flex items-baseline justify-between gap-2 bg-white/[0.015] px-5 py-2.5 text-[13px] font-medium text-foreground">
              <span>Section {i + 1} · {items[0].topic.name}</span>
              <span className="text-xs font-normal text-subtle">Questions {items[0].position}–{items.at(-1)!.position}</span>
            </h3>
            <ul className="divide-y divide-border">
              {items.map((it) => <QuestionRow key={it.position} item={it} editable={editable} onReplace={setTarget} />)}
            </ul>
          </section>
        ))}
      </div>
      <ReplaceDialog
        key={target?.position ?? "none"}
        examId={examId}
        item={target}
        onClose={() => setTarget(null)}
        onReplaced={(r) => {
          setTarget(null);
          onChanged(r.paper, `Replaced ${r.replaced} with ${r.with_code}. All rules still hold.`);
        }}
      />
    </>
  );
}
