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
          <span className="mt-0.5 hidden size-10 shrink-0 items-center justify-center rounded-xl bg-card text-primary ring-1 ring-border-strong sm:inline-flex">
            <Icon className="size-[18px]" strokeWidth={1.9} />
          </span>
        )}
        <div className="min-w-0">
          {eyebrow && <div className="mb-1.5 text-xs font-medium text-subtle">{eyebrow}</div>}
          <h1 className="text-2xl font-semibold tracking-tight text-balance text-foreground">{title}</h1>
          {description && <p className="mt-1.5 max-w-2xl text-sm text-pretty text-muted-foreground">{description}</p>}
        </div>
      </div>
      {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
    </FadeIn>
  );
}
