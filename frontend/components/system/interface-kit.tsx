"use client";

import { FileStack, ShieldCheck } from "lucide-react";

import { EmptyState } from "@/components/kavach/empty-state";
import { HashDisplay } from "@/components/kavach/hash-display";
import { SectionCard } from "@/components/kavach/section-card";
import { StatusBadge } from "@/components/kavach/status-badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";

const SWATCHES = [
  { name: "background", className: "bg-background" },
  { name: "surface", className: "bg-surface" },
  { name: "card", className: "bg-card" },
  { name: "raised", className: "bg-surface-raised" },
  { name: "primary", className: "bg-primary" },
  { name: "indigo", className: "bg-indigo" },
  { name: "success", className: "bg-success" },
  { name: "warning", className: "bg-warning" },
  { name: "danger", className: "bg-danger" },
];

const SAMPLE_HASH = "9f2b7c41e0d85a3f6b1c4e7d2a90f3b8c5e6d71a2b4f09c38e5d6a7b1c2f4e80";

/** Living reference of the KAVACH design system, so every module stays consistent. */
export function InterfaceKit() {
  return (
    <SectionCard title="Interface kit" description="Shared tokens and components every module is built from.">
      <div className="flex flex-col gap-8">
        <div className="flex flex-col gap-3">
          <h3 className="text-xs font-medium text-subtle">Colour tokens</h3>
          <div className="grid grid-cols-3 gap-3 sm:grid-cols-5 lg:grid-cols-9">
            {SWATCHES.map((s) => (
              <div key={s.name} className="flex flex-col gap-1.5">
                <div className={`h-10 rounded-lg ring-1 ring-border-strong ${s.className}`} />
                <span className="font-mono text-[11px] text-subtle">{s.name}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="grid gap-8 lg:grid-cols-2">
          <div className="flex flex-col gap-3">
            <h3 className="text-xs font-medium text-subtle">Buttons</h3>
            <div className="flex flex-wrap gap-2">
              <Button>Primary</Button>
              <Button variant="secondary">Secondary</Button>
              <Button variant="outline">Outline</Button>
              <Button variant="ghost">Ghost</Button>
              <Button variant="destructive">Revoke</Button>
            </div>
          </div>

          <div className="flex flex-col gap-3">
            <h3 className="text-xs font-medium text-subtle">Status badges</h3>
            <div className="flex flex-wrap gap-2">
              <StatusBadge tone="success" dot>
                Verified
              </StatusBadge>
              <StatusBadge tone="warning" dot pulse>
                Pending
              </StatusBadge>
              <StatusBadge tone="danger" dot>
                Alert
              </StatusBadge>
              <StatusBadge tone="primary">Online</StatusBadge>
              <StatusBadge tone="indigo">Offline</StatusBadge>
              <StatusBadge>Draft</StatusBadge>
            </div>
          </div>

          <div className="flex flex-col gap-3">
            <h3 className="text-xs font-medium text-subtle">Hash display</h3>
            <HashDisplay label="SHA-256" value={SAMPLE_HASH} />
          </div>

          <div className="flex flex-col gap-3">
            <h3 className="text-xs font-medium text-subtle">Loading skeleton</h3>
            <div className="flex flex-col gap-2">
              <Skeleton className="h-4 w-3/4 bg-white/[0.06]" />
              <Skeleton className="h-4 w-1/2 bg-white/[0.04]" />
            </div>
          </div>

          <div className="flex flex-col gap-3">
            <h3 className="text-xs font-medium text-subtle">Dialog</h3>
            <Dialog>
              <DialogTrigger render={<Button variant="outline" className="w-fit" />}>
                <ShieldCheck /> Open sample dialog
              </DialogTrigger>
              <DialogContent>
                <DialogHeader>
                  <DialogTitle>Confirm paper approval</DialogTitle>
                  <DialogDescription>
                    Example only. In Phase 5, trustees will confirm approval of a specific paper hash in a dialog like
                    this.
                  </DialogDescription>
                </DialogHeader>
                <HashDisplay label="SHA-256" value={SAMPLE_HASH} />
                <DialogFooter>
                  <DialogClose render={<Button variant="outline" />}>Close</DialogClose>
                </DialogFooter>
              </DialogContent>
            </Dialog>
          </div>
        </div>

        <div className="flex flex-col gap-3">
          <h3 className="text-xs font-medium text-subtle">Empty state</h3>
          <EmptyState
            icon={FileStack}
            title="No papers generated yet"
            description="Generated papers will appear here once the Paper Generator is built."
          />
        </div>
      </div>
    </SectionCard>
  );
}
