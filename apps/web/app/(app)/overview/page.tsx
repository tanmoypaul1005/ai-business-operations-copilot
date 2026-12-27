"use client";

import { Bot, Coins, FileText, MessageSquare, Plug, Zap } from "lucide-react";
import Link from "next/link";
import { Suspense, useEffect, useState } from "react";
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
    <Suspense fallback={<p className="p-6 text-sm text-zinc-500">Loading…</p>}>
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
  const max = Math.max(1, ...(data?.usage_trend.map((r) => r.tokens) ?? []));

  return (
    <main className="w-full overflow-y-auto p-6">
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <h1 className="mr-auto title">Overview</h1>
        {[["Today", 0], ["7 days", 6], ["30 days", 29]].map(([label, ago]) => (
          <button key={label} className="btn-soft"
            onClick={() => { setFrom(day(ago as number)); setTo(day(0)); }}>{label}</button>
        ))}
        <input type="date" aria-label="From" className="input w-auto!" value={from} max={to} onChange={(e) => e.target.value && setFrom(e.target.value)} />
        <input type="date" aria-label="To" className="input w-auto!" value={to} min={from} onChange={(e) => e.target.value && setTo(e.target.value)} />
      </div>
      {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
      {!data && !error && <p className="text-sm text-zinc-500">Loading…</p>}
      {data && t && (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-3">
            {([
              ["Conversations", t.conversations, MessageSquare], ["Documents", t.documents, FileText], ["Active agents", t.active_agents, Bot],
              ["MCP tool runs", t.mcp_executions, Plug], ["Tokens", (t.input_tokens + t.output_tokens).toLocaleString(), Zap],
              ["Estimated AI cost", `$${t.cost.toFixed(4)}`, Coins],
            ] as const).map(([label, value, Icon]) => (
              <div key={label} className="card flex items-center gap-4">
                <span className="rounded-xl bg-indigo-500/10 p-3 text-indigo-500"><Icon size={20} /></span>
                <div className="min-w-0">
                  <p className="text-xs text-zinc-500">{label}</p>
                  <p className="truncate text-2xl font-semibold tracking-tight">{value}</p>
                </div>
              </div>
            ))}
          </div>
          <section className="card mt-4">
            <h2 className="mb-3 font-medium">Tokens per day</h2>
            {data.usage_trend.length ? (
              <div className="flex h-32 items-end gap-1">
                {data.usage_trend.map((r) => (
                  <div key={r.date} title={`${r.date}: ${r.tokens} tokens, ${r.requests} requests`}
                    className="min-w-1 flex-1 rounded-t-md bg-linear-to-t from-indigo-500 to-violet-400" style={{ height: `${(r.tokens / max) * 100}%` }} />
                ))}
              </div>
            ) : <p className="text-sm text-zinc-500">No AI usage in this period.</p>}
          </section>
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
