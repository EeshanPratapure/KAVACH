import type { Metadata } from "next";
import { Suspense } from "react";

import { InvestigationRoute } from "@/components/forensics/investigation-detail";
import { Skeleton } from "@/components/ui/skeleton";

export const metadata: Metadata = { title: "Investigation" };

// The investigation id is only known at request time, so reading it sits behind a Suspense boundary.
export default function Page({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense fallback={<Skeleton className="h-96 w-full bg-white/[0.03]" />}>
      <InvestigationRoute params={params} />
    </Suspense>
  );
}

// Pages wait for the sign-in check in AuthGate, so navigation into them can't be instant.
export const instant = false;
