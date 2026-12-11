"use client";

import { AnimatePresence, motion } from "framer-motion";
import { PanelLeftClose, PanelLeftOpen } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { navForUser, SETTINGS_ITEM, showSettings, type NavItem } from "@/lib/navigation";
import { ROLE_META } from "@/lib/roles";
import type { RoleCode } from "@/lib/types";
import { cn } from "@/lib/utils";

import { useAuth } from "./auth";
import { BackendStatusDot } from "./backend-status";
import { KavachMark, KavachWordmark } from "./logo";
import { useSidebar } from "./providers";

const EXPANDED_WIDTH = 248;
const COLLAPSED_WIDTH = 68;

function isActive(pathname: string, href: string, siblings: string[] = []) {
  if (href === "/") return pathname === "/";
  if (!(pathname === href || pathname.startsWith(href + "/"))) return false;
  // A more specific sibling (e.g. /setter/questions) wins over its parent (/setter).
  return !siblings.some((s) => s !== href && s.startsWith(href + "/") && (pathname === s || pathname.startsWith(s + "/")));
}

function NavLink({
  item,
  active,
  collapsed,
  layoutGroup,
  onNavigate,
}: {
  item: NavItem;
  active: boolean;
  collapsed: boolean;
  layoutGroup: string;
  onNavigate?: () => void;
}) {
  const Icon = item.icon;
  const link = (
    <Link
      href={item.href}
      onClick={onNavigate}
      aria-current={active ? "page" : undefined}
      className={cn(
        "group/nav relative flex h-9 items-center gap-3 rounded-lg px-2.5 text-[13px] font-medium outline-none transition-colors",
        "focus-visible:ring-2 focus-visible:ring-ring",
        active ? "text-foreground" : "text-muted-foreground hover:bg-sidebar-accent hover:text-foreground",
        collapsed && "justify-center px-0",
      )}
    >
      {active && (
        <motion.span
          layoutId={`${layoutGroup}-active`}
          className="absolute inset-0 rounded-lg bg-primary/10 ring-1 ring-primary/25 ring-inset"
          transition={{ type: "spring", stiffness: 500, damping: 40 }}
        >
          <span className="absolute top-1/2 -left-[9px] h-4 w-[3px] -translate-y-1/2 rounded-r-full bg-primary" />
        </motion.span>
      )}
      <Icon
        className={cn(
          "relative size-4 shrink-0 transition-colors",
          active ? "text-primary" : "text-subtle group-hover/nav:text-muted-foreground",
        )}
        strokeWidth={1.9}
      />
      <AnimatePresence initial={false}>
        {!collapsed && (
          <motion.span
            initial={{ opacity: 0, x: -4 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: -4 }}
            transition={{ duration: 0.15 }}
            className="relative flex min-w-0 flex-1 items-center justify-between gap-2"
          >
            <span className="truncate">{item.title}</span>
            {item.status === "planned" && (
              <span className="rounded px-1 font-mono text-[10px] text-subtle/80 tabular-nums">P{item.phase}</span>
            )}
          </motion.span>
        )}
      </AnimatePresence>
    </Link>
  );

  if (!collapsed) return link;
  return (
    <Tooltip>
      <TooltipTrigger render={link} />
      <TooltipContent side="right" sideOffset={10}>
        {item.title}
        {item.status === "planned" && <span className="opacity-60">· Phase {item.phase}</span>}
      </TooltipContent>
    </Tooltip>
  );
}

/** Who is signed in: initials, name and role, at the top of the menu. */
function RoleCard({ name, role, detail }: { name: string; role: RoleCode; detail?: string }) {
  const meta = ROLE_META[role];
  const Icon = meta.icon;
  const initials = name.replace(/[^A-Za-z ]/g, " ").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]!.toUpperCase()).join("") || "KV";
  return (
    <div className="kv-hero -mb-1 flex items-center gap-3 rounded-xl px-3 py-2.5 ring-1 ring-border">
      <span className="inline-flex size-9 shrink-0 items-center justify-center rounded-xl bg-primary/15 text-xs font-semibold text-primary ring-1 ring-primary/30">
        {initials}
      </span>
      <span className="min-w-0">
        <span className="block truncate text-[13px] font-medium text-foreground">{name}</span>
        <span className="flex items-center gap-1 truncate text-[11px] text-subtle">
          <Icon className="size-3 shrink-0 text-primary" /> {meta.label}{detail ? ` · ${detail}` : ""}
        </span>
      </span>
    </div>
  );
}

function SidebarBody({
  collapsed,
  layoutGroup,
  onNavigate,
}: {
  collapsed: boolean;
  layoutGroup: string;
  onNavigate?: () => void;
}) {
  const pathname = usePathname();
  const { user } = useAuth();
  if (!user) return null;
  const role = user.role.code;
  const sections = navForUser(user);
  const hrefs = sections.flatMap((s) => s.items.map((i) => i.href));
  return (
    <nav className="flex flex-1 flex-col gap-6 overflow-x-hidden overflow-y-auto px-3 py-4" aria-label="Modules">
      {!collapsed && <RoleCard name={user.full_name} role={role} detail={(user.setter ?? user.trustee ?? user.centre)?.code} />}
      {sections.map((section) => (
        <div key={section.label} className="flex flex-col gap-0.5">
          <div className="mb-1.5 h-4 px-2.5">
            {collapsed ? (
              <div className="mx-auto mt-2 h-px w-5 bg-border" />
            ) : (
              <span className="text-[11px] font-medium tracking-wide text-subtle uppercase">{section.label}</span>
            )}
          </div>
          {section.items.map((item) => (
            <NavLink
              key={item.href}
              item={item}
              active={isActive(pathname, item.href, hrefs)}
              collapsed={collapsed}
              layoutGroup={layoutGroup}
              onNavigate={onNavigate}
            />
          ))}
        </div>
      ))}
      {showSettings(role) && <div className="mt-auto flex flex-col gap-0.5">
        <NavLink
          item={SETTINGS_ITEM}
          active={isActive(pathname, SETTINGS_ITEM.href)}
          collapsed={collapsed}
          layoutGroup={layoutGroup}
          onNavigate={onNavigate}
        />
      </div>}
    </nav>
  );
}

/** Desktop sidebar: collapsible, animated width. Hidden below the md breakpoint. */
export function AppSidebar() {
  const { collapsed, toggleCollapsed } = useSidebar();
  const { user } = useAuth();
  const ToggleIcon = collapsed ? PanelLeftOpen : PanelLeftClose;

  return (
    <motion.aside
      initial={false}
      animate={{ width: collapsed ? COLLAPSED_WIDTH : EXPANDED_WIDTH }}
      transition={{ type: "spring", stiffness: 380, damping: 38 }}
      className="sticky top-0 hidden h-dvh shrink-0 flex-col border-r border-sidebar-border bg-sidebar md:flex"
    >
      <div className={cn("flex h-14 items-center gap-3 border-b border-sidebar-border px-[18px]", collapsed && "px-0 justify-center")}>
        <Link href={user?.home ?? "/"} aria-label="KAVACH — my workspace" className="flex min-w-0 items-center gap-3 rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-ring">
          <KavachMark />
          {!collapsed && <KavachWordmark />}
        </Link>
      </div>

      <SidebarBody collapsed={collapsed} layoutGroup="desktop" />

      <div className={cn("flex items-center gap-2 border-t border-sidebar-border px-3 py-3", collapsed ? "flex-col" : "justify-between")}>
        <div className={cn("min-w-0 px-1", !collapsed && "flex-1")}>
          <BackendStatusDot collapsed={collapsed} />
        </div>
        <Tooltip>
          <TooltipTrigger
            render={
              <button
                type="button"
                onClick={toggleCollapsed}
                aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
                className="inline-flex size-8 shrink-0 items-center justify-center rounded-lg text-subtle outline-none transition-colors hover:bg-sidebar-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
              />
            }
          >
            <ToggleIcon className="size-4" strokeWidth={1.9} />
          </TooltipTrigger>
          <TooltipContent side="right" sideOffset={10}>
            {collapsed ? "Expand" : "Collapse"} <kbd className="ml-1 font-mono text-[10px] opacity-70">Ctrl B</kbd>
          </TooltipContent>
        </Tooltip>
      </div>
    </motion.aside>
  );
}

/** Mobile navigation drawer, opened from the top bar. */
export function MobileSidebar() {
  const { mobileOpen, setMobileOpen } = useSidebar();
  return (
    <Sheet open={mobileOpen} onOpenChange={setMobileOpen}>
      <SheetContent side="left" className="w-[280px] gap-0 border-sidebar-border bg-sidebar p-0">
        <div className="flex h-14 items-center gap-3 border-b border-sidebar-border px-[18px]">
          <KavachMark />
          <KavachWordmark />
          <SheetTitle className="sr-only">Navigation</SheetTitle>
        </div>
        <SidebarBody collapsed={false} layoutGroup="mobile" onNavigate={() => setMobileOpen(false)} />
        <div className="border-t border-sidebar-border px-4 py-3">
          <BackendStatusDot />
        </div>
      </SheetContent>
    </Sheet>
  );
}
