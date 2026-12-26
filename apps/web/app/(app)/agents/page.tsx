"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, stream } from "@/lib/api";

type Agent = {
  id: string; name: string; description: string; instructions: string; builtin: boolean; enabled: boolean;
  tools: string[]; knowledge_base_ids: string[]; max_iterations: number; temperature: number;
};
type Tool = { name: string; label: string; requires_approval: boolean; source: string };
type Kb = { id: string; name: string };
type Run = { id: string; status: string; output: string; error: string; steps: unknown[]; pending_approval: unknown };

const EMPTY = { name: "", description: "", instructions: "", tools: [] as string[], knowledge_base_ids: [] as string[] };

export default function Agents() {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [tools, setTools] = useState<Tool[]>([]);
  const [kbs, setKbs] = useState<Kb[]>([]);
  const [selected, setSelected] = useState<Agent | "new" | null>(null);
  const [runs, setRuns] = useState<Run[]>([]);
  const [log, setLog] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const fail = (e: Error) => setError(e.message);
  const load = useCallback(() => api<Agent[]>("/agents").then(setAgents).catch(fail), []);
  const id = selected && selected !== "new" ? selected.id : "";
  const loadRuns = useCallback(
    () => (id ? api<Run[]>(`/executions?target_id=${id}`).then(setRuns).catch(fail) : undefined),
    [id],
  );

  useEffect(() => {
    load();
    api<Tool[]>("/tools").then(setTools).catch(fail);
    api<Kb[]>("/knowledge-bases").then(setKbs).catch(fail);
  }, [load]);
  useEffect(() => { loadRuns(); }, [loadRuns]);

  function select(agent: Agent | "new") {
    setSelected(agent);
    setRuns([]);
    setLog([]);
    setError("");
  }

  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const body = {
      ...(selected === "new" ? {} : selected),
      name: form.get("name"), description: form.get("description"), instructions: form.get("instructions"),
      tools: form.getAll("tools"), knowledge_base_ids: form.getAll("kbs"),
    };
    try {
      const saved = selected === "new" ? await api<Agent>("/agents", "POST", body) : await api<Agent>(`/agents/${id}`, "PUT", body);
      select(saved);
      await load();
    } catch (err) {
      fail(err as Error);
    }
  }

  async function remove() {
    if (!confirm("Delete this agent?")) return;
    await api(`/agents/${id}`, "DELETE").then(() => { setSelected(null); return load(); }).catch(fail);
  }

  async function execute(path: string, body: unknown) {
    setBusy(true);
    setError("");
    setLog([]);
    try {
      await stream(path, body, (event, data) => setLog((all) => [...all, `${event}: ${JSON.stringify(data)}`]));
    } catch (err) {
      fail(err as Error);
    }
    await loadRuns();
    setBusy(false);
  }

  function run(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    execute(`/agents/${id}/run`, { input: new FormData(e.currentTarget).get("input") });
  }

  const current = selected === "new" ? EMPTY : selected;

  return (
    <>
      <aside className="w-48 shrink-0 overflow-y-auto border-r border-zinc-200 p-3 text-sm dark:border-zinc-800">
        <button className="btn mb-3 w-full" disabled={busy} onClick={() => select("new")}>New agent</button>
        {agents.map((a) => (
          <button key={a.id} disabled={busy} onClick={() => select(a)}
            className={`block w-full truncate rounded px-2 py-2 text-left ${a.id === id ? "bg-zinc-100 dark:bg-zinc-800" : ""}`}>
            {a.name}
          </button>
        ))}
      </aside>
      <main className="min-w-0 flex-1 overflow-y-auto p-6">
        {error && <p role="alert" className="mb-2 text-sm text-red-600">{error}</p>}
        {!current && <p className="text-sm text-zinc-500">Select an agent to run or edit it.</p>}
        {current && (
          <div className="max-w-3xl space-y-4">
            {id && (
              <section className="card">
                <form onSubmit={run} className="flex gap-2">
                  <input className="input" name="input" placeholder="Give the agent a task" aria-label="Task" required />
                  <button className="btn" disabled={busy}>{busy ? "Running…" : "Run"}</button>
                </form>
                {log.map((line, i) => <pre key={i} className="mt-1 text-xs whitespace-pre-wrap text-zinc-500">{line}</pre>)}
              </section>
            )}
            <form key={id || "new"} onSubmit={save} className="card flex flex-col gap-3 text-sm">
              <input className="input" name="name" placeholder="Name" defaultValue={current.name} required />
              <input className="input" name="description" placeholder="Description" defaultValue={current.description} />
              <textarea className="input" name="instructions" placeholder="Instructions" rows={5} defaultValue={current.instructions} />
              <fieldset className="flex flex-wrap gap-3">
                <legend className="mb-1 text-zinc-500">Tools</legend>
                {tools.map((t) => (
                  <label key={t.name} title={t.source}>
                    <input type="checkbox" name="tools" value={t.name} defaultChecked={current.tools.includes(t.name)} /> {t.label}
                    {t.requires_approval && " (needs approval)"}
                  </label>
                ))}
              </fieldset>
              <fieldset className="flex flex-wrap gap-3">
                <legend className="mb-1 text-zinc-500">Knowledge bases</legend>
                {kbs.map((k) => (
                  <label key={k.id}><input type="checkbox" name="kbs" value={k.id} defaultChecked={current.knowledge_base_ids.includes(k.id)} /> {k.name}</label>
                ))}
              </fieldset>
              <div className="flex gap-3">
                <button className="btn" disabled={busy}>Save</button>
                {id && !(current as Agent).builtin && <button type="button" className="underline" onClick={remove}>Delete</button>}
              </div>
            </form>
            {runs.map((r) => (
              <details key={r.id} className="card text-sm">
                <summary>{r.status} — {(r.output || r.error).slice(0, 80)}</summary>
                <p className="mt-2 whitespace-pre-wrap">{r.output || r.error}</p>
                <pre className="mt-2 overflow-x-auto text-xs text-zinc-500">{JSON.stringify(r.steps, null, 2)}</pre>
                {r.status === "waiting_approval" && (
                  <div className="mt-2">
                    <pre className="text-xs whitespace-pre-wrap">{JSON.stringify(r.pending_approval, null, 2)}</pre>
                    <button className="btn mr-2" disabled={busy} onClick={() => execute(`/executions/${r.id}/approval`, { approved: true })}>Approve</button>
                    <button className="underline" disabled={busy} onClick={() => execute(`/executions/${r.id}/approval`, { approved: false })}>Reject</button>
                  </div>
                )}
              </details>
            ))}
          </div>
        )}
      </main>
    </>
  );
}
