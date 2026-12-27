"use client";

import { useState, type FormEvent } from "react";
import { api } from "@/lib/api";
import { useData } from "@/lib/use-data";

type Connection = {
  id: string; name: string; url: string; enabled: boolean; requires_approval: boolean; has_token: boolean;
  status: string; error: string;
  tools: { name: string; description: string }[];
  resources: { name: string; uri: string }[];
  prompts: { name: string }[];
};
type Execution = { id: string; tool: string; ok: boolean; duration_ms: number; result: string; created_at: string };

export default function Mcp() {
  const list = useData<Connection[]>("/mcp-connections");
  const history = useData<Execution[]>("/mcp-connections/executions");
  const [editing, setEditing] = useState<Connection | "new" | null>(null);
  const [result, setResult] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function act(work: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try {
      await work();
    } catch (e) {
      setError((e as Error).message);
    }
    await Promise.all([list.reload(), history.reload()]);
    setBusy(false);
  }

  const show = (work: () => Promise<{ result: unknown }>) =>
    act(async () => {
      const { result } = await work();
      setResult(typeof result === "string" ? result : JSON.stringify(result, null, 2));
    });

  function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const body = {
      name: form.get("name"), url: form.get("url"), auth_token: form.get("auth_token"),
      enabled: form.has("enabled"), requires_approval: form.has("requires_approval"),
    };
    act(async () => {
      if (editing === "new") await api("/mcp-connections", "POST", body);
      else await api(`/mcp-connections/${editing!.id}`, "PUT", body);
      setEditing(null);
    });
  }

  const current = editing === "new" ? null : editing;

  return (
    <main className="w-full overflow-y-auto p-6 text-sm">
      <div className="max-w-3xl space-y-4">
        <div className="flex">
          <h1 className="mr-auto text-xl font-semibold">MCP integrations</h1>
          <button className="btn" onClick={() => setEditing("new")}>Add server</button>
        </div>
        {(error || list.error) && <p role="alert" className="text-red-600">{error || list.error}</p>}
        {editing && (
          <form key={current?.id ?? "new"} onSubmit={save} className="card flex flex-col gap-2">
            <input className="input" name="name" placeholder="Name" defaultValue={current?.name} required />
            <input className="input" name="url" type="url" placeholder="Streamable HTTP URL" defaultValue={current?.url} required />
            <input className="input" name="auth_token" type="password" autoComplete="off" placeholder={current?.has_token ? "Token saved; leave empty to keep" : "Bearer token (optional)"} />
            <label><input type="checkbox" name="enabled" defaultChecked={current?.enabled ?? true} /> Enabled</label>
            <label><input type="checkbox" name="requires_approval" defaultChecked={current?.requires_approval ?? true} /> Agents need approval to use its tools</label>
            <div className="flex gap-3">
              <button className="btn" disabled={busy}>Save</button>
              <button type="button" className="underline" onClick={() => setEditing(null)}>Cancel</button>
            </div>
          </form>
        )}
        {list.data?.length === 0 && <p className="text-zinc-500">No MCP servers connected.</p>}
        {list.data?.map((c) => (
          <details key={c.id} className="card">
            <summary>{c.name}: {c.status}{!c.enabled && " (disabled)"}</summary>
            <p className="mt-2 break-all text-zinc-500">{c.url}</p>
            {c.error && <p className="text-red-600">{c.error}</p>}
            <div className="my-2 flex gap-3">
              <button className="underline" disabled={busy} onClick={() => act(() => api(`/mcp-connections/${c.id}/refresh`, "POST"))}>Refresh</button>
              <button className="underline" onClick={() => setEditing(c)}>Edit</button>
              <button className="underline" disabled={busy} onClick={() => confirm("Disconnect this server?") && act(() => api(`/mcp-connections/${c.id}`, "DELETE"))}>Delete</button>
            </div>
            {c.tools.map((t) => (
              <form key={t.name} className="mt-2" onSubmit={(e) => {
                e.preventDefault();
                const raw = String(new FormData(e.currentTarget).get("args") || "{}");
                if (confirm(`Run ${t.name} on ${c.name}?`)) show(async () => api(`/mcp-connections/${c.id}/call`, "POST", { tool: t.name, arguments: JSON.parse(raw) }));
              }}>
                <p><strong>{t.name}</strong> <span className="text-zinc-500">{t.description}</span></p>
                <div className="flex gap-2">
                  <input className="input" name="args" placeholder='Arguments as JSON, e.g. {"query": "x"}' aria-label={`${t.name} arguments`} />
                  <button className="btn" disabled={busy}>Run</button>
                </div>
              </form>
            ))}
            {c.resources.map((r) => (
              <button key={r.uri} className="mt-2 block underline" disabled={busy}
                onClick={() => show(() => api(`/mcp-connections/${c.id}/resource`, "POST", { uri: r.uri }))}>Read resource: {r.name}</button>
            ))}
            {c.prompts.map((p) => (
              <button key={p.name} className="mt-2 block underline" disabled={busy}
                onClick={() => show(() => api(`/mcp-connections/${c.id}/prompt`, "POST", { name: p.name }))}>Get prompt: {p.name}</button>
            ))}
          </details>
        ))}
        {result && <pre className="card max-h-80 overflow-auto whitespace-pre-wrap">{result}</pre>}
        {!!history.data?.length && (
          <section className="card">
            <h2 className="mb-2 font-medium">Recent tool runs</h2>
            {history.data.map((h) => (
              <p key={h.id} className="truncate py-1" title={h.result}>
                {new Date(h.created_at).toLocaleString()} · {h.tool} · {h.ok ? "ok" : "failed"} · {h.duration_ms}ms
              </p>
            ))}
          </section>
        )}
      </div>
    </main>
  );
}
