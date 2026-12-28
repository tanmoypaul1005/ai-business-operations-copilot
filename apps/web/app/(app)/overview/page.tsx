"use client";

import { Bot, Coins, FileText, MessageSquare, Plug, Zap } from "lucide-react";
import Link from "next/link";
import { Suspense, useEffect, useState } from "react";
import { Chart, fillDays } from "@/components/chart";
import { PageSkeleton } from "@/components/skeleton";
import { api } from "@/lib/api";

type Data = {
  totals: Record<string, number>;
  usage_trend: { date: string; tokens: number; cost: number; requests: number }[];
  by_model: { model: string; tokens: number; cost: number }[];
  agent_performance: { name: string; runs: number; success_rate: number; avg_ms: number }[];
  document_status: Record<string, number>;
  recent_conversations: { id: string; title: string }[];
  recent_activity: { id: string; action: string; detail?: string }[];
};

// local calendar date, not UTC
const day = (ago: number) => new Date(Date.now() - ago * 864e5).toLocaleDateString("en-CA");

// the dates depend on the visitor's clock, so they cannot be prerendered
export default function Overview() {
  return (
    <Suspense fallback={<div className="w-full p-6"><PageSkeleton /></div>}>
      <OverviewView />
    </Suspense>
  );
}

function OverviewView() {
  const [from, setFrom] = useState(() => day(29));
  const [to, setTo] = useState(() => day(0));
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<Data>(`/dashboard?start=${from}&end=${to}&tz=${-new Date().getTimezoneOffset()}`)
      .then((d) => { setData(d); setError(""); })
      .catch((e) => setError(e.message));
  }, [from, to]);

  const t = data?.totals;

  return (
    <main className="w-full overflow-y-auto p-6">
      <div className="mx-auto max-w-7xl">
      <div className="mb-6 flex flex-wrap items-center gap-2">
        <div className="mr-auto">
          <h1 className="title">Overview</h1>
          <p className="mt-1 text-sm text-zinc-500">Your AI and business activity at a glance.</p>
        </div>
        {[["Today", 0], ["7 days", 6], ["30 days", 29]].map(([label, ago]) => (
          <button key={label} className="btn-soft"
            onClick={() => { setFrom(day(ago as number)); setTo(day(0)); }}>{label}</button>
        ))}
        <input type="date" aria-label="From" className="input w-auto!" value={from} max={to} onChange={(e) => e.target.value && setFrom(e.target.value)} />
        <input type="date" aria-label="To" className="input w-auto!" value={to} min={from} onChange={(e) => e.target.value && setTo(e.target.value)} />
      </div>
      {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
      {!data && !error && <PageSkeleton />}
      {data && t && (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-3">
            {([
              ["Conversations", t.conversations, MessageSquare, "from-indigo-500 to-blue-500"], ["Documents", t.documents, FileText, "from-emerald-500 to-teal-500"],
              ["Active agents", t.active_agents, Bot, "from-violet-500 to-fuchsia-500"], ["MCP tool runs", t.mcp_executions, Plug, "from-sky-500 to-cyan-500"],
              ["Tokens", (t.input_tokens + t.output_tokens).toLocaleString(), Zap, "from-amber-500 to-orange-500"],
              ["Estimated AI cost", `$${t.cost.toFixed(4)}`, Coins, "from-rose-500 to-pink-500"],
            ] as const).map(([label, value, Icon, tint]) => (
              <div key={label} className="card flex items-center gap-4 transition hover:-translate-y-0.5 hover:border-indigo-500/40 hover:shadow-lg">
                <span className={`rounded-xl bg-linear-to-br p-3 text-white shadow-md ${tint}`}><Icon size={20} /></span>
                <div className="min-w-0">
                  <p className="text-xs text-zinc-500">{label}</p>
                  <p className="truncate text-2xl font-semibold tracking-tight">{value}</p>
                </div>
              </div>
            ))}
          </div>
          <div className="mt-4">
            <Chart title="Tokens per day" data={fillDays(data.usage_trend, from, to, { tokens: 0, cost: 0, requests: 0 })} x="date" y="tokens"
              total={`${t.input_tokens.toLocaleString()} in · ${t.output_tokens.toLocaleString()} out`} />
          </div>
          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            <List title="Model usage" rows={data.by_model.map((m) => [m.model, `${m.tokens.toLocaleString()} tokens · $${m.cost.toFixed(4)}`])} />
            <List title="Agent performance" rows={data.agent_performance.map((a) => [a.name, `${a.runs} runs · ${Math.round(a.success_rate * 100)}% success · ${(a.avg_ms / 1000).toFixed(1)}s`])} />
            <List title="Document processing" rows={Object.entries(data.document_status).map(([k, v]) => [k, String(v)])} />
            <List title="Recent activity" rows={data.recent_activity.map((a) => [a.action, a.detail ?? ""])} />
            <section className="card">
              <h2 className="mb-2 font-medium">Recent conversations</h2>
              {data.recent_conversations.map((c) => <Link key={c.id} href="/chat" className="block truncate py-1 text-sm link">{c.title}</Link>)}
              {!data.recent_conversations.length && <p className="text-sm text-zinc-500">Nothing yet.</p>}
            </section>
          </div>
        </>
      )}
      </div>
    </main>
  );
}

function List({ title, rows }: { title: string; rows: string[][] }) {
  return (
    <section className="card">
      <h2 className="mb-2 font-medium">{title}</h2>
      {rows.map(([a, b], i) => (
        <p key={i} className="flex justify-between gap-3 py-1 text-sm"><span className="truncate">{a}</span><span className="text-zinc-500">{b}</span></p>
      ))}
      {!rows.length && <p className="text-sm text-zinc-500">Nothing yet.</p>}
    </section>
  );
}
