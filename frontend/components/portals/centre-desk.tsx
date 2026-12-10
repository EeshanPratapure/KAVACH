"use client";

import { Building2, CircleDashed, HardDriveDownload, History, KeyRound, PackageX, ShieldCheck, Wifi, WifiOff } from "lucide-react";
import Link from "next/link";

import { CentrePackageCard } from "@/components/distribution/centre-package-card";
import { EventList, PackageStatusBadge } from "@/components/distribution/shared";
import { ApiErrorState } from "@/components/kavach/api-error";
import { EmptyState } from "@/components/kavach/empty-state";
import { FadeIn } from "@/components/kavach/motion";
import { PageHeader } from "@/components/kavach/page-header";
import { SectionCard } from "@/components/kavach/section-card";
import { StatCard } from "@/components/kavach/stat-card";
import { StatusBadge } from "@/components/kavach/status-badge";
import { Button } from "@/components/ui/button";
import { useApi } from "@/hooks/use-api";
import { formatDate, formatNumber, formatTime } from "@/lib/format";
import { api } from "@/services/api";

import { CardSkeleton, Facts } from "./shared";

export function CentreDesk() {
  const { data, error, refresh } = useApi(api.centreOverview);
  const packages = useApi(api.myPackages, { refreshInterval: 30_000 });
  const ModeIcon = data?.mode === "offline" ? WifiOff : Wifi;
  const list = packages.data?.packages ?? [];
  const live = list.filter((p) => p.status !== "superseded");
  const replaced = list.filter((p) => p.status === "superseded");
  const lastVerified = live.map((p) => p.verified_at).filter(Boolean).sort().at(-1) ?? null;
  const ready = packages.data?.ready ?? false;

  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        eyebrow={data ? `${data.code} · Centre Operator` : "Centre Operator"}
        title={data?.name ?? "Centre Desk"}
        icon={Building2}
        description="Your centre's sealed examination packages. Download and verify each one before exam day — this centre is READY only after KAVACH confirms the verification."
        actions={
          data && (
            <div className="flex flex-wrap gap-2">
              <StatusBadge tone={data.mode === "offline" ? "info" : "primary"} icon={<ModeIcon />}>
                {data.mode === "offline" ? "Offline centre" : "Online centre"}
              </StatusBadge>
              {packages.data && (
                <StatusBadge tone={ready ? "success" : "warning"} icon={ready ? <ShieldCheck /> : <CircleDashed />}>
                  {ready ? "READY" : "Not ready"}
                </StatusBadge>
              )}
              {data.mode === "offline" && (
                <Button size="sm" nativeButton={false} render={<Link href="/airlock" />}>
                  <HardDriveDownload /> Open AIRLOCK vault
                </Button>
              )}
            </div>
          )
        }
      />

      {error && !data ? (
        <ApiErrorState error={error} onRetry={() => void refresh()} />
      ) : (
        <>
          <FadeIn className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <StatCard label="Readiness" display={packages.data ? (ready ? "READY" : "Not ready") : undefined} icon={ShieldCheck}
              loading={!packages.data} hint={ready ? "Package verified by KAVACH" : "Verify your package to become ready"} />
            <StatCard label="Current packages" value={packages.data ? live.length : undefined} icon={KeyRound} loading={!packages.data} />
            <StatCard label="Last verified" display={packages.data ? (lastVerified ? formatDate(lastVerified) : "—") : undefined} icon={ShieldCheck}
              loading={!packages.data} hint={lastVerified ? formatTime(lastVerified) : "Not yet"} />
            <StatCard label="Seats" value={data ? data.capacity : undefined} icon={Building2} loading={!data}
              hint={data ? `${data.city}, ${data.state}` : undefined} />
          </FadeIn>

          <section className="flex flex-col gap-4" aria-labelledby="packages-heading">
            <h2 id="packages-heading" className="text-sm font-medium text-foreground">Examination packages</h2>
            {packages.error && !packages.data ? (
              <ApiErrorState error={packages.error} onRetry={() => void packages.refresh()} />
            ) : !packages.data ? (
              <div className="rounded-xl bg-card p-5 ring-1 ring-border"><CardSkeleton rows={5} /></div>
            ) : live.length === 0 ? (
              <div className="rounded-xl bg-card ring-1 ring-border">
                <EmptyState icon={PackageX} title="No package issued yet"
                  description="A sealed package appears here after trustees approve a paper and the Exam Controller distributes it to this centre." />
              </div>
            ) : (
              live.map((p) => (
                <CentrePackageCard key={p.id} pkg={p} centreCode={packages.data!.centre_code} onChanged={() => void packages.refresh()} />
              ))
            )}
          </section>

          <FadeIn className="grid grid-cols-1 gap-4 lg:grid-cols-[1.4fr_1fr]">
            <SectionCard title="Download and verification history" description="Every attempt is recorded with your account and the time."
              action={<History className="size-4 text-subtle" />}>
              {!packages.data ? <CardSkeleton rows={4} /> : <EventList events={packages.data.events} />}
            </SectionCard>

            <div className="flex flex-col gap-4">
              <SectionCard title="Centre details">
                {!data ? (
                  <CardSkeleton rows={5} />
                ) : (
                  <Facts
                    items={[
                      ["Centre ID", <span key="c" className="font-mono">{data.code}</span>],
                      ["Location", `${data.city}, ${data.state}`],
                      ["Region", data.region],
                      ["Mode", data.mode === "offline" ? "Offline — package and authorization capsule are provisioned into the AIRLOCK vault" : "Online — package downloads through this portal"],
                      ["Operators", formatNumber(data.operators)],
                      ["Device key", data.device_bound ? "AIRLOCK vault registered" : data.mode === "offline" ? "Not registered — open the AIRLOCK vault" : "Not needed for online centres"],
                    ]}
                  />
                )}
              </SectionCard>
              {replaced.length > 0 && (
                <SectionCard title="Replaced packages" description="Older attempts the Exam Controller reissued. They can no longer be downloaded.">
                  <ul className="flex flex-col gap-2">
                    {replaced.map((p) => (
                      <li key={p.id} className="flex flex-wrap items-center justify-between gap-2 text-[13px]">
                        <span className="font-mono text-xs text-muted-foreground">{p.code}</span>
                        <PackageStatusBadge status={p.status} />
                      </li>
                    ))}
                  </ul>
                </SectionCard>
              )}
            </div>
          </FadeIn>
        </>
      )}
    </div>
  );
}
