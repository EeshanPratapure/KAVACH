import {
  BellRing,
  Building2,
  ClipboardCheck,
  FileQuestion,
  FileStack,
  Fingerprint,
  Gavel,
  HardDriveDownload,
  LayoutDashboard,
  ListChecks,
  ScanEye,
  ScrollText,
  Send,
  Settings,
  ShieldCheck,
  UserCog,
  Vault,
  type LucideIcon,
} from "lucide-react";

import { canAccess } from "./roles";
import type { CurrentUser, RoleCode } from "./types";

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
        description: "Configure exams, generate rule-compliant 90-question papers, create centre variants and export PDFs.",
        module: 3,
        phase: 5,
        status: "live",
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
        description: "Register of approval rounds: signed trustee decisions bound to the package hash, 3 of 5 to release.",
        module: 4,
        phase: 6,
        status: "live",
        capabilities: [
          "Individual authenticated approval for each of 5 trustees",
          "Minimum 3 distinct approvals",
          "Approval bound to the paper's SHA-256 hash",
          "Ed25519-signed decisions, re-verified before release",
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
        title: "Centre Distribution",
        href: "/distribution",
        icon: Send,
        description: "Sealed, signed, centre-bound packages of approved papers: online download, offline transfers and READY status for all 500 centres.",
        module: 6,
        phase: 7,
        status: "live",
        capabilities: [
          "Distribution only after 3 valid trustee signatures",
          "AES-256-GCM sealed package per centre variant, Ed25519-signed manifest",
          "Resumable downloads, verified in the browser and again on the server",
          "Recorded physical transfer for offline centres",
        ],
        keywords: ["distribution", "package", "centres", "download", "ready", "transfer", "offline", "online"],
      },
      {
        title: "AIRLOCK Control",
        href: "/offline-vault",
        icon: HardDriveDownload,
        description: "Offline centres: vaults, custodians, signed authorization capsules, revocation and synchronised release audit.",
        module: 6,
        phase: 8,
        status: "live",
        capabilities: [
          "Trustee Authorization Capsules (Ed25519) bound to centre, exam, paper, package hash and approval round",
          "Package key split between two custodians — dual-custody release",
          "Offline verification and release in the centre's browser vault",
          "Signed, hash-chained local audit synchronised after reconnection",
        ],
        keywords: ["offline", "airlock", "capsule", "custodian", "release", "revoke", "vault", "token"],
      },
      {
        title: "Leak Investigation",
        href: "/leak-detection",
        icon: Fingerprint,
        description: "Paper DNA registry and forensic matching of suspected leaked copies — investigative leads, not proof.",
        module: 7,
        phase: 9,
        status: "live",
        capabilities: [
          "Append-only Paper DNA registry of every centre variant, with integrity check and fingerprint lookup",
          "Evidence upload (PDF, PNG, JPG) kept encrypted, with OCR and investigator-corrected text",
          "Ranking of registered copies by question sequence and option order, with score breakdown",
          "Notes, status, case history and PDF report — investigative leads, not proof",
        ],
        keywords: ["leak", "forensics", "investigation", "dna", "variant", "evidence", "ocr", "fingerprint"],
      },
      {
        title: "Audit Logs",
        href: "/audit",
        icon: ScrollText,
        description: "Tamper-evident, hash-chained record of every sensitive action.",
        module: 8,
        phase: 10,
        status: "live",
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
  phase: 6,
  status: "live",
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

/** Role workspaces (Phase 4): each role's own dashboard, shown first in its sidebar. */
const ws = (item: Omit<NavItem, "phase" | "status" | "capabilities">): NavItem => ({
  ...item,
  phase: 4,
  status: "live",
  capabilities: [],
});

export const WORKSPACE_ITEMS: NavItem[] = [
  ws({ title: "Administration", href: "/admin", icon: UserCog, description: "Accounts, roles and the permission matrix.", keywords: ["users", "roles", "permissions", "accounts", "admin"] }),
  ws({ title: "Controller Desk", href: "/controller", icon: ClipboardCheck, description: "Monitor all 40 setters, review submissions and track question-bank readiness.", keywords: ["controller", "setters", "readiness", "review"] }),
  ws({ title: "My Dashboard", href: "/setter", icon: FileQuestion, description: "Your questions, review outcomes and progress toward 75.", keywords: ["setter", "my", "progress"] }),
  ws({ title: "My Questions", href: "/setter/questions", icon: ListChecks, description: "Write, edit, submit and resubmit your questions.", keywords: ["draft", "submit", "my questions"] }),
  ws({ title: "Trustee Desk", href: "/trustee", icon: Gavel, description: "Papers awaiting your signed approval, your decisions and the approval history.", keywords: ["trustee", "approve"] }),
  ws({ title: "Centre Desk", href: "/centre", icon: Building2, description: "Download and verify your centre's sealed paper package; READY status and history.", keywords: ["centre", "operator", "package", "download", "verify", "ready"] }),
  { title: "AIRLOCK Vault", href: "/airlock", icon: HardDriveDownload, description: "Offline centres: this computer's vault — provisioning, offline checks and dual-custody release.", phase: 8, status: "live", capabilities: [], keywords: ["airlock", "offline", "vault", "custodian", "release"] },
  ws({ title: "Audit Overview", href: "/auditor", icon: ScanEye, description: "Audit-chain integrity, security events and recent activity.", keywords: ["audit", "chain", "security", "logins"] }),
];

export const ALL_NAV_ITEMS: NavItem[] = [
  ...WORKSPACE_ITEMS,
  ...NAV_SECTIONS.flatMap((s) => s.items),
  NOTIFICATIONS_ITEM,
  SETTINGS_ITEM,
];

const matches = (pathname: string, href: string) =>
  href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(href + "/");

/**
 * What each role sees in its sidebar and search: only the pages its job needs. A role may still open
 * other pages it has read access to (e.g. from a link on its dashboard), but they aren't listed.
 * The backend permission checks are the real control; this is about a focused menu.
 */
const ROLE_MENU: Record<RoleCode, { label: string; hrefs: string[] }[]> = {
  SUPER_ADMIN: [
    { label: "Workspace", hrefs: ["/admin"] },
    { label: "Oversight", hrefs: ["/", "/auditor", "/audit"] },
  ],
  EXAM_CONTROLLER: [
    { label: "Workspace", hrefs: ["/controller", "/"] },
    { label: "Exam lifecycle", hrefs: ["/questions", "/papers", "/approvals"] },
    { label: "Distribution", hrefs: ["/distribution", "/offline-vault"] },
  ],
  QUESTION_SETTER: [{ label: "Workspace", hrefs: ["/setter", "/setter/questions"] }],
  TRUSTEE: [{ label: "Workspace", hrefs: ["/trustee"] }],
  CENTRE_OPERATOR: [{ label: "Workspace", hrefs: ["/centre", "/airlock"] }],
  AUDIT_OFFICER: [
    { label: "Workspace", hrefs: ["/auditor"] },
    { label: "Forensics", hrefs: ["/leak-detection"] },
    { label: "Oversight", hrefs: ["/audit", "/approvals"] },
  ],
};

/** Settings (platform health, rules, integrations) is listed only for the roles that run the platform. */
const SETTINGS_ROLES: RoleCode[] = ["SUPER_ADMIN", "EXAM_CONTROLLER"];

export function showSettings(role: RoleCode): boolean {
  return SETTINGS_ROLES.includes(role) && canAccess(role, SETTINGS_ITEM.href);
}

const isOfflineCentre = (user: CurrentUser) => /\boffline$/.test(user.centre?.detail ?? "");

/** The sidebar for one user: a short, role-specific menu (never a page the role can't open). */
export function navForUser(user: CurrentUser): NavSection[] {
  const role = user.role.code;
  const byHref = new Map(ALL_NAV_ITEMS.map((i) => [i.href, i]));
  const keep = (href: string) =>
    canAccess(role, href) && (href !== "/airlock" || isOfflineCentre(user)) && byHref.has(href);
  return ROLE_MENU[role]
    .map((s) => ({ label: s.label, items: s.hrefs.filter(keep).map((h) => byHref.get(h)!) }))
    .filter((s) => s.items.length > 0);
}

/** Pages offered by the command search: the menu, plus notifications and settings where they apply. */
export function navItemsForUser(user: CurrentUser): NavItem[] {
  const role = user.role.code;
  const items = navForUser(user).flatMap((s) => s.items);
  if (canAccess(role, NOTIFICATIONS_ITEM.href)) items.push(NOTIFICATIONS_ITEM);
  if (showSettings(role)) items.push(SETTINGS_ITEM);
  return items;
}

export function findNavItem(pathname: string): { item?: NavItem; section?: string } {
  if (matches(pathname, SETTINGS_ITEM.href)) return { item: SETTINGS_ITEM, section: "Platform" };
  if (matches(pathname, NOTIFICATIONS_ITEM.href)) return { item: NOTIFICATIONS_ITEM, section: "Exam lifecycle" };
  // Longest match first, so /setter/questions beats /setter.
  const ws = WORKSPACE_ITEMS.filter((i) => matches(pathname, i.href)).sort((a, b) => b.href.length - a.href.length)[0];
  if (ws) return { item: ws, section: "Workspace" };
  for (const section of NAV_SECTIONS) {
    const item = section.items.find((i) => matches(pathname, i.href));
    if (item) return { item, section: section.label };
  }
  return {};
}
