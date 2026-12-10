import { Activity } from "lucide-react";
import type { Metadata } from "next";

import { FadeIn } from "@/components/kavach/motion";
import { PageHeader } from "@/components/kavach/page-header";
import { InterfaceKit } from "@/components/system/interface-kit";
import { SystemStatus } from "@/components/system/system-status";

export const metadata: Metadata = { title: "System Status" };

export default function SystemPage() {
  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        icon={Activity}
        eyebrow="Platform"
        title="System Status"
        description="API health, database connection, audit-chain integrity and the shared interface kit."
      />
      <SystemStatus />
      <FadeIn delay={0.25}>
        <InterfaceKit />
      </FadeIn>
    </div>
  );
}
