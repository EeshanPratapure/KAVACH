"use client";

import { Check, KeyRound, Minus, MonitorSmartphone, Search, ShieldAlert, UserCog, Users } from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";

import { ApiErrorState } from "@/components/kavach/api-error";
import { FadeIn } from "@/components/kavach/motion";
import { PageHeader } from "@/components/kavach/page-header";
import { SectionCard } from "@/components/kavach/section-card";
import { StatCard } from "@/components/kavach/stat-card";
import { StatusBadge } from "@/components/kavach/status-badge";
import { SimpleSelect } from "@/components/questions/simple-select";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useApi } from "@/hooks/use-api";
import { relativeTime } from "@/lib/format";
import { ROLE_META } from "@/lib/roles";
import { api } from "@/services/api";

import { CardSkeleton } from "./shared";

const ALL = "all";

export function AdminConsole() {
  const { data, error, refresh } = useApi(api.accessOverview);
  const [search, setSearch] = useState("");
  const [role, setRole] = useState(ALL);

  const users = useMemo(() => {
    const q = search.trim().toLowerCase();
    return (data?.users ?? []).filter(
      (u) =>
        (role === ALL || u.role === role) &&
        (!q || u.username.includes(q) || u.full_name.toLowerCase().includes(q) || u.linked.toLowerCase().includes(q)),
    );
  }, [data, search, role]);

  const sessions = data?.users.reduce((n, u) => n + u.active_sessions, 0);

  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        eyebrow="Super Admin"
        title="Administration"
        icon={UserCog}
        description="Accounts, roles and what each role may do. Permissions are enforced by the API on every request."
        actions={
          <Button variant="outline" nativeButton={false} render={<Link href="/settings" />}>
            System status
          </Button>
        }
      />

      {error && !data ? (
        <ApiErrorState error={error} onRetry={() => void refresh()} />
      ) : (
        <>
          <FadeIn className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <StatCard label="Accounts" value={data?.users.length} icon={Users} loading={!data}
              hint={data ? `${data.users.filter((u) => u.is_active).length} active` : undefined} />
            <StatCard label="Roles" value={data?.roles.length} icon={KeyRound} loading={!data} hint="Defined in code, synced on start" />
            <StatCard label="Live sessions" value={sessions} icon={MonitorSmartphone} loading={!data} hint="Signed in right now" />
            <StatCard label="Failed sign-ins" value={data?.failed_logins_24h} icon={ShieldAlert} loading={!data} hint="Last 24 hours" />
          </FadeIn>

          <FadeIn delay={0.05}>
            <SectionCard title="Role permission matrix" description="Each check is enforced on the server. Hiding a menu item is never the only protection."
              bodyClassName="p-0">
              {!data ? (
                <div className="p-5"><CardSkeleton rows={6} /></div>
              ) : (
                <div className="overflow-x-auto">
                  <Table>
                    <TableHeader>
                      <TableRow className="hover:bg-transparent">
                        <TableHead className="min-w-[260px] text-xs">Permission</TableHead>
                        {data.roles.map((r) => {
                          const Icon = ROLE_META[r.code].icon;
                          return (
                            <TableHead key={r.code} className="text-center text-xs">
                              <span className="inline-flex flex-col items-center gap-1 py-1">
                                <Icon className="size-3.5 text-primary" aria-hidden />
                                {ROLE_META[r.code].short}
                              </span>
                            </TableHead>
                          );
                        })}
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {data.permissions.map((p) => (
                        <TableRow key={p.code}>
                          <TableCell className="whitespace-normal">
                            <span className="font-mono text-[11px] text-subtle">{p.code}</span>
                            <p className="text-[13px] text-muted-foreground">{p.description}</p>
                          </TableCell>
                          {data.roles.map((r) => (
                            <TableCell key={r.code} className="text-center">
                              {r.permissions.includes(p.code) ? (
                                <Check className="mx-auto size-4 text-success" aria-label="Allowed" />
                              ) : (
                                <Minus className="mx-auto size-4 text-subtle/50" aria-label="Not allowed" />
                              )}
                            </TableCell>
                          ))}
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
              )}
            </SectionCard>
          </FadeIn>

          <FadeIn delay={0.1}>
            <SectionCard title="Accounts" description="Demo accounts created on first start. Passwords are stored only as scrypt hashes." bodyClassName="p-0">
              <div className="flex flex-col gap-3 border-b border-border p-3 sm:flex-row sm:items-center">
                <div className="relative flex-1">
                  <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-subtle" aria-hidden />
                  <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search name, username or linked record…"
                    aria-label="Search accounts" className="pl-8" />
                </div>
                <div className="sm:w-56">
                  <SimpleSelect ariaLabel="Filter by role" value={role} onChange={setRole}
                    options={[{ value: ALL, label: "All roles" }, ...(data?.roles ?? []).map((r) => ({ value: r.code, label: `${r.name} (${r.users})` }))]} />
                </div>
              </div>
              <div className="overflow-x-auto">
                <Table>
                  <TableHeader>
                    <TableRow className="hover:bg-transparent">
                      <TableHead className="text-xs">User</TableHead>
                      <TableHead className="text-xs">Role</TableHead>
                      <TableHead className="text-xs">Linked to</TableHead>
                      <TableHead className="text-xs">Status</TableHead>
                      <TableHead className="text-right text-xs">Last sign-in</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {!data
                      ? Array.from({ length: 6 }, (_, i) => (
                          <TableRow key={i}><TableCell colSpan={5}><CardSkeleton rows={1} /></TableCell></TableRow>
                        ))
                      : users.map((u) => (
                          <TableRow key={u.id}>
                            <TableCell>
                              <div className="flex flex-col">
                                <span className="text-[13px] text-foreground">{u.full_name}</span>
                                <span className="font-mono text-[11px] text-subtle">@{u.username}</span>
                              </div>
                            </TableCell>
                            <TableCell className="text-xs text-muted-foreground">{u.role_name}</TableCell>
                            <TableCell className="max-w-[220px] truncate text-xs text-muted-foreground">{u.linked}</TableCell>
                            <TableCell>
                              {u.is_active ? (
                                <StatusBadge tone={u.active_sessions ? "success" : "neutral"} dot>
                                  {u.active_sessions ? "Signed in" : "Active"}
                                </StatusBadge>
                              ) : (
                                <StatusBadge tone="danger" dot>Disabled</StatusBadge>
                              )}
                            </TableCell>
                            <TableCell className="text-right text-xs whitespace-nowrap text-subtle">
                              {u.last_login_at ? relativeTime(u.last_login_at) : "Never"}
                            </TableCell>
                          </TableRow>
                        ))}
                  </TableBody>
                </Table>
                {data && users.length === 0 && (
                  <p className="border-t border-border px-5 py-6 text-center text-sm text-muted-foreground">No account matches these filters.</p>
                )}
              </div>
            </SectionCard>
          </FadeIn>
        </>
      )}
    </div>
  );
}
