"use client";

import { SectionCard } from "@/components/kavach/section-card";
import { SourceBadge } from "@/components/kavach/source-badge";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { formatNumber } from "@/lib/format";
import type { DashboardSummary } from "@/lib/types";

import { LegendItem, SegmentedBar, type Segment } from "./chart-kit";

const LEVELS = [
  { key: "easy", label: "Easy", color: "var(--viz-easy)", ink: "dark" },
  { key: "medium", label: "Medium", color: "var(--viz-medium)", ink: "dark" },
  { key: "hard", label: "Hard", color: "var(--viz-hard)", ink: "light" },
] as const;

export function DifficultyMix({ questions }: { questions: DashboardSummary["questions"] }) {
  const overall: Segment[] = LEVELS.map((l) => ({ ...l, value: questions.by_difficulty[l.key] }));

  return (
    <SectionCard
      title="Difficulty distribution"
      description="Easy, medium and hard questions — overall and per topic"
      action={<SourceBadge source="live" />}
    >
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)] lg:gap-10">
        <div className="flex flex-col gap-2.5">
          <span className="text-[11px] font-medium tracking-wide text-subtle uppercase">All {formatNumber(questions.total)} questions</span>
          <SegmentedBar label="Overall difficulty split" segments={overall} />
          <div className="flex flex-wrap gap-4">
            {LEVELS.map((l) => (
              <LegendItem key={l.key} color={l.color} label={l.label} value={formatNumber(questions.by_difficulty[l.key])} />
            ))}
          </div>
          <p className="mt-2 text-[11px] text-pretty text-subtle">
            Per-topic bars show the same split; the right-hand figure is the share of hard questions, which limits how
            balanced a 90-question paper can be.
          </p>
        </div>

        {/* Thin 100% bars per topic: shows where hard questions are scarce for paper balancing. */}
        <ul className="grid content-start gap-x-8 gap-y-2.5 sm:grid-cols-2" aria-label="Difficulty split per topic">
          {questions.by_topic.map((t) => {
            const total = t.easy + t.medium + t.hard || 1;
            const summary = `${t.name}: ${t.easy} easy, ${t.medium} medium, ${t.hard} hard`;
            return (
              <li key={t.code}>
                <Tooltip>
                  <TooltipTrigger
                    render={
                      <div className="group grid grid-cols-[2.5rem_1fr_2.25rem] items-center gap-3 rounded outline-none focus-visible:ring-2 focus-visible:ring-ring" tabIndex={0} aria-label={summary} />
                    }
                  >
                    <span className="font-mono text-[11px] text-subtle">{t.code}</span>
                    <span className="flex h-2 gap-0.5 transition-opacity group-hover:opacity-90">
                      {LEVELS.map((l) => (
                        <span
                          key={l.key}
                          className="h-full rounded-full first:rounded-l-full last:rounded-r-full"
                          style={{ width: `${(t[l.key] / total) * 100}%`, background: l.color }}
                        />
                      ))}
                    </span>
                    <span className="text-right font-mono text-[11px] text-subtle tabular-nums">{Math.round((t.hard / total) * 100)}%</span>
                  </TooltipTrigger>
                  <TooltipContent side="left">{summary}</TooltipContent>
                </Tooltip>
              </li>
            );
          })}
        </ul>
      </div>
    </SectionCard>
  );
}
