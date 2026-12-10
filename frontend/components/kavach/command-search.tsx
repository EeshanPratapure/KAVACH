"use client";

import { CornerDownLeft, Search } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
import { navItemsForRole, type NavItem } from "@/lib/navigation";
import { cn } from "@/lib/utils";

import { useAuth } from "./auth";

function score(item: NavItem, q: string): number {
  if (!q) return 1;
  const title = item.title.toLowerCase();
  if (title.startsWith(q)) return 3;
  if (title.includes(q)) return 2;
  const haystack = [item.description, ...(item.keywords ?? [])].join(" ").toLowerCase();
  return haystack.includes(q) ? 1 : 0;
}

/** Ctrl/⌘ + K palette that searches and opens KAVACH modules. */
export function CommandSearch() {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const { user } = useAuth();
  const role = user?.role.code;

  const results = useMemo(() => {
    const q = query.trim().toLowerCase();
    // Only offer pages this role may open.
    return (role ? navItemsForRole(role) : []).map((item) => ({ item, s: score(item, q) }))
      .filter((r) => r.s > 0)
      .sort((a, b) => b.s - a.s)
      .map((r) => r.item);
  }, [query, role]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen((o) => !o);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  function onOpenChange(next: boolean) {
    setOpen(next);
    if (!next) {
      setQuery("");
      setActive(0);
    }
  }

  function go(item: NavItem | undefined) {
    if (!item) return;
    onOpenChange(false);
    router.push(item.href);
  }

  function onKeyDown(e: React.KeyboardEvent) {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((i) => Math.min(i + 1, results.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((i) => Math.max(i - 1, 0));
    } else if (e.key === "Enter") {
      e.preventDefault();
      go(results[active]);
    }
  }

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="group hidden h-8 w-56 items-center gap-2 rounded-lg bg-white/[0.03] px-2.5 text-[13px] text-subtle ring-1 ring-border outline-none transition-colors ring-inset hover:bg-white/[0.05] hover:text-muted-foreground focus-visible:ring-2 focus-visible:ring-ring md:flex lg:w-64"
      >
        <Search className="size-3.5" />
        <span>Search modules…</span>
        <kbd className="ml-auto rounded bg-white/[0.06] px-1.5 py-0.5 font-mono text-[10px] text-subtle ring-1 ring-border">
          Ctrl K
        </kbd>
      </button>
      <button
        type="button"
        onClick={() => setOpen(true)}
        aria-label="Search modules"
        className="inline-flex size-8 items-center justify-center rounded-lg text-muted-foreground outline-none hover:bg-white/5 hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring md:hidden"
      >
        <Search className="size-4" />
      </button>

      <Dialog open={open} onOpenChange={onOpenChange}>
        <DialogContent showCloseButton={false} className="top-[18%] translate-y-0 gap-0 p-0 sm:max-w-lg">
          <DialogTitle className="sr-only">Search KAVACH modules</DialogTitle>
          <div className="flex items-center gap-3 border-b border-border px-4">
            <Search className="size-4 shrink-0 text-subtle" />
            <input
              autoFocus
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setActive(0);
              }}
              onKeyDown={onKeyDown}
              placeholder="Search modules, e.g. “trustee” or “offline”"
              className="h-12 w-full bg-transparent text-sm text-foreground outline-none placeholder:text-subtle"
              aria-label="Search modules"
            />
          </div>
          <ul className="max-h-80 overflow-y-auto p-2" role="listbox" aria-label="Results">
            {results.length === 0 && <li className="px-3 py-8 text-center text-sm text-subtle">No matching modules.</li>}
            {results.map((item, i) => {
              const Icon = item.icon;
              return (
                <li key={item.href} role="option" aria-selected={i === active}>
                  <button
                    type="button"
                    onMouseEnter={() => setActive(i)}
                    onClick={() => go(item)}
                    className={cn(
                      "flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left outline-none",
                      i === active ? "bg-white/[0.06]" : "hover:bg-white/[0.03]",
                    )}
                  >
                    <span className="inline-flex size-8 shrink-0 items-center justify-center rounded-lg bg-white/[0.04] text-primary ring-1 ring-border">
                      <Icon className="size-4" strokeWidth={1.8} />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="flex items-center gap-2 text-sm font-medium text-foreground">
                        {item.title}
                        {item.status === "planned" && (
                          <span className="font-mono text-[10px] font-normal text-subtle">Phase {item.phase}</span>
                        )}
                      </span>
                      <span className="block truncate text-xs text-subtle">{item.description}</span>
                    </span>
                    {i === active && <CornerDownLeft className="size-3.5 shrink-0 text-subtle" />}
                  </button>
                </li>
              );
            })}
          </ul>
        </DialogContent>
      </Dialog>
    </>
  );
}
