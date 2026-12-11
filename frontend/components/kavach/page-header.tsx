import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

import { FadeIn } from "./motion";

interface PageHeaderProps {
  title: string;
  description?: string;
  icon?: LucideIcon;
  /** Small label above the title, e.g. "Audit · Paper DNA". */
  eyebrow?: ReactNode;
  actions?: ReactNode;
  className?: string;
}

export function PageHeader({ title, description, icon: Icon, eyebrow, actions, className }: PageHeaderProps) {
  return (
    <FadeIn className={cn("flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between", className)}>
      <div className="flex min-w-0 items-start gap-4">
        {Icon && (
          <span className="mt-1 hidden size-11 shrink-0 items-center justify-center rounded-2xl bg-primary/10 text-primary ring-1 ring-primary/25 sm:inline-flex">
            <Icon className="size-5" strokeWidth={1.8} />
          </span>
        )}
        <div className="min-w-0">
          {eyebrow && (
            <div className="mb-2.5 inline-flex max-w-full items-center gap-2 rounded-full bg-white/[0.03] px-2.5 py-1 text-[11px] font-medium text-muted-foreground ring-1 ring-border">
              <span aria-hidden className="size-1.5 shrink-0 rounded-full bg-primary" />
              <span className="truncate">{eyebrow}</span>
            </div>
          )}
          <h1 className="text-2xl font-semibold tracking-tight text-balance text-foreground sm:text-[28px] sm:leading-tight">{title}</h1>
          {description && <p className="mt-2 max-w-2xl text-sm text-pretty text-muted-foreground">{description}</p>}
        </div>
      </div>
      {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
    </FadeIn>
  );
}
