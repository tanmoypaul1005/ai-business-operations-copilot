/** The chosen organization; kept in storage so the first request after a reload already carries it. */
export const setOrg = (id: string) => (id ? localStorage.setItem("org", id) : localStorage.removeItem("org"));

const csrf = () => document.cookie.match(/(?:^|; )csrf_token=([^;]*)/)?.[1] ?? "";

let refreshing: Promise<boolean> | null = null;
function refresh() {
  if (!csrf()) return Promise.resolve(false); // never signed in: nothing to refresh
  refreshing ??= fetch("/api/v1/auth/refresh", { method: "POST", headers: { "x-csrf-token": csrf() } })
    .then((r) => r.ok)
    .finally(() => (refreshing = null));
  return refreshing;
}

let joining: Promise<unknown> | null = null;
/** Gives a visitor without a session a guest one. Parallel requests share the same call. */
function joinAsGuest() {
  joining ??= fetch("/api/v1/auth/guest", { method: "POST" })
    .then((r) => { if (r.ok) setOrg(""); })
    .finally(() => (joining = null));
  return joining;
}

export async function request(path: string, init: RequestInit = {}): Promise<Response> {
  const send = () => {
    const headers = new Headers(init.headers);
    headers.set("x-csrf-token", csrf());
    const orgId = localStorage.getItem("org");
    if (orgId) headers.set("x-org-id", orgId);
    return fetch(`/api/v1${path}`, { ...init, headers });
  };
  let res = await send();
  if (res.status === 401 && !/^\/auth\/(login|register)/.test(path)) {
    if (await refresh()) res = await send();
    // accepting an invitation needs a real account, so it must not create a guest
    else if (!path.startsWith("/invitations")) {
      await joinAsGuest();
      res = await send();
    }
  }
  if (!res.ok) {
    const detail = (await res.json().catch(() => null))?.detail;
    const message = Array.isArray(detail) ? detail.map((d) => `${d.loc?.at(-1)}: ${d.msg}`).join(", ") : detail;
    throw Object.assign(new Error(message || `Request failed (${res.status})`), { status: res.status });
  }
  return res;
}

export async function api<T = unknown>(path: string, method = "GET", body?: unknown): Promise<T> {
  const form = body instanceof FormData;
  const res = await request(path, {
    method,
    headers: body && !form ? { "content-type": "application/json" } : undefined,
    body: form ? body : body ? JSON.stringify(body) : undefined,
  });
  return res.json();
}

/** Reads a server-sent event stream. */
// eslint-disable-next-line @typescript-eslint/no-explicit-any -- each event has its own shape
export async function stream(path: string, body: unknown, on: (event: string, data: any) => void, signal?: AbortSignal) {
  const res = await request(path, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  const reader = res.body!.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    buffer += value;
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop()!;
    for (const block of blocks) {
      const event = block.match(/^event: (.*)$/m)?.[1];
      const data = block.match(/^data: (.*)$/m)?.[1];
      if (event && data) on(event, JSON.parse(data));
    }
  }
}
