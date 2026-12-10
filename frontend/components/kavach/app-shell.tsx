"use client";

import { LockKeyhole, ServerCrash } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { canAccess, isPublicPath, ROLE_META } from "@/lib/roles";

import { AppSidebar, MobileSidebar } from "./app-sidebar";
import { useAuth } from "./auth";
import { EmptyState } from "./empty-state";
import { KavachMark } from "./logo";
import { AppProviders } from "./providers";
import { TopBar } from "./top-bar";

/** Sidebar + top bar + scrollable content area, shown only to signed-in users. */
export function AppShell({ children }: { children: ReactNode }) {
  return (
    <AppProviders>
      <AuthGate>{children}</AuthGate>
    </AppProviders>
  );
}

function Frame({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-dvh w-full">
      <AppSidebar />
      <MobileSidebar />
      <div className="kv-canvas flex min-w-0 flex-1 flex-col">
        <TopBar />
        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-8 md:px-8 md:py-10">{children}</main>
      </div>
    </div>
  );
}

function Splash({ label }: { label: string }) {
  return (
    <div className="kv-canvas flex min-h-dvh flex-col items-center justify-center gap-4" role="status" aria-live="polite">
      <KavachMark className="size-10 animate-pulse" />
      <span className="text-xs text-subtle">{label}</span>
    </div>
  );
}

/**
 * Client-side route guard. It decides what to SHOW; the backend independently refuses every API
 * request the user's role is not allowed to make.
 */
function AuthGate({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { status, user, retry } = useAuth();
  const isPublic = isPublicPath(pathname);
  const role = user?.role.code;
  const allowed = role ? canAccess(role, pathname) : false;

  useEffect(() => {
    if (isPublic) return;
    if (status === "signed-out") {
      router.replace(pathname === "/" ? "/login" : `/login?next=${encodeURIComponent(pathname)}`);
    } else if (status === "signed-in" && user && !allowed && pathname === "/") {
      router.replace(user.home); // the Command Centre isn't every role's home
    }
  }, [isPublic, status, user, allowed, pathname, router]);

  if (isPublic) return <>{children}</>;
  if (status === "loading") return <Splash label="Checking your session…" />;
  if (status === "unreachable") {
    return (
      <div className="kv-canvas flex min-h-dvh items-center justify-center p-6">
        <EmptyState
          tone="danger"
          icon={ServerCrash}
          title="Can't reach the KAVACH API"
          description="Sign-in needs the backend. Start it and try again."
          action={<Button variant="outline" size="sm" onClick={retry}>Try again</Button>}
          className="w-full max-w-lg bg-card"
        />
      </div>
    );
  }
  if (status === "signed-out" || !user) return <Splash label="Redirecting to sign-in…" />;
  if (!allowed && pathname === "/") return <Splash label="Opening your workspace…" />;

  return (
    <Frame>
      {allowed ? (
        children
      ) : (
        <EmptyState
          icon={LockKeyhole}
          title="You don't have access to this page"
          description={`This area isn't available to the ${ROLE_META[user.role.code].label} role. If you need it, ask a Super Admin.`}
          action={
            <Button size="sm" nativeButton={false} render={<Link href={user.home} />}>
              Go to my workspace
            </Button>
          }
          className="mt-10"
        />
      )}
    </Frame>
  );
}
