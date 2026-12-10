"use client";

import { Bot, KeyRound, Loader2, Send, Sparkles } from "lucide-react";
import { useState } from "react";

import { SectionCard } from "@/components/kavach/section-card";
import { StatusBadge } from "@/components/kavach/status-badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { useApi } from "@/hooks/use-api";
import type { Difficulty, GenerateResult, Question } from "@/lib/types";
import { cn } from "@/lib/utils";
import { api } from "@/services/api";

import { DuplicateBadge, QuestionStatusBadge } from "./badges";
import { Notice } from "./notice";
import { DIFFICULTY_OPTIONS, LETTERS, setterOptions, topicOptions } from "./question-form";
import { QuestionSheet } from "./question-sheet";
import { SimpleSelect } from "./simple-select";
import { useVault } from "./vault-context";

export function AiGenerator() {
  const { topics, setters, changed } = useVault();
  const status = useApi(api.aiStatus);
  const [topic, setTopic] = useState("");
  const [setter, setSetter] = useState("");
  const [difficulty, setDifficulty] = useState<Difficulty | "">("");
  const [count, setCount] = useState("10");
  const [subtopic, setSubtopic] = useState("");
  const [instructions, setInstructions] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<GenerateResult | null>(null);
  const [drafts, setDrafts] = useState<Question[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [submitted, setSubmitted] = useState<string | null>(null);
  const [open, setOpen] = useState<Question | null>(null);

  const configured = status.data?.configured ?? false;
  const n = Number(count);
  const countValid = Number.isInteger(n) && n >= 10 && n <= 20;
  const ready = configured && topic && setter && difficulty && countValid;

  async function generate() {
    if (!ready) return;
    setBusy(true);
    setError(null);
    setResult(null);
    setSubmitted(null);
    try {
      const r = await api.generateQuestions({
        topic_id: Number(topic), setter_id: Number(setter), difficulty: difficulty as Difficulty, count: n,
        subtopic: subtopic.trim(), instructions: instructions.trim(),
      });
      setResult(r);
      setDrafts(r.created);
      changed();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function submitAll() {
    const ids = drafts.filter((q) => q.status === "draft").map((q) => q.id);
    if (!ids.length) return;
    setSubmitting(true);
    try {
      const r = await api.reviewQuestions(ids, "submit");
      const byId = new Map(r.updated.map((q) => [q.id, q]));
      setDrafts(drafts.map((q) => byId.get(q.id) ?? q));
      setSubmitted(`${r.updated.length} draft${r.updated.length === 1 ? "" : "s"} sent to the review queue.`);
      changed();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,380px)_minmax(0,1fr)]">
      <SectionCard
        title="Generate questions"
        description="Gemini writes a batch of 10–20 MCQs. They are validated, checked for duplicates and saved as drafts — never approved automatically."
        action={
          status.loading ? <Skeleton className="h-5 w-24" /> : configured ? (
            <StatusBadge tone="success" dot>Gemini ready</StatusBadge>
          ) : (
            <StatusBadge tone="warning" icon={<KeyRound className="size-3" />}>Not configured</StatusBadge>
          )
        }
      >
        <div className="flex flex-col gap-4">
          {status.error && <Notice tone="error" title="Couldn't check Gemini status">{status.error.message}</Notice>}
          {status.data && !configured && (
            <Notice tone="warning" title="Gemini is not configured">
              Add <code className="font-mono text-foreground">GEMINI_API_KEY</code> to <code className="font-mono text-foreground">backend/.env</code>{" "}
              and restart the API. The key stays on the server and is never sent to the browser. There is no simulated
              fallback: without a key, nothing is generated.
            </Notice>
          )}
          {status.data && (
            <p className="text-xs text-subtle">Model: <span className="font-mono text-muted-foreground">{status.data.model}</span></p>
          )}
          <fieldset className="flex flex-col gap-4" disabled={busy || !configured}>
            <div className="flex flex-col gap-2">
              <Label htmlFor="gen-topic">Topic</Label>
              <SimpleSelect id="gen-topic" ariaLabel="Topic" value={topic} onChange={setTopic} options={topicOptions(topics)} placeholder="Choose topic" disabled={busy || !configured} />
            </div>
            <div className="flex flex-col gap-2">
              <Label htmlFor="gen-subtopic">Subtopic <span className="font-normal text-subtle">(optional)</span></Label>
              <Input id="gen-subtopic" value={subtopic} onChange={(e) => setSubtopic(e.target.value)} maxLength={120} placeholder="e.g. Time and work" />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="flex flex-col gap-2">
                <Label htmlFor="gen-difficulty">Difficulty</Label>
                <SimpleSelect id="gen-difficulty" ariaLabel="Difficulty" value={difficulty} onChange={(v) => setDifficulty(v as Difficulty)}
                  options={DIFFICULTY_OPTIONS} placeholder="Choose" disabled={busy || !configured} />
              </div>
              <div className="flex flex-col gap-2">
                <Label htmlFor="gen-count">Questions</Label>
                <Input id="gen-count" type="number" min={10} max={20} value={count} onChange={(e) => setCount(e.target.value)}
                  aria-invalid={!countValid || undefined} aria-describedby="gen-count-hint" />
              </div>
            </div>
            <p id="gen-count-hint" className={cn("-mt-2 text-xs", countValid ? "text-subtle" : "text-danger")}>Batches of 10 to 20 questions.</p>
            <div className="flex flex-col gap-2">
              <Label htmlFor="gen-setter">Credit to setter</Label>
              <SimpleSelect id="gen-setter" ariaLabel="Setter" value={setter} onChange={setSetter} options={setterOptions(setters)} placeholder="Choose setter" disabled={busy || !configured} />
            </div>
            <div className="flex flex-col gap-2">
              <Label htmlFor="gen-instructions">Extra instructions <span className="font-normal text-subtle">(optional)</span></Label>
              <Textarea id="gen-instructions" value={instructions} onChange={(e) => setInstructions(e.target.value)} rows={3} maxLength={500}
                placeholder="e.g. Use contexts from rural India; avoid trick questions." />
            </div>
          </fieldset>
          <Button onClick={() => void generate()} disabled={!ready || busy} className="w-full">
            {busy ? <Loader2 className="animate-spin" /> : <Sparkles />} {busy ? "Generating…" : `Generate ${countValid ? n : ""} questions`}
          </Button>
          {busy && <p className="text-center text-xs text-subtle">This usually takes 15–60 seconds.</p>}
        </div>
      </SectionCard>

      <SectionCard
        title="Generated drafts"
        description="Read every question before submitting it. AI can be wrong; a human reviewer still has to approve each one."
        action={drafts.some((q) => q.status === "draft") ? (
          <Button size="sm" onClick={() => void submitAll()} disabled={submitting}>
            {submitting ? <Loader2 className="animate-spin" /> : <Send />} Submit all for review
          </Button>
        ) : undefined}
      >
        <div className="flex flex-col gap-4">
          {error && <Notice tone="error" title="Generation failed — nothing was saved">{error}</Notice>}
          {submitted && <Notice tone="success" title={submitted} />}
          {result && (
            <Notice tone={result.rejected.length || result.duplicates_flagged ? "warning" : "success"}
              title={`${result.created.length} of ${result.requested} saved as drafts (${result.model})`}>
              {[
                result.rejected.length ? `${result.rejected.length} failed validation and were discarded.` : "",
                result.duplicates_flagged ? `${result.duplicates_flagged} look like duplicates and are flagged for review.` : "",
              ].filter(Boolean).join(" ") || "All passed validation and duplicate checks."}
            </Notice>
          )}
          {result?.rejected.length ? (
            <ul className="flex flex-col gap-1 text-xs text-muted-foreground">
              {result.rejected.map((r) => (
                <li key={r.index}>#{r.index}: <span className="text-foreground">{r.text || "(empty)"}</span> — {r.reason}</li>
              ))}
            </ul>
          ) : null}
          {busy && Array.from({ length: 3 }, (_, i) => <Skeleton key={i} className="h-28 w-full bg-white/[0.04]" />)}
          {!busy && drafts.length === 0 && (
            <div className="flex flex-col items-center gap-2 py-12 text-center">
              <Bot className="size-6 text-subtle" aria-hidden />
              <p className="text-sm text-muted-foreground">Generated questions will appear here.</p>
            </div>
          )}
          <ol className="flex flex-col gap-3">
            {drafts.map((q) => (
              <li key={q.id}>
                <button type="button" onClick={() => setOpen(q)}
                  className="flex w-full flex-col gap-3 rounded-lg p-4 text-left ring-1 ring-border transition-colors hover:bg-white/[0.02] hover:ring-border-strong">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs text-muted-foreground">{q.code}</span>
                    <QuestionStatusBadge status={q.status} />
                    <DuplicateBadge duplicate={q.duplicate} />
                    {q.subtopic && <span className="text-[11px] text-subtle">{q.subtopic}</span>}
                  </div>
                  <p className="text-sm text-foreground">{q.text}</p>
                  <ul className="grid grid-cols-1 gap-1.5 sm:grid-cols-2">
                    {q.options.map((o, i) => (
                      <li key={i} className={cn("flex gap-2 rounded-md px-2.5 py-1.5 text-[13px] ring-1",
                        i === q.correct_index ? "bg-success/[0.06] text-foreground ring-success/30" : "text-muted-foreground ring-border")}>
                        <span className="font-mono text-xs text-subtle">{LETTERS[i]}</span>
                        <span className="min-w-0 flex-1">{o}</span>
                        {i === q.correct_index && <span className="text-[11px] font-medium text-success">Correct</span>}
                      </li>
                    ))}
                  </ul>
                  {q.explanation && <p className="text-xs text-subtle">{q.explanation}</p>}
                </button>
              </li>
            ))}
          </ol>
        </div>
      </SectionCard>

      <QuestionSheet open={!!open} onOpenChange={(o) => !o && setOpen(null)} question={open} />
    </div>
  );
}
