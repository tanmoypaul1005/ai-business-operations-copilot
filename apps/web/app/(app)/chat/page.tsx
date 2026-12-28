"use client";

import {
  Archive, ArchiveRestore, ArrowUp, Copy, FileText, Lightbulb, Mail, Pencil, Plus, RotateCcw, Sparkles, Square, ThumbsDown,
  ThumbsUp, Trash2,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import ReactMarkdown from "react-markdown";
import rehypeHighlight from "rehype-highlight";
import remarkGfm from "remark-gfm";
import "highlight.js/styles/github-dark.css";
import { MicButton } from "@/components/mic-button";
import { ListSkeleton } from "@/components/skeleton";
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

const SUGGESTIONS = [
  { icon: FileText, text: "Summarise my documents", hint: "Key points from your files" },
  { icon: Mail, text: "Draft a reply to a customer", hint: "Polite and ready to send" },
  { icon: Lightbulb, text: "Ideas to increase sales", hint: "Practical next steps" },
];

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
  const [opening, setOpening] = useState(false);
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
    if (!id) return;
    setOpening(true);
    await fetchMessages(id).catch(fail);
    setOpening(false);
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
      <aside className="hidden w-64 shrink-0 flex-col gap-2 overflow-y-auto border-r border-line p-3 text-sm md:flex">
        <button className="btn" disabled={busy} onClick={() => open("")}><Plus size={16} /> New chat</button>
        <input className="input" placeholder="Search chats" aria-label="Search conversations" value={q} onChange={(e) => setQ(e.target.value)} />
        <label className="flex items-center gap-2 px-1 text-xs text-zinc-500"><input type="checkbox" checked={archived} onChange={(e) => setArchived(e.target.checked)} /> Show archived</label>
        <div className="space-y-0.5">
          {!list.data && !list.error && <ListSkeleton />}
          {list.data?.map((c) => (
            <div key={c.id} className={`group item flex items-center py-1.5! ${c.id === current ? "item-active" : ""}`}>
              <button className="flex-1 truncate text-left" disabled={busy} onClick={() => open(c.id)}>{c.title}</button>
              <span className="hidden group-focus-within:flex group-hover:flex">
                <button className="icon-btn p-1!" aria-label="Rename conversation" title="Rename" disabled={busy}
                  onClick={() => { const title = prompt("New title", c.title)?.trim(); if (title) change(c.id, "PATCH", { title }); }}><Pencil size={14} /></button>
                <button className="icon-btn p-1!" aria-label={archived ? "Restore conversation" : "Archive conversation"} title={archived ? "Restore" : "Archive"} disabled={busy}
                  onClick={() => change(c.id, "PATCH", { archived: !archived })}>{archived ? <ArchiveRestore size={14} /> : <Archive size={14} />}</button>
                <button className="icon-btn p-1!" aria-label="Delete conversation" title="Delete" disabled={busy}
                  onClick={() => confirm("Delete this conversation?") && change(c.id, "DELETE")}><Trash2 size={14} /></button>
              </span>
            </div>
          ))}
        </div>
      </aside>
      <main className="flex min-w-0 flex-1 flex-col">
        <div className="flex-1 overflow-y-auto px-4 py-6">
          <div className="mx-auto flex min-h-full max-w-3xl flex-col gap-6">
            {opening && <ListSkeleton rows={5} />}
            {!messages.length && !opening && (
              <div className="m-auto text-center">
                <span className="mb-4 inline-block rounded-2xl bg-linear-to-br from-indigo-500 to-violet-600 p-4 text-white shadow-lg shadow-indigo-500/30"><Sparkles size={28} /></span>
                <h1 className="title">How can I help you today?</h1>
                <p className="mt-2 text-sm text-zinc-500">Pick a knowledge base below to get answers from your own documents.</p>
                <div className="mt-8 grid gap-3 text-left sm:grid-cols-3">
                  {SUGGESTIONS.map(({ icon: Icon, text, hint }) => (
                    <button key={text} className="card p-4! transition hover:-translate-y-0.5 hover:border-indigo-400 hover:shadow-md" onClick={() => setInput(text)}>
                      <Icon size={18} className="mb-3 text-indigo-500" />
                      <span className="block text-sm font-medium">{text}</span>
                      <span className="mt-1 block text-xs text-zinc-500">{hint}</span>
                    </button>
                  ))}
                </div>
              </div>
            )}
            {messages.map((m, i) => m.role === "user" ? (
              <div key={m.id} className="ml-auto max-w-[85%] rounded-2xl rounded-br-md bg-linear-to-br from-indigo-500 to-violet-600 px-4 py-2.5 text-sm whitespace-pre-wrap text-white shadow-sm">{m.content}</div>
            ) : (
              <div key={m.id} className="flex gap-3 text-sm">
                <span className="h-fit shrink-0 rounded-xl bg-indigo-500/10 p-2 text-indigo-500"><Sparkles size={16} /></span>
                <div className="min-w-0 flex-1 pt-1">
                  {m.content ? (
                    <div className="markdown">
                      <ReactMarkdown remarkPlugins={[remarkGfm]} rehypePlugins={[rehypeHighlight]}>{m.content}</ReactMarkdown>
                    </div>
                  ) : !m.error && <span className="inline-block animate-pulse text-zinc-500">Thinking…</span>}
                  {m.error && <p className="rounded-xl border border-red-500/30 bg-red-500/10 px-3 py-2 text-red-600 dark:text-red-400">{m.error}</p>}
                  {!!m.citations?.length && (
                    <div className="mt-3 flex flex-wrap gap-2">
                      {m.citations.map((c) => (
                        <span key={c.number} className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface px-2 py-1 text-xs text-zinc-500" title={c.snippet}>
                          <FileText size={12} /> [{c.number}] {c.filename}{c.page ? `, page ${c.page}` : ""}
                        </span>
                      ))}
                    </div>
                  )}
                  {!busy && (
                    <div className="mt-2 flex flex-wrap items-center gap-1 text-xs text-zinc-500">
                      <button className="icon-btn" aria-label="Copy" title="Copy" onClick={() => navigator.clipboard.writeText(m.content)}><Copy size={14} /></button>
                      {i === messages.length - 1 && current && <button className="icon-btn" aria-label="Regenerate" title={m.error ? "Retry" : "Regenerate"} onClick={regenerate}><RotateCcw size={14} /></button>}
                      {m.id !== "pending" && <>
                        <button className="icon-btn" aria-label="Good answer" title="Good answer" aria-pressed={m.feedback === 1} onClick={() => rate(m, 1)}><ThumbsUp size={14} /></button>
                        <button className="icon-btn" aria-label="Bad answer" title="Bad answer" aria-pressed={m.feedback === -1} onClick={() => rate(m, -1)}><ThumbsDown size={14} /></button>
                      </>}
                      {!!m.output_tokens && <span className="ml-2">{m.input_tokens} in · {m.output_tokens} out · {((m.response_ms ?? 0) / 1000).toFixed(1)}s</span>}
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
        {(error || list.error) && <p role="alert" className="px-4 text-center text-sm text-red-600">{error || list.error}</p>}
        <form onSubmit={send} className="px-4 pb-4">
          <div className="relative mx-auto max-w-3xl rounded-3xl border border-line bg-surface p-2.5 shadow-lg shadow-black/5 transition focus-within:border-indigo-500 focus-within:ring-4 focus-within:ring-indigo-500/10">
            <textarea className="field-sizing-content max-h-40 w-full resize-none bg-transparent px-3 py-2 text-sm focus:outline-none" rows={2} value={input}
              onChange={(e) => setInput(e.target.value)} placeholder="Message Copilot…" aria-label="Message"
              onKeyDown={(e) => {
                // Enter sends, Shift+Enter adds a line; ignore Enter while an input method is composing
                if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                  e.preventDefault();
                  e.currentTarget.form?.requestSubmit();
                }
              }} />
            <div className="flex flex-wrap items-center gap-2">
              <select className="input w-40! py-1.5! text-xs!" value={kb} disabled={busy} onChange={(e) => choose(e.target.value, model)} aria-label="Knowledge base">
                <option value="">No documents</option>
                {kbs.data?.map((k) => <option key={k.id} value={k.id}>{k.name}</option>)}
              </select>
              <select className="input w-44! py-1.5! text-xs!" value={model} disabled={busy} onChange={(e) => choose(kb, e.target.value)} aria-label="Model">
                <option value="">Default model</option>
                {models.data?.providers.filter((p) => p.configured).flatMap((p) => p.models.map((name) => <option key={`${p.name}:${name}`} value={`${p.name}:${name}`}>{name}</option>))}
              </select>
              <div className="ml-auto flex items-center gap-2">
                {!busy && <MicButton onText={(text) => setInput((v) => (v.trim() ? `${v.trimEnd()} ${text}` : text))} onError={setError} />}
                {busy ? <button type="button" className="btn px-2.5!" aria-label="Stop" title="Stop" onClick={() => { controller.current?.abort(); }}><Square size={16} /></button>
                  : <button className="btn px-2.5!" aria-label="Send" title="Send" disabled={!input.trim()}><ArrowUp size={16} /></button>}
              </div>
            </div>
          </div>
        </form>
      </main>
    </>
  );
}
