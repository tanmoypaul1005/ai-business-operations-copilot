"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api } from "@/lib/api";

const STATUSES = ["pending", "processing", "shipped", "delivered", "cancelled"];
type Order = { id: string; number: string; customer_name: string; status: string; total: number; items: { name: string; quantity: number }[] };
type Customer = { id: string; name: string };
type Product = { sku: string; name: string };

export default function Orders() {
  const [orders, setOrders] = useState<Order[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [error, setError] = useState("");

  const fail = (e: Error) => setError(e.message);
  const load = useCallback(
    () => api<{ items: Order[]; total: number }>(`/orders?page=${page}&status=${status}&q=${encodeURIComponent(q)}`)
      .then((r) => { setOrders(r.items); setTotal(r.total); })
      .catch(fail),
    [page, status, q],
  );
  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    api<{ items: Customer[] }>("/customers?size=100").then((r) => setCustomers(r.items)).catch(fail);
    api<{ items: Product[] }>("/products?size=100").then((r) => setProducts(r.items)).catch(fail);
  }, []);

  const change = (promise: Promise<unknown>) => promise.then(() => { setError(""); return load(); }).catch(fail);

  async function create(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const data = new FormData(form);
    await change(api("/orders", "POST", {
      customer_id: data.get("customer_id"),
      items: [{ sku: data.get("sku"), quantity: Number(data.get("quantity")) }],
    }).then(() => form.reset()));
  }

  return (
    <main className="w-full overflow-auto p-6">
      <div className="mb-4 flex flex-wrap gap-2">
        <h1 className="mr-auto text-xl font-semibold">Orders</h1>
        <input className="input w-56!" placeholder="Search" aria-label="Search" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        <select className="input w-40!" aria-label="Status filter" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
          <option value="">All statuses</option>
          {STATUSES.map((s) => <option key={s}>{s}</option>)}
        </select>
      </div>
      <form onSubmit={create} className="card mb-4 flex flex-wrap gap-2">
        <select className="input w-48!" name="customer_id" aria-label="Customer" required defaultValue="">
          <option value="" disabled>Customer</option>
          {customers.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
        <select className="input w-48!" name="sku" aria-label="Product" required defaultValue="">
          <option value="" disabled>Product</option>
          {products.map((p) => <option key={p.sku} value={p.sku}>{p.name}</option>)}
        </select>
        <input className="input w-24!" name="quantity" type="number" min={1} defaultValue={1} aria-label="Quantity" required />
        <button className="btn">Create order</button>
      </form>
      {error && <p role="alert" className="mb-2 text-sm text-red-600">{error}</p>}
      {orders.map((o) => (
        <div key={o.id} className="flex flex-wrap items-center gap-3 border-t border-zinc-200 py-2 text-sm dark:border-zinc-800">
          <strong>{o.number}</strong>
          <span>{o.customer_name}</span>
          <span className="text-zinc-500">{o.items.map((i) => `${i.quantity}× ${i.name}`).join(", ")}</span>
          <span className="ml-auto">{o.total.toFixed(2)}</span>
          <select className="input w-36!" aria-label={`Status of ${o.number}`} value={o.status}
            onChange={(e) => change(api(`/orders/${o.id}`, "PATCH", { status: e.target.value }))}>
            {STATUSES.map((s) => <option key={s}>{s}</option>)}
          </select>
          <button className="underline" onClick={() => confirm("Delete this order?") && change(api(`/orders/${o.id}`, "DELETE"))}>Delete</button>
        </div>
      ))}
      {!orders.length && <p className="py-4 text-sm text-zinc-500">No orders.</p>}
      <div className="mt-3 flex gap-3 text-sm">
        <button className="underline disabled:opacity-40" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</button>
        <span className="text-zinc-500">{total} total</span>
        <button className="underline disabled:opacity-40" disabled={page * 20 >= total} onClick={() => setPage(page + 1)}>Next</button>
      </div>
    </main>
  );
}
