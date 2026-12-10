import { AlertTriangle, CheckCircle2, Info, XCircle } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

const TONES = {
  success: { icon: CheckCircle2, cls: "bg-success/[0.07] text-success ring-success/20" },
  error: { icon: XCircle, cls: "bg-danger/[0.07] text-danger ring-danger/25" },
  warning: { icon: AlertTriangle, cls: "bg-warning/[0.07] text-warning ring-warning/20" },
  info: { icon: Info, cls: "bg-primary/[0.07] text-primary ring-primary/20" },
} as const;

/** Inline message with an icon and text, so meaning never depends on colour alone. */
export function Notice({ tone, title, children, className }: { tone: keyof typeof TONES; title: string; children?: ReactNode; className?: string }) {
  const t = TONES[tone];
  const Icon = t.icon;
  return (
    <div role={tone === "error" ? "alert" : "status"} className={cn("flex gap-3 rounded-lg px-3.5 py-3 text-sm ring-1", t.cls, className)}>
      <Icon className="mt-0.5 size-4 shrink-0" aria-hidden />
      <div className="min-w-0">
        <p className="font-medium">{title}</p>
        {children && <div className="mt-0.5 text-[13px] text-muted-foreground">{children}</div>}
      </div>
    </div>
  );
}
