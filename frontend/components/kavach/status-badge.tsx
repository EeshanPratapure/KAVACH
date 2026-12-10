import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

export type Tone = "neutral" | "primary" | "indigo" | "success" | "warning" | "danger" | "info";

const TONES: Record<Tone, { badge: string; dot: string }> = {
  neutral: { badge: "bg-white/[0.04] text-muted-foreground ring-white/10", dot: "bg-subtle" },
  primary: { badge: "bg-primary/10 text-primary ring-primary/25", dot: "bg-primary" },
  indigo: { badge: "bg-indigo/10 text-indigo ring-indigo/25", dot: "bg-indigo" },
  success: { badge: "bg-success/10 text-success ring-success/20", dot: "bg-success" },
  warning: { badge: "bg-warning/10 text-warning ring-warning/20", dot: "bg-warning" },
  danger: { badge: "bg-danger/10 text-danger ring-danger/25", dot: "bg-danger" },
  info: { badge: "bg-info/10 text-info ring-info/20", dot: "bg-info" },
};

interface StatusBadgeProps {
  tone?: Tone;
  children: ReactNode;
  /** Show a leading status dot. */
  dot?: boolean;
  /** Gently pulse the dot (for live / pending states). */
  pulse?: boolean;
  icon?: ReactNode;
  className?: string;
}

export function StatusBadge({ tone = "neutral", children, dot, pulse, icon, className }: StatusBadgeProps) {
  const t = TONES[tone];
  return (
    <span
      className={cn(
        "inline-flex h-6 items-center gap-1.5 rounded-full px-2.5 text-xs font-medium whitespace-nowrap ring-1 ring-inset [&_svg]:size-3.5",
        t.badge,
        className,
      )}
    >
      {dot && (
        <span className="relative flex size-1.5">
          {pulse && <span className={cn("absolute inset-0 animate-ping rounded-full opacity-60", t.dot)} />}
          <span className={cn("relative size-1.5 rounded-full", t.dot)} />
        </span>
      )}
      {icon}
      {children}
    </span>
  );
}
