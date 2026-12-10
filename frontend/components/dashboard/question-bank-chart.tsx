"use client";

import { Bar, BarChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { SectionCard } from "@/components/kavach/section-card";
import { SourceBadge } from "@/components/kavach/source-badge";
import { formatNumber } from "@/lib/format";
import type { DashboardSummary, TopicProgress } from "@/lib/types";

import { AXIS_TICK, GAP_STROKE, GRID_STROKE, LegendItem, TOOLTIP_CURSOR, TooltipPanel } from "./chart-kit";

function TopicTooltip({ active, payload }: { active?: boolean; payload?: Array<{ payload: TopicProgress }> }) {
  const t = payload?.[0]?.payload;
  if (!active || !t) return null;
  return (
    <TooltipPanel
      title={t.name}
      rows={[
        { label: "Approved", value: formatNumber(t.approved), color: "var(--viz-online)" },
        { label: "Awaiting review", value: formatNumber(t.pending), color: "var(--viz-neutral)" },
        { label: "Rejected", value: formatNumber(t.rejected) },
      ]}
      footer={`${formatNumber(t.total)} received · target ${t.target}`}
    />
  );
}

export function QuestionBankChart({ questions }: { questions: DashboardSummary["questions"] }) {
  const target = questions.by_topic[0]?.target ?? 300;
  const pct = (questions.approved / questions.target) * 100;

  return (
    <SectionCard
      title="Question bank by topic"
      description={`Approved and awaiting-review questions against the ${target}-per-topic target`}
      action={<SourceBadge source="live" />}
    >
      <div className="flex flex-col gap-5">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="flex items-baseline gap-2">
            <span className="text-3xl font-semibold tracking-tight text-foreground">{formatNumber(questions.approved)}</span>
            <span className="text-sm text-muted-foreground">
              of {formatNumber(questions.target)} approved · {pct.toFixed(1)}%
            </span>
          </div>
          <div className="flex flex-wrap gap-4">
            <LegendItem color="var(--viz-online)" label="Approved" />
            <LegendItem color="var(--viz-neutral)" label="Awaiting review" />
          </div>
        </div>

        <div className="h-64" role="img" aria-label="Column chart of approved and awaiting-review questions for each of 10 topics">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={questions.by_topic} margin={{ top: 16, right: 4, bottom: 0, left: -18 }}>
              <CartesianGrid vertical={false} stroke={GRID_STROKE} />
              <XAxis dataKey="code" tick={AXIS_TICK} tickLine={false} axisLine={{ stroke: GRID_STROKE }} interval={0} />
              <YAxis tick={AXIS_TICK} tickLine={false} axisLine={false} domain={[0, target]} ticks={[0, 100, 200, target]} />
              <Tooltip cursor={TOOLTIP_CURSOR} content={(p) => <TopicTooltip {...(p as object)} />} />
              <ReferenceLine
                y={target}
                stroke="var(--subtle)"
                strokeOpacity={0.6}
                label={{ value: `Target ${target}`, position: "insideTopRight", fill: "var(--subtle)", fontSize: 11, dy: -14 }}
              />
              <Bar dataKey="approved" stackId="q" fill="var(--viz-online)" maxBarSize={24} {...GAP_STROKE} />
              <Bar dataKey="pending" stackId="q" fill="var(--viz-neutral)" maxBarSize={24} radius={[4, 4, 0, 0]} {...GAP_STROKE} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </SectionCard>
  );
}
