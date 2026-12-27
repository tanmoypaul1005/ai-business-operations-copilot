"use client";

import { useState } from "react";
import { Runs } from "@/components/runs";
import { api } from "@/lib/api";
import { useData } from "@/lib/use-data";

type Config = Record<string, unknown>;
type Step = { id: string; type: string; name?: string; config: Config };
type Workflow = { id?: string; name: string; description: string; steps: Step[]; enabled: boolean };
type Named = { id: string; name: string };
type Tool = { name: string; label: string; source: string };

const TYPES = ["llm", "knowledge", "tool", "agent", "condition", "approval"];

export default function Workflows() {
  const list = useData<Workflow[]>("/workflows");
  const agents = useData<Named[]>("/agents");
  const kbs = useData<Named[]>("/knowledge-bases");
  const tools = useData<Tool[]>("/tools");
  const [draft, setDraft] = useState<Workflow | null>(null);
  const [error, setError] = useState("");

  const edit = (w: Workflow | null) => { setDraft(w); setError(""); };
  const change = (index: number, step: Step) => setDraft({ ...draft!, steps: draft!.steps.map((s, i) => (i === index ? step : s)) });

  function add(type: string) {
    let n = 1;
    while (draft!.steps.some((s) => s.id === `step_${n}`)) n++;
    setDraft({ ...draft!, steps: [...draft!.steps, { id: `step_${n}`, type, config: {} }] });
  }

  function move(index: number, by: number) {
    const steps = [...draft!.steps];
    [steps[index], steps[index + by]] = [steps[index + by], steps[index]];
    setDraft({ ...draft!, steps });
  }

  async function save() {
    const { id, name, description, steps, enabled } = draft!;
    try {
      // tool arguments are edited as text and parsed here
      const parsed = steps.map((s) => (s.type === "tool" && typeof s.config.arguments === "string"
        ? { ...s, config: { ...s.config, arguments: JSON.parse(s.config.arguments || "{}") } } : s));
      const saved = await api<Workflow>(id ? `/workflows/${id}` : "/workflows", id ? "PUT" : "POST", { name, description, steps: parsed, enabled });
      edit(saved);
      await list.reload();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function remove() {
    if (!confirm("Delete this workflow?")) return;
    try {
      await api(`/workflows/${draft!.id}`, "DELETE");
      edit(null);
      await list.reload();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <>
      <aside className="w-48 shrink-0 overflow-y-auto border-r border-zinc-200 p-3 text-sm dark:border-zinc-800">
        <button className="btn mb-3 w-full" onClick={() => edit({ name: "", description: "", steps: [], enabled: true })}>New workflow</button>
        {list.data?.map((w) => (
          <button key={w.id} onClick={() => edit(w)}
            className={`block w-full truncate rounded px-2 py-2 text-left ${w.id === draft?.id ? "bg-zinc-100 dark:bg-zinc-800" : ""}`}>{w.name}</button>
        ))}
      </aside>
      <main className="min-w-0 flex-1 overflow-y-auto p-6 text-sm">
        {(error || list.error) && <p role="alert" className="mb-2 text-red-600">{error || list.error}</p>}
        {!draft && <p className="text-zinc-500">Select or create a workflow. Steps run from top to bottom.</p>}
        {draft && (
          <div className="max-w-3xl space-y-3">
            <input className="input" placeholder="Workflow name" aria-label="Workflow name" value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} />
            <input className="input" placeholder="Description" aria-label="Description" value={draft.description} onChange={(e) => setDraft({ ...draft, description: e.target.value })} />
            {draft.steps.map((step, index) => {
              const value = (key: string) => {
                const v = step.config[key];
                return typeof v === "object" ? JSON.stringify(v) : String(v ?? "");
              };
              const set = (key: string, v: unknown) => change(index, { ...step, config: { ...step.config, [key]: v } });
              const text = (key: string, label: string) => (
                <textarea className="input" rows={2} placeholder={label} aria-label={label} value={value(key)} onChange={(e) => set(key, e.target.value)} />
              );
              const select = (key: string, label: string, options: [string, string][]) => (
                <select className="input" aria-label={label} value={value(key)} onChange={(e) => set(key, e.target.value)}>
                  <option value="">{label}</option>
                  {options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                </select>
              );
              return (
                <section key={step.id} className="card space-y-2">
                  <div className="flex gap-2">
                    <strong className="mr-auto">{index + 1}. {step.type} <span className="font-normal text-zinc-500">{`{{steps.${step.id}}}`}</span></strong>
                    <button className="underline disabled:opacity-40" disabled={index === 0} onClick={() => move(index, -1)}>Up</button>
                    <button className="underline disabled:opacity-40" disabled={index === draft.steps.length - 1} onClick={() => move(index, 1)}>Down</button>
                    <button className="underline" onClick={() => setDraft({ ...draft, steps: draft.steps.filter((_, i) => i !== index) })}>Remove</button>
                  </div>
                  {step.type === "llm" && <>{text("system", "System instructions")}{text("prompt", "Prompt, e.g. Summarise {{input}}")}</>}
                  {step.type === "agent" && <>{select("agent_id", "Choose agent", agents.data?.map((a) => [a.id, a.name]) ?? [])}{text("prompt", "Prompt, e.g. {{last}}")}</>}
                  {step.type === "knowledge" && (
                    <>
                      <select className="input" aria-label="Knowledge base" value={(step.config.knowledge_base_ids as string[] | undefined)?.[0] ?? ""}
                        onChange={(e) => set("knowledge_base_ids", e.target.value ? [e.target.value] : [])}>
                        <option value="">Choose knowledge base</option>
                        {kbs.data?.map((k) => <option key={k.id} value={k.id}>{k.name}</option>)}
                      </select>
                      {text("query", "Search query, e.g. {{input}}")}
                    </>
                  )}
                  {step.type === "tool" && <>{select("tool", "Choose tool", tools.data?.map((t) => [t.name, `${t.label} (${t.source})`]) ?? [])}{text("arguments", 'Arguments as JSON, e.g. {"query": "{{input}}"}')}</>}
                  {step.type === "approval" && text("message", "Message shown to the approver")}
                  {step.type === "condition" && (
                    <>
                      {text("left", "Value to test (default {{last}})")}
                      {select("operator", "is not empty", [["contains", "contains"], ["equals", "equals"], ["gt", "is greater than"], ["lt", "is less than"]])}
                      {text("right", "Compare with")}
                      {select("on_false", "If false: stop", draft.steps.slice(index + 1).map((s) => [s.id, `If false: jump to ${s.id}`]))}
                    </>
                  )}
                </section>
              );
            })}
            <div className="flex flex-wrap gap-2">
              {TYPES.map((t) => <button key={t} className="rounded-md border border-zinc-300 px-3 py-1 dark:border-zinc-700" onClick={() => add(t)}>+ {t}</button>)}
            </div>
            <div className="flex gap-3">
              <button className="btn" disabled={!draft.name || !draft.steps.length} onClick={save}>Save</button>
              {draft.id && <button className="underline" onClick={remove}>Delete</button>}
            </div>
            {draft.id && <><p className="text-zinc-500">Runs use the last saved version.</p><Runs key={draft.id} kind="workflows" id={draft.id} /></>}
          </div>
        )}
      </main>
    </>
  );
}
