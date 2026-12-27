"use client";

import { Bot, GitFork, ShieldCheck, Wrench } from "lucide-react";
import { useState, type FormEvent } from "react";
import { ListSkeleton } from "@/components/skeleton";
import { api, stream } from "@/lib/api";
import { useData } from "@/lib/use-data";

type Step = {
  type: string; n?: number; inherited?: boolean; name?: string; model?: string; result?: string; ok?: boolean;
  args?: unknown; tool_calls?: { name: string; args: unknown }[]; approved?: boolean;
  input_tokens?: number; output_tokens?: number; cost?: number; latency_ms?: number;
};
type Run = {
  id: string; kind: string; target_id: string; target_name: string; status: string; input: string; output: string;
  error: string; parent_id: string; fork_step: number; overrides: Record<string, string>; steps: Step[];
  input_tokens: number; output_tokens: number; cost: number; duration_ms: number; created_at: string;
  pending_approval: unknown;
};
type Agent = { id: string; name: string; instructions: string };
type Models = { providers: { name: string; configured: boolean; models: string[] }[] };

const DEMO_TASK = "What is in order DEMO-1001 and is there enough stock to send one more of the same?";

export default function Traces() {
  const runs = useData<Run[]>("/executions?kind=agent");
  const agents = useData<Agent[]>("/agents");
  const models = useData<Models>("/models");
  const [selected, setSelected] = useState("");
  const [other, setOther] = useState("");
  const [forking, setForking] = useState<number | null>(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  const run = runs.data?.find((r) => r.id === selected);
  const compare = runs.data?.find((r) => r.id === other);
  const agent = agents.data?.find((a) => a.id === run?.target_id);

  /** Streams a run to its end, then shows it next to the run it came from. */
  async function execute(label: string, path: string, body: unknown, from = "") {
    setBusy(label);
    setError("");
    let id = "";
    try {
      await stream(path, body, (event, data) => {
        if (event === "start") id = data.execution_id;
        if (event === "error") setError(data.message);
      });
    } catch (e) {
      setError((e as Error).message);
    }
    await runs.reload();
    if (id) {
      setSelected(id);
      setOther(from);
      setForking(null);
    }
    setBusy("");
  }

  async function demo() {
    setBusy("Running the demo…");
    try {
      await api("/demo/sample-data", "POST");
      const orderAgent = (await api<Agent[]>("/agents")).find((a) => a.name.startsWith("Order"));
      if (!orderAgent) throw new Error("The Order Management Agent was deleted");
      await execute("Running the demo…", `/agents/${orderAgent.id}/run`, { input: DEMO_TASK });
    } catch (e) {
      setError((e as Error).message);
      setBusy("");
    }
  }

  function fork(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const [provider, ...model] = String(form.get("model")).split(":");
    const instructions = String(form.get("instructions"));
    execute("Replaying…", `/executions/${run!.id}/fork`, {
      step: forking, provider, model: model.join(":"),
      // unchanged instructions keep the recorded prompt exactly
      instructions: instructions === (run!.overrides.instructions ?? agent?.instructions ?? "") ? null : instructions,
    }, run!.id);
  }

  return (
    <>
      <aside className="hidden w-64 shrink-0 flex-col gap-2 overflow-y-auto border-r border-line p-3 text-sm md:flex">
        <button className="btn" disabled={!!busy} onClick={demo}>Try a demo run</button>
        {!runs.data && !runs.error && <ListSkeleton />}
        {runs.data?.map((r) => (
          <button key={r.id} disabled={!!busy} onClick={() => { setSelected(r.id); setOther(""); setForking(null); }}
            className={`item text-left ${r.id === selected ? "item-active" : ""}`}>
            <span className="flex items-center gap-1.5">{r.parent_id && <GitFork size={13} />}<span className="truncate">{r.input}</span></span>
            <span className="block text-xs text-zinc-500">{r.status} · {new Date(r.created_at).toLocaleString()}</span>
          </button>
        ))}
      </aside>
      <main className="min-w-0 flex-1 overflow-y-auto p-6 text-sm">
        <div className="mb-4 flex flex-wrap items-center gap-2">
          <h1 className="title mr-auto">Time Travel</h1>
          <select className="input w-64! md:hidden" aria-label="Run" value={selected} onChange={(e) => { setSelected(e.target.value); setOther(""); }}>
            <option value="">Choose a run</option>
            {runs.data?.map((r) => <option key={r.id} value={r.id}>{r.input.slice(0, 50)}</option>)}
          </select>
          {run && (
            <select className="input w-64!" aria-label="Compare with" value={other} onChange={(e) => setOther(e.target.value)}>
              <option value="">Compare with…</option>
              {runs.data?.filter((r) => r.id !== run.id && r.target_id === run.target_id).map((r) => (
                <option key={r.id} value={r.id}>{r.parent_id ? "Fork: " : ""}{r.input.slice(0, 40)} ({new Date(r.created_at).toLocaleTimeString()})</option>
              ))}
            </select>
          )}
        </div>
        {busy && <p role="status" className="mb-3 animate-pulse text-zinc-500">{busy}</p>}
        {(error || runs.error) && <p role="alert" className="mb-3 text-red-600">{error || runs.error}</p>}
        {!run && (
          <div className="card space-y-3 text-center">
            <p>See every step an agent took, then go back to any model call and try a different prompt or model.</p>
            <button className="btn" disabled={!!busy} onClick={demo}>Try a demo run</button>
            <p className="text-xs text-zinc-500">The demo adds one labelled sample order (DEMO-1001) to your workspace and asks the Order Management Agent about it.</p>
          </div>
        )}
        {run && (
          <div className={`grid gap-4 ${compare ? "xl:grid-cols-2" : "max-w-3xl"}`}>
            <Timeline run={run} onFork={(i) => setForking(i)} forkAt={forking} busy={!!busy}
              approve={(approved) => execute("Continuing…", `/executions/${run.id}/approval`, { approved }, other)}>
              <form onSubmit={fork} className="mt-3 space-y-2 border-t border-line pt-3">
                <label className="block">Instructions
                  <textarea className="input mt-1" name="instructions" rows={4} defaultValue={run.overrides.instructions ?? agent?.instructions ?? ""} />
                </label>
                <select className="input" name="model" aria-label="Model">
                  <option value="">Agent&apos;s model</option>
                  {models.data?.providers.filter((p) => p.configured).flatMap((p) => p.models.map((m) => <option key={`${p.name}:${m}`} value={`${p.name}:${m}`}>{m}</option>))}
                </select>
                <div className="flex gap-3">
                  <button className="btn" disabled={!!busy}>Run from here</button>
                  <button type="button" className="link" onClick={() => setForking(null)}>Cancel</button>
                </div>
              </form>
            </Timeline>
            {compare && <Timeline run={compare} busy={!!busy} />}
          </div>
        )}
      </main>
    </>
  );
}

function Timeline({ run, onFork, forkAt, busy, approve, children }: {
  run: Run; onFork?: (index: number) => void; forkAt?: number | null; busy: boolean;
  approve?: (approved: boolean) => void; children?: React.ReactNode;
}) {
  return (
    <section className="min-w-0 space-y-3">
      <div className="card">
        <p className="font-medium">{run.parent_id ? `Fork from model call ${run.fork_step}` : "Original run"} · {run.status}</p>
        <p className="mt-1 text-zinc-500">{run.input}</p>
        <p className="mt-2 text-xs text-zinc-500">
          {run.input_tokens} in · {run.output_tokens} out · ${run.cost.toFixed(5)} · {(run.duration_ms / 1000).toFixed(1)}s
          {run.parent_id && " (this replay only)"}
        </p>
        {Object.entries(run.overrides ?? {}).map(([k, v]) => <p key={k} className="mt-1 text-xs text-indigo-500">Changed {k}: {v || "(empty)"}</p>)}
      </div>
      {run.steps.map((s, i) => s.type !== "fork" && (
        <article key={i} className={`card p-4! ${s.inherited ? "opacity-55" : ""}`}>
          <p className="flex flex-wrap items-center gap-2 font-medium">
            {s.type === "llm" ? <Bot size={16} className="text-indigo-500" /> : s.type === "tool" ? <Wrench size={16} className="text-amber-500" /> : <ShieldCheck size={16} className="text-emerald-500" />}
            {s.type === "llm" ? `Model call ${s.n}` : s.type === "tool" ? s.name : s.approved ? "Approved" : "Rejected"}
            <span className="text-xs font-normal text-zinc-500">
              {s.model}{s.latency_ms !== undefined && ` · ${(s.latency_ms / 1000).toFixed(2)}s`}
              {s.type === "llm" && ` · ${s.input_tokens}+${s.output_tokens} tokens · $${(s.cost ?? 0).toFixed(5)}`}
              {s.ok === false && " · failed"}{s.inherited && " · from the original"}
            </span>
            {onFork && s.type === "llm" && (
              <button className="link ml-auto text-xs" disabled={busy} onClick={() => onFork(i)}>Fork from here</button>
            )}
          </p>
          {s.tool_calls?.map((c, j) => <p key={j} className="mt-1 text-xs break-all text-zinc-500">Calls {c.name} {JSON.stringify(c.args)}</p>)}
          {s.result && <p className="mt-2 max-h-40 overflow-auto break-words whitespace-pre-wrap">{s.result}</p>}
          {forkAt === i && children}
        </article>
      ))}
      {run.error && <p className="text-red-600">{run.error}</p>}
      {approve && run.status === "waiting_approval" && (
        <div className="card">
          <p className="font-medium">Waiting for your approval</p>
          <pre className="my-2 text-xs whitespace-pre-wrap">{JSON.stringify(run.pending_approval, null, 2)}</pre>
          <button className="btn mr-3" disabled={busy} onClick={() => approve(true)}>Approve</button>
          <button className="link" disabled={busy} onClick={() => approve(false)}>Reject</button>
        </div>
      )}
    </section>
  );
}
