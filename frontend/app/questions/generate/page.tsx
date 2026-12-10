import type { Metadata } from "next";

import { AiGenerator } from "@/components/questions/ai-generator";

export const metadata: Metadata = { title: "Generate with AI · Question Vault" };

export default function GeneratePage() {
  return <AiGenerator />;
}
