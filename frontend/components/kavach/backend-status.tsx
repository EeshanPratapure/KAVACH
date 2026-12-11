"use client";

import { cn } from "@/lib/utils";

import { useHealth, type ConnectionState } from "./providers";
import { StatusBadge, type Tone } from "./status-badge";

const LABELS: Record<ConnectionState, { text: string; tone: Tone }> = {
  checking: { text: "Checking API…", tone: "neutral" },
  connected: { text: "API connected", tone: "success" },
  degraded: { text: "API degraded", tone: "warning" },
  offline: { text: "API offline", tone: "danger" },
};

/** Pill used in the top bar. */
export function BackendStatusBadge({ className }: { className?: string }) {
  const { state } = useHealth();
  const { text, tone } = LABELS[state];
  return (
    <StatusBadge tone={tone} dot pulse={state === "connected"} className={className}>
      {text}
    </StatusBadge>
  );
}

/** Compact row used at the bottom of the sidebar. */
export function BackendStatusDot({ collapsed }: { collapsed?: boolean }) {
  const { state, health } = useHealth();
  const { text } = LABELS[state];
  const dot = {
    checking: "bg-subtle",
    connected: "bg-success",
    degraded: "bg-warning",
    offline: "bg-danger",
  }[state];
  return (
    <div className={cn("flex items-center gap-2.5 text-xs text-muted-foreground", collapsed && "justify-center")}>
      <span className="relative flex size-2 shrink-0">
        {state === "connected" && <span className={cn("absolute inset-0 animate-ping rounded-full opacity-50", dot)} />}
        <span className={cn("relative size-2 rounded-full", dot)} />
      </span>
      {!collapsed && (
        <span className="truncate">
          {text}
          {health?.demo_workspace
            ? <span className="text-warning"> · demo data</span>
            : health && <span className="text-subtle"> · v{health.version}</span>}
        </span>
      )}
    </div>
  );
}
