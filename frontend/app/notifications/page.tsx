import type { Metadata } from "next";

import { ModulePlaceholder } from "@/components/kavach/module-placeholder";

export const metadata: Metadata = { title: "Notifications" };

export default function Page() {
  return <ModulePlaceholder href="/notifications" />;
}

// Pages wait for the sign-in check in AuthGate, so navigation into them can't be instant.
export const instant = false;
