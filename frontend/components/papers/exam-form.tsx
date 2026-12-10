"use client";

import { AlertTriangle, ArrowDown, ArrowUp, CheckCircle2, Loader2, Search, Wifi, WifiOff } from "lucide-react";
import { useMemo, useState, type FormEvent, type ReactNode } from "react";

import { SectionCard } from "@/components/kavach/section-card";
import { SimpleSelect } from "@/components/questions/simple-select";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { formatNumber } from "@/lib/format";
import type { CentreBrief, ExamInfo, ExamInput, ExamSetup, TopicSetup } from "@/lib/types";
import { cn } from "@/lib/utils";

type Scope = "all" | "online" | "offline" | "custom";

const SCOPES: { value: Scope; label: string }[] = [
  { value: "all", label: "All centres" },
  { value: "online", label: "Online only" },
  { value: "offline", label: "Offline only" },
  { value: "custom", label: "Choose centres" },
];

const DURATIONS = [90, 120, 150, 180];

/** "2027-01-20T09:30" in the browser's time zone, for <input type="datetime-local">. */
function toLocalInput(iso: string): string {
  const d = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function defaultDate(): string {
  const d = new Date(Date.now() + 30 * 24 * 3600 * 1000);
  d.setHours(10, 0, 0, 0);
  return toLocalInput(d.toISOString());
}

function scopeOf(ids: number[], centres: CentreBrief[]): Scope {
  const set = new Set(ids);
  const online = centres.filter((c) => c.mode === "online");
  const offline = centres.filter((c) => c.mode === "offline");
  if (set.size === centres.length) return "all";
  if (set.size === online.length && online.every((c) => set.has(c.id))) return "online";
  if (set.size === offline.length && offline.every((c) => set.has(c.id))) return "offline";
  return "custom";
}

function Field({ label, htmlFor, hint, children }: { label: string; htmlFor?: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor={htmlFor} className="text-xs text-muted-foreground">{label}</Label>
      {children}
      {hint && <p className="text-[11px] text-subtle">{hint}</p>}
    </div>
  );
}

function PoolCount({ n, need }: { n: number; need: number }) {
  const ok = n >= need;
  return (
    <span className={cn("inline-flex items-center gap-1 tabular-nums", ok ? "text-muted-foreground" : "text-warning")}>
      {ok ? null : <AlertTriangle className="size-3" aria-hidden />}
      {formatNumber(n)}
    </span>
  );
}

function TopicOrder({ topics, order, onChange, need }: {
  topics: TopicSetup[]; order: number[]; onChange: (o: number[]) => void; need: number;
}) {
  const byId = new Map(topics.map((t) => [t.id, t]));
  const move = (i: number, d: -1 | 1) => {
    const next = [...order];
    [next[i], next[i + d]] = [next[i + d], next[i]];
    onChange(next);
  };
  return (
    <ol className="flex flex-col divide-y divide-border rounded-lg ring-1 ring-border">
      <li className="hidden grid-cols-[2rem_1fr_repeat(3,3.5rem)_4.5rem] items-center gap-2 px-3 py-2 text-[11px] text-subtle sm:grid">
        <span>#</span><span>Topic section</span>
        <span className="text-right">Easy</span><span className="text-right">Med.</span><span className="text-right">Hard</span>
        <span className="text-right">Order</span>
      </li>
      {order.map((id, i) => {
        const t = byId.get(id);
        if (!t) return null;
        return (
          <li key={id} className="grid grid-cols-[2rem_1fr_auto] items-center gap-2 px-3 py-2 sm:grid-cols-[2rem_1fr_repeat(3,3.5rem)_4.5rem]">
            <span className="text-xs tabular-nums text-subtle">{i + 1}</span>
            <span className="min-w-0 text-[13px]">
              <span className="font-mono text-xs text-subtle">{t.code}</span>{" "}
              <span className="text-foreground">{t.name}</span>
              <span className="ml-2 text-[11px] text-subtle">9 questions</span>
            </span>
            <span className="hidden text-right text-xs sm:block"><PoolCount n={t.easy} need={need} /></span>
            <span className="hidden text-right text-xs sm:block"><PoolCount n={t.medium} need={need} /></span>
            <span className="hidden text-right text-xs sm:block"><PoolCount n={t.hard} need={need} /></span>
            <span className="flex justify-end gap-1">
              <Button type="button" size="icon-sm" variant="ghost" disabled={i === 0} onClick={() => move(i, -1)}
                aria-label={`Move ${t.name} up`}>
                <ArrowUp />
              </Button>
              <Button type="button" size="icon-sm" variant="ghost" disabled={i === order.length - 1} onClick={() => move(i, 1)}
                aria-label={`Move ${t.name} down`}>
                <ArrowDown />
              </Button>
            </span>
          </li>
        );
      })}
    </ol>
  );
}

function CentrePicker({ centres, selected, onChange }: {
  centres: CentreBrief[]; selected: Set<number>; onChange: (s: Set<number>) => void;
}) {
  const [scope, setScope] = useState<Scope>(() => scopeOf([...selected], centres));
  const [query, setQuery] = useState("");
  const [region, setRegion] = useState("");
  const [limit, setLimit] = useState(60);
  const regions = useMemo(() => [...new Set(centres.map((c) => c.region))].sort(), [centres]);

  const pick = (s: Scope) => {
    setScope(s);
    if (s === "all") onChange(new Set(centres.map((c) => c.id)));
    if (s === "online") onChange(new Set(centres.filter((c) => c.mode === "online").map((c) => c.id)));
    if (s === "offline") onChange(new Set(centres.filter((c) => c.mode === "offline").map((c) => c.id)));
  };

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    return centres.filter((c) => (!region || c.region === region) &&
      (!q || c.code.toLowerCase().includes(q) || c.name.toLowerCase().includes(q) ||
        c.city.toLowerCase().includes(q) || c.state.toLowerCase().includes(q)));
  }, [centres, query, region]);

  const toggle = (id: number, on: boolean) => {
    const next = new Set(selected);
    if (on) next.add(id);
    else next.delete(id);
    onChange(next);
  };
  const setShown = (on: boolean) => {
    const next = new Set(selected);
    for (const c of shown) {
      if (on) next.add(c.id);
      else next.delete(c.id);
    }
    onChange(next);
  };

  const chosen = centres.filter((c) => selected.has(c.id));
  const online = chosen.filter((c) => c.mode === "online").length;

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="Which centres sit this exam">
        {SCOPES.map((s) => (
          <button key={s.value} type="button" role="radio" aria-checked={scope === s.value} onClick={() => pick(s.value)}
            className={cn("rounded-lg px-3 py-1.5 text-[13px] ring-1 transition-colors",
              scope === s.value ? "bg-primary/10 text-primary ring-primary/30" : "text-muted-foreground ring-border hover:bg-white/[0.03] hover:text-foreground")}>
            {s.label}
          </button>
        ))}
      </div>

      <p className="text-[13px] text-muted-foreground" aria-live="polite">
        <span className="font-medium tabular-nums text-foreground">{formatNumber(chosen.length)}</span> centre{chosen.length === 1 ? "" : "s"} selected ·{" "}
        <Wifi className="inline size-3.5 text-[var(--viz-online)]" aria-hidden /> {formatNumber(online)} online ·{" "}
        <WifiOff className="inline size-3.5 text-[var(--viz-offline)]" aria-hidden /> {formatNumber(chosen.length - online)} offline.
        {" "}Each centre gets its own paper variant.
      </p>

      {scope === "custom" && (
        <div className="flex flex-col gap-3">
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-[1fr_12rem]">
            <div className="relative">
              <Search className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-subtle" aria-hidden />
              <Input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search code, name, city or state…"
                aria-label="Search centres" className="pl-8" />
            </div>
            <SimpleSelect value={region} onChange={setRegion} ariaLabel="Filter by region"
              options={[{ value: "", label: "All regions" }, ...regions.map((r) => ({ value: r, label: r }))]} />
          </div>
          <div className="flex items-center justify-between gap-2 text-xs text-subtle">
            <span>{formatNumber(shown.length)} shown</span>
            <span className="flex gap-1">
              <Button type="button" size="sm" variant="ghost" onClick={() => setShown(true)}>Select shown</Button>
              <Button type="button" size="sm" variant="ghost" onClick={() => setShown(false)}>Clear shown</Button>
            </span>
          </div>
          <ul className="max-h-80 divide-y divide-border overflow-y-auto rounded-lg ring-1 ring-border">
            {shown.slice(0, limit).map((c) => (
              <li key={c.id}>
                <label className="flex cursor-pointer items-center gap-3 px-3 py-2 hover:bg-white/[0.02]">
                  <Checkbox checked={selected.has(c.id)} onCheckedChange={(v) => toggle(c.id, v === true)} aria-label={`${c.code} ${c.name}`} />
                  <span className="w-24 shrink-0 font-mono text-xs text-subtle">{c.code}</span>
                  <span className="min-w-0 flex-1 truncate text-[13px] text-foreground">{c.name}</span>
                  <span className="hidden text-xs text-muted-foreground sm:inline">{c.city}</span>
                  <span className={cn("w-14 text-right text-[11px]", c.mode === "online" ? "text-[var(--viz-online)]" : "text-[var(--viz-offline)]")}>{c.mode}</span>
                </label>
              </li>
            ))}
            {shown.length === 0 && <li className="px-3 py-6 text-center text-xs text-subtle">No centres match.</li>}
          </ul>
          {shown.length > limit && (
            <Button type="button" variant="outline" size="sm" className="self-start" onClick={() => setLimit((l) => l + 120)}>
              Show more ({formatNumber(shown.length - limit)} hidden)
            </Button>
          )}
        </div>
      )}
    </div>
  );
}

export function ExamForm({ setup, initial, submitLabel, onSubmit, onCancel }: {
  setup: ExamSetup;
  initial?: ExamInfo;
  submitLabel: string;
  onSubmit: (input: ExamInput) => Promise<void>;
  onCancel?: () => void;
}) {
  const [name, setName] = useState(initial?.name ?? "");
  const [date, setDate] = useState(initial ? toLocalInput(initial.exam_date) : defaultDate());
  const [duration, setDuration] = useState(String(initial?.duration_minutes ?? 180));
  const [instructions, setInstructions] = useState(initial ? initial.instructions : setup.default_instructions.join("\n"));
  const [order, setOrder] = useState<number[]>(initial?.topic_order ?? setup.topics.map((t) => t.id));
  const [centres, setCentres] = useState<Set<number>>(() => new Set(initial?.centre_ids ?? setup.centres.map((c) => c.id)));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const need = setup.rules.per_difficulty;
  const short = setup.topics.filter((t) => t.easy < need || t.medium < need || t.hard < need);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    const minutes = Number(duration);
    if (name.trim().length < 3) return setError("Give the exam a name (at least 3 characters).");
    if (!date || new Date(date).getTime() <= Date.now()) return setError("Pick a date and start time in the future.");
    if (!Number.isInteger(minutes) || minutes < 30 || minutes > 360) return setError("Duration must be 30–360 minutes.");
    if (centres.size === 0) return setError("Select at least one examination centre.");
    setBusy(true);
    try {
      await onSubmit({
        name: name.trim(), exam_date: new Date(date).toISOString(), duration_minutes: minutes,
        instructions: instructions.trim(), topic_order: order, centre_ids: [...centres],
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
      <SectionCard title="Exam details" description="Shown on every paper and answer key.">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-[2fr_1fr_1fr]">
          <Field label="Exam name" htmlFor="exam-name">
            <Input id="exam-name" value={name} onChange={(e) => setName(e.target.value)} maxLength={200}
              placeholder="e.g. National Engineering Aptitude Test 2027" required />
          </Field>
          <Field label="Date and start time" htmlFor="exam-date" hint="Your local time.">
            <Input id="exam-date" type="datetime-local" value={date} onChange={(e) => setDate(e.target.value)} required />
          </Field>
          <Field label="Duration (minutes)" htmlFor="exam-duration" hint={
            <span className="flex gap-2">{DURATIONS.map((m) => (
              <button key={m} type="button" className="underline-offset-2 hover:text-foreground hover:underline" onClick={() => setDuration(String(m))}>{m}</button>
            ))}</span>}>
            <Input id="exam-duration" type="number" min={30} max={360} step={5} value={duration}
              onChange={(e) => setDuration(e.target.value)} required />
          </Field>
        </div>
      </SectionCard>

      <SectionCard
        title="Topic sections"
        description={`Every paper has ${setup.rules.per_topic} questions from each of the ${setup.rules.topics} topics (${need} easy, ${need} medium, ${need} hard) — ${setup.rules.questions} in total. Choose the order the sections appear in.`}
        action={short.length === 0
          ? <span className="inline-flex items-center gap-1 text-xs text-success"><CheckCircle2 className="size-3.5" aria-hidden /> Bank can supply every section</span>
          : <span className="inline-flex items-center gap-1 text-xs text-warning"><AlertTriangle className="size-3.5" aria-hidden /> {short.length} topic{short.length === 1 ? "" : "s"} short</span>}
      >
        <TopicOrder topics={setup.topics} order={order} onChange={setOrder} need={need} />
        <p className="mt-2 text-[11px] text-subtle">Counts are approved questions not flagged as duplicates.</p>
      </SectionCard>

      <SectionCard title="Examination centres" description="Each selected centre receives its own variant of the paper (Paper DNA).">
        <CentrePicker centres={setup.centres} selected={centres} onChange={setCentres} />
      </SectionCard>

      <SectionCard title="Candidate instructions" description="One instruction per line. Printed on every question paper.">
        <Textarea value={instructions} onChange={(e) => setInstructions(e.target.value)} rows={6} maxLength={4000}
          aria-label="Candidate instructions" />
      </SectionCard>

      {error && (
        <p role="alert" className="rounded-lg bg-danger/10 px-3 py-2 text-sm text-danger ring-1 ring-danger/25">{error}</p>
      )}
      <div className="flex flex-wrap justify-end gap-2">
        {onCancel && <Button type="button" variant="ghost" onClick={onCancel} disabled={busy}>Cancel</Button>}
        <Button type="submit" disabled={busy}>
          {busy && <Loader2 className="animate-spin" />} {submitLabel}
        </Button>
      </div>
    </form>
  );
}
