let orgId = "";
export const setOrg = (id: string) => {
  orgId = id;
};

const csrf = () => document.cookie.match(/(?:^|; )csrf_token=([^;]*)/)?.[1] ?? "";

let refreshing: Promise<boolean> | null = null;
function refresh() {
  refreshing ??= fetch("/api/v1/auth/refresh", { method: "POST", headers: { "x-csrf-token": csrf() } })
    .then((r) => r.ok)
    .finally(() => (refreshing = null));
  return refreshing;
}

export async function request(path: string, init: RequestInit = {}): Promise<Response> {
  const send = () => {
    const headers = new Headers(init.headers);
    headers.set("x-csrf-token", csrf());
    if (orgId) headers.set("x-org-id", orgId);
    return fetch(`/api/v1${path}`, { ...init, headers });
  };
  let res = await send();
  if (res.status === 401 && !/^\/auth\/(login|register)/.test(path) && (await refresh())) res = await send();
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
export async function stream(path: string, body: unknown, on: (event: string, data: any) => void) {
  const res = await request(path, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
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
