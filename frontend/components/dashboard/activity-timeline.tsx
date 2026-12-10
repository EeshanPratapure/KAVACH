"use client";

import { FileStack, FingerprintPattern, HardDriveDownload, PackageCheck, ShieldCheck, SearchCheck } from "lucide-react";
import type { LucideIcon } from "lucide-react";

import { HashDisplay } from "@/components/kavach/hash-display";
import { SectionCard } from "@/components/kavach/section-card";
import { SourceBadge } from "@/components/kavach/source-badge";
import { relativeTime } from "@/lib/format";
import type { ActivityEvent, ActivityKind } from "@/lib/types";
import { cn } from "@/lib/utils";

const KIND_ICON: Record<ActivityKind, LucideIcon> = {
  paper_generated: FileStack,
  approval_received: ShieldCheck,
  hash_verified: SearchCheck,
  package_prepared: PackageCheck,
  offline_access: HardDriveDownload,
  investigation_opened: FingerprintPattern,
};

export function ActivityTimeline({ events }: { events: ActivityEvent[] }) {
  return (
    <SectionCard
      title="Security activity"
      description="Most recent events first"
      className="h-full"
      action={<SourceBadge source="demo" compact note="Sample events. The real hash-chained audit log arrives with the Audit Logs module." />}
    >
      <ol className="relative flex flex-col">
        {events.map((e, i) => {
          const Icon = KIND_ICON[e.kind];
          const last = i === events.length - 1;
          return (
            <li key={e.id} className="relative flex gap-3.5 pb-5 last:pb-0">
              {!last && <span className="absolute top-9 bottom-1 left-[15px] w-px bg-border" aria-hidden />}
              <span
                className={cn(
                  "relative z-10 inline-flex size-8 shrink-0 items-center justify-center rounded-lg ring-1 ring-inset",
                  e.severity === "warning"
                    ? "bg-warning/10 text-warning ring-warning/20"
                    : "bg-white/[0.04] text-primary ring-border-strong",
                )}
              >
                <Icon className="size-[15px]" strokeWidth={1.9} />
              </span>
              <div className="min-w-0 flex-1 pt-0.5">
                <div className="flex items-baseline justify-between gap-3">
                  <span className="truncate text-[13px] font-medium text-foreground">{e.title}</span>
                  <time dateTime={e.at} className="shrink-0 text-[11px] text-subtle">
                    {relativeTime(e.at)}
                  </time>
                </div>
                <p className="mt-0.5 text-xs text-pretty text-muted-foreground">{e.detail}</p>
                <div className="mt-1.5 flex flex-wrap items-center gap-2">
                  <span className="text-[11px] text-subtle">{e.actor}</span>
                  {e.hash && <HashDisplay value={e.hash} head={6} tail={4} className="h-6" />}
                </div>
              </div>
            </li>
          );
        })}
      </ol>
    </SectionCard>
  );
}
