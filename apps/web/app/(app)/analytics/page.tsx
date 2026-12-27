"use client";

import { Suspense, useState } from "react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useData } from "@/lib/use-data";

type Business = {
  revenue: number; orders: number; average_order_value: number; customers: number;
  daily: { date: string; revenue: number; orders: number }[];
  top_products: { name: string; revenue: number }[];
  by_status: Record<string, number>;
  low_stock: { sku: string; name: string; stock: number }[];
};
type Usage = {
  usage_trend: { date: string; tokens: number; cost: number; requests: number }[];
  by_model: { model: string; tokens: number; cost: number }[];
};

// local calendar date, not UTC
const day = (ago: number) => new Date(Date.now() - ago * 864e5).toLocaleDateString("en-CA");

// the dates depend on the visitor's clock, so they cannot be prerendered
export default function Analytics() {
  return (
    <Suspense fallback={<p className="p-6 text-sm text-zinc-500">Loading…</p>}>
      <AnalyticsView />
    </Suspense>
  );
}

function AnalyticsView() {
  const [days, setDays] = useState(30);
  const business = useData<Business>(`/analytics/business?days=${days}`);
  const usage = useData<Usage>(`/dashboard?start=${day(days - 1)}&end=${day(0)}&tz=${-new Date().getTimezoneOffset()}`);
  const b = business.data;
  const u = usage.data;

  return (
    <main className="w-full overflow-y-auto p-6">
      <div className="mb-4 flex items-center gap-2">
        <h1 className="mr-auto text-xl font-semibold">Analytics</h1>
        <select className="input w-auto!" aria-label="Period" value={days} onChange={(e) => setDays(Number(e.target.value))}>
          <option value={7}>Last 7 days</option><option value={30}>Last 30 days</option><option value={90}>Last 90 days</option>
        </select>
      </div>
      {(business.error || usage.error) && <p role="alert" className="text-sm text-red-600">{business.error || usage.error}</p>}
      {b && (
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          {[["Revenue", b.revenue.toLocaleString()], ["Orders", b.orders], ["Average order", b.average_order_value], ["Customers", b.customers]].map(([label, value]) => (
            <div key={label} className="card"><p className="text-xs text-zinc-500">{label}</p><p className="text-2xl font-semibold">{value}</p></div>
          ))}
        </div>
      )}
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        {b && <Chart title="Revenue per day" data={b.daily} x="date" y="revenue" />}
        {b && <Chart title="Top products by revenue" data={b.top_products} x="name" y="revenue" />}
        {u && <Chart title="AI requests per day" data={u.usage_trend} x="date" y="requests" />}
        {u && <Chart title="Estimated AI cost per day (USD)" data={u.usage_trend} x="date" y="cost" />}
        {u && <Chart title="Tokens by model" data={u.by_model} x="model" y="tokens" />}
        {b && <Chart title="Orders by status" data={Object.entries(b.by_status).map(([status, count]) => ({ status, count }))} x="status" y="count" />}
        {b && (
          <section className="card text-sm">
            <h2 className="mb-2 font-medium">Low stock</h2>
            {b.low_stock.map((p) => <p key={p.sku} className="flex justify-between py-1"><span>{p.name}</span><span className="text-zinc-500">{p.stock} left</span></p>)}
            {!b.low_stock.length && <p className="text-zinc-500">Nothing is running low.</p>}
          </section>
        )}
      </div>
    </main>
  );
}

function Chart({ title, data, x, y }: { title: string; data: object[]; x: string; y: string }) {
  return (
    <section className="card">
      <h2 className="mb-2 text-sm font-medium">{title}</h2>
      {data.length ? (
        <ResponsiveContainer width="100%" height={200}>
          <BarChart data={data}>
            <XAxis dataKey={x} tick={{ fontSize: 11 }} />
            <YAxis tick={{ fontSize: 11 }} width={45} />
            <Tooltip cursor={{ opacity: 0.1 }} contentStyle={{ background: "var(--background)", color: "var(--foreground)" }} />
            <Bar dataKey={y} fill="#6366f1" radius={[3, 3, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      ) : <p className="text-sm text-zinc-500">No data in this period.</p>}
    </section>
  );
}
