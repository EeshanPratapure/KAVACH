"use client";

import { Bell, Inbox } from "lucide-react";
import { useRouter } from "next/navigation";

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useApi } from "@/hooks/use-api";
import { relativeTime } from "@/lib/format";
import { NOTIFICATIONS_ITEM } from "@/lib/navigation";
import { canAccess } from "@/lib/roles";
import { cn } from "@/lib/utils";
import { api } from "@/services/api";

import { useUser } from "./auth";

/** The signed-in user's own notices (Phase 6). The same notices go out by WhatsApp when Twilio is configured. */
export function NotificationsMenu() {
  const router = useRouter();
  const user = useUser();
  const { data, refresh } = useApi(api.myNotifications, { refreshInterval: 30_000 });
  const unread = data?.filter((n) => !n.read).length ?? 0;
  const canOpenLog = canAccess(user.role.code, NOTIFICATIONS_ITEM.href);

  return (
    <DropdownMenu
      onOpenChange={(open) => {
        if (!open && unread > 0) void api.markNotificationsRead().then(() => refresh(), () => undefined);
      }}
    >
      <DropdownMenuTrigger
        aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}
        className="relative inline-flex size-8 items-center justify-center rounded-lg text-muted-foreground outline-none transition-colors hover:bg-white/5 hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring aria-expanded:bg-white/5 aria-expanded:text-foreground"
      >
        <Bell className="size-4" strokeWidth={1.9} />
        {unread > 0 && (
          <span className="absolute top-1 right-1 flex size-3.5 items-center justify-center rounded-full bg-primary text-[9px] font-semibold text-primary-foreground ring-2 ring-background">
            {unread > 9 ? "9+" : unread}
          </span>
        )}
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" sideOffset={8} className="w-80 p-0">
        <DropdownMenuGroup>
          <DropdownMenuLabel className="flex items-center justify-between px-3 py-2.5">
            <span className="text-sm font-medium text-foreground">Notifications</span>
            {unread > 0 && <span className="text-[11px] text-subtle">{unread} unread</span>}
          </DropdownMenuLabel>
        </DropdownMenuGroup>
        <DropdownMenuSeparator className="my-0" />
        <div className="max-h-80 overflow-y-auto p-1">
          {data && data.length === 0 && (
            <p className="flex flex-col items-center gap-2 px-3 py-6 text-center text-xs text-subtle">
              <Inbox className="size-5" aria-hidden /> Nothing yet. Approval requests and decisions appear here.
            </p>
          )}
          {data?.map((n) => (
            <DropdownMenuItem key={n.id} onClick={() => n.href && router.push(n.href)} className="items-start gap-3 px-2.5 py-2.5">
              <span className={cn("mt-1.5 size-1.5 shrink-0 rounded-full", n.read ? "bg-transparent" : "bg-primary")} />
              <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                <span className="flex items-baseline justify-between gap-2">
                  <span className="truncate text-[13px] font-medium text-foreground">{n.title}</span>
                  <span className="shrink-0 text-[11px] text-subtle">{relativeTime(n.created_at)}</span>
                </span>
                <span className="line-clamp-2 text-xs text-pretty text-subtle">{n.body.split("\n")[0].replace(/^KAVACH: /, "")}</span>
              </span>
            </DropdownMenuItem>
          ))}
        </div>
        {canOpenLog && (
          <>
            <DropdownMenuSeparator className="my-0" />
            <div className="p-1">
              <DropdownMenuItem onClick={() => router.push(NOTIFICATIONS_ITEM.href)} className="justify-center text-xs text-muted-foreground">
                Open notification centre
              </DropdownMenuItem>
            </div>
          </>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
