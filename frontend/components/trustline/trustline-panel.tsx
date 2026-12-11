"use client";

import {
  BellRing, FlaskConical, Loader2, MessageSquareText, Radio, RotateCw, Send, ShieldAlert, Terminal, Webhook,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { useCallback, useState } from "react";

import { ApiErrorState } from "@/components/kavach/api-error";
import { useUser } from "@/components/kavach/auth";
import { EmptyState } from "@/components/kavach/empty-state";
import { SectionCard } from "@/components/kavach/section-card";
import { StatusBadge } from "@/components/kavach/status-badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { useApi } from "@/hooks/use-api";
import { formatNumber, relativeTime } from "@/lib/format";
import type { TrustlineEventInfo, TrustlineMessage, TrustlineSimulation, TrustlineStatus, TrustlineView } from "@/lib/types";
import { cn } from "@/lib/utils";
import { api } from "@/services/api";

import { DeliveryBadge } from "./delivery-badge";

const VIEWS: { id: TrustlineView; label: string; audit?: boolean }[] = [
  { id: "all", label: "History" },
  { id: "pending", label: "Pending" },
  { id: "failed", label: "Failed" },
  { id: "incidents", label: "Incidents", audit: true },
];

const OUTCOMES: Record<string, string> = {
  answered: "Answered",
  help: "Help sent",
  refused: "Refused (role)",
  refused_centre: "Refused (other centre)",
  decision_refused: "Decision refused",
  unknown_sender: "Unknown number",
  ambiguous_sender: "Shared number",
  bad_signature: "Bad signature",
  applied: "Receipt applied",
  unknown_message: "Unknown message",
  ignored: "Duplicate ignored",
};

const KINDS: Record<TrustlineEventInfo["kind"], string> = {
  inbound: "Inbound",
  status: "Receipt",
  rejected: "Refused call",
  duplicate: "Duplicate",
  simulated: "Portal test",
};

function Stat({ label, value, hint }: { label: string; value: number; hint?: string }) {
  return (
    <div className="min-w-0 rounded-lg bg-white/[0.02] px-3 py-2.5 ring-1 ring-border">
      <p className="text-xs text-subtle">{label}</p>
      <p className="mt-1 font-mono text-lg font-semibold tabular-nums text-foreground">{formatNumber(value)}</p>
      {hint && <p className="truncate text-[11px] text-subtle">{hint}</p>}
    </div>
  );
}

function Row({ icon: Icon, label, value, tone }: { icon: LucideIcon; label: string; value: string; tone?: "ok" | "warn" }) {
  return (
    <div className="flex items-start justify-between gap-3 py-1.5 text-xs">
      <span className="flex items-center gap-2 text-muted-foreground"><Icon className="size-3.5 shrink-0" aria-hidden />{label}</span>
      <span className={cn("text-right", tone === "warn" ? "text-warning" : tone === "ok" ? "text-success" : "text-foreground")}>{value}</span>
    </div>
  );
}

function ModeBadge({ status }: { status: TrustlineStatus }) {
  return status.live
    ? <StatusBadge tone="success" icon={<Radio />}>Live · Twilio Sandbox</StatusBadge>
    : <StatusBadge tone="neutral" icon={<FlaskConical />}>Simulated · mock provider</StatusBadge>;
}

function MessageList({ view }: { view: TrustlineView }) {
  const fetcher = useCallback(() => api.trustlineMessages(view), [view]);
  const { data, error, loading, refresh } = useApi(fetcher, { refreshInterval: 30_000 });
  if (error && !data) return <div className="p-4"><ApiErrorState error={error} onRetry={refresh} /></div>;
  if (loading && !data) {
    return <div className="flex flex-col gap-2 p-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-12 bg-white/[0.04]" />)}</div>;
  }
  if (!data?.length) {
    const text: Record<TrustlineView, string> = {
      all: "Messages appear here when questions, papers, approvals, packages or AIRLOCK events happen.",
      pending: "Nothing is waiting to be sent or retried.",
      failed: "No message has failed.",
      incidents: "No security incident has been reported.",
    };
    return <div className="p-4"><EmptyState icon={BellRing} title="Nothing here" description={text[view]} /></div>;
  }
  return (
    <ul className="divide-y divide-border">
      {data.map((m: TrustlineMessage) => (
        <li key={m.id} className="flex items-start justify-between gap-3 px-4 py-3">
          <div className="min-w-0">
            <p className="truncate text-sm text-foreground">{m.title}</p>
            <p className="mt-0.5 truncate text-xs text-subtle">
              {m.recipient}{m.to_masked ? ` · ${m.to_masked}` : ""} · {relativeTime(m.created_at)}
              {m.attempts > 1 ? ` · ${m.attempts} attempts` : ""}
            </p>
            {m.error && m.status !== "simulated" && <p className="mt-0.5 line-clamp-1 text-xs text-danger">{m.error}</p>}
            {m.status === "retrying" && m.next_attempt_at && (
              <p className="mt-0.5 text-xs text-warning">Next attempt {relativeTime(m.next_attempt_at)}</p>
            )}
          </div>
          <DeliveryBadge status={m.status} />
        </li>
      ))}
    </ul>
  );
}

function Tools({ status, onChanged }: { status: TrustlineStatus; onChanged: () => void }) {
  const [text, setText] = useState("MY TASKS");
  const [busy, setBusy] = useState<string | null>(null);
  const [result, setResult] = useState<TrustlineSimulation | null>(null);
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);

  async function run(name: string, action: () => Promise<string>) {
    setBusy(name);
    setNote(null);
    try {
      setNote({ ok: true, text: await action() });
      onChanged();
    } catch (e) {
      setNote({ ok: false, text: e instanceof Error ? e.message : "Something went wrong." });
    } finally {
      setBusy(null);
    }
  }

  async function simulate(e: React.FormEvent) {
    e.preventDefault();
    if (!text.trim()) return;
    setBusy("simulate");
    setNote(null);
    try {
      setResult(await api.trustlineSimulate(text.trim()));
    } catch (err) {
      setNote({ ok: false, text: err instanceof Error ? err.message : "Something went wrong." });
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <form onSubmit={simulate} className="flex flex-col gap-2">
        <label htmlFor="trustline-command" className="flex items-center gap-2 text-xs font-medium text-muted-foreground">
          <Terminal className="size-3.5" aria-hidden /> Try a command as yourself
        </label>
        <div className="flex gap-2">
          <Input id="trustline-command" value={text} maxLength={200} onChange={(e) => setText(e.target.value)}
            placeholder="STATUS, MY TASKS, PENDING APPROVALS, CENTRE STATUS, HELP" className="font-mono text-xs" />
          <Button type="submit" size="sm" variant="outline" disabled={busy !== null || !text.trim()}>
            {busy === "simulate" ? <Loader2 className="animate-spin" /> : "Run"}
          </Button>
        </div>
        {result && (
          <div className="rounded-lg bg-white/[0.02] p-3 ring-1 ring-border">
            <p className="mb-1.5 flex items-center gap-1.5 text-[11px] text-subtle">
              <FlaskConical className="size-3" aria-hidden /> Simulated reply to {result.command} — nothing was sent
            </p>
            <p className="whitespace-pre-wrap break-words text-xs text-foreground">{result.reply}</p>
          </div>
        )}
      </form>
      <div className="flex flex-wrap gap-2">
        {status.can_manage && (
          <Button size="sm" variant="outline" disabled={busy !== null}
            onClick={() => run("test", async () => {
              const sent = await api.trustlineTestAll();
              const simulated = sent.filter((m) => m.status === "simulated");
              if (simulated.length === sent.length) {
                return `Test messages recorded as simulated (${simulated[0]?.error || "Twilio not configured"}).`;
              }
              return `Test message queued for ${sent.length} WhatsApp number${sent.length === 1 ? "" : "s"}: ${sent
                .map((m) => `${m.recipient.split(" ")[0]} ${m.to_masked}`).join(", ")}.`;
            })}>
            {busy === "test" ? <Loader2 className="animate-spin" /> : <Send />} Test all linked numbers
          </Button>
        )}
        {status.can_manage && (
          <Button size="sm" variant="ghost" disabled={busy !== null}
            onClick={() => run("retry", async () => (await api.trustlineRetry()).detail)}>
            {busy === "retry" ? <Loader2 className="animate-spin" /> : <RotateCw />} Retry failed
          </Button>
        )}
        {status.can_remind && (
          <Button size="sm" variant="outline" disabled={busy !== null}
            onClick={() => run("remind", async () => (await api.trustlineReminders()).detail)}>
            {busy === "remind" ? <Loader2 className="animate-spin" /> : <BellRing />} Remind pending trustees
          </Button>
        )}
      </div>
      {note && <p role="status" className={cn("text-xs", note.ok ? "text-muted-foreground" : "text-danger")}>{note.text}</p>}
    </div>
  );
}

function EventList({ refreshKey }: { refreshKey: number }) {
  const fetcher = useCallback(() => {
    void refreshKey;
    return api.trustlineEvents();
  }, [refreshKey]);
  const { data } = useApi(fetcher, { refreshInterval: 30_000 });
  if (!data?.length) return <p className="text-xs text-subtle">No inbound commands or receipts yet.</p>;
  return (
    <ul className="flex flex-col gap-1.5">
      {data.map((e) => (
        <li key={e.id} className="flex items-center justify-between gap-2 text-xs">
          <span className="min-w-0 truncate text-muted-foreground">
            <span className="text-foreground">{KINDS[e.kind]}</span>
            {e.command ? ` · ${e.command}` : ""}{e.user ? ` · ${e.user}` : e.from_masked ? ` · ${e.from_masked}` : ""}
          </span>
          <span className={cn("shrink-0", ["bad_signature", "unknown_sender", "decision_refused", "refused_centre"].includes(e.outcome)
            ? "text-warning" : "text-subtle")}>
            {OUTCOMES[e.outcome] ?? e.outcome} · {relativeTime(e.received_at)}
          </span>
        </li>
      ))}
    </ul>
  );
}

/** KAVACH TRUSTLINE on the Command Centre: provider, delivery counts, history, webhook health and tests. */
export function TrustlinePanel() {
  const user = useUser();
  const status = useApi(api.trustlineStatus, { refreshInterval: 30_000 });
  const [view, setView] = useState<TrustlineView>("all");
  const [tick, setTick] = useState(0);
  const canAudit = user?.permissions.includes("audit.read") ?? false;
  const s = status.data;

  const changed = () => {
    void status.refresh();
    setTick((t) => t + 1);
  };

  if (status.error && !s) {
    return <SectionCard title="TRUSTLINE · WhatsApp"><ApiErrorState error={status.error} onRetry={status.refresh} /></SectionCard>;
  }
  if (!s) {
    return (
      <SectionCard title="TRUSTLINE · WhatsApp" description="Loading notification status…">
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-16 bg-white/[0.04]" />)}</div>
      </SectionCard>
    );
  }

  const w = s.webhook;
  return (
    <SectionCard title="TRUSTLINE · WhatsApp" description={s.detail} action={<ModeBadge status={s} />} bodyClassName="p-0">
      <div className="grid grid-cols-2 gap-3 border-b border-border p-4 sm:grid-cols-3 xl:grid-cols-5">
        <Stat label="Sent" value={s.counts.sent} hint={s.live ? "via Twilio" : "simulated mode"} />
        <Stat label="Delivered" value={s.counts.delivered} hint={w.receipts_enabled ? "Twilio receipts" : "no receipts"} />
        <Stat label="Failed" value={s.counts.failed} hint={`${s.max_attempts} attempts max`} />
        <Stat label="Pending" value={s.counts.pending} hint="queued or retrying" />
        <Stat label="Simulated" value={s.counts.simulated} hint={`${formatNumber(s.counts.in_app)} in-app only`} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-5">
        <div className="min-w-0 border-border lg:col-span-3 lg:border-r">
          <div role="tablist" aria-label="Message views" className="flex gap-1 overflow-x-auto border-b border-border px-3 py-2">
            {VIEWS.filter((v) => !v.audit || canAudit).map((v) => (
              <button key={v.id} role="tab" type="button" aria-selected={view === v.id} onClick={() => setView(v.id)}
                className={cn("flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs whitespace-nowrap transition-colors",
                  view === v.id ? "bg-white/[0.06] text-foreground" : "text-muted-foreground hover:text-foreground")}>
                {v.id === "incidents" && <ShieldAlert className="size-3.5" aria-hidden />}{v.label}
              </button>
            ))}
          </div>
          <MessageList key={`${view}-${tick}`} view={view} />
        </div>

        <div className="flex min-w-0 flex-col gap-5 border-t border-border p-4 lg:col-span-2 lg:border-t-0">
          <div>
            <h3 className="mb-1 flex items-center gap-2 text-xs font-semibold text-foreground"><Webhook className="size-3.5" aria-hidden /> Webhooks</h3>
            <Row icon={Webhook} label="Inbound + receipts" value={w.enabled ? "On · signature required" : "Off · Twilio not configured"} tone={w.enabled ? "ok" : undefined} />
            <Row icon={Radio} label="Public URL" value={w.public_url_set ? "Set" : "Not set (no receipts)"} tone={w.public_url_set ? "ok" : "warn"} />
            <Row icon={MessageSquareText} label="Last inbound" value={w.last_inbound_at ? relativeTime(w.last_inbound_at) : "Never"} />
            <Row icon={MessageSquareText} label="Last receipt" value={w.last_status_at ? relativeTime(w.last_status_at) : "Never"} />
            <Row icon={ShieldAlert} label="Refused (24 h)" value={`${w.rejected_24h} bad signature · ${w.duplicates_24h} duplicate`} tone={w.rejected_24h ? "warn" : undefined} />
            <p className="mt-1 text-[11px] text-subtle">
              {s.configured_recipients} number{s.configured_recipients === 1 ? "" : "s"} configured. WhatsApp can never approve, reject or release a paper.
            </p>
          </div>
          <Tools status={s} onChanged={changed} />
          <div>
            <h3 className="mb-2 text-xs font-semibold text-foreground">Recent commands and receipts</h3>
            <EventList refreshKey={tick} />
          </div>
        </div>
      </div>
    </SectionCard>
  );
}
