"use client";

import { CheckCircle2, Loader2, Pencil } from "lucide-react";
import { useState } from "react";

import { Meter } from "@/components/dashboard/chart-kit";
import { ApiErrorState } from "@/components/kavach/api-error";
import { SectionCard } from "@/components/kavach/section-card";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { formatNumber } from "@/lib/format";
import type { TopicInfo } from "@/lib/types";
import { api } from "@/services/api";

import { Notice } from "./notice";
import { useVault } from "./vault-context";

function Progress({ value, target }: { value: number; target: number }) {
  const pct = target ? Math.min(100, (value / target) * 100) : 0;
  const done = value >= target;
  return (
    <div className="flex min-w-[140px] items-center gap-3">
      <Meter percent={pct} color={done ? "var(--success)" : "var(--primary)"} className="flex-1" />
      <span className="flex w-16 items-center justify-end gap-1 font-mono text-xs text-muted-foreground tabular-nums">
        {done && <CheckCircle2 className="size-3 text-success" aria-label="Target met" />}
        {value}/{target}
      </span>
    </div>
  );
}

function TopicEditor({ topic, onClose }: { topic: TopicInfo; onClose: () => void }) {
  const { changed } = useVault();
  const [name, setName] = useState(topic.name);
  const [description, setDescription] = useState(topic.description);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save() {
    if (name.trim().length < 2) return setError("The name needs at least 2 characters.");
    setBusy(true);
    setError(null);
    try {
      await api.updateTopic(topic.id, { name: name.trim(), description: description.trim() });
      changed();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <DialogHeader>
        <DialogTitle>Edit topic {topic.code}</DialogTitle>
        <DialogDescription>The code and the 300-question target stay fixed. The change is recorded in the audit log.</DialogDescription>
      </DialogHeader>
      <div className="flex flex-col gap-4">
        {error && <Notice tone="error" title={error} />}
        <div className="flex flex-col gap-2">
          <Label htmlFor="topic-name">Name</Label>
          <Input id="topic-name" value={name} onChange={(e) => setName(e.target.value)} maxLength={80} />
        </div>
        <div className="flex flex-col gap-2">
          <Label htmlFor="topic-desc">Description</Label>
          <Textarea id="topic-desc" value={description} onChange={(e) => setDescription(e.target.value)} maxLength={255} rows={3} />
        </div>
      </div>
      <DialogFooter>
        <Button variant="outline" onClick={onClose}>Cancel</Button>
        <Button onClick={() => void save()} disabled={busy}>{busy && <Loader2 className="animate-spin" />} Save topic</Button>
      </DialogFooter>
    </>
  );
}

export function Contributors() {
  const { topics, setters, referenceError, referenceLoading, changed } = useVault();
  const [editing, setEditing] = useState<TopicInfo | null>(null);

  if (referenceError && !topics.length) return <ApiErrorState error={referenceError} onRetry={changed} />;

  const settersAtQuota = setters.filter((s) => s.submitted >= s.quota).length;
  const topicsAtTarget = topics.filter((t) => t.submitted >= t.target).length;
  const skeleton = referenceLoading && !topics.length;

  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        {[
          { label: "Setters at quota", value: skeleton ? null : `${settersAtQuota} / ${setters.length}`, hint: "75 submitted questions each" },
          { label: "Topics at target", value: skeleton ? null : `${topicsAtTarget} / ${topics.length}`, hint: "300 submitted questions each" },
          { label: "Drafts not yet submitted", value: skeleton ? null : formatNumber(setters.reduce((n, s) => n + s.draft, 0)), hint: "Drafts don't count towards targets" },
        ].map((s) => (
          <div key={s.label} className="rounded-xl bg-card p-4 ring-1 ring-border">
            <p className="text-[13px] text-muted-foreground">{s.label}</p>
            {s.value === null ? <Skeleton className="mt-2 h-7 w-20" /> : <p className="mt-1 text-2xl font-semibold tracking-tight text-foreground">{s.value}</p>}
            <p className="mt-1 text-xs text-subtle">{s.hint}</p>
          </div>
        ))}
      </div>

      <SectionCard title="Topics" description="10 configurable topics, each targeting 300 questions. Counts include every submitted question (pending, approved or rejected)." bodyClassName="p-0">
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead className="text-xs">Topic</TableHead>
              <TableHead className="text-xs">Submitted vs target</TableHead>
              <TableHead className="text-right text-xs">Approved</TableHead>
              <TableHead className="text-right text-xs">Pending</TableHead>
              <TableHead className="text-right text-xs">Rejected</TableHead>
              <TableHead className="text-right text-xs">Drafts</TableHead>
              <TableHead className="text-right text-xs">Easy / Med / Hard</TableHead>
              <TableHead className="w-10"><span className="sr-only">Edit</span></TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {skeleton
              ? Array.from({ length: 5 }, (_, i) => <TableRow key={i}><TableCell colSpan={8}><Skeleton className="h-5 w-full" /></TableCell></TableRow>)
              : topics.map((t) => (
                  <TableRow key={t.id}>
                    <TableCell className="whitespace-normal">
                      <div className="flex items-baseline gap-2">
                        <span className="font-mono text-xs text-subtle">{t.code}</span>
                        <span className="text-[13px] text-foreground">{t.name}</span>
                      </div>
                      {t.description && <p className="mt-0.5 line-clamp-1 max-w-sm text-[11px] text-subtle">{t.description}</p>}
                    </TableCell>
                    <TableCell><Progress value={t.submitted} target={t.target} /></TableCell>
                    <TableCell className="text-right font-mono text-xs tabular-nums">{t.approved}</TableCell>
                    <TableCell className="text-right font-mono text-xs tabular-nums">{t.pending}</TableCell>
                    <TableCell className="text-right font-mono text-xs tabular-nums">{t.rejected}</TableCell>
                    <TableCell className="text-right font-mono text-xs tabular-nums">{t.draft}</TableCell>
                    <TableCell className="text-right font-mono text-xs text-muted-foreground tabular-nums">{t.easy} / {t.medium} / {t.hard}</TableCell>
                    <TableCell>
                      <Button variant="ghost" size="icon-sm" aria-label={`Edit topic ${t.code}`} onClick={() => setEditing(t)}><Pencil /></Button>
                    </TableCell>
                  </TableRow>
                ))}
          </TableBody>
        </Table>
      </SectionCard>

      <SectionCard title="Setters" description="40 setters, each with a quota of 75 submitted questions." bodyClassName="p-0">
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead className="text-xs">Setter</TableHead>
              <TableHead className="text-xs">Main topic</TableHead>
              <TableHead className="text-xs">Submitted vs quota</TableHead>
              <TableHead className="text-right text-xs">Approved</TableHead>
              <TableHead className="text-right text-xs">Pending</TableHead>
              <TableHead className="text-right text-xs">Rejected</TableHead>
              <TableHead className="text-right text-xs">Drafts</TableHead>
              <TableHead className="text-right text-xs">Manual / AI / OCR</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {skeleton
              ? Array.from({ length: 8 }, (_, i) => <TableRow key={i}><TableCell colSpan={8}><Skeleton className="h-5 w-full" /></TableCell></TableRow>)
              : setters.map((s) => (
                  <TableRow key={s.id}>
                    <TableCell>
                      <div className="flex items-baseline gap-2">
                        <span className="font-mono text-xs text-subtle">{s.code}</span>
                        <span className="text-[13px] text-foreground">{s.name}</span>
                      </div>
                      <p className="mt-0.5 text-[11px] text-subtle">{s.institution}</p>
                    </TableCell>
                    <TableCell className="text-xs text-muted-foreground">{s.primary_topic?.name ?? "—"}</TableCell>
                    <TableCell><Progress value={s.submitted} target={s.quota} /></TableCell>
                    <TableCell className="text-right font-mono text-xs tabular-nums">{s.approved}</TableCell>
                    <TableCell className="text-right font-mono text-xs tabular-nums">{s.pending}</TableCell>
                    <TableCell className="text-right font-mono text-xs tabular-nums">{s.rejected}</TableCell>
                    <TableCell className="text-right font-mono text-xs tabular-nums">{s.draft}</TableCell>
                    <TableCell className="text-right font-mono text-xs text-muted-foreground tabular-nums">
                      {s.by_source.manual ?? 0} / {s.by_source.ai ?? 0} / {s.by_source.ocr ?? 0}
                    </TableCell>
                  </TableRow>
                ))}
          </TableBody>
        </Table>
      </SectionCard>

      <Dialog open={!!editing} onOpenChange={(o) => !o && setEditing(null)}>
        <DialogContent>{editing && <TopicEditor key={editing.id} topic={editing} onClose={() => setEditing(null)} />}</DialogContent>
      </Dialog>
    </div>
  );
}
