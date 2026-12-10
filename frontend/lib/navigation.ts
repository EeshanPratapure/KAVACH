import {
  Activity,
  BellRing,
  FileStack,
  Fingerprint,
  HardDriveDownload,
  LayoutDashboard,
  ScrollText,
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
  /** Build phase that delivers this module. */
  phase: number;
  status: ModuleStatus;
  /** Planned capabilities, listed on the placeholder page until the module is built. */
  capabilities: string[];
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
        description: "Live view of centres, question bank, approvals, alerts and audit activity.",
        phase: 2,
        status: "planned",
        capabilities: [
          "Centre readiness across 400 online and 100 offline centres",
          "Setter and question-bank progress",
          "Pending trustee approvals and security alerts",
          "Live audit activity feed",
        ],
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
        description: "Author, import and review questions with OCR and duplicate detection.",
        phase: 3,
        status: "planned",
        capabilities: [
          "Manual question entry with topic, setter and difficulty",
          "PDF and image upload with PaddleOCR extraction",
          "Exact and near-duplicate detection",
          "Review and approval workflow",
        ],
      },
      {
        title: "Paper Generator",
        href: "/papers",
        icon: FileStack,
        description: "Assemble rule-compliant 90-question papers and export them as PDF.",
        phase: 4,
        status: "planned",
        capabilities: [
          "Exactly 90 questions — 9 from each of 10 topics",
          "At most 6 questions from any single setter",
          "Balanced difficulty and duplicate prevention",
          "Validation report and PDF export",
        ],
      },
      {
        title: "Trustee Approval",
        href: "/approvals",
        icon: ShieldCheck,
        description: "Release papers only after three distinct trustees approve the exact hash.",
        phase: 5,
        status: "planned",
        capabilities: [
          "Individual authenticated approval for each of 5 trustees",
          "Minimum 3 distinct approvals",
          "Approval bound to the paper's SHA-256 hash",
          "Full approval history",
        ],
      },
      {
        title: "Notifications",
        href: "/notifications",
        icon: BellRing,
        description: "WhatsApp alerts that send trustees to the portal — never approve by message.",
        phase: 5,
        status: "planned",
        capabilities: [
          "Twilio WhatsApp Sandbox notifications",
          "Clearly labelled simulation mode when Twilio is not configured",
          "Delivery log per trustee",
        ],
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
        phase: 6,
        status: "planned",
        capabilities: [
          "AES-256-GCM encrypted paper packages",
          "Ed25519-signed authorisation tokens bound to a centre",
          "Local verification and offline opening (PWA + IndexedDB)",
          "Local audit records synced back later",
        ],
      },
      {
        title: "Paper DNA",
        href: "/leak-detection",
        icon: Fingerprint,
        description: "Centre-specific variants and similarity analysis to trace suspected leaks.",
        phase: 7,
        status: "planned",
        capabilities: [
          "Equivalent paper variants per centre",
          "OCR of a suspected leaked copy",
          "Similarity ranking of likely originating centres",
          "Forensic report — investigative leads, not proof",
        ],
      },
      {
        title: "Audit Logs",
        href: "/audit",
        icon: ScrollText,
        description: "Tamper-evident, hash-chained record of every sensitive action.",
        phase: 8,
        status: "planned",
        capabilities: [
          "Paper creation, approvals and distribution events",
          "Offline openings and hash verifications",
          "Investigations",
          "Hash-chain integrity check",
        ],
      },
    ],
  },
];

export const SYSTEM_ITEM: NavItem = {
  title: "System Status",
  href: "/system",
  icon: Activity,
  description: "API health, database, audit-chain integrity and the KAVACH interface kit.",
  phase: 1,
  status: "live",
  capabilities: [],
};

export const ALL_NAV_ITEMS: NavItem[] = [...NAV_SECTIONS.flatMap((s) => s.items), SYSTEM_ITEM];

export function findNavItem(pathname: string): { item?: NavItem; section?: string } {
  if (pathname === SYSTEM_ITEM.href) return { item: SYSTEM_ITEM, section: "Platform" };
  for (const section of NAV_SECTIONS) {
    const item = section.items.find((i) =>
      i.href === "/" ? pathname === "/" : pathname === i.href || pathname.startsWith(i.href + "/"),
    );
    if (item) return { item, section: section.label };
  }
  return {};
}
