import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

interface EmptyStateProps {
  icon: LucideIcon;
  title: string;
  description?: ReactNode;
  action?: ReactNode;
  tone?: "neutral" | "danger";
  className?: string;
}

/** Used for empty lists, not-yet-built areas and error states. */
export function EmptyState({ icon: Icon, title, description, action, tone = "neutral", className }: EmptyStateProps) {
  return (
    <div
      className={cn(
        "kv-grid relative flex flex-col items-center justify-center gap-4 overflow-hidden rounded-xl px-6 py-14 text-center ring-1 ring-border ring-inset",
        className,
      )}
    >
      <span
        className={cn(
          "inline-flex size-11 items-center justify-center rounded-xl bg-card ring-1 ring-border-strong",
          tone === "danger" ? "text-danger" : "text-primary",
        )}
      >
        <Icon className="size-5" strokeWidth={1.8} />
      </span>
      <div className="flex max-w-md flex-col gap-1.5">
        <h3 className="text-sm font-semibold text-foreground">{title}</h3>
        {description && <div className="text-sm text-pretty text-muted-foreground">{description}</div>}
      </div>
      {action}
    </div>
  );
}
