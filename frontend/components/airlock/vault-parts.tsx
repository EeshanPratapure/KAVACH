"use client";

import { CheckCircle2, CircleDashed, CloudUpload, KeyRound, Loader2, LockKeyhole, ShieldCheck, XCircle } from "lucide-react";
import { useState } from "react";

import { HashDisplay } from "@/components/kavach/hash-display";
import { StatusBadge } from "@/components/kavach/status-badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";
import type { Check, LocalCustodian, ReleasedPaper } from "@/services/airlock/vault";
import type { StoredEvent } from "@/services/airlock/store";

export const EVENT_LABEL: Record<string, string> = {
  vault_registered: "Vault registered",
  custodian_enrolled: "Custodian enrolled",
  provisioned: "Provisioning receipt",
  provisioning_rejected: "Provisioning rejected",
  revocation_applied: "Revocation applied",
  custodian_confirmed: "Custodian confirmed",
  custodian_failed: "Custodian check failed",
  release_refused: "Release refused",
  clock_anomaly: "Clock anomaly",
  verification_failed: "Verification failed",
  released: "Paper released (dual custody)",
  reopened: "Paper re-opened (dual custody)",
};

const BAD_EVENTS = new Set(["provisioning_rejected", "custodian_failed", "release_refused", "clock_anomaly", "verification_failed"]);

export function CheckList({ checks, empty }: { checks: Check[] | null; empty: string }) {
  if (!checks) return <p className="text-sm text-subtle">{empty}</p>;
  return (
    <ul className="divide-y divide-border">
      {checks.map((c) => (
        <li key={c.key} className="flex items-start gap-3 py-2.5 first:pt-0 last:pb-0">
          {c.ok ? <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-success" aria-hidden /> : <XCircle className="mt-0.5 size-4 shrink-0 text-danger" aria-hidden />}
          <div className="min-w-0">
            <p className="text-sm text-foreground">
              {c.label} <span className="sr-only">{c.ok ? "passed" : "failed"}</span>
            </p>
            <p className="break-words text-xs text-subtle">{c.detail}</p>
          </div>
        </li>
      ))}
    </ul>
  );
}

export function CustodianPanel({ slot, custodian, confirmed, disabled, onConfirm }: {
  slot: "A" | "B";
  custodian?: LocalCustodian;
  confirmed?: { user: string; at: string };
  disabled: boolean;
  onConfirm: (passphrase: string, attested: boolean) => Promise<void>;
}) {
  const [passphrase, setPassphrase] = useState("");
  const [attested, setAttested] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await onConfirm(passphrase, attested);
      setPassphrase("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Confirmation failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={cn("rounded-lg p-4 ring-1", confirmed ? "bg-success/5 ring-success/30" : "bg-background/40 ring-border")}>
      <div className="flex items-center justify-between gap-2">
        <div className="min-w-0">
          <p className="text-xs font-medium uppercase tracking-wide text-subtle">Custodian {slot}</p>
          <p className="truncate text-sm font-medium text-foreground">{custodian ? custodian.name : "Not enrolled"}</p>
          {custodian && <p className="truncate font-mono text-xs text-subtle">{custodian.user} · key {custodian.keyId}</p>}
        </div>
        {confirmed ? (
          <StatusBadge tone="success" icon={<ShieldCheck />}>Confirmed</StatusBadge>
        ) : (
          <StatusBadge tone="neutral" icon={<CircleDashed />}>Waiting</StatusBadge>
        )}
      </div>
      {confirmed ? (
        <p className="mt-3 text-xs text-subtle">Confirmed at {new Date(confirmed.at).toLocaleTimeString()}. Their key half is held in memory only.</p>
      ) : (
        <form onSubmit={submit} className="mt-3 space-y-3">
          <Input
            type="password"
            autoComplete="off"
            placeholder={`Custodian ${slot} passphrase`}
            value={passphrase}
            onChange={(e) => setPassphrase(e.target.value)}
            disabled={disabled || !custodian || busy}
            aria-label={`Custodian ${slot} passphrase`}
          />
          <label className="flex items-start gap-2 text-xs text-muted-foreground">
            <Checkbox checked={attested} onCheckedChange={(v) => setAttested(v === true)} disabled={disabled || !custodian || busy} className="mt-0.5" />
            I checked the exam start time on an independent clock (not this computer).
          </label>
          {error && <p className="text-xs text-danger" role="alert">{error}</p>}
          <Button type="submit" size="sm" className="w-full" disabled={disabled || !custodian || busy || !passphrase || !attested}>
            {busy ? <Loader2 className="animate-spin" /> : <KeyRound />} Confirm as custodian {slot}
          </Button>
        </form>
      )}
    </div>
  );
}

export function EventLog({ events }: { events: StoredEvent[] }) {
  if (!events.length) return <p className="text-sm text-subtle">No local events yet.</p>;
  return (
    <ol className="max-h-96 divide-y divide-border overflow-y-auto pr-1">
      {[...events].reverse().map((e) => {
        const data = (JSON.parse(e.body) as { data?: Record<string, unknown> }).data ?? {};
        const who = (data.custodian ?? data.by ?? data.custodian_a) as string | undefined;
        return (
          <li key={e.seq} className="flex items-start gap-3 py-2.5">
            <span className="mt-0.5 w-8 shrink-0 font-mono text-xs text-subtle">#{e.seq}</span>
            <div className="min-w-0 flex-1">
              <p className={cn("text-sm", BAD_EVENTS.has(e.kind) ? "text-danger" : "text-foreground")}>
                {EVENT_LABEL[e.kind] ?? e.kind}
                {who ? <span className="text-subtle"> · {who}{data.custodian_b ? ` + ${String(data.custodian_b)}` : ""}</span> : null}
              </p>
              <div className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-subtle">
                <span>{new Date(e.at).toLocaleString()}</span>
                <HashDisplay value={e.hash} head={8} tail={6} />
              </div>
            </div>
            {e.synced ? (
              <StatusBadge tone="success" icon={<CloudUpload />}>Synced</StatusBadge>
            ) : (
              <StatusBadge tone="warning" icon={<LockKeyhole />}>Local</StatusBadge>
            )}
          </li>
        );
      })}
    </ol>
  );
}

export function PaperView({ paper, onClose }: { paper: ReleasedPaper; onClose: () => void }) {
  return (
    <section className="rounded-xl bg-card ring-1 ring-primary/40">
      <header className="flex flex-wrap items-start justify-between gap-3 border-b border-border px-5 py-4">
        <div>
          <h2 className="text-sm font-semibold text-foreground">{paper.exam.name} · {paper.exam.code}</h2>
          <p className="mt-0.5 text-xs text-subtle">
            Centre {paper.centre.code} · paper {paper.paper_id} · {paper.exam.duration_minutes} minutes. Shown from memory only — it is not saved; closing
            or reloading this page clears it.
          </p>
        </div>
        <Button size="sm" variant="outline" onClick={onClose}>Close paper</Button>
      </header>
      <div className="space-y-6 p-5">
        <ul className="list-disc space-y-1 pl-5 text-sm text-muted-foreground">
          {paper.instructions.map((line, i) => <li key={i}>{line}</li>)}
        </ul>
        {paper.sections.map((s, i) => (
          <div key={i}>
            <h3 className="mb-3 text-xs font-semibold uppercase tracking-wide text-subtle">{s.topic}</h3>
            <ol className="space-y-4">
              {s.questions.map((q) => (
                <li key={q.number} className="text-sm">
                  <p className="text-foreground"><span className="mr-2 font-mono text-subtle">{q.number}.</span>{q.text}</p>
                  <ol className="mt-1.5 grid gap-1 pl-7 sm:grid-cols-2">
                    {q.options.map((o, k) => (
                      <li key={k} className="text-muted-foreground"><span className="mr-1.5 font-mono text-subtle">{String.fromCharCode(65 + k)}.</span>{o}</li>
                    ))}
                  </ol>
                </li>
              ))}
            </ol>
          </div>
        ))}
      </div>
    </section>
  );
}
