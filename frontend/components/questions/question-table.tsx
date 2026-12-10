"use client";

import { ArrowDown, ArrowUp, ArrowUpDown, Check, ChevronLeft, ChevronRight, CopyCheck, Loader2, Search, SearchX, Send, X } from "lucide-react";
import { useCallback, useRef, useState, type ReactNode } from "react";

import { ApiErrorState } from "@/components/kavach/api-error";
import { EmptyState } from "@/components/kavach/empty-state";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useApi } from "@/hooks/use-api";
import { formatNumber, relativeTime } from "@/lib/format";
import type { Question, QuestionQuery, ReviewAction } from "@/lib/types";
import { cn } from "@/lib/utils";
import { api } from "@/services/api";

import { DifficultyLabel, DuplicateBadge, QuestionStatusBadge, SourceLabel } from "./badges";
import { Notice } from "./notice";
import { DIFFICULTY_OPTIONS, setterOptions, topicOptions } from "./question-form";
import { QuestionSheet } from "./question-sheet";
import { SimpleSelect } from "./simple-select";
import { useVault } from "./vault-context";

type SortKey = NonNullable<QuestionQuery["sort"]>;

const ALL = "all";
const STATUS_OPTIONS = [
  { value: ALL, label: "All statuses" },
  { value: "draft", label: "Draft" },
  { value: "pending", label: "Pending" },
  { value: "approved", label: "Approved" },
  { value: "rejected", label: "Rejected" },
];
const SOURCE_OPTIONS = [
  { value: ALL, label: "All sources" },
  { value: "manual", label: "Manual" },
  { value: "ai", label: "AI draft" },
  { value: "ocr", label: "OCR import" },
  { value: "seed", label: "Sample data" },
];
const PAGE_SIZE = 25;

interface SortHeadProps {
  k: SortKey;
  sort: SortKey;
  order: "asc" | "desc";
  onSort: (k: SortKey) => void;
  children: ReactNode;
  className?: string;
}

function SortHead({ k, sort, order, onSort, children, className }: SortHeadProps) {
  const active = sort === k;
  const Icon = !active ? ArrowUpDown : order === "asc" ? ArrowUp : ArrowDown;
  return (
    <TableHead className={className} aria-sort={active ? (order === "asc" ? "ascending" : "descending") : undefined}>
      <button type="button" onClick={() => onSort(k)}
        className={cn("inline-flex items-center gap-1 text-xs font-medium hover:text-foreground", active ? "text-foreground" : "text-muted-foreground")}>
        {children}
        <Icon className={cn("size-3", !active && "opacity-40")} aria-hidden />
      </button>
    </TableHead>
  );
}

interface QuestionTableProps {
  /** Filters fixed by the page (e.g. the review queue shows only pending questions). */
  preset?: Partial<QuestionQuery>;
  /** Which bulk actions to offer for selected rows. */
  actions?: ReviewAction[];
  emptyTitle?: string;
  emptyDescription?: ReactNode;
  toolbar?: ReactNode;
}

export function QuestionTable({ preset = {}, actions = ["submit", "approve", "reject"], emptyTitle, emptyDescription, toolbar }: QuestionTableProps) {
  const { topics, setters, version, changed, ownOnly } = useVault();
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [topic, setTopic] = useState(ALL);
  const [setter, setSetter] = useState(ALL);
  const [status, setStatus] = useState(ALL);
  const [difficulty, setDifficulty] = useState(ALL);
  const [source, setSource] = useState(ALL);
  const [dupOnly, setDupOnly] = useState(false);
  const [sort, setSort] = useState<SortKey>(preset.sort ?? "updated_at");
  const [order, setOrder] = useState<"asc" | "desc">(preset.order ?? "desc");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [open, setOpen] = useState<Question | null>(null);
  const [rejectNote, setRejectNote] = useState("");
  const [askReject, setAskReject] = useState(false);
  const [busy, setBusy] = useState<ReviewAction | null>(null);
  const [result, setResult] = useState<{ tone: "success" | "warning" | "error"; title: string; body?: string } | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);

  const pick = (v: string) => (v === ALL ? undefined : v);
  const query: QuestionQuery = {
    search: search || undefined,
    topic_id: pick(topic) ? Number(topic) : undefined,
    setter_id: pick(setter) ? Number(setter) : undefined,
    status: pick(status) as QuestionQuery["status"],
    difficulty: pick(difficulty) as QuestionQuery["difficulty"],
    source: pick(source) as QuestionQuery["source"],
    duplicates: dupOnly || undefined,
    sort,
    order,
    page,
    page_size: PAGE_SIZE,
    ...preset,
  };
  const key = JSON.stringify(query);
  // eslint-disable-next-line react-hooks/exhaustive-deps -- `key` captures every query field; `version` reloads after changes
  const fetcher = useCallback(() => api.questions(JSON.parse(key) as QuestionQuery), [key, version]);
  const { data, error, loading, refresh } = useApi(fetcher);

  const resetPage = <T,>(setter: (v: T) => void) => (v: T) => {
    setter(v);
    setPage(1);
    setSelected(new Set());
  };

  function onSearch(value: string) {
    setSearchInput(value);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => {
      setSearch(value.trim());
      setPage(1);
      setSelected(new Set());
    }, 300);
  }

  function toggleSort(next: SortKey) {
    if (sort === next) setOrder(order === "asc" ? "desc" : "asc");
    else {
      setSort(next);
      setOrder(next === "updated_at" ? "desc" : "asc");
    }
    setPage(1);
  }

  const items = data?.items ?? [];
  const pageCount = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;
  const allOnPage = items.length > 0 && items.every((q) => selected.has(q.id));
  const filtersActive = !!search || [topic, setter, status, difficulty, source].some((v) => v !== ALL) || dupOnly;

  function toggleAll() {
    const next = new Set(selected);
    if (allOnPage) items.forEach((q) => next.delete(q.id));
    else items.forEach((q) => next.add(q.id));
    setSelected(next);
  }

  function toggleOne(id: number) {
    const next = new Set(selected);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setSelected(next);
  }

  async function bulk(action: ReviewAction) {
    if (action === "reject" && !rejectNote.trim()) {
      setAskReject(true);
      return;
    }
    setBusy(action);
    setResult(null);
    try {
      const res = await api.reviewQuestions([...selected], action, action === "reject" ? rejectNote.trim() : "");
      const verbs: Record<ReviewAction, string> = { submit: "submitted for review", approve: "approved", reject: "rejected", clear_duplicate: "cleared of duplicate flags" };
      const reasons = [...new Set(res.skipped.map((s) => s.reason))];
      setResult({
        tone: res.updated.length === 0 ? "error" : res.skipped.length ? "warning" : "success",
        title: `${res.updated.length} question${res.updated.length === 1 ? "" : "s"} ${verbs[action]}`,
        body: res.skipped.length ? `${res.skipped.length} skipped: ${reasons.join("; ")}.` : undefined,
      });
      setSelected(new Set());
      setAskReject(false);
      setRejectNote("");
      changed();
    } catch (err) {
      setResult({ tone: "error", title: "Review action failed", body: err instanceof Error ? err.message : String(err) });
    } finally {
      setBusy(null);
    }
  }

  const sortProps = { sort, order, onSort: toggleSort };

  const bulkLabels: Record<ReviewAction, { label: string; icon: typeof Check }> = {
    submit: { label: "Submit", icon: Send },
    approve: { label: "Approve", icon: Check },
    reject: { label: "Reject", icon: X },
    clear_duplicate: { label: "Not a duplicate", icon: CopyCheck },
  };

  return (
    <div className="flex flex-col gap-4">
      {/* Filters */}
      <div className="flex flex-col gap-3 rounded-xl bg-card p-3 ring-1 ring-border">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-subtle" aria-hidden />
            <Input value={searchInput} onChange={(e) => onSearch(e.target.value)} placeholder="Search question text, code or subtopic…"
              aria-label="Search questions" className="pl-8" />
          </div>
          {toolbar}
        </div>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-6">
          <SimpleSelect ariaLabel="Filter by topic" value={topic} onChange={resetPage(setTopic)}
            options={[{ value: ALL, label: "All topics" }, ...topicOptions(topics)]} />
          {!ownOnly && (
            <SimpleSelect ariaLabel="Filter by setter" value={setter} onChange={resetPage(setSetter)}
              options={[{ value: ALL, label: "All setters" }, ...setterOptions(setters)]} />
          )}
          {!preset.status && (
            <SimpleSelect ariaLabel="Filter by status" value={status} onChange={resetPage(setStatus)} options={STATUS_OPTIONS} />
          )}
          <SimpleSelect ariaLabel="Filter by difficulty" value={difficulty} onChange={resetPage(setDifficulty)}
            options={[{ value: ALL, label: "All difficulties" }, ...DIFFICULTY_OPTIONS]} />
          <SimpleSelect ariaLabel="Filter by source" value={source} onChange={resetPage(setSource)} options={SOURCE_OPTIONS} />
          {!preset.duplicates && (
            <label className="flex h-8 items-center gap-2 rounded-lg px-2.5 text-sm text-muted-foreground ring-1 ring-input">
              <Checkbox checked={dupOnly} onCheckedChange={(v) => resetPage(setDupOnly)(v === true)} />
              Suspected duplicates
            </label>
          )}
        </div>
        {filtersActive && (
          <div>
            <Button variant="ghost" size="xs" onClick={() => {
              setSearchInput(""); setSearch(""); setTopic(ALL); setSetter(ALL); setStatus(ALL); setDifficulty(ALL); setSource(ALL); setDupOnly(false); setPage(1);
            }}>
              Clear filters
            </Button>
          </div>
        )}
      </div>

      {result && <Notice tone={result.tone} title={result.title}>{result.body}</Notice>}

      {/* Bulk actions */}
      {selected.size > 0 && (
        <div className="flex flex-col gap-3 rounded-xl bg-primary/[0.06] p-3 ring-1 ring-primary/20 sm:flex-row sm:items-center">
          <span className="text-sm font-medium text-foreground">{selected.size} selected</span>
          {askReject && (
            <Input autoFocus value={rejectNote} onChange={(e) => setRejectNote(e.target.value)} maxLength={500}
              placeholder="Reason for rejecting (required)" aria-label="Reason for rejecting" className="sm:max-w-xs" />
          )}
          <div className="flex flex-wrap gap-2 sm:ml-auto">
            {(ownOnly ? actions.filter((a) => a === "submit") : actions).map((a) => {
              const { label, icon: Icon } = bulkLabels[a];
              return (
                <Button key={a} size="sm" variant={a === "approve" ? "default" : "outline"} disabled={!!busy} onClick={() => void bulk(a)}>
                  {busy === a ? <Loader2 className="animate-spin" /> : <Icon />} {label}
                </Button>
              );
            })}
            <Button size="sm" variant="ghost" onClick={() => { setSelected(new Set()); setAskReject(false); }}>Cancel</Button>
          </div>
        </div>
      )}

      {/* Table */}
      {error && !data ? (
        <ApiErrorState error={error} onRetry={() => void refresh()} />
      ) : (
        <div className="overflow-hidden rounded-xl bg-card ring-1 ring-border">
          <Table className={cn(loading && data && "opacity-60")}>
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                <TableHead className="w-10">
                  <Checkbox checked={allOnPage} onCheckedChange={toggleAll} aria-label="Select all on this page" disabled={!items.length} />
                </TableHead>
                <SortHead {...sortProps} k="code" className="w-28">Code</SortHead>
                <TableHead className="min-w-[320px] text-xs">Question</TableHead>
                <SortHead {...sortProps} k="topic">Topic</SortHead>
                {!ownOnly && <SortHead {...sortProps} k="setter">Setter</SortHead>}
                <SortHead {...sortProps} k="difficulty">Difficulty</SortHead>
                <TableHead className="text-xs">Source</TableHead>
                <SortHead {...sortProps} k="status">Status</SortHead>
                <SortHead {...sortProps} k="updated_at" className="text-right">Updated</SortHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {!data
                ? Array.from({ length: 8 }, (_, i) => (
                    <TableRow key={i}>
                      <TableCell colSpan={ownOnly ? 8 : 9}><Skeleton className="h-5 w-full bg-white/[0.04]" /></TableCell>
                    </TableRow>
                  ))
                : items.map((q) => (
                    <TableRow key={q.id} data-state={selected.has(q.id) ? "selected" : undefined} className="cursor-pointer"
                      onClick={() => setOpen(q)}>
                      <TableCell onClick={(e) => e.stopPropagation()}>
                        <Checkbox checked={selected.has(q.id)} onCheckedChange={() => toggleOne(q.id)} aria-label={`Select ${q.code}`} />
                      </TableCell>
                      <TableCell className="font-mono text-xs text-muted-foreground">{q.code}</TableCell>
                      <TableCell className="max-w-[460px] whitespace-normal">
                        <button type="button" className="line-clamp-2 text-left text-[13px] text-foreground hover:underline"
                          onClick={(e) => { e.stopPropagation(); setOpen(q); }}>
                          {q.text}
                        </button>
                        {ownOnly && q.status === "rejected" && q.review_note && (
                          <p className="mt-1 line-clamp-1 text-[11px] text-danger">Reviewer: {q.review_note}</p>
                        )}
                        {(q.subtopic || q.duplicate.status !== "none") && (
                          <div className="mt-1 flex flex-wrap items-center gap-2">
                            {q.subtopic && <span className="text-[11px] text-subtle">{q.subtopic}</span>}
                            <DuplicateBadge duplicate={q.duplicate} />
                          </div>
                        )}
                      </TableCell>
                      <TableCell className="text-xs text-muted-foreground" title={q.topic.name}>{q.topic.code}</TableCell>
                      {!ownOnly && <TableCell className="text-xs text-muted-foreground" title={q.setter.name}>{q.setter.code}</TableCell>}
                      <TableCell><DifficultyLabel difficulty={q.difficulty} /></TableCell>
                      <TableCell><SourceLabel source={q.source} /></TableCell>
                      <TableCell><QuestionStatusBadge status={q.status} /></TableCell>
                      <TableCell className="text-right text-xs whitespace-nowrap text-subtle">{relativeTime(q.updated_at ?? q.created_at)}</TableCell>
                    </TableRow>
                  ))}
            </TableBody>
          </Table>
          {data && items.length === 0 && (
            <EmptyState icon={SearchX} title={filtersActive ? "No questions match these filters" : (emptyTitle ?? "No questions yet")}
              description={filtersActive ? "Try a different search or clear the filters." : emptyDescription} className="border-t border-border" />
          )}
          {data && data.total > 0 && (
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border px-4 py-3 text-xs text-muted-foreground">
              <span>
                {formatNumber((data.page - 1) * data.page_size + 1)}–{formatNumber(Math.min(data.page * data.page_size, data.total))} of{" "}
                {formatNumber(data.total)}
              </span>
              <div className="flex items-center gap-2">
                <Button variant="outline" size="icon-sm" aria-label="Previous page" disabled={page <= 1} onClick={() => setPage(page - 1)}>
                  <ChevronLeft />
                </Button>
                <span>Page {page} of {pageCount}</span>
                <Button variant="outline" size="icon-sm" aria-label="Next page" disabled={page >= pageCount} onClick={() => setPage(page + 1)}>
                  <ChevronRight />
                </Button>
              </div>
            </div>
          )}
        </div>
      )}

      <QuestionSheet open={!!open} onOpenChange={(o) => !o && setOpen(null)} question={open} />
    </div>
  );
}
