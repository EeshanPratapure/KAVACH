import type { Metadata } from "next";

import { ModulePlaceholder } from "@/components/kavach/module-placeholder";

export const metadata: Metadata = { title: "Notifications" };

export default function Page() {
  return <ModulePlaceholder href="/notifications" />;
}
