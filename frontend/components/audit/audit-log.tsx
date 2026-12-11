"use client";

import { ChevronDown, Link2, Link2Off, Lock, RefreshCw, ScrollText, Search, ShieldCheck } from "lucide-react";
import { Fragment, useEffect, useMemo, useRef, useState } from "react";

import { ApiErrorState } from "@/components/kavach/api-error";
import { EmptyState } from "@/components/kavach/empty-state";
import { PageHeader } from "@/components/kavach/page-header";
import { SectionCard } from "@/components/kavach/section-card";
import { StatusBadge, type Tone } from "@/components/kavach/status-badge";
import { SimpleSelect } from "@/components/questions/simple-select";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { formatDate, formatNumber, formatTime, relativeTime } from "@/lib/format";
import type { AuditChain, AuditEntry, AuditPage } from "@/lib/types";
import { cn } from "@/lib/utils";
import { api } from "@/services/api";

const SEVERITY: Record<string, Tone> = { info: "neutral", warning: "warning", critical: "danger" };
const SEVERITY_OPTIONS = [
  { value: "", label: "All severities" },
  { value: "info", label: "Info" },
  { value: "warning", label: "Warning" },
  { value: "critical", label: "Critical" },
];
const PAGE = 50;

interface Filters { category: string; severity: string; q: string }

function ChainCard() {
  const [chain, setChain] = useState<AuditChain>();
  const [error, setError] = useState<Error>();
  const [busy, setBusy] = useState(false);

  function verify() {
    setBusy(true);
    api.verifyAuditChain().then(
      (c) => { setChain(c); setError(undefined); setBusy(false); },
      (e: Error) => { setError(e); setBusy(false); },
    );
  }

  useEffect(() => {
    let active = true;
    api.verifyAuditChain().then((c) => active && setChain(c), (e: Error) => active && setError(e));
    return () => { active = false; };
  }, []);

  const Icon = !chain ? ShieldCheck : chain.intact ? Link2 : Link2Off;
  return (
    <div className="flex flex-col gap-4 rounded-xl bg-card p-5 ring-1 ring-border sm:flex-row sm:items-center sm:justify-between">
      <div className="flex items-start gap-3">
        <span className={cn("inline-flex size-10 shrink-0 items-center justify-center rounded-lg ring-1 ring-inset",
          !chain ? "bg-white/[0.04] text-subtle ring-border" : chain.intact
            ? "bg-success/10 text-success ring-success/20" : "bg-danger/10 text-danger ring-danger/25")}>
          <Icon className="size-[18px]" />
        </span>
        <div className="flex min-w-0 flex-col gap-1">
          <span className="text-sm font-medium text-foreground">
            {error ? "Could not verify the hash chain" : !chain ? "Verifying the hash chain…"
              : chain.intact ? "Hash chain intact" : `Hash chain broken at entry #${chain.broken_at_id}`}
          </span>
          <span className="text-xs text-pretty text-subtle">
            {chain
              ? `${formatNumber(chain.checked)} of ${formatNumber(chain.total)} entries re-hashed from the first one. ` +
                (chain.intact ? "No stored entry has been edited, removed or reordered."
                  : "An entry from this point on was changed outside KAVACH. Investigate before trusting later entries.")
              : "Each entry's SHA-256 covers the previous entry's hash, so editing any stored entry breaks every hash after it."}
          </span>
        </div>
      </div>
      <Button variant="outline" size="sm" onClick={verify} disabled={busy} className="shrink-0">
        <RefreshCw className={busy ? "animate-spin" : undefined} /> Verify again
      </Button>
    </div>
  );
}

function DetailRow({ e }: { e: AuditEntry }) {
  const entries = Object.entries(e.details);
  return (
    <TableRow className="hover:bg-transparent">
      <TableCell colSpan={5} className="bg-white/[0.015] whitespace-normal">
        <div className="flex flex-col gap-3 py-1">
          {e.details_hidden ? (
            <span className="flex items-center gap-1.5 text-xs text-subtle">
              <Lock className="size-3.5" /> Details of leak investigations are visible to the Audit Officer only.
            </span>
          ) : entries.length === 0 ? (
            <span className="text-xs text-subtle">No further details recorded.</span>
          ) : (
            <dl className="grid grid-cols-1 gap-x-6 gap-y-1.5 text-xs sm:grid-cols-[minmax(0,180px)_1fr]">
              {entries.map(([k, v]) => (
                <Fragment key={k}>
                  <dt className="text-subtle">{k.replaceAll("_", " ")}</dt>
                  <dd className="font-mono break-all text-muted-foreground">
                    {typeof v === "string" ? v : JSON.stringify(v)}
                  </dd>
                </Fragment>
              ))}
            </dl>
          )}
          <div className="flex flex-col gap-1 font-mono text-[11px] break-all text-subtle">
            <span>prev&nbsp; {e.prev_hash}</span>
            <span>entry {e.entry_hash}</span>
          </div>
        </div>
      </TableCell>
    </TableRow>
  );
}

export function AuditLogPage() {
  const [filters, setFilters] = useState<Filters>({ category: "", severity: "", q: "" });
  const [search, setSearch] = useState("");
  const [result, setResult] = useState<{ key: string; page: AuditPage }>();
  const [error, setError] = useState<Error>();
  const [more, setMore] = useState(false);
  const [open, setOpen] = useState<number | null>(null);
  const [categories, setCategories] = useState<string[]>([]);
  const request = useRef(0);
  const key = JSON.stringify(filters);

  // Debounce the search box.
  useEffect(() => {
    const t = setTimeout(() => setFilters((f) => (f.q === search.trim() ? f : { ...f, q: search.trim() })), 300);
    return () => clearTimeout(t);
  }, [search]);

  useEffect(() => {
    const id = ++request.current;
    api.auditEvents({ ...filters, limit: PAGE }).then(
      (page) => {
        if (id !== request.current) return;
        setResult({ key, page });
        setError(undefined);
        if (page.categories.length) setCategories(page.categories);
      },
      (e: Error) => id === request.current && setError(e),
    );
  }, [filters, key]);

  function loadMore() {
    if (!result) return;
    const last = result.page.items.at(-1);
    setMore(true);
    api.auditEvents({ ...filters, limit: PAGE, before_id: last?.id }).then(
      (page) => {
        setResult((r) => r && r.key === key
          ? { key, page: { ...page, items: [...r.page.items, ...page.items] } } : r);
        setMore(false);
      },
      (e: Error) => { setError(e); setMore(false); },
    );
  }

  const categoryOptions = useMemo(
    () => [{ value: "", label: "All categories" }, ...categories.map((c) => ({ value: c, label: c[0].toUpperCase() + c.slice(1) }))],
    [categories],
  );
  const loading = !result || result.key !== key;
  const items = result?.page.items ?? [];
  const filtered = filters.category || filters.severity || filters.q;

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Audit Logs"
        icon={ScrollText}
        description="Every sensitive action in KAVACH — sign-ins, question reviews, paper generation, approvals, distribution, offline release and investigations — in one hash-chained, append-only log. Read-only."
      />

      <ChainCard />

      <SectionCard
        title="Entries"
        description={result ? `${formatNumber(result.page.total)} ${filtered ? "matching" : "in total"} · newest first` : "Loading…"}
        bodyClassName="p-0"
      >
        <div className="flex flex-col gap-3 border-b border-border p-4 sm:flex-row sm:items-center">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-subtle" />
            <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search the log"
              aria-label="Search the audit log" className="pl-8" maxLength={120} />
          </div>
          <SimpleSelect ariaLabel="Category" value={filters.category} options={categoryOptions} placeholder="All categories"
            onChange={(category) => setFilters((f) => ({ ...f, category }))} className="sm:w-44" />
          <SimpleSelect ariaLabel="Severity" value={filters.severity} options={SEVERITY_OPTIONS} placeholder="All severities"
            onChange={(severity) => setFilters((f) => ({ ...f, severity }))} className="sm:w-40" />
        </div>

        {error && !result ? (
          <div className="p-4"><ApiErrorState error={error} onRetry={() => setFilters((f) => ({ ...f }))} /></div>
        ) : loading && !result ? (
          <div className="flex flex-col gap-2 p-4">
            {Array.from({ length: 8 }, (_, i) => <Skeleton key={i} className="h-9 bg-white/[0.04]" />)}
          </div>
        ) : items.length === 0 ? (
          <div className="p-4">
            <EmptyState icon={ScrollText} title={filtered ? "No matching entries" : "No entries yet"}
              description={filtered ? "Try another search or clear the filters." : "Actions appear here as soon as they happen."} />
          </div>
        ) : (
          <div className={cn("transition-opacity", loading && "opacity-60")}>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-28">When</TableHead>
                  <TableHead>Action</TableHead>
                  <TableHead className="hidden lg:table-cell">Actor</TableHead>
                  <TableHead>Category</TableHead>
                  <TableHead className="hidden text-right xl:table-cell">Entry hash</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {items.map((e) => (
                  <Fragment key={e.id}>
                    <TableRow className="cursor-pointer" onClick={() => setOpen(open === e.id ? null : e.id)}
                      aria-expanded={open === e.id}>
                      <TableCell className="align-top text-xs whitespace-nowrap text-subtle">
                        <div className="text-muted-foreground">{formatDate(e.timestamp)}</div>
                        <div>{formatTime(e.timestamp)} · {relativeTime(e.timestamp)}</div>
                      </TableCell>
                      <TableCell className="align-top whitespace-normal">
                        <button type="button" className="flex items-start gap-1.5 text-left outline-none focus-visible:underline"
                          onClick={(ev) => { ev.stopPropagation(); setOpen(open === e.id ? null : e.id); }}>
                          <ChevronDown className={cn("mt-0.5 size-3.5 shrink-0 text-subtle transition-transform", open === e.id && "rotate-180")} />
                          <span>
                            <span className="text-[13px] text-foreground">{e.action}</span>
                            {e.target && <span className="text-xs text-subtle"> · {e.target}</span>}
                            <span className="block text-xs text-subtle lg:hidden">{e.actor}</span>
                          </span>
                        </button>
                      </TableCell>
                      <TableCell className="hidden max-w-[240px] truncate align-top text-xs text-muted-foreground lg:table-cell">{e.actor}</TableCell>
                      <TableCell className="align-top">
                        <StatusBadge tone={SEVERITY[e.severity] ?? "neutral"} dot>{e.category}</StatusBadge>
                      </TableCell>
                      <TableCell className="hidden text-right align-top font-mono text-[11px] text-subtle xl:table-cell">
                        {e.entry_hash.slice(0, 12)}…
                      </TableCell>
                    </TableRow>
                    {open === e.id && <DetailRow e={e} />}
                  </Fragment>
                ))}
              </TableBody>
            </Table>
            {result?.page.has_more && (
              <div className="flex justify-center border-t border-border p-3">
                <Button variant="outline" size="sm" onClick={loadMore} disabled={more || loading}>
                  {more ? "Loading…" : "Load older entries"}
                </Button>
              </div>
            )}
          </div>
        )}
      </SectionCard>
    </div>
  );
}
