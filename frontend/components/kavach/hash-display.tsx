"use client";

import { Check, Copy } from "lucide-react";
import { useState } from "react";

import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

interface HashDisplayProps {
  value: string;
  /** Characters to keep at the start and end when shortened. */
  head?: number;
  tail?: number;
  label?: string;
  className?: string;
}

/** Monospace, shortened SHA-256 / signature with copy-to-clipboard. */
export function HashDisplay({ value, head = 10, tail = 8, label, className }: HashDisplayProps) {
  const [copied, setCopied] = useState(false);
  const short = value.length > head + tail + 1 ? `${value.slice(0, head)}…${value.slice(-tail)}` : value;

  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      setTimeout(() => setCopied(false), 1400);
    } catch {
      /* clipboard blocked — the full value is still visible in the tooltip */
    }
  }

  return (
    <span
      className={cn(
        "inline-flex h-7 max-w-full items-center gap-2 rounded-md bg-white/[0.03] pr-1 pl-2.5 ring-1 ring-border ring-inset",
        className,
      )}
    >
      {label && <span className="shrink-0 text-[11px] font-medium whitespace-nowrap text-subtle">{label}</span>}
      <Tooltip>
        <TooltipTrigger render={<span className="truncate font-mono text-xs text-muted-foreground" />}>
          {short}
        </TooltipTrigger>
        <TooltipContent className="max-w-sm font-mono text-[11px] break-all">{value}</TooltipContent>
      </Tooltip>
      <button
        type="button"
        onClick={copy}
        aria-label="Copy full value"
        className="inline-flex size-5 shrink-0 items-center justify-center rounded text-subtle outline-none transition-colors hover:bg-white/5 hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
      >
        {copied ? <Check className="size-3 text-success" /> : <Copy className="size-3" />}
      </button>
    </span>
  );
}
