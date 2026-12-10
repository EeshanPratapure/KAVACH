import type { Metadata } from "next";

import { ReviewQueue } from "@/components/questions/review-queue";

export const metadata: Metadata = { title: "Review queue · Question Vault" };

export default function ReviewPage() {
  return <ReviewQueue />;
}
