"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { api, setOrg } from "@/lib/api";

type Me = { user: { name: string }; organizations: { id: string; name: string }[] };

export default function AppLayout({ children }: { children: ReactNode }) {
  const router = useRouter();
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
    <div className="flex h-dvh flex-col">
      <header className="flex items-center gap-4 border-b border-zinc-200 px-4 py-3 text-sm dark:border-zinc-800">
        <strong>{me.organizations[0]?.name ?? "Copilot"}</strong>
        <Link href="/chat">Chat</Link>
        <Link href="/documents">Documents</Link>
        <span className="ml-auto text-zinc-500">{me.user.name}</span>
        <button onClick={logout} className="underline">Sign out</button>
      </header>
      <div className="flex min-h-0 flex-1">{children}</div>
    </div>
  );
}
