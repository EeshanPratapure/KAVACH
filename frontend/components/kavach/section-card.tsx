import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

interface SectionCardProps {
  title?: string;
  description?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
  bodyClassName?: string;
}

/** The standard KAVACH content panel: glass graphite surface, hairline ring, optional header. */
export function SectionCard({ title, description, action, children, className, bodyClassName }: SectionCardProps) {
  return (
    <section className={cn("kv-glass flex flex-col rounded-2xl ring-1 ring-border", className)}>
      {(title || action) && (
        <header className="flex items-start justify-between gap-4 border-b border-border/70 px-5 py-4">
          <div className="min-w-0">
            {title && (
              <h2 className="flex items-center gap-2 text-sm font-semibold tracking-tight text-foreground">
                <span aria-hidden className="h-3.5 w-[3px] rounded-full bg-primary/70" />
                {title}
              </h2>
            )}
            {description && <p className="mt-1 pl-[11px] text-xs text-subtle">{description}</p>}
          </div>
          {action}
        </header>
      )}
      <div className={cn("p-5", bodyClassName)}>{children}</div>
    </section>
  );
}
