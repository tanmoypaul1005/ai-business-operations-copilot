"use client";

import { Play, Plus, Trash2, Upload } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Chart } from "@/components/chart";
import { api } from "@/lib/api";
import { useData } from "@/lib/use-data";

type Case = { question: string; expected: string; expected_sources: string[]; expected_tools: string[] };
type Dataset = { id: string; name: string; cases: Case[] };
type Result = Record<string, unknown> & {
  question: string; expected: string; answer?: string; notes?: string; error?: string; score: number; passed: boolean;
  sources?: string[]; tools_called?: string[];
};
type Run = {
  id: string; name: string; target: string; target_name: string; dataset_id: string; status: string; error: string;
  provider: string; model: string; judge_model: string; system_prompt: string; created_at: string;
  cases: Case[]; results: Result[]; averages: Record<string, number>;
};
type Named = { id: string; name: string };
type Models = { providers: { name: string; configured: boolean; models: string[] }[] };

const METRICS: [string, string, "exact" | "judge"][] = [
  ["source_recall", "Source recall", "exact"], ["citation_validity", "Citation validity", "exact"],
  ["tool_accuracy", "Tool accuracy", "exact"], ["task_completion", "Task completion", "exact"],
  ["context_precision", "Context precision", "judge"], ["context_recall", "Context recall", "judge"],
  ["retrieval_relevance", "Retrieval relevance", "judge"], ["faithfulness", "Faithfulness", "judge"],
  ["answer_relevance", "Answer relevance", "judge"], ["correctness", "Correctness", "judge"],
];
const EMPTY: Case = { question: "", expected: "", expected_sources: [], expected_tools: [] };
const pct = (v: unknown) => (typeof v === "number" ? `${Math.round(v * 100)}%` : "–");
const list = (text: string) => text.split(";").map((s) => s.trim()).filter(Boolean);

export default function Evaluations() {
  const datasets = useData<Dataset[]>("/evaluation-datasets");
  const runs = useData<Run[]>("/evaluations");
  const kbs = useData<Named[]>("/knowledge-bases");
  const agents = useData<Named[]>("/agents");
  const models = useData<Models>("/models");
  const [editing, setEditing] = useState<{ id: string; name: string; cases: Case[] } | null>(null);
  const [target, setTarget] = useState("rag");
  const [picked, setPicked] = useState<string[]>([]);
  const [open, setOpen] = useState("");
  const [error, setError] = useState("");

  const running = !!runs.data?.some((r) => r.status === "running");
  const reloadRuns = runs.reload;
  useEffect(() => {
    if (!running) return;
    const timer = setInterval(reloadRuns, 2000);
    return () => clearInterval(timer);
  }, [running, reloadRuns]);

  const attempt = (work: () => Promise<unknown>) => {
    setError("");
    work().catch((e: Error) => setError(e.message));
  };

  function saveDataset(e: FormEvent) {
    e.preventDefault();
    const { id, name, cases } = editing!;
    attempt(async () => {
      await api(`/evaluation-datasets${id ? `/${id}` : ""}`, id ? "PUT" : "POST", { name, cases });
      setEditing(null);
      await datasets.reload();
    });
  }

  function importFile(file: File) {
    const form = new FormData();
    form.set("file", file);
    form.set("name", file.name.replace(/\.(csv|json)$/i, ""));
    attempt(async () => {
      await api("/evaluation-datasets/import", "POST", form);
      await datasets.reload();
    });
  }

  function start(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const [provider, ...model] = String(form.get("model")).split(":");
    attempt(async () => {
      await api("/evaluations", "POST", {
        name: form.get("name"), target, dataset_id: form.get("dataset"), system_prompt: form.get("prompt"),
        [target === "rag" ? "knowledge_base_id" : "agent_id"]: form.get("subject"),
        provider, model: model.join(":"),
      });
      await runs.reload();
    });
  }

  const remove = (path: string, reload: () => Promise<void>) => {
    if (confirm("Delete this?")) attempt(async () => { await api(path, "DELETE"); await reload(); });
  };
  const setCase = (i: number, change: Partial<Case>) =>
    setEditing((d) => d && { ...d, cases: d.cases.map((c, j) => (j === i ? { ...c, ...change } : c)) });

  const compared = picked.map((id) => runs.data?.find((r) => r.id === id)).filter((r): r is Run => !!r);
  const detail = runs.data?.find((r) => r.id === open);
  const history = [...(runs.data ?? [])].reverse().filter((r) => r.status === "completed")
    .map((r, i) => ({ run: `${i + 1}. ${r.name}`, score: r.averages.score ?? 0 }));

  return (
    <main className="w-full overflow-y-auto p-6">
      <div className="mx-auto max-w-7xl space-y-4">
        <div>
          <h1 className="title">Evaluation Center</h1>
          <p className="mt-1 text-sm text-zinc-500">Test your knowledge bases and agents against the same questions, and compare configurations.</p>
        </div>
        {(error || datasets.error || runs.error) && <p role="alert" className="text-sm text-red-600">{error || datasets.error || runs.error}</p>}

        <section className="card">
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <h2 className="mr-auto font-medium">Datasets</h2>
            <label className="btn-soft cursor-pointer" title="CSV columns: question, expected, expected_sources, expected_tools (lists separated by ;)">
              <Upload size={15} /> Import CSV / JSON
              <input type="file" accept=".csv,.json" className="sr-only"
                onChange={(e) => { const f = e.target.files?.[0]; if (f) importFile(f); e.target.value = ""; }} />
            </label>
            <button className="btn" onClick={() => setEditing({ id: "", name: "", cases: [{ ...EMPTY }] })}><Plus size={15} /> New dataset</button>
          </div>
          {datasets.data?.map((d) => (
            <div key={d.id} className="item flex items-center gap-2 text-sm">
              <button className="flex-1 truncate text-left" onClick={() => setEditing(structuredClone(d))}>{d.name} <span className="text-zinc-500">· {d.cases.length} cases</span></button>
              <button className="icon-btn" aria-label={`Delete ${d.name}`} onClick={() => remove(`/evaluation-datasets/${d.id}`, datasets.reload)}><Trash2 size={15} /></button>
            </div>
          ))}
          {datasets.data?.length === 0 && <p className="text-sm text-zinc-500">No datasets yet. Create or import one to start.</p>}

          {editing && (
            <form onSubmit={saveDataset} className="mt-4 space-y-3 border-t border-line pt-4 text-sm">
              <input className="input" placeholder="Dataset name" aria-label="Dataset name" required value={editing.name}
                onChange={(e) => setEditing({ ...editing, name: e.target.value })} />
              {/* keys remount after add/remove so the uncontrolled list inputs show the right case */}
              {editing.cases.map((c, i) => (
                <div key={`${editing.id}-${editing.cases.length}-${i}`} className="grid gap-2 rounded-xl border border-line p-3 sm:grid-cols-2">
                  <input className="input" placeholder="Question" aria-label={`Question ${i + 1}`} required value={c.question} onChange={(e) => setCase(i, { question: e.target.value })} />
                  <input className="input" placeholder="Expected answer" aria-label={`Expected answer ${i + 1}`} value={c.expected} onChange={(e) => setCase(i, { expected: e.target.value })} />
                  <input className="input" placeholder="Expected source files (a.pdf; b.md)" aria-label={`Expected sources ${i + 1}`} defaultValue={c.expected_sources.join("; ")} onChange={(e) => setCase(i, { expected_sources: list(e.target.value) })} />
                  <div className="flex gap-2">
                    <input className="input" placeholder="Expected tools (get_order; calculator)" aria-label={`Expected tools ${i + 1}`} defaultValue={c.expected_tools.join("; ")} onChange={(e) => setCase(i, { expected_tools: list(e.target.value) })} />
                    <button type="button" className="icon-btn" aria-label={`Remove case ${i + 1}`} disabled={editing.cases.length === 1}
                      onClick={() => setEditing({ ...editing, cases: editing.cases.filter((_, j) => j !== i) })}><Trash2 size={15} /></button>
                  </div>
                </div>
              ))}
              <div className="flex gap-2">
                <button type="button" className="btn-soft" disabled={editing.cases.length >= 25} onClick={() => setEditing({ ...editing, cases: [...editing.cases, { ...EMPTY }] })}>Add case</button>
                <button className="btn ml-auto">Save</button>
                <button type="button" className="btn-soft" onClick={() => setEditing(null)}>Cancel</button>
              </div>
            </form>
          )}
        </section>

        <form onSubmit={start} className="card grid gap-3 text-sm sm:grid-cols-2 lg:grid-cols-3">
          <h2 className="font-medium sm:col-span-2 lg:col-span-3">New run</h2>
          <input className="input" name="name" placeholder="Run name" aria-label="Run name" required />
          <select className="input" aria-label="What to test" value={target} onChange={(e) => setTarget(e.target.value)}>
            <option value="rag">Knowledge base (RAG)</option>
            <option value="agent">Agent</option>
          </select>
          <select key={target} className="input" name="subject" aria-label={target === "rag" ? "Knowledge base" : "Agent"} required>
            <option value="">{target === "rag" ? "Choose knowledge base" : "Choose agent"}</option>
            {(target === "rag" ? kbs.data : agents.data)?.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
          </select>
          <select className="input" name="dataset" aria-label="Dataset" required>
            <option value="">Choose dataset</option>
            {datasets.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select>
          <select className="input" name="model" aria-label="Model">
            <option value="">Default model</option>
            {models.data?.providers.filter((p) => p.configured).flatMap((p) => p.models.map((m) => <option key={`${p.name}:${m}`} value={`${p.name}:${m}`}>{m}</option>))}
          </select>
          <button className="btn"><Play size={15} /> Run</button>
          <textarea className="input sm:col-span-2 lg:col-span-3" name="prompt" rows={2} aria-label="Prompt to test"
            placeholder={target === "rag" ? "Optional system prompt to test" : "Optional instructions that replace the agent's own"} />
          <p className="text-xs text-zinc-500 sm:col-span-2 lg:col-span-3">Runs use AI tokens. Agent runs never change data: write actions and MCP tools are simulated.</p>
        </form>

        {history.length > 1 && <Chart title="Average score per completed run" data={history} x="run" y="score" />}

        <section className="card overflow-x-auto text-sm">
          <h2 className="mb-2 font-medium">Runs <span className="text-xs font-normal text-zinc-500">· tick two or more to compare</span></h2>
          <table className="w-full text-left">
            <thead><tr className="text-xs text-zinc-500 uppercase">{["", "Run", "Target", "Model", "Status", "Score", "Pass rate", "Latency", "Cost", ""].map((h, i) => <th key={i} className="py-2 pr-3 font-medium">{h}</th>)}</tr></thead>
            <tbody>
              {runs.data?.map((r) => (
                <tr key={r.id} className="border-t border-line">
                  <td className="py-2 pr-3"><input type="checkbox" aria-label={`Compare ${r.name}`} disabled={r.status !== "completed"} checked={picked.includes(r.id)}
                    onChange={(e) => setPicked((p) => (e.target.checked ? [...p, r.id] : p.filter((id) => id !== r.id)))} /></td>
                  <td className="pr-3"><button className="link" onClick={() => setOpen(open === r.id ? "" : r.id)}>{r.name}</button></td>
                  <td className="pr-3">{r.target_name}</td>
                  <td className="pr-3">{r.model}</td>
                  <td className="pr-3">{r.status === "running" ? `running ${r.results.length}/${r.cases.length}` : r.status}</td>
                  <td className="pr-3">{pct(r.averages.score)}</td>
                  <td className="pr-3">{pct(r.averages.pass_rate)}</td>
                  <td className="pr-3">{r.averages.latency_ms ? `${(r.averages.latency_ms / 1000).toFixed(1)}s` : "–"}</td>
                  <td className="pr-3">{r.averages.total_cost === undefined ? "–" : `$${r.averages.total_cost.toFixed(4)}`}</td>
                  <td><button className="icon-btn" aria-label={`Delete ${r.name}`} onClick={() => remove(`/evaluations/${r.id}`, runs.reload)}><Trash2 size={15} /></button></td>
                </tr>
              ))}
            </tbody>
          </table>
          {runs.data?.length === 0 && <p className="py-4 text-zinc-500">No runs yet.</p>}
        </section>

        {compared.length > 1 && <Compare runs={compared} />}

        {detail && (
          <section className="card space-y-2 text-sm">
            <h2 className="font-medium">{detail.name}: results</h2>
            <p className="text-xs text-zinc-500">Judge: {detail.judge_model || "default"}. Judge scores are a model&apos;s opinion, not ground truth.
              {detail.system_prompt && ` Prompt tested: "${detail.system_prompt.slice(0, 200)}"`}</p>
            {detail.error && <p className="text-red-600">{detail.error}</p>}
            {/* failed cases first */}
            {[...detail.results].sort((a, b) => Number(a.passed) - Number(b.passed)).map((r, i) => (
              <details key={`${detail.id}-${i}`} className="rounded-xl border border-line p-3">
                <summary><span className={r.passed ? "text-emerald-500" : "text-red-500"}>{r.passed ? "Passed" : "Failed"}</span> · {pct(r.score)} · {r.question}</summary>
                <div className="mt-2 space-y-2">
                  {r.error && <p className="text-red-600">{r.error}</p>}
                  {typeof r.faithfulness === "number" && r.faithfulness < 0.5 && <p className="text-amber-500">Possible hallucination: low faithfulness.</p>}
                  {r.expected && <p><b>Expected:</b> {r.expected}</p>}
                  {r.answer && <p className="whitespace-pre-wrap"><b>Answer:</b> {r.answer}</p>}
                  {!!r.sources?.length && <p className="text-zinc-500">Retrieved: {r.sources.join(", ")}</p>}
                  {!!r.tools_called?.length && <p className="text-zinc-500">Tools: {r.tools_called.join(", ")}</p>}
                  <p className="text-zinc-500">{METRICS.filter(([k]) => k in r).map(([k, label, kind]) => `${label} ${pct(r[k])} (${kind})`).join(" · ")}</p>
                  {r.notes && <p className="text-zinc-500">Judge notes: {r.notes}</p>}
                </div>
              </details>
            ))}
          </section>
        )}
      </div>
    </main>
  );
}

/** Metrics side by side. The first ticked run is the baseline for regressions. */
function Compare({ runs }: { runs: Run[] }) {
  const [base, ...others] = runs;
  const passed = new Set(base.results.filter((r) => r.passed).map((r) => r.question));
  const rows = [["score", "Score"], ["pass_rate", "Pass rate"], ...METRICS].filter(([k]) => runs.some((r) => k in r.averages));
  return (
    <section className="card overflow-x-auto text-sm">
      <h2 className="mb-2 font-medium">Comparison <span className="text-xs font-normal text-zinc-500">· baseline: {base.name}</span></h2>
      {new Set(runs.map((r) => r.dataset_id)).size > 1 && <p className="mb-2 text-amber-500">These runs used different datasets, so the numbers are not directly comparable.</p>}
      <table className="w-full text-left">
        <thead><tr className="text-xs text-zinc-500"><th className="py-2">Metric</th>{runs.map((r) => <th key={r.id} className="pr-3">{r.name} ({r.model})</th>)}</tr></thead>
        <tbody>
          {rows.map(([key, label]) => (
            <tr key={key} className="border-t border-line">
              <td className="py-1.5">{label}</td>
              {runs.map((r) => {
                const delta = (r.averages[key] - base.averages[key]) * 100;
                return (
                  <td key={r.id} className="pr-3">{pct(r.averages[key])}
                    {r !== base && Math.abs(delta) >= 0.5 && <span className={delta > 0 ? "ml-1 text-emerald-500" : "ml-1 text-red-500"}>{delta > 0 ? "+" : ""}{Math.round(delta)}</span>}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      {others.map((r) => {
        const regressed = r.results.filter((x) => !x.passed && passed.has(x.question));
        return <p key={r.id} className={`mt-2 ${regressed.length ? "text-red-500" : "text-zinc-500"}`}>
          {r.name}: {regressed.length ? `${regressed.length} regression(s): ${regressed.map((x) => x.question).join("; ")}` : "no regressions"}
        </p>;
      })}
    </section>
  );
}
