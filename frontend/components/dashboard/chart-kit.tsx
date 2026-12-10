"use client";

/**
 * Small chart building blocks shared by every Command Centre visual.
 * Rules (from the dataviz guidance): thin marks, 2px surface gaps, hairline
 * solid grid, text in text tokens (never the series colour), a legend for 2+ series,
 * and tooltips that enhance but never gate a value.
 */

import { cn } from "@/lib/utils";
import { formatNumber } from "@/lib/format";

/** Recharts axis/grid styling, using CSS-variable colours. */
export const AXIS_TICK = { fill: "var(--subtle)", fontSize: 11 } as const;
export const GRID_STROKE = "var(--viz-grid)";
export const TOOLTIP_CURSOR = { fill: "oklch(1 0 0 / 0.035)" } as const;
/** Surface-coloured stroke that draws the 2px gap between touching segments. */
export const GAP_STROKE = { stroke: "var(--card)", strokeWidth: 2 } as const;

export interface TooltipRow {
  label: string;
  value: string;
  color?: string;
}

/** Floating tooltip panel; content is built by each chart from its own data. */
export function TooltipPanel({ title, rows, footer }: { title: string; rows: TooltipRow[]; footer?: string }) {
  return (
    <div className="min-w-44 rounded-lg bg-popover px-3 py-2.5 text-xs shadow-xl ring-1 ring-border-strong">
      <div className="mb-1.5 font-medium text-foreground">{title}</div>
      <div className="flex flex-col gap-1">
        {rows.map((r) => (
          <div key={r.label} className="flex items-center justify-between gap-4">
            <span className="flex items-center gap-2 text-muted-foreground">
              {r.color && <span className="size-2 rounded-[3px]" style={{ background: r.color }} />}
              {r.label}
            </span>
            <span className="font-mono text-foreground tabular-nums">{r.value}</span>
          </div>
        ))}
      </div>
      {footer && <div className="mt-2 border-t border-border pt-1.5 text-subtle">{footer}</div>}
    </div>
  );
}

export function LegendItem({ color, label, value }: { color: string; label: string; value?: string }) {
  return (
    <span className="flex items-center gap-2 text-xs text-muted-foreground">
      <span className="size-2.5 rounded-[3px]" style={{ background: color }} />
      {label}
      {value && <span className="text-foreground tabular-nums">{value}</span>}
    </span>
  );
}

export interface Segment {
  key: string;
  label: string;
  value: number;
  color: string;
  /** Text colour for the in-block label: white or near-black depending on the fill. */
  ink: "light" | "dark";
}

/**
 * Tall segmented bar (28px): one whole split into parts, share printed inside each
 * block when it fits. Hover/focus titles carry name, amount and share.
 */
export function SegmentedBar({ segments, className, label }: { segments: Segment[]; className?: string; label: string }) {
  const total = segments.reduce((s, x) => s + x.value, 0);
  return (
    <div role="img" aria-label={label} className={cn("flex h-7 w-full gap-0.5", className)}>
      {segments
        .filter((s) => s.value > 0)
        .map((s) => {
          const share = total ? (s.value / total) * 100 : 0;
          return (
            <div
              key={s.key}
              title={`${s.label}: ${formatNumber(s.value)} (${share.toFixed(1)}%)`}
              className="flex h-full min-w-0 items-center rounded px-2 transition-[filter] duration-150 hover:brightness-110"
              style={{ width: `${share}%`, background: s.color }}
            >
              {share >= 9 && (
                <span
                  className={cn(
                    "truncate text-[11px] font-semibold tabular-nums",
                    s.ink === "light" ? "text-white" : "text-[#0b0c10]",
                  )}
                >
                  {Math.round(share)}%
                </span>
              )}
            </div>
          );
        })}
    </div>
  );
}

/** Thin 6px meter; unfilled track is a quiet step of the same surface. */
export function Meter({ percent, color = "var(--primary)", className }: { percent: number; color?: string; className?: string }) {
  return (
    <div className={cn("h-1.5 w-full overflow-hidden rounded-full bg-white/[0.06]", className)}>
      <div
        className="h-full rounded-full transition-[width] duration-700 ease-out"
        style={{ width: `${Math.max(0, Math.min(100, percent))}%`, background: color }}
      />
    </div>
  );
}
