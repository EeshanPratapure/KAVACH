import { CircleDashed, Construction } from "lucide-react";

import { ALL_NAV_ITEMS } from "@/lib/navigation";

import { FadeIn } from "./motion";
import { PageHeader } from "./page-header";
import { SectionCard } from "./section-card";
import { StatusBadge } from "./status-badge";

/**
 * Honest placeholder for a module that has not been built yet.
 * It lists what is planned — it never pretends the feature works.
 */
export function ModulePlaceholder({ href }: { href: string }) {
  const item = ALL_NAV_ITEMS.find((i) => i.href === href);
  if (!item) return null;
  const index = ALL_NAV_ITEMS.indexOf(item) + 1;

  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        icon={item.icon}
        eyebrow={`Module ${String(index).padStart(2, "0")}`}
        title={item.title}
        description={item.description}
        actions={
          <StatusBadge tone="warning" dot>
            Planned · Phase {item.phase}
          </StatusBadge>
        }
      />

      <FadeIn delay={0.08} className="grid gap-4 lg:grid-cols-[1.4fr_1fr]">
        <SectionCard title="Planned capabilities" description="What this module will do once it is built.">
          <ul className="flex flex-col gap-3">
            {item.capabilities.map((c) => (
              <li key={c} className="flex items-start gap-3 text-sm text-muted-foreground">
                <CircleDashed className="mt-0.5 size-4 shrink-0 text-subtle" strokeWidth={1.8} />
                {c}
              </li>
            ))}
          </ul>
        </SectionCard>

        <SectionCard>
          <div className="flex h-full flex-col gap-4">
            <span className="inline-flex size-10 items-center justify-center rounded-xl bg-warning/10 text-warning ring-1 ring-warning/20">
              <Construction className="size-[18px]" strokeWidth={1.8} />
            </span>
            <div>
              <h2 className="text-sm font-semibold text-foreground">Not built yet</h2>
              <p className="mt-1.5 text-sm text-pretty text-muted-foreground">
                This screen is a placeholder. No {item.title.toLowerCase()} features work yet. They arrive in Phase{" "}
                {item.phase} of the build plan.
              </p>
            </div>
          </div>
        </SectionCard>
      </FadeIn>
    </div>
  );
}
