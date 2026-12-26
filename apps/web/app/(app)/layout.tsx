"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { api, setOrg } from "@/lib/api";

type Me = { user: { name: string }; organizations: { id: string; name: string }[] };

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
    api<Me>("/auth/me")
      .then((data) => {
        setOrg(data.organizations[0]?.id ?? "");
        setMe(data);
      })
      .catch((e) => (e.status === 401 ? router.replace("/login") : setError(e.message)));
  }, [router]);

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
        <button onClick={logout} className="px-3 py-2 text-left whitespace-nowrap text-zinc-500 md:mt-auto">
          Sign out ({me.user.name})
        </button>
      </nav>
      <div className="flex min-h-0 min-w-0 flex-1">{children}</div>
    </div>
  );
}
