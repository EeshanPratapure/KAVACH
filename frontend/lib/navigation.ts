import {
  BellRing,
  FileStack,
  Fingerprint,
  HardDriveDownload,
  LayoutDashboard,
  ScrollText,
  Settings,
  ShieldCheck,
  Vault,
  type LucideIcon,
} from "lucide-react";

export type ModuleStatus = "live" | "planned";

export interface NavItem {
  title: string;
  href: string;
  icon: LucideIcon;
  /** One-line description shown in page headers and placeholders. */
  description: string;
  /** Module number from the KAVACH plan (1–8). Undefined for platform pages. */
  module?: number;
  /** Build phase that delivers this page. */
  phase: number;
  status: ModuleStatus;
  /** Planned capabilities, listed on the placeholder page until the module is built. */
  capabilities: string[];
  /** Extra words that should match this page in search. */
  keywords?: string[];
}

export interface NavSection {
  label: string;
  items: NavItem[];
}

export const NAV_SECTIONS: NavSection[] = [
  {
    label: "Overview",
    items: [
      {
        title: "Command Centre",
        href: "/",
        icon: LayoutDashboard,
        description: "Live view of centres, question bank, approvals, alerts and security activity.",
        module: 1,
        phase: 2,
        status: "live",
        capabilities: [],
        keywords: ["dashboard", "home", "overview", "readiness"],
      },
    ],
  },
  {
    label: "Exam lifecycle",
    items: [
      {
        title: "Question Vault",
        href: "/questions",
        icon: Vault,
        description: "Author, generate, import and review questions with OCR and duplicate detection.",
        module: 2,
        phase: 3,
        status: "live",
        capabilities: [
          "Manual question entry with topic, setter and difficulty",
          "PDF and image upload with PaddleOCR extraction",
          "Exact and near-duplicate detection",
          "Review and approval workflow",
        ],
        keywords: ["questions", "ocr", "upload", "setters", "duplicates", "gemini", "ai", "generate", "review", "topics"],
      },
      {
        title: "Paper Generator",
        href: "/papers",
        icon: FileStack,
        description: "Assemble rule-compliant 90-question papers and export them as PDF.",
        module: 3,
        phase: 4,
        status: "planned",
        capabilities: [
          "Exactly 90 questions — 9 from each of 10 topics",
          "At most 6 questions from any single setter",
          "Balanced difficulty and duplicate prevention",
          "Validation report and PDF export",
        ],
        keywords: ["paper", "generate", "pdf", "validation"],
      },
      {
        title: "Trustee Approvals",
        href: "/approvals",
        icon: ShieldCheck,
        description: "Release papers only after three distinct trustees approve the exact hash.",
        module: 4,
        phase: 5,
        status: "planned",
        capabilities: [
          "Individual authenticated approval for each of 5 trustees",
          "Minimum 3 distinct approvals",
          "Approval bound to the paper's SHA-256 hash",
          "Full approval history",
        ],
        keywords: ["trustee", "approve", "hash", "release"],
      },
    ],
  },
  {
    label: "Distribution & forensics",
    items: [
      {
        title: "Offline Vault",
        href: "/offline-vault",
        icon: HardDriveDownload,
        description: "Encrypted, centre-bound paper packages that open offline at exam time.",
        module: 6,
        phase: 6,
        status: "planned",
        capabilities: [
          "AES-256-GCM encrypted paper packages",
          "Ed25519-signed authorisation tokens bound to a centre",
          "Local verification and offline opening (PWA + IndexedDB)",
          "Local audit records synced back later",
        ],
        keywords: ["offline", "encryption", "package", "centre", "token"],
      },
      {
        title: "Paper DNA",
        href: "/leak-detection",
        icon: Fingerprint,
        description: "Centre-specific variants and similarity analysis to trace suspected leaks.",
        module: 7,
        phase: 7,
        status: "planned",
        capabilities: [
          "Equivalent paper variants per centre",
          "OCR of a suspected leaked copy",
          "Similarity ranking of likely originating centres",
          "Forensic report — investigative leads, not proof",
        ],
        keywords: ["leak", "forensics", "investigation", "dna", "variant"],
      },
      {
        title: "Audit Logs",
        href: "/audit",
        icon: ScrollText,
        description: "Tamper-evident, hash-chained record of every sensitive action.",
        module: 8,
        phase: 8,
        status: "planned",
        capabilities: [
          "Paper creation, approvals and distribution events",
          "Offline openings and hash verifications",
          "Investigations",
          "Hash-chain integrity check",
        ],
        keywords: ["audit", "log", "history", "chain"],
      },
    ],
  },
];

/** Reached from the header bell, not the sidebar. */
export const NOTIFICATIONS_ITEM: NavItem = {
  title: "Notifications",
  href: "/notifications",
  icon: BellRing,
  description: "WhatsApp alerts that send trustees to the portal — never approve by message.",
  module: 5,
  phase: 5,
  status: "planned",
  capabilities: [
    "Twilio WhatsApp Sandbox notifications",
    "Clearly labelled simulation mode when Twilio is not configured",
    "Delivery log per trustee",
  ],
  keywords: ["whatsapp", "twilio", "alerts", "messages"],
};

export const SETTINGS_ITEM: NavItem = {
  title: "Settings",
  href: "/settings",
  icon: Settings,
  description: "Platform health, examination rules, integrations and the KAVACH interface kit.",
  phase: 2,
  status: "live",
  capabilities: [],
  keywords: ["system", "status", "health", "rules", "api", "integrations"],
};

export const ALL_NAV_ITEMS: NavItem[] = [...NAV_SECTIONS.flatMap((s) => s.items), NOTIFICATIONS_ITEM, SETTINGS_ITEM];

const matches = (pathname: string, href: string) =>
  href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(href + "/");

export function findNavItem(pathname: string): { item?: NavItem; section?: string } {
  if (matches(pathname, SETTINGS_ITEM.href)) return { item: SETTINGS_ITEM, section: "Platform" };
  if (matches(pathname, NOTIFICATIONS_ITEM.href)) return { item: NOTIFICATIONS_ITEM, section: "Exam lifecycle" };
  for (const section of NAV_SECTIONS) {
    const item = section.items.find((i) => matches(pathname, i.href));
    if (item) return { item, section: section.label };
  }
  return {};
}
