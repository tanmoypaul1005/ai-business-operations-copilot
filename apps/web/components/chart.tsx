"use client";

import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

const short = new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 4 });
const DATE = /^\d{4}-\d{2}-\d{2}$/;
const label = (v: string) => (DATE.test(v) ? new Date(`${v}T00:00:00Z`).toLocaleDateString("en", { month: "short", day: "numeric", timeZone: "UTC" }) : v);

/** One row for every day from `from` to `to`, so days without data show as gaps instead of vanishing. */
export function fillDays<T extends { date: string }>(rows: T[], from: string, to: string, empty: Omit<T, "date">): T[] {
  const byDate = new Map(rows.map((r) => [r.date, r]));
  const out: T[] = [];
  for (let t = Date.parse(from); t <= Date.parse(to) && out.length <= 366; t += 864e5) {
    const date = new Date(t).toISOString().slice(0, 10);
    out.push(byDate.get(date) ?? ({ ...empty, date } as T));
  }
  return out;
}

export function Chart({ title, data, x, y, total }: { title: string; data: object[]; x: string; y: string; total?: string }) {
  const empty = !data.some((row) => Number((row as Record<string, unknown>)[y]) > 0);
  const gradient = `fill-${y}`;
  return (
    <section className="card">
      <div className="mb-4 flex items-baseline justify-between gap-3">
        <h2 className="font-medium">{title}</h2>
        {total && <span className="text-sm text-zinc-500">{total}</span>}
      </div>
      {empty ? <p className="flex h-56 items-center justify-center text-sm text-zinc-500">No data in this period.</p> : (
        <ResponsiveContainer width="100%" height={224}>
          <BarChart data={data} margin={{ top: 4, right: 4, left: 0, bottom: 0 }}>
            <defs>
              <linearGradient id={gradient} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#8b5cf6" />
                <stop offset="100%" stopColor="#6366f1" />
              </linearGradient>
            </defs>
            <CartesianGrid vertical={false} stroke="var(--line)" />
            <XAxis dataKey={x} tickFormatter={label} tick={{ fontSize: 11, fill: "#71717a" }} tickLine={false} axisLine={false} minTickGap={16} />
            <YAxis tickFormatter={(v) => short.format(v)} tick={{ fontSize: 11, fill: "#71717a" }} tickLine={false} axisLine={false} width={48} />
            <Tooltip cursor={{ fill: "#6366f1", opacity: 0.08 }} labelFormatter={(v) => label(String(v))}
              contentStyle={{ background: "var(--surface)", border: "1px solid var(--line)", borderRadius: 12, fontSize: 12 }} />
            <Bar dataKey={y} fill={`url(#${gradient})`} maxBarSize={36} radius={[6, 6, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      )}
    </section>
  );
}
