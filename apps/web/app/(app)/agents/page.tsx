"use client";

import { Bot, Plus } from "lucide-react";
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
      <aside className="w-56 shrink-0 space-y-1 overflow-y-auto border-r border-line bg-surface/70 p-3 text-sm">
        {!guest && <button className="btn mb-3 w-full" onClick={() => select("new")}><Plus size={16} /> New agent</button>}
        {agents.map((a) => (
          <button key={a.id} onClick={() => select(a)}
            title={a.name} className={`item flex w-full items-center gap-2.5 text-left ${a.id === id ? "item-active" : ""}`}>
            <Bot size={16} className="shrink-0 text-indigo-500" />
            <span className="truncate">{a.name}</span>
          </button>
        ))}
      </aside>
      <main className="min-w-0 flex-1 overflow-y-auto p-6">
        {error && <p role="alert" className="mb-2 text-sm text-red-600">{error}</p>}
        {!current && (
          <div className="mx-auto max-w-5xl">
            <h1 className="title">AI Agents</h1>
            <p className="mt-1 mb-6 text-sm text-zinc-500">Pick an agent to run it{guest ? "" : " or edit it"}.</p>
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {agents.map((a) => (
                <button key={a.id} onClick={() => select(a)} className="card flex flex-col items-start text-left transition hover:-translate-y-0.5 hover:border-indigo-500/50 hover:shadow-lg">
                  <span className="mb-4 rounded-xl bg-linear-to-br from-violet-500 to-fuchsia-500 p-3 text-white shadow-md"><Bot size={20} /></span>
                  <span className="font-medium">{a.name}</span>
                  <span className="mt-1 line-clamp-3 text-sm text-zinc-500">{a.description}</span>
                  <span className="mt-4 rounded-full bg-indigo-500/10 px-2.5 py-1 text-xs text-indigo-600 dark:text-indigo-300">{a.tools.length} tools</span>
                </button>
              ))}
            </div>
          </div>
        )}
        {current && (
          <div className="mx-auto max-w-3xl space-y-4">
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
