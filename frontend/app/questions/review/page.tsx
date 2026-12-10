import type { Metadata } from "next";

import { ReviewQueue } from "@/components/questions/review-queue";

export const metadata: Metadata = { title: "Review queue · Question Vault" };

export default function ReviewPage() {
  return <ReviewQueue />;
}

// Pages wait for the sign-in check in AuthGate, so navigation into them can't be instant.
export const instant = false;
