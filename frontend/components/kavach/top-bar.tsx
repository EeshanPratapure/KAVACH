"use client";

import { Activity, BookOpenText, ChevronRight, Menu } from "lucide-react";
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
import { findNavItem } from "@/lib/navigation";
import { API_BASE_URL } from "@/services/api";

import { BackendStatusBadge } from "./backend-status";
import { useSidebar } from "./providers";
import { StatusBadge } from "./status-badge";

export function TopBar() {
  const pathname = usePathname();
  const router = useRouter();
  const { setMobileOpen } = useSidebar();
  const { item, section } = findNavItem(pathname);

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
        <span className="hidden text-subtle sm:inline">KAVACH</span>
        {section && (
          <>
            <ChevronRight className="hidden size-3.5 text-subtle/60 sm:inline" />
            <span className="hidden truncate text-subtle sm:inline">{section}</span>
          </>
        )}
        {item && (
          <>
            <ChevronRight className="hidden size-3.5 text-subtle/60 sm:inline" />
            <span className="truncate font-medium text-foreground">{item.title}</span>
          </>
        )}
      </nav>

      <div className="ml-auto flex items-center gap-2">
        <StatusBadge tone="indigo" className="hidden lg:inline-flex">
          Hackathon prototype
        </StatusBadge>
        <BackendStatusBadge className="hidden sm:inline-flex" />

        <DropdownMenu>
          <DropdownMenuTrigger
            className="ml-1 rounded-full outline-none focus-visible:ring-2 focus-visible:ring-ring"
            aria-label="Account menu"
          >
            <Avatar className="size-8 ring-1 ring-border">
              <AvatarFallback className="bg-surface-raised text-[11px] font-medium text-muted-foreground">EC</AvatarFallback>
            </Avatar>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" sideOffset={8} className="w-60">
            <DropdownMenuGroup>
              <DropdownMenuLabel className="flex flex-col gap-0.5 py-2">
                <span className="text-sm font-medium text-foreground">Exam Controller</span>
                <span className="text-xs font-normal text-subtle">Demo operator · no sign-in yet</span>
              </DropdownMenuLabel>
            </DropdownMenuGroup>
            <DropdownMenuSeparator />
            <DropdownMenuItem onClick={() => router.push("/system")}>
              <Activity />
              System status
            </DropdownMenuItem>
            <DropdownMenuItem render={<a href={`${API_BASE_URL}/docs`} target="_blank" rel="noreferrer" />}>
              <BookOpenText />
              API documentation
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  );
}
