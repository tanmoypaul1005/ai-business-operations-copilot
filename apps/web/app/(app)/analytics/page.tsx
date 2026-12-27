"use client";

import { Suspense, useState } from "react";
import { Chart, fillDays } from "@/components/chart";
import { PageSkeleton } from "@/components/skeleton";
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
    <Suspense fallback={<div className="w-full p-6"><PageSkeleton cards={4} /></div>}>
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
  const trend = fillDays(u?.usage_trend ?? [], day(days - 1), day(0), { tokens: 0, cost: 0, requests: 0 });

  return (
    <main className="w-full overflow-y-auto p-6">
      <div className="mb-4 flex items-center gap-2">
        <h1 className="mr-auto title">Analytics</h1>
        <select className="input w-auto!" aria-label="Period" value={days} onChange={(e) => setDays(Number(e.target.value))}>
          <option value={7}>Last 7 days</option><option value={30}>Last 30 days</option><option value={90}>Last 90 days</option>
        </select>
      </div>
      {(business.error || usage.error) && <p role="alert" className="text-sm text-red-600">{business.error || usage.error}</p>}
      {(!b || !u) && !business.error && !usage.error && <PageSkeleton cards={4} />}
      {b && (
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          {[["Revenue", b.revenue.toLocaleString()], ["Orders", b.orders], ["Average order", b.average_order_value], ["Customers", b.customers]].map(([label, value]) => (
            <div key={label} className="card"><p className="text-xs text-zinc-500">{label}</p><p className="text-2xl font-semibold">{value}</p></div>
          ))}
        </div>
      )}
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        {b && <Chart title="Revenue per day" data={fillDays(b.daily, day(days - 1), day(0), { revenue: 0, orders: 0 })} x="date" y="revenue" />}
        {b && <Chart title="Top products by revenue" data={b.top_products} x="name" y="revenue" />}
        {u && <Chart title="AI requests per day" data={trend} x="date" y="requests" />}
        {u && <Chart title="Estimated AI cost per day (USD)" data={trend} x="date" y="cost" />}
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
