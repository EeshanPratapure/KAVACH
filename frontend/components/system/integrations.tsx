import { KeyRound, MessageCircle, ScanText } from "lucide-react";
import type { LucideIcon } from "lucide-react";

import { SectionCard } from "@/components/kavach/section-card";
import { StatusBadge } from "@/components/kavach/status-badge";

interface Integration {
  name: string;
  icon: LucideIcon;
  detail: string;
  status: string;
  phase: number;
}

const INTEGRATIONS: Integration[] = [
  {
    name: "PaddleOCR engine",
    icon: ScanText,
    detail: "Extracts questions from uploaded PDFs and images.",
    status: "Not installed",
    phase: 3,
  },
  {
    name: "Twilio WhatsApp Sandbox",
    icon: MessageCircle,
    detail: "Notifies trustees of pending approvals. Falls back to a labelled simulation without credentials.",
    status: "Not configured",
    phase: 5,
  },
  {
    name: "Ed25519 signing keys",
    icon: KeyRound,
    detail: "Sign centre authorisation tokens for the Offline Vault. Generated locally, never committed.",
    status: "Not generated",
    phase: 6,
  },
];

/** Read-only for now — each integration becomes configurable in the phase that needs it. */
export function Integrations() {
  return (
    <SectionCard title="Integrations" description="External engines and keys used by later modules." bodyClassName="p-0">
      <ul className="divide-y divide-border">
        {INTEGRATIONS.map(({ name, icon: Icon, detail, status, phase }) => (
          <li key={name} className="flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex min-w-0 items-start gap-3">
              <span className="mt-0.5 inline-flex size-8 shrink-0 items-center justify-center rounded-lg bg-white/[0.04] text-subtle ring-1 ring-border">
                <Icon className="size-4" strokeWidth={1.8} />
              </span>
              <div className="min-w-0">
                <div className="text-sm font-medium text-foreground">{name}</div>
                <p className="mt-0.5 text-xs text-pretty text-subtle">{detail}</p>
              </div>
            </div>
            <StatusBadge className="self-start sm:self-center">
              {status} · Phase {phase}
            </StatusBadge>
          </li>
        ))}
      </ul>
    </SectionCard>
  );
}
