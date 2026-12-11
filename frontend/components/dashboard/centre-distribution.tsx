"use client";

import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { SectionCard } from "@/components/kavach/section-card";
import { SourceBadge } from "@/components/kavach/source-badge";
import { formatNumber } from "@/lib/format";
import type { DashboardSummary, RegionCentres } from "@/lib/types";

import { AXIS_TICK, GAP_STROKE, GRID_STROKE, LegendItem, SegmentedBar, TOOLTIP_CURSOR, TooltipPanel } from "./chart-kit";

function RegionTooltip({ active, payload }: { active?: boolean; payload?: Array<{ payload: RegionCentres }> }) {
  const r = payload?.[0]?.payload;
  if (!active || !r) return null;
  return (
    <TooltipPanel
      title={`${r.region} region`}
      rows={[
        { label: "Online", value: formatNumber(r.online), color: "var(--viz-online)" },
        { label: "Offline", value: formatNumber(r.offline), color: "var(--viz-offline)" },
      ]}
      footer={`${formatNumber(r.online + r.offline)} centres`}
    />
  );
}

export function CentreDistribution({ centres }: { centres: DashboardSummary["centres"] }) {
  return (
    <SectionCard
      title="Centre distribution"
      description="Registered centre records by region (synthetic sample data, not live sites)"
      className="h-full"
      action={<SourceBadge source="live" />}
    >
      <div className="flex flex-col gap-5">
        <div className="flex flex-col gap-2.5">
          <SegmentedBar
            label={`${centres.online} online and ${centres.offline} offline centres`}
            segments={[
              { key: "online", label: "Online", value: centres.online, color: "var(--viz-online)", ink: "light" },
              { key: "offline", label: "Offline", value: centres.offline, color: "var(--viz-offline)", ink: "dark" },
            ]}
          />
          <div className="flex gap-4">
            <LegendItem color="var(--viz-online)" label="Online" value={formatNumber(centres.online)} />
            <LegendItem color="var(--viz-offline)" label="Offline" value={formatNumber(centres.offline)} />
          </div>
        </div>

        <div className="h-52" role="img" aria-label="Bar chart of online and offline centres in each region">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={centres.by_region} layout="vertical" margin={{ top: 0, right: 8, bottom: 0, left: 0 }} barCategoryGap="28%">
              <CartesianGrid horizontal={false} stroke={GRID_STROKE} />
              <XAxis type="number" tick={AXIS_TICK} tickLine={false} axisLine={false} />
              <YAxis type="category" dataKey="region" tick={AXIS_TICK} tickLine={false} axisLine={false} width={74} />
              <Tooltip cursor={TOOLTIP_CURSOR} content={(p) => <RegionTooltip {...(p as object)} />} />
              <Bar dataKey="online" stackId="c" fill="var(--viz-online)" maxBarSize={14} {...GAP_STROKE} />
              <Bar dataKey="offline" stackId="c" fill="var(--viz-offline)" maxBarSize={14} radius={[0, 4, 4, 0]} {...GAP_STROKE} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </SectionCard>
  );
}
