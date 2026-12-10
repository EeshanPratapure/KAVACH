import { LayoutDashboard } from "lucide-react";

import { FoundationOverview } from "@/components/dashboard/foundation-overview";
import { PageHeader } from "@/components/kavach/page-header";

export default function CommandCentrePage() {
  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        icon={LayoutDashboard}
        eyebrow="Module 01"
        title="Command Centre"
        description="Live view of examination centres, the question bank, setters and trustees, loaded from the KAVACH API."
      />
      <FoundationOverview />
    </div>
  );
}
