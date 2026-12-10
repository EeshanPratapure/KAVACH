"use client";

import { Building2, CircleDashed, HardDriveDownload, KeyRound, PackageX, Wifi, WifiOff } from "lucide-react";

import { ApiErrorState } from "@/components/kavach/api-error";
import { EmptyState } from "@/components/kavach/empty-state";
import { FadeIn } from "@/components/kavach/motion";
import { PageHeader } from "@/components/kavach/page-header";
import { SectionCard } from "@/components/kavach/section-card";
import { StatusBadge } from "@/components/kavach/status-badge";
import { useApi } from "@/hooks/use-api";
import { formatNumber } from "@/lib/format";
import { api } from "@/services/api";

import { CardSkeleton, Facts } from "./shared";

const CHECKLIST = [
  "Register this centre's device (Ed25519 key pair) so packages are bound to it",
  "Download the encrypted paper package before exam day",
  "Receive the signed release token at the scheduled time",
  "Open the paper locally — works without internet for offline centres",
  "Sync the local audit log back to KAVACH after the exam",
];

export function CentreDesk() {
  const { data, error, refresh } = useApi(api.centreOverview);
  const ModeIcon = data?.mode === "offline" ? WifiOff : Wifi;

  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        eyebrow={data ? `${data.code} · Centre Operator` : "Centre Operator"}
        title={data?.name ?? "Centre Desk"}
        icon={Building2}
        description="Your examination centre and its paper-package status. Package delivery and offline opening arrive in a later phase."
        actions={
          data && (
            <StatusBadge tone={data.mode === "offline" ? "info" : "primary"} icon={<ModeIcon />}>
              {data.mode === "offline" ? "Offline centre" : "Online centre"}
            </StatusBadge>
          )
        }
      />

      {error && !data ? (
        <ApiErrorState error={error} onRetry={() => void refresh()} />
      ) : (
        <FadeIn className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <SectionCard title="Centre details">
            {!data ? (
              <CardSkeleton rows={5} />
            ) : (
              <Facts
                items={[
                  ["Centre ID", <span key="c" className="font-mono">{data.code}</span>],
                  ["Location", `${data.city}, ${data.state}`],
                  ["Region", data.region],
                  ["Seats", formatNumber(data.capacity)],
                  ["Mode", data.mode === "offline" ? "Offline — paper opens from an encrypted local package" : "Online — paper is released over the network"],
                  ["Operators", formatNumber(data.operators)],
                  ["Status", <StatusBadge key="s" tone="success" dot>{data.status}</StatusBadge>],
                ]}
              />
            )}
          </SectionCard>

          <div className="flex flex-col gap-4">
            <SectionCard title="Device binding" action={<KeyRound className="size-4 text-subtle" />}>
              {!data ? (
                <CardSkeleton rows={2} />
              ) : data.device_bound ? (
                <StatusBadge tone="success" dot>Device registered</StatusBadge>
              ) : (
                <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
                  <StatusBadge tone="neutral" dot>Not registered</StatusBadge>
                  No device key is bound to this centre yet.
                </div>
              )}
            </SectionCard>
            <SectionCard title="Paper package" action={<HardDriveDownload className="size-4 text-subtle" />}>
              <EmptyState icon={PackageX} title="No package issued"
                description="Encrypted, centre-bound packages are created after trustees release a paper." />
            </SectionCard>
          </div>

          <SectionCard title="Exam-day steps" description="What this desk will do once the Offline Vault is built." className="lg:col-span-2">
            <ol className="grid grid-cols-1 gap-3 md:grid-cols-2">
              {CHECKLIST.map((step, i) => (
                <li key={step} className="flex items-start gap-3 rounded-lg bg-white/[0.02] px-3.5 py-3 text-sm text-muted-foreground ring-1 ring-border">
                  <CircleDashed className="mt-0.5 size-4 shrink-0 text-subtle" aria-hidden />
                  <span><span className="text-subtle">{i + 1}.</span> {step}</span>
                </li>
              ))}
            </ol>
          </SectionCard>
        </FadeIn>
      )}
    </div>
  );
}
