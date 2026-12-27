"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Runs } from "@/components/runs";
import { api } from "@/lib/api";
import { useData } from "@/lib/use-data";

type Agent = {
  id: string; name: string; description: string; instructions: string; builtin: boolean; enabled: boolean;
  tools: string[]; knowledge_base_ids: string[]; max_iterations: number; temperature: number;
};
type Tool = { name: string; label: string; requires_approval: boolean; source: string };
type Kb = { id: string; name: string };

const EMPTY = { name: "", description: "", instructions: "", tools: [] as string[], knowledge_base_ids: [] as string[] };

export default function Agents() {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [tools, setTools] = useState<Tool[]>([]);
  const [kbs, setKbs] = useState<Kb[]>([]);
  const [selected, setSelected] = useState<Agent | "new" | null>(null);
  const [error, setError] = useState("");

  const guest = !!useData<{ user: { is_guest: boolean } }>("/auth/me").data?.user.is_guest;
  const fail = (e: Error) => setError(e.message);
  const load = useCallback(() => api<Agent[]>("/agents").then(setAgents).catch(fail), []);
  const id = selected && selected !== "new" ? selected.id : "";

  useEffect(() => {
    load();
    api<Tool[]>("/tools").then(setTools).catch(fail);
    api<Kb[]>("/knowledge-bases").then(setKbs).catch(fail);
  }, [load]);

  function select(agent: Agent | "new") {
    setSelected(agent);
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

  const current = selected === "new" ? EMPTY : selected;

  return (
    <>
      <aside className="w-48 shrink-0 overflow-y-auto border-r border-line bg-surface p-3 text-sm">
        {!guest && <button className="btn mb-3 w-full" onClick={() => select("new")}>New agent</button>}
        {agents.map((a) => (
          <button key={a.id} onClick={() => select(a)}
            className={`item block w-full truncate text-left ${a.id === id ? "item-active" : ""}`}>
            {a.name}
          </button>
        ))}
      </aside>
      <main className="min-w-0 flex-1 overflow-y-auto p-6">
        {error && <p role="alert" className="mb-2 text-sm text-red-600">{error}</p>}
        {!current && <p className="text-sm text-zinc-500">Select an agent to run or edit it.</p>}
        {current && (
          <div className="max-w-3xl space-y-4">
            {id && <Runs key={id} kind="agents" id={id} />}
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
              {guest && <p className="text-zinc-500">Sign in to create or change agents.</p>}
              <div className={guest ? "hidden" : "flex gap-3"}>
                <button className="btn">Save</button>
                {id && !(current as Agent).builtin && <button type="button" className="link" onClick={remove}>Delete</button>}
              </div>
            </form>
          </div>
        )}
      </main>
    </>
  );
}
