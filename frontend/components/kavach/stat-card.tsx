import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

import { AnimatedNumber } from "./motion";

interface StatCardProps {
  label: string;
  /** Numeric value — animated on first render. */
  value?: number;
  /** Custom value content (e.g. "3 of 5") — used instead of `value`. */
  display?: ReactNode;
  icon?: LucideIcon;
  /** Secondary line under the value. */
  hint?: ReactNode;
  /** Extra content at the bottom (meter, breakdown…). */
  footer?: ReactNode;
  loading?: boolean;
  className?: string;
}

export function StatCard({ label, value, display, icon: Icon, hint, footer, loading, className }: StatCardProps) {
  const hasValue = display !== undefined || value !== undefined;
  return (
    <div
      className={cn(
        "kv-glass group relative flex flex-col gap-4 overflow-hidden rounded-2xl p-5 ring-1 ring-border transition-[box-shadow,transform] duration-200 hover:-translate-y-0.5 hover:ring-border-strong",
        className,
      )}
    >
      <span aria-hidden className="kv-edge" />
      <div className="flex items-center justify-between gap-3">
        <span className="text-[13px] font-medium text-muted-foreground">{label}</span>
        {Icon && (
          <span className="inline-flex size-8 items-center justify-center rounded-xl bg-primary/10 text-primary ring-1 ring-primary/20 transition-colors duration-200 group-hover:bg-primary/15">
            <Icon className="size-4" strokeWidth={1.9} />
          </span>
        )}
      </div>
      <div className="flex flex-col gap-1">
        {loading || !hasValue ? (
          <>
            <Skeleton className="h-8 w-24 bg-white/[0.06]" />
            <Skeleton className="mt-1 h-3.5 w-32 bg-white/[0.04]" />
          </>
        ) : (
          <>
            <span className="text-[30px] leading-9 font-semibold tracking-tight text-foreground tabular-nums">
              {display ?? <AnimatedNumber value={value!} />}
            </span>
            {hint && <span className="text-xs text-subtle">{hint}</span>}
          </>
        )}
      </div>
      {footer && !loading && <div className="mt-auto">{footer}</div>}
    </div>
  );
}
