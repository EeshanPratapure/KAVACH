"use client";

import { Bar, BarChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { SectionCard } from "@/components/kavach/section-card";
import { SourceBadge } from "@/components/kavach/source-badge";
import { formatNumber } from "@/lib/format";
import type { SetterProgress } from "@/lib/types";

import { AXIS_TICK, GAP_STROKE, GRID_STROKE, LegendItem, TOOLTIP_CURSOR, TooltipPanel } from "./chart-kit";

function SetterTooltip({ active, payload }: { active?: boolean; payload?: Array<{ payload: SetterProgress }> }) {
  const s = payload?.[0]?.payload;
  if (!active || !s) return null;
  return (
    <TooltipPanel
      title={`${s.code} · ${s.name}`}
      rows={[
        { label: "Approved", value: formatNumber(s.approved), color: "var(--viz-online)" },
        { label: "Awaiting review", value: formatNumber(s.pending), color: "var(--viz-neutral)" },
        { label: "Rejected", value: formatNumber(s.rejected) },
      ]}
      footer={`${s.submitted} of ${s.quota} submitted · ${s.institution}`}
    />
  );
}

export function SetterContribution({ setters }: { setters: SetterProgress[] }) {
  const quota = setters[0]?.quota ?? 75;
  const complete = setters.filter((s) => s.submitted >= s.quota).length;
  const approved = setters.reduce((sum, s) => sum + s.approved, 0);
  const submitted = setters.reduce((sum, s) => sum + s.submitted, 0);
  const lowest = setters.reduce<SetterProgress | undefined>((min, s) => (!min || s.approved < min.approved ? s : min), undefined);

  const stats = [
    { label: "Setters at full quota", value: `${complete} / ${setters.length}` },
    { label: "Approval rate", value: submitted ? `${((approved / submitted) * 100).toFixed(1)}%` : "—" },
    { label: "Lowest approved", value: lowest ? `${lowest.approved} · ${lowest.code}` : "—" },
  ];

  return (
    <SectionCard
      title="Setter contributions"
      description={`Questions per setter against the ${quota}-question quota`}
      action={<SourceBadge source="live" />}
    >
      <div className="flex flex-col gap-5">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <dl className="grid grid-cols-3 gap-6">
            {stats.map((s) => (
              <div key={s.label}>
                <dt className="text-[11px] text-subtle">{s.label}</dt>
                <dd className="mt-1 text-lg font-semibold tracking-tight text-foreground">{s.value}</dd>
              </div>
            ))}
          </dl>
          <div className="flex gap-4">
            <LegendItem color="var(--viz-online)" label="Approved" />
            <LegendItem color="var(--viz-neutral)" label="Awaiting review" />
          </div>
        </div>

        <div className="h-56" role="img" aria-label={`Column chart of approved and awaiting-review questions for ${setters.length} setters`}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={setters} margin={{ top: 16, right: 4, bottom: 0, left: -24 }} barCategoryGap="22%">
              <CartesianGrid vertical={false} stroke={GRID_STROKE} />
              <XAxis
                dataKey="code"
                tick={AXIS_TICK}
                tickLine={false}
                axisLine={{ stroke: GRID_STROKE }}
                interval="preserveStartEnd"
                minTickGap={12}
              />
              <YAxis tick={AXIS_TICK} tickLine={false} axisLine={false} domain={[0, quota]} ticks={[0, 25, 50, quota]} />
              <Tooltip cursor={TOOLTIP_CURSOR} content={(p) => <SetterTooltip {...(p as object)} />} />
              <ReferenceLine
                y={quota}
                stroke="var(--subtle)"
                strokeOpacity={0.6}
                label={{ value: `Quota ${quota}`, position: "insideTopRight", fill: "var(--subtle)", fontSize: 11, dy: -14 }}
              />
              <Bar dataKey="approved" stackId="s" fill="var(--viz-online)" maxBarSize={16} {...GAP_STROKE} />
              <Bar dataKey="pending" stackId="s" fill="var(--viz-neutral)" maxBarSize={16} radius={[4, 4, 0, 0]} {...GAP_STROKE} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </SectionCard>
  );
}
