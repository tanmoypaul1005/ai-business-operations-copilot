"use client";

import {
  Bot, Boxes, ChartColumn, FileText, History, LayoutDashboard, Lock, LogIn, LogOut, MessageSquare, Plug, Settings, ShoppingCart,
  Sparkles, Users, Workflow,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { api, setOrg } from "@/lib/api";

type Me = { user: { name: string; is_guest: boolean }; organizations: { id: string; name: string }[]; current: string };

const NAV = [
  ["/overview", "Overview", LayoutDashboard],
  ["/chat", "AI Chat", MessageSquare],
  ["/documents", "Knowledge Base", FileText],
  ["/agents", "AI Agents", Bot],
  ["/traces", "Time Travel", History],
  ["/workflows", "Workflows", Workflow],
  ["/mcp", "MCP", Plug],
  ["/products", "Products", Boxes],
  ["/orders", "Orders", ShoppingCart],
  ["/customers", "Customers", Users],
  ["/analytics", "Analytics", ChartColumn],
  ["/settings", "Settings", Settings],
] as const;

// the API enforces this too; here it only explains why a page is closed
const ACCOUNT_ONLY = ["/workflows", "/mcp", "/settings"];

export default function AppLayout({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<Me>("/auth/me")
      .then((data) => {
        const stored = localStorage.getItem("org");
        const current = data.organizations.find((o) => o.id === stored)?.id;
        if (stored && !current) { // left over from another account
          setOrg("");
          return window.location.reload();
        }
        setMe({ ...data, current: current ?? data.organizations[0]?.id ?? "" });
      })
      .catch((e) => setError(e.message));
  }, []);

  async function logout() {
    await api("/auth/logout", "POST").catch(() => {});
    setOrg("");
    router.replace("/login");
  }

  const guest = !!me?.user.is_guest;
  const locked = guest && ACCOUNT_ONLY.includes(pathname);
  const row = "flex items-center gap-3 rounded-xl px-3 py-2 whitespace-nowrap transition";

  return (
    <div className="flex h-dvh flex-col md:flex-row">
      <nav className="flex shrink-0 items-center gap-1 overflow-x-auto border-b border-line bg-surface p-3 text-sm md:w-60 md:flex-col md:items-stretch md:overflow-y-auto md:border-r md:border-b-0">
        <div className="flex shrink-0 items-center gap-3 px-1 md:mb-4">
          <span className="rounded-xl bg-linear-to-br from-indigo-500 to-violet-600 p-2 text-white shadow-sm shadow-indigo-500/30"><Sparkles size={18} /></span>
          <span className="hidden min-w-0 md:block">
            <strong className="block leading-tight">Copilot</strong>
            <span className="block truncate text-xs text-zinc-500">{me?.organizations.find((o) => o.id === me.current)?.name ?? "Business AI"}</span>
          </span>
        </div>
        {me && me.organizations.length > 1 && (
          <select className="input w-auto! shrink-0 md:mb-2 md:w-full!" aria-label="Organization" value={me.current}
            onChange={(e) => { setOrg(e.target.value); window.location.reload(); }}>
            {me.organizations.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
          </select>
        )}
        {NAV.map(([href, label, Icon]) => (
          <Link key={href} href={href} aria-current={pathname === href ? "page" : undefined}
            className={`${row} text-zinc-500 hover:bg-zinc-500/10 hover:text-foreground aria-[current=page]:bg-indigo-500/10 aria-[current=page]:font-medium aria-[current=page]:text-indigo-700 dark:aria-[current=page]:text-indigo-300`}>
            <Icon size={17} />
            {label}
            {guest && ACCOUNT_ONLY.includes(href) && <Lock size={13} className="ml-auto opacity-60" aria-label="Needs an account" />}
          </Link>
        ))}
        <div className="shrink-0 md:mt-auto md:pt-4">
          {!me ? null : me.user.is_guest ? (
            <Link href="/login" className="btn w-full"><LogIn size={16} /> Sign in / Register</Link>
          ) : (
            <button onClick={logout} className={`${row} w-full text-left text-zinc-500 hover:bg-zinc-500/10 hover:text-foreground`}>
              <LogOut size={17} /> <span className="truncate">Sign out ({me.user.name})</span>
            </button>
          )}
        </div>
      </nav>
      <div className="flex min-h-0 min-w-0 flex-1">
        {error && <p role="alert" className="p-3 text-sm text-red-600">{error}</p>}
        {locked && (
          <div className="card m-auto max-w-sm text-center">
            <Lock className="mx-auto mb-3 text-indigo-500" />
            <h1 className="title">Sign in to continue</h1>
            <p className="my-3 text-sm text-zinc-500">This feature needs a free account. Your guest data stays with you when you register.</p>
            <Link href="/login" className="btn">Sign in / Register</Link>
          </div>
        )}
        {/* the page stays rendered (only hidden) so Next.js can validate navigation to it */}
        <div className={locked ? "hidden" : "contents"}>{children}</div>
      </div>
    </div>
  );
}
