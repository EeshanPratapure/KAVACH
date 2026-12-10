import type { ReactNode } from "react";

import { AppSidebar, MobileSidebar } from "./app-sidebar";
import { AppProviders } from "./providers";
import { TopBar } from "./top-bar";

/** Sidebar + top bar + scrollable content area shared by every page. */
export function AppShell({ children }: { children: ReactNode }) {
  return (
    <AppProviders>
      <div className="flex min-h-dvh w-full">
        <AppSidebar />
        <MobileSidebar />
        <div className="kv-canvas flex min-w-0 flex-1 flex-col">
          <TopBar />
          <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-8 md:px-8 md:py-10">{children}</main>
        </div>
      </div>
    </AppProviders>
  );
}
