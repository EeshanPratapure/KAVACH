"use client";

import { CheckCircle2 } from "lucide-react";
import { PolarAngleAxis, RadialBar, RadialBarChart, ResponsiveContainer } from "recharts";

import { SectionCard } from "@/components/kavach/section-card";
import { SourceBadge } from "@/components/kavach/source-badge";
import type { CommandCentreData } from "@/lib/types";

import { Meter } from "./chart-kit";

export function ReadinessCard({ readiness }: { readiness: CommandCentreData["readiness"] }) {
  const live = readiness.stages.filter((s) => s.source === "live").length;
  const demo = readiness.stages.length - live;

  return (
    <SectionCard
      title="Examination readiness"
      description="Progress through each stage before the paper can be released"
      action={<SourceBadge source="demo" compact note={`${demo} of ${readiness.stages.length} stages use demo data until their modules are built.`} />}
    >
      <div className="flex flex-col gap-6 md:flex-row md:items-center md:gap-8">
        <div className="flex items-center gap-5 md:w-52 md:shrink-0 md:flex-col md:items-start md:gap-3">
          <div className="relative size-32 shrink-0">
            <ResponsiveContainer width="100%" height="100%">
              <RadialBarChart
                data={[{ name: "Readiness", value: readiness.overall }]}
                innerRadius="80%"
                outerRadius="100%"
                startAngle={90}
                endAngle={-270}
                barSize={9}
              >
                <PolarAngleAxis type="number" domain={[0, 100]} tick={false} axisLine={false} />
                <RadialBar dataKey="value" cornerRadius={6} fill="var(--primary)" background={{ fill: "oklch(1 0 0 / 0.06)" }} />
              </RadialBarChart>
            </ResponsiveContainer>
            <div className="absolute inset-0 flex flex-col items-center justify-center" role="img" aria-label={`Overall readiness ${Math.round(readiness.overall)} percent`}>
              <span className="text-[26px] leading-none font-semibold tracking-tight text-foreground">
                {Math.round(readiness.overall)}
                <span className="text-sm text-subtle">%</span>
              </span>
              <span className="mt-1 text-[10px] tracking-wide text-subtle uppercase">overall</span>
            </div>
          </div>
          <p className="text-xs text-pretty text-subtle">
            Average of {readiness.stages.length} stages: {live} read live from the database, {demo} from the demo scenario.
          </p>
        </div>

        <ul className="grid flex-1 gap-x-8 gap-y-4 sm:grid-cols-2">
          {readiness.stages.map((s) => (
            <li key={s.label} className="flex flex-col gap-1.5">
              <div className="flex items-center justify-between gap-3 text-[13px]">
                <span className="flex min-w-0 items-center gap-2 text-foreground">
                  {s.percent >= 100 && <CheckCircle2 className="size-3.5 shrink-0 text-success" aria-label="Complete" />}
                  <span className="truncate">{s.label}</span>
                  <SourceBadge source={s.source} compact className="h-4 px-1.5 text-[10px]" />
                </span>
                <span className="font-mono text-xs text-muted-foreground tabular-nums">{Math.round(s.percent)}%</span>
              </div>
              <Meter percent={s.percent} color={s.percent >= 100 ? "var(--success)" : "var(--primary)"} />
              <span className="text-[11px] text-subtle">{s.detail}</span>
            </li>
          ))}
        </ul>
      </div>
    </SectionCard>
  );
}
