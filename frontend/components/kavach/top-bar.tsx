"use client";

import { BookOpenText, ChevronRight, KeyRound, LogOut, Menu, Settings } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";

import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { findNavItem, SETTINGS_ITEM } from "@/lib/navigation";
import { canAccess, ROLE_META } from "@/lib/roles";
import { API_BASE_URL } from "@/services/api";

import { useAuth } from "./auth";
import { BackendStatusBadge } from "./backend-status";
import { CommandSearch } from "./command-search";
import { NotificationsMenu } from "./notifications-menu";
import { useSidebar } from "./providers";

export function TopBar() {
  const pathname = usePathname();
  const router = useRouter();
  const { setMobileOpen } = useSidebar();
  const { item, section } = findNavItem(pathname);
  const { user, signOut } = useAuth();
  if (!user) return null;
  const role = user.role.code;
  const RoleIcon = ROLE_META[role].icon;
  const initials = user.full_name
    .replace(/[^A-Za-z ]/g, " ")
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]!.toUpperCase())
    .join("") || "KV";
  const linked = user.setter ?? user.trustee ?? user.centre;

  async function onSignOut() {
    await signOut().catch(() => undefined);
    router.replace("/login");
  }

  return (
    <header className="sticky top-0 z-30 flex h-14 shrink-0 items-center gap-3 border-b border-border bg-background/75 px-4 backdrop-blur-xl md:px-6">
      <button
        type="button"
        onClick={() => setMobileOpen(true)}
        aria-label="Open navigation"
        className="-ml-1 inline-flex size-8 items-center justify-center rounded-lg text-muted-foreground outline-none hover:bg-white/5 hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring md:hidden"
      >
        <Menu className="size-[18px]" />
      </button>

      <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-1.5 text-[13px]">
        <span className="hidden text-subtle lg:inline">KAVACH</span>
        {section && (
          <>
            <ChevronRight className="hidden size-3.5 text-subtle/60 lg:inline" />
            <span className="hidden truncate text-subtle lg:inline">{section}</span>
          </>
        )}
        {item && (
          <>
            <ChevronRight className="hidden size-3.5 text-subtle/60 lg:inline" />
            <span className="truncate font-medium text-foreground">{item.title}</span>
          </>
        )}
      </nav>

      <div className="ml-auto flex items-center gap-1.5 sm:gap-2">
        <CommandSearch />
        <BackendStatusBadge className="hidden xl:inline-flex" />
        {canAccess(role, "/notifications") && <NotificationsMenu />}

        <DropdownMenu>
          <DropdownMenuTrigger
            className="ml-1 flex items-center gap-2.5 rounded-full outline-none focus-visible:ring-2 focus-visible:ring-ring"
            aria-label="Account menu"
          >
            <Avatar className="size-8 ring-1 ring-border">
              <AvatarFallback className="bg-surface-raised text-[11px] font-medium text-muted-foreground">{initials}</AvatarFallback>
            </Avatar>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" sideOffset={8} className="w-72">
            <DropdownMenuGroup>
              <DropdownMenuLabel className="flex flex-col gap-1 py-2">
                <span className="truncate text-sm font-medium text-foreground">{user.full_name}</span>
                <span className="flex items-center gap-1.5 text-xs font-normal text-muted-foreground">
                  <RoleIcon className="size-3.5 text-primary" /> {user.role.name}
                  <span className="text-subtle">· @{user.username}</span>
                </span>
                {linked && (
                  <span className="truncate font-mono text-[11px] font-normal text-subtle">
                    {linked.code} · {linked.name}
                  </span>
                )}
              </DropdownMenuLabel>
            </DropdownMenuGroup>
            <DropdownMenuSeparator />
            <DropdownMenuItem onClick={() => router.push("/account")}>
              <KeyRound />
              Account &amp; password
            </DropdownMenuItem>
            {canAccess(role, SETTINGS_ITEM.href) && (
              <DropdownMenuItem onClick={() => router.push(SETTINGS_ITEM.href)}>
                <Settings />
                Settings &amp; system status
              </DropdownMenuItem>
            )}
            <DropdownMenuItem render={<a href={`${API_BASE_URL}/docs`} target="_blank" rel="noreferrer" />}>
              <BookOpenText />
              API documentation
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem onClick={() => void onSignOut()}>
              <LogOut />
              Sign out
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  );
}
