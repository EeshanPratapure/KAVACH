"use client";

import { FileQuestion } from "lucide-react";
import Link from "next/link";
import { use } from "react";

import { EmptyState } from "@/components/kavach/empty-state";
import { Button } from "@/components/ui/button";

import { TrusteeRound } from "./trustee-round";

export function TrusteeRoundRoute({ params }: { params: Promise<{ roundId: string }> }) {
  const { roundId } = use(params);
  const id = Number(roundId);
  if (!Number.isInteger(id) || id <= 0) {
    return (
      <EmptyState icon={FileQuestion} title="Approval round not found" description="That link doesn't point to an approval round."
        action={<Button nativeButton={false} render={<Link href="/trustee" />}>Trustee Desk</Button>} />
    );
  }
  return <TrusteeRound key={id} roundId={id} />;
}
