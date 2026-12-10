import type { Metadata } from "next";
import { Suspense } from "react";

import { TrusteeRoundRoute } from "@/components/approvals/trustee-round-route";
import { Skeleton } from "@/components/ui/skeleton";

export const metadata: Metadata = { title: "Review paper" };

// The round id is only known at request time, so reading it sits behind a Suspense boundary.
export default function Page({ params }: { params: Promise<{ roundId: string }> }) {
  return (
    <Suspense fallback={<Skeleton className="h-96 w-full bg-white/[0.03]" />}>
      <TrusteeRoundRoute params={params} />
    </Suspense>
  );
}

// Pages wait for the sign-in check in AuthGate, so navigation into them can't be instant.
export const instant = false;
