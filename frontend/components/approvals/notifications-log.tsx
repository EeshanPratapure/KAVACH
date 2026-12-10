"use client";

import { AlertTriangle, BellRing, CheckCircle2, Clock3, FlaskConical, MessageSquareOff, XCircle } from "lucide-react";

import { ApiErrorState } from "@/components/kavach/api-error";
import { EmptyState } from "@/components/kavach/empty-state";
import { FadeIn } from "@/components/kavach/motion";
import { PageHeader } from "@/components/kavach/page-header";
import { SectionCard } from "@/components/kavach/section-card";
import { StatusBadge } from "@/components/kavach/status-badge";
import { CardSkeleton } from "@/components/portals/shared";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useApi } from "@/hooks/use-api";
import { formatDate, formatTime } from "@/lib/format";
import type { NotificationDelivery } from "@/lib/types";
import { api } from "@/services/api";

function DeliveryBadge({ status }: { status: NotificationDelivery }) {
  if (status === "sent") return <StatusBadge tone="success" icon={<CheckCircle2 />}>Sent</StatusBadge>;
  if (status === "failed") return <StatusBadge tone="danger" icon={<XCircle />}>Failed</StatusBadge>;
  if (status === "queued") return <StatusBadge tone="info" icon={<Clock3 />}>Sending</StatusBadge>;
  return <StatusBadge tone="neutral" icon={<FlaskConical />}>Simulated</StatusBadge>;
}

const EVENTS: Record<string, string> = {
  round_opened: "Approval requested",
  decision: "Trustee decision",
  round_closed: "Round closed",
  round_invalidated: "Round voided",
};

export function NotificationsLog() {
  const status = useApi(api.notificationStatus);
  const log = useApi(api.notificationLog, { refreshInterval: 20_000 });

  return (
    <div className="flex flex-col gap-8">
      <PageHeader eyebrow="WhatsApp notifications" title="Notifications" icon={BellRing}
        description="Delivery log for approval notices. Messages only point people to the portal — nothing can be approved by WhatsApp." />

      <FadeIn className="flex flex-col gap-3">
        {status.data && (status.data.mode === "simulated" ? (
          <p className="flex items-start gap-2 rounded-lg bg-warning/10 px-4 py-3 text-sm text-warning ring-1 ring-warning/20">
            <FlaskConical className="mt-0.5 size-4 shrink-0" aria-hidden />
            <span><b className="font-medium">Simulated — Twilio not configured.</b> Notices are recorded below and in each person&apos;s
              in-app inbox; no WhatsApp message is sent. Add the Twilio sandbox settings in backend/.env to send real messages.</span>
          </p>
        ) : (
          <p className="flex items-start gap-2 rounded-lg bg-success/10 px-4 py-3 text-sm text-success ring-1 ring-success/20">
            <CheckCircle2 className="mt-0.5 size-4 shrink-0" aria-hidden /> {status.data.detail}
          </p>
        ))}
        <p className="flex items-start gap-2 text-xs text-muted-foreground">
          <MessageSquareOff className="mt-0.5 size-3.5 shrink-0" aria-hidden />
          KAVACH has no WhatsApp reply handler. Every approval and rejection is made by a signed-in trustee in the portal.
        </p>
      </FadeIn>

      <SectionCard title="Delivery log" description="Newest first. Phone numbers are masked." bodyClassName="p-0">
        {log.error && !log.data ? (
          <div className="p-5"><ApiErrorState error={log.error} onRetry={() => void log.refresh()} /></div>
        ) : !log.data ? (
          <div className="p-5"><CardSkeleton rows={5} /></div>
        ) : log.data.length === 0 ? (
          <div className="p-5"><EmptyState icon={BellRing} title="No notifications yet"
            description="Notices are sent when a paper is submitted for approval, when trustees decide, and when a round closes." /></div>
        ) : (
          <div className="overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead className="text-xs">When</TableHead>
                  <TableHead className="text-xs">Recipient</TableHead>
                  <TableHead className="text-xs">Message</TableHead>
                  <TableHead className="text-xs">Delivery</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {log.data.map((n) => (
                  <TableRow key={n.id}>
                    <TableCell className="align-top text-xs whitespace-nowrap text-muted-foreground">
                      {formatDate(n.created_at)}<br />{formatTime(n.created_at)}
                    </TableCell>
                    <TableCell className="align-top text-[13px] whitespace-normal">
                      <span className="text-foreground">{n.recipient}</span>
                      {n.to_masked && <span className="block font-mono text-[11px] text-subtle">{n.to_masked}</span>}
                    </TableCell>
                    <TableCell className="max-w-md align-top whitespace-normal">
                      <span className="text-[11px] text-subtle">{EVENTS[n.event] ?? n.event}</span>
                      <p className="text-[13px] text-foreground">{n.title}</p>
                      <p className="mt-0.5 line-clamp-2 text-xs text-muted-foreground">{n.body.split("\n")[0].replace(/^KAVACH: /, "")}</p>
                    </TableCell>
                    <TableCell className="align-top whitespace-normal">
                      <DeliveryBadge status={n.status} />
                      {n.error && (
                        <span className="mt-1 flex items-start gap-1 text-[11px] text-subtle">
                          {n.status === "failed" && <AlertTriangle className="mt-px size-3 text-danger" aria-hidden />} {n.error}
                        </span>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </SectionCard>
    </div>
  );
}
