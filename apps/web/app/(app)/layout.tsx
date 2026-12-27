"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { api, setOrg } from "@/lib/api";

type Me = { user: { name: string; is_guest: boolean }; organizations: { id: string; name: string }[]; current: string };

const NAV = [
  ["/overview", "Overview"],
  ["/chat", "AI Chat"],
  ["/documents", "Knowledge Base"],
  ["/agents", "AI Agents"],
  ["/workflows", "Workflows"],
  ["/mcp", "MCP"],
  ["/products", "Products"],
  ["/orders", "Orders"],
  ["/customers", "Customers"],
  ["/analytics", "Analytics"],
  ["/settings", "Settings"],
];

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

  return (
    <div className="flex h-dvh flex-col md:flex-row">
      <nav className="flex shrink-0 gap-1 overflow-x-auto border-b border-zinc-200 p-3 text-sm md:w-52 md:flex-col md:border-r md:border-b-0 dark:border-zinc-800">
        {me && me.organizations.length > 1 ? (
          <select className="input w-auto! shrink-0" aria-label="Organization" value={me.current}
            onChange={(e) => { setOrg(e.target.value); window.location.reload(); }}>
            {me.organizations.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
          </select>
        ) : (
          <strong className="truncate px-3 py-2">{me?.organizations[0]?.name ?? "Copilot"}</strong>
        )}
        {NAV.map(([href, label]) => (
          <Link key={href} href={href} aria-current={pathname === href ? "page" : undefined}
            className="rounded-md px-3 py-2 whitespace-nowrap hover:bg-zinc-100 aria-[current=page]:bg-zinc-100 aria-[current=page]:font-medium dark:hover:bg-zinc-800 dark:aria-[current=page]:bg-zinc-800">
            {label}
          </Link>
        ))}
        {!me ? null : me.user.is_guest ? (
          <Link href="/login" className="px-3 py-2 whitespace-nowrap text-zinc-500 md:mt-auto">
            Sign in / Register
          </Link>
        ) : (
          <button onClick={logout} className="px-3 py-2 text-left whitespace-nowrap text-zinc-500 md:mt-auto">
            Sign out ({me.user.name})
          </button>
        )}
      </nav>
      <div className="flex min-h-0 min-w-0 flex-1">
        {error && <p role="alert" className="p-3 text-sm text-red-600">{error}</p>}
        {children}
      </div>
    </div>
  );
}
