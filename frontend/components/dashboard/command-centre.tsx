"use client";

import { useState } from "react";

import { ApiErrorState } from "@/components/kavach/api-error";
import { useUser } from "@/components/kavach/auth";
import { FadeIn } from "@/components/kavach/motion";
import { TrustlinePanel } from "@/components/trustline/trustline-panel";
import { Skeleton } from "@/components/ui/skeleton";
import { useApi } from "@/hooks/use-api";
import { canAccess, ROLE_META } from "@/lib/roles";
import { getCommandCentre } from "@/services/dashboard";

import { ActivityTimeline } from "./activity-timeline";
import { CentreDistribution } from "./centre-distribution";
import { DashboardHero } from "./dashboard-hero";
import { DifficultyMix } from "./difficulty-mix";
import { MetricCards } from "./metric-cards";
import { QuestionBankChart } from "./question-bank-chart";
import { ReadinessCard } from "./readiness-card";
import { SecurityAlerts } from "./security-alerts";
import { SetterContribution } from "./setter-contribution";
import { TrusteeApprovals } from "./trustee-approvals";

function PanelSkeleton({ className }: { className?: string }) {
  return (
    <div className={`flex flex-col gap-4 rounded-xl bg-card p-5 ring-1 ring-border ${className ?? ""}`}>
      <Skeleton className="h-4 w-40 bg-white/[0.06]" />
      <Skeleton className="h-3 w-64 bg-white/[0.04]" />
      <Skeleton className="mt-2 flex-1 bg-white/[0.03]" />
    </div>
  );
}

/** Command Centre: one data fetch, then each section renders its slice of the view model. */
export function CommandCentre() {
  const { data, error, loading, refresh } = useApi(getCommandCentre, { refreshInterval: 60_000 });
  const [refreshing, setRefreshing] = useState(false);
  const user = useUser();
  const role = user?.role.code;
  const roleLabel = role ? ROLE_META[role].label : undefined;
  const canOpen = (href: string) => (role ? canAccess(role, href) : false);

  async function onRefresh() {
    setRefreshing(true);
    await refresh();
    setRefreshing(false);
  }

  if (error && !data) {
    return (
      <div className="flex flex-col gap-8">
        <DashboardHero roleLabel={roleLabel} refreshing={false} onRefresh={onRefresh} />
        <ApiErrorState error={error} onRetry={onRefresh} />
      </div>
    );
  }

  return (
    // While refreshing, keep the previous render (dimmed) instead of flashing skeletons.
    <div className={`flex flex-col gap-6 transition-opacity duration-300 ${refreshing ? "opacity-70" : ""}`}>
      <DashboardHero exam={data?.exam} roleLabel={roleLabel} updatedAt={data?.summary.generated_at} refreshing={refreshing} onRefresh={onRefresh} />

      <MetricCards summary={data?.summary} loading={loading} />

      {!data ? (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <PanelSkeleton className="h-96" />
          <PanelSkeleton className="h-96 lg:col-span-2" />
          <PanelSkeleton className="h-80 lg:col-span-2" />
          <PanelSkeleton className="h-80" />
        </div>
      ) : (
        <>
          {/* Two independent columns so cards of different heights don't leave gaps. */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <FadeIn delay={0.1} className="flex min-w-0 flex-col gap-4 lg:col-span-2">
              <ReadinessCard readiness={data.readiness} />
              <TrusteeApprovals trustees={data.trustees} approvals={data.approvals} exam={data.exam} />
              <QuestionBankChart questions={data.summary.questions} />
            </FadeIn>
            <FadeIn delay={0.15} className="flex min-w-0 flex-col gap-4">
              <SecurityAlerts alerts={data.alerts} canOpen={canOpen} />
              <div className="flex-1">
                <ActivityTimeline events={data.activity} />
              </div>
            </FadeIn>
          </div>

          {user?.permissions.includes("trustline.read") && (
            <FadeIn delay={0.18}>
              <TrustlinePanel />
            </FadeIn>
          )}

          <FadeIn delay={0.2} className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <div className="lg:col-span-2">
              <SetterContribution setters={data.summary.setters} />
            </div>
            <CentreDistribution centres={data.summary.centres} />
          </FadeIn>

          <FadeIn delay={0.25}>
            <DifficultyMix questions={data.summary.questions} />
          </FadeIn>
        </>
      )}
    </div>
  );
}
