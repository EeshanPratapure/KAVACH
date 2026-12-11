"use client";

import { Check, Minus, ScanText, X } from "lucide-react";
import { useState } from "react";

import { StatusBadge } from "@/components/kavach/status-badge";
import type { ForensicAnalysis, ForensicCandidate, ForensicResult } from "@/lib/types";
import { formatDate, formatTime } from "@/lib/format";
import { cn } from "@/lib/utils";

import { OUTCOME, bits } from "./shared";

function Mark({ value }: { value: boolean | null }) {
  if (value === null) return <Minus className="size-3.5 text-subtle" aria-label="not observed" />;
  return value
    ? <Check className="size-3.5 text-success" aria-label="match" />
    : <X className="size-3.5 text-danger" aria-label="mismatch" />;
}

function Metric({ label, value, hint }: { label: string; value: string | number; hint?: string }) {
  return (
    <div className="rounded-lg bg-white/[0.02] px-3 py-2.5 ring-1 ring-border">
      <p className="text-[11px] text-subtle">{label}</p>
      <p className="mt-0.5 font-mono text-sm text-foreground tabular-nums">{value}</p>
      {hint && <p className="text-[11px] text-subtle">{hint}</p>}
    </div>
  );
}

function Verdict({ r }: { r: ForensicResult }) {
  const m = OUTCOME[r.outcome];
  const lead = r.outcome === "strong" || r.outcome === "moderate";
  return (
    <div className={cn("flex items-start gap-3 rounded-xl px-4 py-3.5 ring-1",
      lead ? "bg-warning/[0.06] ring-warning/30" : "bg-white/[0.02] ring-border")}>
      <m.icon className={cn("mt-0.5 size-5 shrink-0", lead ? "text-warning" : "text-subtle")} aria-hidden />
      <div className="min-w-0">
        <p className="text-sm font-medium text-foreground">{m.label}</p>
        <p className="text-[13px] text-muted-foreground">{r.outcome_text}</p>
        {lead && (
          <p className="mt-1 text-xs text-subtle">
            Margin over the runner-up: {r.margin_bits.toFixed(1)} bits (likelihood ratio ≈ 2^{Math.round(r.margin_bits)}).
            {" "}Investigative lead only — not proof of a leak or of anyone&apos;s responsibility.
          </p>
        )}
      </div>
    </div>
  );
}

function CandidateTable({ r, selected, onSelect }: { r: ForensicResult; selected: number; onSelect: (i: number) => void }) {
  const lead = r.outcome === "strong" || r.outcome === "moderate";
  const rows: ForensicCandidate[] = lead ? r.candidates.slice(0, 5) : r.candidates.slice(0, Math.min(5, Math.max(r.tied_candidates ?? 0, 2)));
  return (
    <div className="overflow-x-auto rounded-lg ring-1 ring-border">
      <table className="w-full min-w-[640px] text-left text-[13px]">
        <caption className="sr-only">Registered copies ranked by matching evidence</caption>
        <thead className="bg-white/[0.02] text-[11px] text-subtle">
          <tr>
            <th className="px-3 py-2 font-medium">#</th>
            <th className="px-3 py-2 font-medium">Copy</th>
            <th className="px-3 py-2 font-medium">Centre</th>
            <th className="px-3 py-2 text-right font-medium">Score (bits)</th>
            <th className="px-3 py-2 font-medium">Sequence</th>
            <th className="px-3 py-2 font-medium">Option order</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {rows.map((c, i) => (
            <tr key={c.variant_code}
              className={cn(lead && i < 3 ? "cursor-pointer hover:bg-white/[0.03]" : "", selected === i && lead ? "bg-primary/[0.06]" : "")}
              onClick={() => lead && i < 3 && onSelect(i)}>
              <td className="px-3 py-2 font-mono text-subtle">{c.rank}</td>
              <td className="px-3 py-2">
                <span className="font-mono whitespace-nowrap text-foreground">{c.variant_code}</span>
                {c.status === "discarded" && <span className="ml-2 text-[11px] text-subtle">(discarded version)</span>}
                {c.fingerprint && <p className="font-mono text-[11px] text-subtle">{c.fingerprint}…</p>}
              </td>
              <td className="px-3 py-2">
                <span className="font-mono whitespace-nowrap">{c.centre.code}</span>
                <p className="max-w-[16rem] truncate text-[11px] text-subtle">{c.centre.name}{c.centre.city ? ` · ${c.centre.city}` : ""}{c.centre.mode ? ` · ${c.centre.mode}` : ""}</p>
              </td>
              <td className="px-3 py-2 text-right font-mono tabular-nums text-foreground">
                {bits(c.score_bits)}
                {i > 0 && <p className="text-[11px] text-subtle">−{c.behind_top_bits.toFixed(1)} vs #1</p>}
              </td>
              <td className="px-3 py-2 font-mono text-xs">
                <span className="text-success">{c.sequence.matches}✓</span> <span className="text-danger">{c.sequence.mismatches}✗</span>
                <span className="ml-1.5 text-subtle">{bits(c.sequence.bits)}</span>
              </td>
              <td className="px-3 py-2 font-mono text-xs">
                <span className="text-success">{c.options.matches}✓</span> <span className="text-danger">{c.options.mismatches}✗</span>
                <span className="ml-1.5 text-subtle">{bits(c.options.bits)}</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function QuestionTable({ r, candidate }: { r: ForensicResult; candidate: number }) {
  const rows = r.questions;
  const withCands = rows.length > 0 && rows[0].candidates.length > candidate;
  const [all, setAll] = useState(false);
  const shown = all ? rows : rows.slice(0, 15);
  return (
    <div className="flex flex-col gap-2">
      <div className="overflow-x-auto rounded-lg ring-1 ring-border">
        <table className="w-full min-w-[680px] text-left text-[12.5px]">
          <caption className="sr-only">Questions found in the evidence</caption>
          <thead className="bg-white/[0.02] text-[11px] text-subtle">
            <tr>
              <th className="px-3 py-2 font-medium">Ev.</th>
              <th className="px-3 py-2 font-medium">Printed no.</th>
              <th className="px-3 py-2 font-medium">Master question</th>
              <th className="px-3 py-2 font-medium">Similarity</th>
              <th className="px-3 py-2 font-medium">Options seen</th>
              {withCands && <th className="px-3 py-2 font-medium">#{candidate + 1}: position · options</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {shown.map((q) => {
              const c = withCands ? q.candidates[candidate] : null;
              return (
                <tr key={q.evidence_index}>
                  <td className="px-3 py-2 font-mono text-subtle">{q.evidence_index}</td>
                  <td className="px-3 py-2 font-mono">{q.evidence_number ?? "—"}</td>
                  <td className="px-3 py-2">
                    <span className="font-mono text-xs text-foreground">Q{q.master_position} · {q.master_code}</span>
                    <p className="max-w-[22rem] truncate text-[11px] text-subtle">{q.excerpt}</p>
                  </td>
                  <td className="px-3 py-2 font-mono text-xs text-muted-foreground">{q.text_similarity.toFixed(0)}% · {q.option_similarity.toFixed(0)}%</td>
                  <td className="px-3 py-2 font-mono text-xs">{q.options_seen || "—"}</td>
                  {c && (
                    <td className="px-3 py-2">
                      <span className="flex items-center gap-2 font-mono text-xs">
                        <Mark value={c.sequence_match} /> {c.position}
                        <span className="text-subtle">·</span>
                        <Mark value={c.options_match} /> {c.option_order}
                      </span>
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {rows.length > 15 && (
        <button type="button" className="self-start text-xs text-primary hover:underline" onClick={() => setAll((v) => !v)}>
          {all ? "Show fewer" : `Show all ${rows.length} questions`}
        </button>
      )}
      <p className="text-[11px] text-subtle">
        &ldquo;Options seen&rdquo; lists the master options (A–D in the master paper) in the order they appear in the evidence;
        the last column shows where the selected copy has the question and its option order. — = not readable.
      </p>
    </div>
  );
}

export function AnalysisView({ analysis }: { analysis: ForensicAnalysis }) {
  const r = analysis.result;
  const [cand, setCand] = useState(0);
  const q = r.quality;
  const lead = r.outcome === "strong" || r.outcome === "moderate";
  const pi = r.printed_identifiers;
  const printed = [...pi.variant_codes, ...pi.centre_codes, ...pi.paper_codes];
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2 text-xs text-subtle">
        <span>Run {analysis.run_no}</span>·<span>{analysis.text_source === "reviewed" ? "reviewed text" : "OCR text"}</span>·
        <span>{formatDate(analysis.created_at)} {formatTime(analysis.created_at)}</span>·<span>{analysis.created_by}</span>
        {r.paper && <><span>·</span><span className="font-mono">{r.paper.paper_code} v{r.paper.version} · {r.paper.exam_code}</span></>}
      </div>
      <Verdict r={r} />

      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <Metric label="Questions identified" value={q.questions_identified} hint={`${q.characters.toLocaleString("en-IN")} characters read`} />
        <Metric label="Question numbers read" value={q.numbers_read} hint={q.implausible_numbers ? `${q.implausible_numbers} implausible ignored` : "sequence signal"} />
        <Metric label="Option orders read" value={`${q.options_full} + ${q.options_partial}`} hint="full + partial" />
        <Metric label="Copies compared" value={r.candidates_considered || "—"} hint={q.ambiguous_dropped ? `${q.ambiguous_dropped} ambiguous dropped` : "variants + master"} />
      </div>

      {r.candidates.length > 0 && (
        <div className="flex flex-col gap-2">
          <h4 className="text-[13px] font-medium text-foreground">
            {lead ? "Ranked candidates" : "Best-fitting copies (not distinguishable — not a lead)"}
          </h4>
          <CandidateTable r={r} selected={cand} onSelect={setCand} />
          <p className="text-[11px] text-subtle">
            Each observation adds bits when a copy agrees with the evidence and subtracts when it disagrees (log₂ likelihood
            ratio against a randomly shuffled variant, allowing {Math.round(r.error_rate * 100)}% OCR error). +10 bits ≈ 1000× more
            likely. {lead && "Click one of the top three to compare it question by question."}
          </p>
        </div>
      )}

      {r.questions.length > 0 && (
        <div className="flex flex-col gap-2">
          <h4 className="flex items-center gap-2 text-[13px] font-medium text-foreground"><ScanText className="size-4 text-subtle" /> Matching evidence</h4>
          <QuestionTable r={r} candidate={lead ? cand : 99} />
        </div>
      )}

      {printed.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
          <span>Printed codes in the evidence:</span>
          {printed.map((c) => <span key={c} className="rounded bg-white/[0.04] px-1.5 py-0.5 font-mono ring-1 ring-border">{c}</span>)}
          {pi.agrees_with_top !== null && (
            <StatusBadge tone={pi.agrees_with_top ? "success" : "danger"}>
              {pi.agrees_with_top ? "Agrees with #1" : "Disagrees with #1"}
            </StatusBadge>
          )}
          <span className="text-subtle">(context only — never scored)</span>
        </div>
      )}

      {r.other_papers.length > 0 && (
        <p className="text-xs text-muted-foreground">
          Also resembles: {r.other_papers.map((o) => `${o.paper_code} v${o.version} (${o.questions_identified} questions)`).join(", ")}.
        </p>
      )}
      {r.notes.length > 0 && (
        <ul className="list-disc space-y-1 pl-5 text-xs text-muted-foreground">
          {r.notes.map((n) => <li key={n}>{n}</li>)}
        </ul>
      )}
      <p className="font-mono text-[11px] text-subtle">{r.engine} · text SHA-256 {r.text_sha256.slice(0, 16)}…</p>
    </div>
  );
}
