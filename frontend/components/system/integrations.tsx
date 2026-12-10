"use client";

import { Bot, KeyRound, MessageCircle, ScanText } from "lucide-react";
import type { LucideIcon } from "lucide-react";

import { SectionCard } from "@/components/kavach/section-card";
import { StatusBadge } from "@/components/kavach/status-badge";
import { useApi } from "@/hooks/use-api";
import { api } from "@/services/api";

type Tone = "success" | "warning" | "neutral";

interface Integration {
  name: string;
  icon: LucideIcon;
  detail: string;
  status: string;
  tone: Tone;
}

/** Live status for the engines and keys built so far; later integrations stay read-only until their phase ships. */
export function Integrations() {
  const ai = useApi(api.aiStatus);
  const ocr = useApi(api.ocrStatus);
  const wa = useApi(api.notificationStatus);
  const keys = useApi(api.trusteeKeys);
  const withKeys = keys.data?.filter((k) => k.public_key).length ?? 0;

  const items: Integration[] = [
    {
      name: "Google Gemini",
      icon: Bot,
      detail: ai.data
        ? `Generates draft MCQs with ${ai.data.model}. The key lives in backend/.env and never reaches the browser.`
        : "Generates draft MCQs for the Question Vault.",
      status: ai.error ? "Unknown — API offline" : !ai.data ? "Checking…" : ai.data.configured ? "Configured" : "Not configured · add GEMINI_API_KEY",
      tone: ai.data?.configured ? "success" : ai.data ? "warning" : "neutral",
    },
    {
      name: "PaddleOCR engine",
      icon: ScanText,
      detail: ocr.data ? ocr.data.detail : "Extracts questions from uploaded PDFs and images.",
      status: ocr.error ? "Unknown — API offline" : !ocr.data ? "Checking…" : ocr.data.available ? "Installed" : "Unavailable",
      tone: ocr.data?.available ? "success" : ocr.data ? "warning" : "neutral",
    },
    {
      name: "Twilio WhatsApp Sandbox",
      icon: MessageCircle,
      detail: wa.data ? wa.data.detail : "Notifies trustees of pending approvals. Falls back to a labelled simulation without credentials.",
      status: wa.error ? "Unknown — API offline" : !wa.data ? "Checking…" : wa.data.mode === "twilio" ? "Configured" : "Simulated — not configured",
      tone: wa.data?.mode === "twilio" ? "success" : wa.data ? "warning" : "neutral",
    },
    {
      name: "Ed25519 trustee signing keys",
      icon: KeyRound,
      detail: "Sign each trustee decision. Private keys stay in backend/keys/trustees (git-ignored); centre tokens follow in Phase 7.",
      status: keys.error ? "Not visible to this role" : !keys.data ? "Checking…" : `${withKeys} of ${keys.data.length} trustees have a key`,
      tone: keys.data && withKeys > 0 ? "success" : "neutral",
    },
  ];

  return (
    <SectionCard title="Integrations" description="External engines and keys used by KAVACH modules." bodyClassName="p-0">
      <ul className="divide-y divide-border">
        {items.map(({ name, icon: Icon, detail, status, tone }) => (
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
            <StatusBadge tone={tone} dot className="self-start sm:self-center">
              {status}
            </StatusBadge>
          </li>
        ))}
      </ul>
    </SectionCard>
  );
}
