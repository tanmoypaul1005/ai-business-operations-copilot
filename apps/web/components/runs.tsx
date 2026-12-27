"use client";

import { useState, type FormEvent } from "react";
import { stream } from "@/lib/api";
import { useData } from "@/lib/use-data";

type Run = { id: string; status: string; output: string; error: string; steps: unknown[]; pending_approval: unknown };

/** Run box, live event log, history and approvals for an agent or a workflow. */
export function Runs({ kind, id }: { kind: "agents" | "workflows"; id: string }) {
  const { data: runs, error, reload, setError } = useData<Run[]>(`/executions?target_id=${id}`);
  const [log, setLog] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);

  async function execute(path: string, body: unknown) {
    setBusy(true);
    setError("");
    setLog([]);
    let failure = "";
    try {
      await stream(path, body, (event, data) => setLog((all) => [...all, `${event}: ${JSON.stringify(data)}`]));
    } catch (e) {
      failure = (e as Error).message;
    }
    await reload();
    setError(failure);
    setBusy(false);
  }

  function run(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    execute(`/${kind}/${id}/run`, { input: new FormData(e.currentTarget).get("input") });
  }

  return (
    <div className="space-y-4">
      <section className="card">
        <form onSubmit={run} className="flex gap-2">
          <input className="input" name="input" placeholder="Give it a task" aria-label="Task" required />
          <button className="btn" disabled={busy}>{busy ? "Running…" : "Run"}</button>
        </form>
        {error && <p role="alert" className="mt-2 text-sm text-red-600">{error}</p>}
        {log.map((line, i) => <pre key={i} className="mt-1 text-xs whitespace-pre-wrap text-zinc-500">{line}</pre>)}
      </section>
      {runs?.map((r) => (
        <details key={r.id} className="card text-sm">
          <summary>{r.status}: {(r.output || r.error).slice(0, 80)}</summary>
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
  );
}
