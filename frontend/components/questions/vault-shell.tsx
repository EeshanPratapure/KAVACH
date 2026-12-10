"use client";

import { CheckCircle2, Clock3, Copy, FilePen, Layers, Plus, XCircle } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, type ReactNode } from "react";

import { PageHeader } from "@/components/kavach/page-header";
import { StatCard } from "@/components/kavach/stat-card";
import { Button } from "@/components/ui/button";
import { formatNumber } from "@/lib/format";
import { findNavItem } from "@/lib/navigation";
import { cn } from "@/lib/utils";

import { QuestionSheet } from "./question-sheet";
import { useVault, VaultProvider } from "./vault-context";

const TABS = [
  { href: "/questions", label: "Question bank" },
  { href: "/questions/review", label: "Review queue" },
  { href: "/questions/generate", label: "Generate with AI" },
  { href: "/questions/import", label: "Import document" },
  { href: "/questions/contributors", label: "Setters & topics" },
];

function VaultStats() {
  const { stats } = useVault();
  const loading = !stats;
  const pct = (n: number) => (stats && stats.total ? `${((n / stats.total) * 100).toFixed(1)}% of bank` : undefined);
  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
      <StatCard label="Total questions" value={stats?.total} icon={Layers} loading={loading}
        hint={stats ? `${formatNumber(stats.eligible_for_paper)} eligible for papers` : undefined} />
      <StatCard label="Approved" value={stats?.approved} icon={CheckCircle2} loading={loading} hint={stats && pct(stats.approved)} />
      <StatCard label="Pending review" value={stats?.pending} icon={Clock3} loading={loading} hint="Awaiting a reviewer" />
      <StatCard label="Rejected" value={stats?.rejected} icon={XCircle} loading={loading} hint={stats && pct(stats.rejected)} />
      <StatCard label="Drafts" value={stats?.draft} icon={FilePen} loading={loading} hint="Not yet submitted" />
      <StatCard label="Suspected duplicates" value={stats?.duplicates} icon={Copy} loading={loading} hint="Flagged for human review" />
    </div>
  );
}

function VaultTabs() {
  const pathname = usePathname();
  return (
    <nav aria-label="Question Vault sections" className="-mx-1 overflow-x-auto border-b border-border">
      <ul className="flex min-w-max gap-1 px-1">
        {TABS.map((tab) => {
          const active = tab.href === "/questions" ? pathname === "/questions" : pathname.startsWith(tab.href);
          return (
            <li key={tab.href}>
              <Link
                href={tab.href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "relative inline-flex h-10 items-center px-3 text-[13px] font-medium transition-colors",
                  active ? "text-foreground" : "text-muted-foreground hover:text-foreground",
                )}
              >
                {tab.label}
                {active && <span className="absolute inset-x-2 -bottom-px h-0.5 rounded-full bg-primary" />}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

function VaultHeader() {
  const { item } = findNavItem("/questions");
  const [creating, setCreating] = useState(false);
  return (
    <>
      <PageHeader
        title="Question Vault"
        eyebrow="Module 02"
        icon={item?.icon}
        description="Write, generate and import multiple-choice questions. Every question is checked for duplicates and must be approved by a reviewer before the paper generator can use it."
        actions={
          <Button onClick={() => setCreating(true)}>
            <Plus /> New question
          </Button>
        }
      />
      <QuestionSheet open={creating} onOpenChange={setCreating} />
    </>
  );
}

export function VaultShell({ children }: { children: ReactNode }) {
  return (
    <VaultProvider>
      <div className="flex flex-col gap-6">
        <VaultHeader />
        <VaultStats />
        <VaultTabs />
        {children}
      </div>
    </VaultProvider>
  );
}
