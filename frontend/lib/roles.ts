import {
  Building2,
  ClipboardCheck,
  FileQuestion,
  Gavel,
  LayoutGrid,
  ScanEye,
  UserCog,
  type LucideIcon,
} from "lucide-react";

import type { CurrentUser, RoleCode } from "./types";

/**
 * Role-based access for the frontend (Phase 4).
 *
 * This only decides what each role SEES. The real protection is on the server: every API route
 * checks the signed-in user's permissions (backend/utils/roles.py), so hiding a link is never the
 * only barrier. Keep ROUTE_ACCESS in step with those permissions.
 */

export const ROLE_META: Record<RoleCode, { label: string; short: string; icon: LucideIcon; home: string }> = {
  SUPER_ADMIN: { label: "Super Admin", short: "Admin", icon: UserCog, home: "/admin" },
  EXAM_CONTROLLER: { label: "Exam Controller", short: "Controller", icon: ClipboardCheck, home: "/controller" },
  QUESTION_SETTER: { label: "Question Setter", short: "Setter", icon: FileQuestion, home: "/setter" },
  TRUSTEE: { label: "Trustee", short: "Trustee", icon: Gavel, home: "/trustee" },
  CENTRE_OPERATOR: { label: "Centre Operator", short: "Centre", icon: Building2, home: "/centre" },
  AUDIT_OFFICER: { label: "Audit Officer", short: "Audit", icon: ScanEye, home: "/auditor" },
};

export const ALL_ROLES = Object.keys(ROLE_META) as RoleCode[];

const ADMIN: RoleCode = "SUPER_ADMIN";
const CONTROLLER: RoleCode = "EXAM_CONTROLLER";

/** Path prefix -> roles allowed. The longest matching prefix wins; unknown paths are denied. */
export const ROUTE_ACCESS: Record<string, RoleCode[]> = {
  "/": [ADMIN, CONTROLLER, "AUDIT_OFFICER"],
  "/admin": [ADMIN],
  "/controller": [ADMIN, CONTROLLER],
  "/setter": ["QUESTION_SETTER"],
  "/trustee": ["TRUSTEE"],
  "/centre": ["CENTRE_OPERATOR"],
  "/auditor": [ADMIN, "AUDIT_OFFICER"],
  "/questions": [ADMIN, CONTROLLER],
  // Separation of duties: only the Exam Controller builds papers and sees answer keys.
  "/papers": [CONTROLLER],
  // Read-only for admin, controller and auditor; only trustees decide (on /trustee/rounds/*).
  "/approvals": [ADMIN, CONTROLLER, "TRUSTEE", "AUDIT_OFFICER"],
  "/notifications": [ADMIN, CONTROLLER, "TRUSTEE", "AUDIT_OFFICER"],
  // Admin and auditor watch; only the Exam Controller distributes. Operators use /centre.
  "/distribution": [ADMIN, CONTROLLER, "AUDIT_OFFICER"],
  "/offline-vault": [ADMIN, CONTROLLER, "AUDIT_OFFICER"],
  "/airlock": ["CENTRE_OPERATOR"],
  // Leak investigation and the Paper DNA registry: the Audit Officer only (backend: forensics.investigate).
  "/leak-detection": ["AUDIT_OFFICER"],
  "/audit": [ADMIN, "AUDIT_OFFICER"],
  "/settings": [ADMIN, CONTROLLER, "AUDIT_OFFICER"],
  "/account": ALL_ROLES,
};

/** Pages rendered without the sign-in gate. /airlock is the offline vault: it must open when the KAVACH
 *  server is unreachable, so it does its own checks; every server call it makes still needs a session. */
export const PUBLIC_PATHS = ["/login", "/airlock"];

const matches = (pathname: string, prefix: string) =>
  prefix === "/" ? pathname === "/" : pathname === prefix || pathname.startsWith(prefix + "/");

export function canAccess(role: RoleCode, pathname: string): boolean {
  const prefix = Object.keys(ROUTE_ACCESS)
    .filter((p) => matches(pathname, p))
    .sort((a, b) => b.length - a.length)[0];
  return prefix ? ROUTE_ACCESS[prefix].includes(role) : false;
}

export function isPublicPath(pathname: string): boolean {
  return PUBLIC_PATHS.some((p) => matches(pathname, p));
}

export function hasPermission(user: CurrentUser | null | undefined, permission: string): boolean {
  return !!user?.permissions.includes(permission);
}

/** Only allow same-site relative redirects after sign-in (no "//evil.com" or absolute URLs). */
export function safeNext(next: string | null | undefined): string | null {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) return null;
  return next;
}

export const HOME_ICON = LayoutGrid;
