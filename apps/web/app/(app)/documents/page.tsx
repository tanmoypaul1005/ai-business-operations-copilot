"use client";

import { useCallback, useEffect, useState, type ChangeEvent, type FormEvent } from "react";
import { api } from "@/lib/api";

type Kb = { id: string; name: string; document_count: number };
type Doc = { id: string; filename: string; folder: string; status: string; error: string };

export default function Documents() {
  const [kbs, setKbs] = useState<Kb[]>([]);
  const [selected, setSelected] = useState("");
  const [docs, setDocs] = useState<Doc[]>([]);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [q, setQ] = useState("");
  const [folder, setFolder] = useState("");

  const fail = (e: Error) => setMessage(e.message);
  const loadKbs = useCallback(() => api<Kb[]>("/knowledge-bases").then((list) => {
    setKbs(list);
    setSelected((s) => s || list[0]?.id || "");
  }).catch(fail), []);
  const loadDocs = useCallback(
    () => (selected ? api<Doc[]>(`/documents?knowledge_base_id=${selected}&q=${encodeURIComponent(q)}`).then(setDocs).catch(fail) : undefined),
    [selected, q],
  );

  useEffect(() => { loadKbs(); }, [loadKbs]);
  useEffect(() => { loadDocs(); }, [loadDocs]);
  useEffect(() => {
    if (!docs.some((d) => !["completed", "failed"].includes(d.status))) return;
    const timer = setTimeout(loadDocs, 2000);
    return () => clearTimeout(timer);
  }, [docs, loadDocs]);

  async function create(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    try {
      const kb = await api<Kb>("/knowledge-bases", "POST", Object.fromEntries(new FormData(form)));
      form.reset();
      setSelected(kb.id);
      await loadKbs();
    } catch (err) {
      fail(err as Error);
    }
  }

  async function upload(e: ChangeEvent<HTMLInputElement>) {
    const input = e.target;
    setBusy(true);
    setMessage("");
    const errors: string[] = [];
    // one request per file keeps each body under the host's size limit
    for (const file of input.files ?? []) {
      const form = new FormData();
      form.append("files", file);
      form.append("folder", folder);
      try {
        const res = await api<{ rejected: { filename: string; error: string }[] }>(`/knowledge-bases/${selected}/documents`, "POST", form);
        errors.push(...res.rejected.map((r) => `${r.filename}: ${r.error}`));
      } catch (err) {
        errors.push(`${file.name}: ${(err as Error).message}`);
      }
      setMessage(errors.join(", "));
      await Promise.all([loadDocs(), loadKbs()]);
    }
    input.value = "";
    setBusy(false);
  }

  async function remove(id: string) {
    if (!confirm("Delete this document?")) return;
    await api(`/documents/${id}`, "DELETE").then(() => Promise.all([loadDocs(), loadKbs()])).catch(fail);
  }

  return (
    <main className="mx-auto w-full max-w-3xl overflow-y-auto p-6">
      <h1 className="mb-4 text-xl font-semibold">Knowledge bases</h1>
      <form onSubmit={create} className="mb-4 flex gap-2">
        <input className="input" name="name" placeholder="New knowledge base name" required />
        <button className="btn">Create</button>
      </form>
      <div className="mb-6 flex flex-wrap gap-2">
        {kbs.map((k) => (
          <button key={k.id} onClick={() => setSelected(k.id)}
            className={k.id === selected ? "btn" : "rounded-md border border-zinc-300 px-4 py-2 text-sm dark:border-zinc-700"}>
            {k.name} ({k.document_count})
          </button>
        ))}
      </div>
      {selected && (
        <div className="mb-3 flex gap-2">
          <input className="input" placeholder="Search documents" aria-label="Search documents" value={q} onChange={(e) => setQ(e.target.value)} />
          <input className="input" placeholder="Folder for new uploads" aria-label="Folder" maxLength={100} value={folder} onChange={(e) => setFolder(e.target.value)} />
        </div>
      )}
      {selected && (
        <label className="block text-sm">
          Upload documents
          <input type="file" multiple onChange={upload} disabled={busy} className="input mt-1" />
        </label>
      )}
      {busy && <p className="mt-2 text-sm text-zinc-500">Uploading…</p>}
      {message && <p role="alert" className="mt-2 text-sm text-red-600">{message}</p>}
      <ul className="mt-4 divide-y divide-zinc-200 dark:divide-zinc-800">
        {selected && docs.map((d) => (
          <li key={d.id} className="flex items-center gap-3 py-2 text-sm">
            <span className="truncate">{d.folder && `${d.folder}/`}{d.filename}</span>
            {d.status === "failed" && <button className="underline" onClick={() => api(`/documents/${d.id}/retry`, "POST").then(loadDocs).catch(fail)}>Retry</button>}
            <span className="ml-auto text-zinc-500" title={d.error}>{d.status}{d.error && `: ${d.error}`}</span>
            <button onClick={() => remove(d.id)} className="underline">Delete</button>
          </li>
        ))}
      </ul>
    </main>
  );
}
