"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, stream } from "@/lib/api";

type Citation = { number: number; filename: string; page?: number; snippet: string };
type Message = { id: string; role: string; content: string; error?: string; citations?: Citation[] };
type Conversation = { id: string; title: string; knowledge_base_ids: string[] };
type Kb = { id: string; name: string };

export default function Chat() {
  const [list, setList] = useState<Conversation[]>([]);
  const [kbs, setKbs] = useState<Kb[]>([]);
  const [current, setCurrent] = useState("");
  const [kb, setKb] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const fail = (e: Error) => setError(e.message);
  const loadList = useCallback(() => api<Conversation[]>("/conversations").then(setList).catch(fail), []);

  useEffect(() => {
    loadList();
    api<Kb[]>("/knowledge-bases").then(setKbs).catch(fail);
  }, [loadList]);

  async function open(id: string) {
    setError("");
    setCurrent(id);
    setMessages([]);
    if (!id) return setKb("");
    await api<Conversation & { messages: Message[] }>(`/conversations/${id}`)
      .then((c) => {
        setMessages(c.messages);
        setKb(c.knowledge_base_ids[0] ?? "");
      })
      .catch(fail);
  }

  async function chooseKb(id: string) {
    setKb(id);
    if (current) await api(`/conversations/${current}`, "PATCH", { knowledge_base_ids: id ? [id] : [] }).catch(fail);
  }

  async function remove(id: string) {
    if (!confirm("Delete this conversation?")) return;
    await api(`/conversations/${id}`, "DELETE").catch(fail);
    if (id === current) await open("");
    await loadList();
  }

  async function send(e: FormEvent) {
    e.preventDefault();
    const content = input.trim();
    if (!content || busy) return;
    setBusy(true);
    setError("");
    const patch = (change: (m: Message) => Message) =>
      setMessages((all) => [...all.slice(0, -1), change(all[all.length - 1])]);
    try {
      let id = current;
      if (!id) {
        id = (await api<Conversation>("/conversations", "POST", { knowledge_base_ids: kb ? [kb] : [] })).id;
        setCurrent(id);
      }
      setInput("");
      setMessages((all) => [...all, { id: "u" + Date.now(), role: "user", content }, { id: "pending", role: "assistant", content: "" }]);
      await stream(`/conversations/${id}/stream`, { content }, (event, data) => {
        if (event === "chunk") patch((m) => ({ ...m, content: m.content + data.text }));
        if (event === "error") patch((m) => ({ ...m, error: data.message }));
        if (event === "done") patch((m) => ({ ...m, id: data.id, content: data.content, citations: data.citations }));
      });
    } catch (err) {
      fail(err as Error);
    }
    await loadList();
    setBusy(false);
  }

  return (
    <>
      <aside className="hidden w-60 shrink-0 overflow-y-auto border-r border-zinc-200 p-3 text-sm sm:block dark:border-zinc-800">
        <button className="btn mb-3 w-full" disabled={busy} onClick={() => open("")}>New chat</button>
        {list.map((c) => (
          <div key={c.id} className={`flex items-center gap-1 rounded px-2 py-1 ${c.id === current ? "bg-zinc-100 dark:bg-zinc-800" : ""}`}>
            <button className="flex-1 truncate text-left" disabled={busy} onClick={() => open(c.id)}>{c.title}</button>
            <button aria-label="Delete conversation" disabled={busy} onClick={() => remove(c.id)}>×</button>
          </div>
        ))}
      </aside>
      <main className="flex min-w-0 flex-1 flex-col">
        <div className="flex-1 space-y-4 overflow-y-auto p-4">
          {!messages.length && <p className="text-sm text-zinc-500">Ask a question. Pick a knowledge base to answer from your documents.</p>}
          {messages.map((m) => (
            <div key={m.id} className={`max-w-3xl rounded-lg p-3 text-sm ${m.role === "user" ? "ml-auto bg-zinc-100 dark:bg-zinc-800" : ""}`}>
              <p className="whitespace-pre-wrap">{m.content || (!m.error && "…")}</p>
              {m.error && <p className="text-red-600">{m.error}</p>}
              {m.citations?.map((c) => (
                <p key={c.number} className="mt-1 text-xs text-zinc-500" title={c.snippet}>
                  [{c.number}] {c.filename}{c.page ? `, page ${c.page}` : ""}
                </p>
              ))}
            </div>
          ))}
        </div>
        {error && <p role="alert" className="px-4 text-sm text-red-600">{error}</p>}
        <form onSubmit={send} className="flex gap-2 border-t border-zinc-200 p-3 dark:border-zinc-800">
          <select className="input w-44!" value={kb} disabled={busy} onChange={(e) => chooseKb(e.target.value)} aria-label="Knowledge base">
            <option value="">No documents</option>
            {kbs.map((k) => <option key={k.id} value={k.id}>{k.name}</option>)}
          </select>
          <input className="input" value={input} onChange={(e) => setInput(e.target.value)} placeholder="Message" aria-label="Message" />
          <button className="btn" disabled={busy || !input.trim()}>Send</button>
        </form>
      </main>
    </>
  );
}
