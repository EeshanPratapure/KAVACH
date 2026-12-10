import { FlaskConical } from "lucide-react";

import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import type { DataSource } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * Marks where data comes from. "Demo" = sample data standing in for a module
 * that is not built yet; "Live" = read from the KAVACH database.
 */
export function SourceBadge({
  source,
  note,
  compact,
  className,
}: {
  source: DataSource;
  /** Tooltip text, e.g. which phase replaces the demo data. */
  note?: string;
  compact?: boolean;
  className?: string;
}) {
  const badge =
    source === "live" ? (
      <span
        className={cn(
          "inline-flex h-5 items-center gap-1.5 rounded-full bg-success/10 px-2 text-[11px] font-medium text-success ring-1 ring-success/20 ring-inset",
          className,
        )}
      >
        <span className="size-1.5 rounded-full bg-success" />
        Live
      </span>
    ) : (
      <span
        className={cn(
          "inline-flex h-5 items-center gap-1 rounded-full bg-indigo/10 px-2 text-[11px] font-medium text-indigo ring-1 ring-indigo/25 ring-inset",
          className,
        )}
      >
        <FlaskConical className="size-3" strokeWidth={2} />
        {compact ? "Demo" : "Demo data"}
      </span>
    );

  if (!note) return badge;
  return (
    <Tooltip>
      <TooltipTrigger render={<span className="inline-flex cursor-default" tabIndex={0} />}>{badge}</TooltipTrigger>
      <TooltipContent className="max-w-60">{note}</TooltipContent>
    </Tooltip>
  );
}
