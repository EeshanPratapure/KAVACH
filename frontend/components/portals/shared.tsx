"use client";

import type { ReactNode } from "react";

import { Meter } from "@/components/dashboard/chart-kit";
import { Skeleton } from "@/components/ui/skeleton";
import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

/** A labelled horizontal bar: label · value / max · thin meter. Value is always shown as text. */
export function BarRow({ label, hint, value, max, color, className }: {
  label: ReactNode;
  hint?: ReactNode;
  value: number;
  max: number;
  color?: string;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-col gap-1.5", className)}>
      <div className="flex items-baseline justify-between gap-3 text-[13px]">
        <span className="min-w-0 truncate text-muted-foreground">{label}</span>
        <span className="shrink-0 tabular-nums text-foreground">
          {formatNumber(value)}
          {hint && <span className="ml-1 text-xs text-subtle">{hint}</span>}
        </span>
      </div>
      <Meter percent={max ? (value / max) * 100 : 0} color={color} />
    </div>
  );
}

/** Placeholder rows while a card loads. */
export function CardSkeleton({ rows = 5 }: { rows?: number }) {
  return (
    <div className="flex flex-col gap-4" aria-busy>
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} className="h-7 w-full bg-white/[0.04]" />
      ))}
    </div>
  );
}

/** Definition list used on profile and centre cards. */
export function Facts({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-[minmax(0,9rem)_1fr] gap-x-4 gap-y-3 text-sm">
      {items.map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-subtle">{k}</dt>
          <dd className="min-w-0 text-foreground">{v}</dd>
        </div>
      ))}
    </dl>
  );
}
