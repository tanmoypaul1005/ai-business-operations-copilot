"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import ReactMarkdown from "react-markdown";
import rehypeHighlight from "rehype-highlight";
import remarkGfm from "remark-gfm";
import "highlight.js/styles/github-dark.css";
import { api, stream } from "@/lib/api";
import { useData } from "@/lib/use-data";

type Citation = { number: number; filename: string; page?: number; snippet: string };
type Message = {
  id: string; role: string; content: string; error?: string; citations?: Citation[]; feedback?: number;
  input_tokens?: number; output_tokens?: number; response_ms?: number;
};
type Conversation = { id: string; title: string; knowledge_base_ids: string[]; provider: string; model: string };
type Kb = { id: string; name: string };
type Models = { providers: { name: string; configured: boolean; models: string[] }[] };

export default function Chat() {
  const [q, setQ] = useState("");
  const [archived, setArchived] = useState(false);
  const list = useData<Conversation[]>(`/conversations?archived=${archived}&q=${encodeURIComponent(q)}`);
  const kbs = useData<Kb[]>("/knowledge-bases");
  const models = useData<Models>("/models");
  const [current, setCurrent] = useState("");
  const [kb, setKb] = useState("");
  const [model, setModel] = useState(""); // "provider:model", empty for the default
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const controller = useRef<AbortController | null>(null);

  const fail = (e: Error) => setError(e.message);
  const settings = (kbId: string, chosen: string) => {
    const [provider, ...rest] = chosen.split(":");
    return { knowledge_base_ids: kbId ? [kbId] : [], provider: chosen ? provider : "", model: rest.join(":") };
  };

  // stop a running answer when the page is left
  useEffect(() => () => controller.current?.abort(), []);

  const fetchMessages = useCallback(async (id: string) => {
    const c = await api<Conversation & { messages: Message[] }>(`/conversations/${id}`);
    setMessages(c.messages);
    setKb(c.knowledge_base_ids[0] ?? "");
    setModel(c.model ? `${c.provider}:${c.model}` : "");
  }, []);

  async function open(id: string) {
    setError("");
    setCurrent(id);
    setMessages([]);
    if (id) await fetchMessages(id).catch(fail);
  }

  async function choose(kbId: string, chosen: string) {
    setKb(kbId);
    setModel(chosen);
    if (current) await api(`/conversations/${current}`, "PATCH", settings(kbId, chosen)).catch(fail);
  }

  async function change(id: string, method: "PATCH" | "DELETE", body?: unknown) {
    await api(`/conversations/${id}`, method, body).catch(fail);
    if (id === current && (method === "DELETE" || (body as { archived?: boolean })?.archived !== undefined)) await open("");
    await list.reload();
  }

  async function answer(id: string, body: unknown) {
    const abort = (controller.current = new AbortController());
    const patch = (update: (m: Message) => Message) => setMessages((all) => [...all.slice(0, -1), update(all[all.length - 1])]);
    let failed = false;
    try {
      await stream(`/conversations/${id}/stream`, body, (event, data) => {
        if (event === "chunk") patch((m) => ({ ...m, content: m.content + data.text }));
        if (event === "error") { failed = true; patch((m) => ({ ...m, error: data.message })); }
        if (event === "done") patch((m) => ({ ...m, id: data.id, content: data.content, citations: data.citations }));
      }, abort.signal);
      if (!failed) await fetchMessages(id); // real ids, token counts and latency
    } catch (err) {
      if (!abort.signal.aborted) fail(err as Error);
    }
    await list.reload();
    setBusy(false);
  }

  async function send(e: FormEvent) {
    e.preventDefault();
    const content = input.trim();
    if (!content || busy) return;
    setBusy(true);
    setError("");
    let id = current;
    try {
      if (!id) {
        id = (await api<Conversation>("/conversations", "POST", settings(kb, model))).id;
        setCurrent(id);
      }
    } catch (err) {
      fail(err as Error);
      return setBusy(false);
    }
    setInput("");
    setMessages((all) => [...all, { id: "u" + Date.now(), role: "user", content }, { id: "pending", role: "assistant", content: "" }]);
    await answer(id, { content });
  }

  async function regenerate() {
    setBusy(true);
    setError("");
    setMessages((all) => [...all.slice(0, all.findLastIndex((m) => m.role === "user") + 1), { id: "pending", role: "assistant", content: "" }]);
    await answer(current, { regenerate: true });
  }

  async function rate(m: Message, value: number) {
    const feedback = m.feedback === value ? 0 : value;
    try {
      await api(`/messages/${m.id}/feedback`, "POST", { feedback });
      setMessages((all) => all.map((x) => (x.id === m.id ? { ...x, feedback } : x)));
    } catch (err) {
      fail(err as Error);
    }
  }

  return (
    <>
      <aside className="hidden w-60 shrink-0 overflow-y-auto border-r border-zinc-200 p-3 text-sm sm:block dark:border-zinc-800">
        <button className="btn mb-2 w-full" disabled={busy} onClick={() => open("")}>New chat</button>
        <input className="input mb-2" placeholder="Search" aria-label="Search conversations" value={q} onChange={(e) => setQ(e.target.value)} />
        <label className="mb-2 block text-zinc-500"><input type="checkbox" checked={archived} onChange={(e) => setArchived(e.target.checked)} /> Archived</label>
        {list.data?.map((c) => (
          <div key={c.id} className={`group flex items-center gap-1 rounded px-2 py-1 ${c.id === current ? "bg-zinc-100 dark:bg-zinc-800" : ""}`}>
            <button className="flex-1 truncate text-left" disabled={busy} onClick={() => open(c.id)}>{c.title}</button>
            <button aria-label="Rename conversation" title="Rename" disabled={busy}
              onClick={() => { const title = prompt("New title", c.title)?.trim(); if (title) change(c.id, "PATCH", { title }); }}>✎</button>
            <button aria-label={archived ? "Restore conversation" : "Archive conversation"} title={archived ? "Restore" : "Archive"} disabled={busy}
              onClick={() => change(c.id, "PATCH", { archived: !archived })}>{archived ? "↩" : "▾"}</button>
            <button aria-label="Delete conversation" title="Delete" disabled={busy}
              onClick={() => confirm("Delete this conversation?") && change(c.id, "DELETE")}>×</button>
          </div>
        ))}
      </aside>
      <main className="flex min-w-0 flex-1 flex-col">
        <div className="flex-1 space-y-4 overflow-y-auto p-4">
          {!messages.length && <p className="text-sm text-zinc-500">Ask a question. Pick a knowledge base to answer from your documents.</p>}
          {messages.map((m, i) => (
            <div key={m.id} className={`max-w-3xl rounded-lg p-3 text-sm ${m.role === "user" ? "ml-auto bg-zinc-100 whitespace-pre-wrap dark:bg-zinc-800" : ""}`}>
              {m.role === "user" ? m.content : m.content ? (
                <div className="markdown">
                  <ReactMarkdown remarkPlugins={[remarkGfm]} rehypePlugins={[rehypeHighlight]}>{m.content}</ReactMarkdown>
                </div>
              ) : !m.error && "…"}
              {m.error && <p className="text-red-600">{m.error}</p>}
              {m.citations?.map((c) => (
                <p key={c.number} className="mt-1 text-xs text-zinc-500" title={c.snippet}>[{c.number}] {c.filename}{c.page ? `, page ${c.page}` : ""}</p>
              ))}
              {m.role === "assistant" && !busy && (
                <div className="mt-2 flex flex-wrap gap-3 text-xs text-zinc-500">
                  <button className="underline" onClick={() => navigator.clipboard.writeText(m.content)}>Copy</button>
                  {i === messages.length - 1 && current && <button className="underline" onClick={regenerate}>{m.error ? "Retry" : "Regenerate"}</button>}
                  {m.id !== "pending" && <>
                    <button aria-pressed={m.feedback === 1} className="aria-pressed:font-bold" onClick={() => rate(m, 1)}>Good</button>
                    <button aria-pressed={m.feedback === -1} className="aria-pressed:font-bold" onClick={() => rate(m, -1)}>Bad</button>
                  </>}
                  {!!m.output_tokens && <span>{m.input_tokens} in · {m.output_tokens} out · {((m.response_ms ?? 0) / 1000).toFixed(1)}s</span>}
                </div>
              )}
            </div>
          ))}
        </div>
        {(error || list.error) && <p role="alert" className="px-4 text-sm text-red-600">{error || list.error}</p>}
        <form onSubmit={send} className="flex flex-wrap gap-2 border-t border-zinc-200 p-3 dark:border-zinc-800">
          <select className="input w-44!" value={kb} disabled={busy} onChange={(e) => choose(e.target.value, model)} aria-label="Knowledge base">
            <option value="">No documents</option>
            {kbs.data?.map((k) => <option key={k.id} value={k.id}>{k.name}</option>)}
          </select>
          <select className="input w-44!" value={model} disabled={busy} onChange={(e) => choose(kb, e.target.value)} aria-label="Model">
            <option value="">Default model</option>
            {models.data?.providers.filter((p) => p.configured).flatMap((p) => p.models.map((name) => <option key={`${p.name}:${name}`} value={`${p.name}:${name}`}>{name}</option>))}
          </select>
          <input className="input min-w-40 flex-1" value={input} onChange={(e) => setInput(e.target.value)} placeholder="Message" aria-label="Message" />
          {busy ? <button type="button" className="btn" onClick={() => { controller.current?.abort(); }}>Stop</button>
            : <button className="btn" disabled={!input.trim()}>Send</button>}
        </form>
      </main>
    </>
  );
}
