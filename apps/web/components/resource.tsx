"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { ListSkeleton } from "@/components/skeleton";
import { api } from "@/lib/api";

export type Field = { name: string; label: string; type?: "text" | "number" | "email"; required?: boolean };
type Item = { id: string } & Record<string, unknown>;

/** Searchable, paginated list with create, edit and delete for one REST resource. */
export function Resource({ title, path, fields }: { title: string; path: string; fields: Field[] }) {
  const [items, setItems] = useState<Item[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const [q, setQ] = useState("");
  const [editing, setEditing] = useState<Item | "new" | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(
    () => api<{ items: Item[]; total: number }>(`/${path}?page=${page}&q=${encodeURIComponent(q)}`)
      .then((r) => { setItems(r.items); setTotal(r.total); })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false)),
    [path, page, q],
  );
  useEffect(() => { load(); }, [load]);

  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const body = Object.fromEntries(fields.map((f) => [f.name, f.type === "number" ? Number(form.get(f.name)) : form.get(f.name)]));
    try {
      if (editing === "new") await api(`/${path}`, "POST", body);
      else await api(`/${path}/${editing!.id}`, "PUT", body);
      setEditing(null);
      setError("");
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function remove(id: string) {
    if (!confirm("Delete this record?")) return;
    await api(`/${path}/${id}`, "DELETE").then(load).catch((e) => setError(e.message));
  }

  return (
    <main className="w-full overflow-auto p-6">
      <div className="mb-4 flex gap-2">
        <h1 className="mr-auto title">{title}</h1>
        <input className="input w-56!" placeholder="Search" aria-label="Search" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        <button className="btn" onClick={() => setEditing("new")}>Add</button>
      </div>
      {error && <p role="alert" className="mb-2 text-sm text-red-600">{error}</p>}
      {editing && (
        <form key={editing === "new" ? "new" : editing.id} onSubmit={save} className="card mb-4 grid gap-3 sm:grid-cols-2">
          {fields.map((f) => (
            <label key={f.name} className="text-sm">
              {f.label}
              <input className="input mt-1" name={f.name} type={f.type ?? "text"} required={f.required}
                min={f.type === "number" ? 0 : undefined} step={f.type === "number" ? "any" : undefined}
                defaultValue={editing === "new" ? "" : String(editing[f.name] ?? "")} />
            </label>
          ))}
          <div className="flex gap-3 sm:col-span-2">
            <button className="btn">Save</button>
            <button type="button" className="text-sm link" onClick={() => setEditing(null)}>Cancel</button>
          </div>
        </form>
      )}
      <div className="card overflow-x-auto py-2!">
      <table className="w-full text-left text-sm">
        <thead>
          <tr className="text-zinc-500">{fields.map((f) => <th key={f.name} className="py-2 pr-3 font-normal">{f.label}</th>)}<th /></tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.id} className="border-t border-line transition hover:bg-zinc-500/5">
              {fields.map((f) => <td key={f.name} className="max-w-60 truncate py-2 pr-3">{String(item[f.name] ?? "")}</td>)}
              <td className="text-right whitespace-nowrap">
                <button className="mr-3 link" onClick={() => setEditing(item)}>Edit</button>
                <button className="link" onClick={() => remove(item.id)}>Delete</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {loading && <ListSkeleton />}
      {!loading && !items.length && <p className="py-8 text-center text-sm text-zinc-500">No records yet. Use Add to create one.</p>}
      </div>
      <div className="mt-3 flex gap-3 text-sm">
        <button className="link disabled:opacity-40" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</button>
        <span className="text-zinc-500">{total} total</span>
        <button className="link disabled:opacity-40" disabled={page * 20 >= total} onClick={() => setPage(page + 1)}>Next</button>
      </div>
    </main>
  );
}
