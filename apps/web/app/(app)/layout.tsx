"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { api, setOrg } from "@/lib/api";

type Me = { user: { name: string; is_guest: boolean }; organizations: { id: string; name: string }[] };

let joining: Promise<unknown> | null = null;

/** The signed-in user, or a new guest session for a visitor without one. */
async function loadMe(): Promise<Me> {
  try {
    return await api<Me>("/auth/me");
  } catch (e) {
    if ((e as { status?: number }).status !== 401) throw e;
    joining ??= api("/auth/guest", "POST").finally(() => (joining = null));
    await joining;
    return api<Me>("/auth/me");
  }
}

const NAV = [
  ["/overview", "Overview"],
  ["/chat", "AI Chat"],
  ["/documents", "Knowledge Base"],
  ["/agents", "AI Agents"],
  ["/products", "Products"],
  ["/orders", "Orders"],
  ["/customers", "Customers"],
];

export default function AppLayout({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    loadMe()
      .then((data) => {
        setOrg(data.organizations[0]?.id ?? "");
        setMe(data);
      })
      .catch((e) => setError(e.message));
  }, []);

  if (!me) return <p className="m-auto text-sm text-zinc-500">{error || "Loading…"}</p>;

  async function logout() {
    await api("/auth/logout", "POST").catch(() => {});
    setOrg("");
    router.replace("/login");
  }

  return (
    <div className="flex h-dvh flex-col md:flex-row">
      <nav className="flex shrink-0 gap-1 overflow-x-auto border-b border-zinc-200 p-3 text-sm md:w-52 md:flex-col md:border-r md:border-b-0 dark:border-zinc-800">
        <strong className="truncate px-3 py-2">{me.organizations[0]?.name ?? "Copilot"}</strong>
        {NAV.map(([href, label]) => (
          <Link key={href} href={href} aria-current={pathname === href ? "page" : undefined}
            className="rounded-md px-3 py-2 whitespace-nowrap hover:bg-zinc-100 aria-[current=page]:bg-zinc-100 aria-[current=page]:font-medium dark:hover:bg-zinc-800 dark:aria-[current=page]:bg-zinc-800">
            {label}
          </Link>
        ))}
        {me.user.is_guest ? (
          <Link href="/login" className="px-3 py-2 whitespace-nowrap text-zinc-500 md:mt-auto">
            Sign in / Register
          </Link>
        ) : (
          <button onClick={logout} className="px-3 py-2 text-left whitespace-nowrap text-zinc-500 md:mt-auto">
            Sign out ({me.user.name})
          </button>
        )}
      </nav>
      <div className="flex min-h-0 min-w-0 flex-1">{children}</div>
    </div>
  );
}
