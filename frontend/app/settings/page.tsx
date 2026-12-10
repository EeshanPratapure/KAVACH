import { Settings } from "lucide-react";
import type { Metadata } from "next";

import { FadeIn } from "@/components/kavach/motion";
import { PageHeader } from "@/components/kavach/page-header";
import { StatusBadge } from "@/components/kavach/status-badge";
import { Integrations } from "@/components/system/integrations";
import { InterfaceKit } from "@/components/system/interface-kit";
import { SystemStatus } from "@/components/system/system-status";

export const metadata: Metadata = { title: "Settings" };

export default function SettingsPage() {
  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        icon={Settings}
        eyebrow="Platform"
        title="Settings"
        description="Platform health, examination rules and integrations. Settings are read-only until the modules that use them are built."
        actions={<StatusBadge>Read-only</StatusBadge>}
      />
      <SystemStatus />
      <FadeIn delay={0.2}>
        <Integrations />
      </FadeIn>
      <FadeIn delay={0.25}>
        <InterfaceKit />
      </FadeIn>
    </div>
  );
}

// Pages wait for the sign-in check in AuthGate, so navigation into them can't be instant.
export const instant = false;
