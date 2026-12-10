import type { Metadata } from "next";

import { ModulePlaceholder } from "@/components/kavach/module-placeholder";

export const metadata: Metadata = { title: "Paper Generator" };

export default function Page() {
  return <ModulePlaceholder href="/papers" />;
}
