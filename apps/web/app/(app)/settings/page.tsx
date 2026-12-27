"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { ListSkeleton } from "@/components/skeleton";
import { api, setOrg } from "@/lib/api";
import { useData } from "@/lib/use-data";

type Me = { user: { name: string; email: string; is_guest: boolean } };
type Org = {
  name: string; role: string; member_permissions: string[]; available_permissions: string[];
  default_provider: string; default_model: string; monthly_budget_usd: number; monthly_token_quota: number;
  month_tokens: number; month_cost: number; configured_keys: Record<string, string | null>;
};
type Members = {
  members: { id: string; name: string; email: string; role: string }[];
  invitations: { id: string; email: string; role: string }[];
};
type Token = { id: string; name: string; prefix: string };
type Session = { id: string; user_agent: string; ip: string; last_used_at: string; current: boolean };

const ROLES = ["MEMBER", "ADMIN", "ORGANIZATION_OWNER"];
const fields = (e: FormEvent<HTMLFormElement>) => {
  e.preventDefault();
  return Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
};

export default function Settings() {
  const me = useData<Me>("/auth/me");
  const org = useData<Org>("/organization");
  const admin = !!org.data && org.data.role !== "MEMBER";
  const members = useData<Members>("/members");
  const tokens = useData<Token[]>(admin ? "/api-tokens" : null);
  const sessions = useData<Session[]>("/auth/sessions");
  const [message, setMessage] = useState("");
  const [secret, setSecret] = useState("");

  /** Runs a change, shows the outcome and refreshes what it touched. */
  async function act(work: () => Promise<unknown>, done = "Saved", ...reload: (() => unknown)[]) {
    try {
      await work();
      setMessage(done);
      await Promise.all(reload.map((r) => r()));
    } catch (e) {
      setMessage((e as Error).message);
    }
  }

  const user = me.data?.user;
  const o = org.data;
  if (!user || !o) {
    const failed = me.error || org.error;
    return <div className="w-full max-w-3xl p-6">{failed ? <p role="alert" className="text-sm text-red-600">{failed}</p> : <ListSkeleton rows={8} />}</div>;
  }

  return (
    <main className="w-full overflow-y-auto p-6 text-sm">
      <div className="max-w-3xl space-y-4">
        <h1 className="title">Settings</h1>
        {message && <p role="status" className="card">{message}</p>}

        <section className="card">
          <h2 className="mb-2 font-medium">Profile</h2>
          {user.is_guest ? (
            <p>You are using a guest workspace. <Link href="/login" className="link">Create an account</Link> to keep it.</p>
          ) : (
            <form className="flex flex-col gap-2" onSubmit={(e) => {
              const { name, current_password, new_password } = fields(e);
              act(() => api("/auth/me", "PATCH", { name, current_password, new_password: new_password || null }), "Profile saved", me.reload);
            }}>
              <p className="text-zinc-500">{user.email}</p>
              <input className="input" name="name" defaultValue={user.name} aria-label="Name" required />
              <input className="input" name="current_password" type="password" placeholder="Current password" />
              <input className="input" name="new_password" type="password" placeholder="New password (optional)" minLength={10} />
              <button className="btn self-start">Save profile</button>
            </form>
          )}
        </section>

        <section className="card space-y-3">
          <h2 className="font-medium">AI usage this month</h2>
          <Meter label="Tokens" used={o.month_tokens} limit={o.monthly_token_quota} />
          <Meter label="Estimated cost (USD)" used={o.month_cost} limit={o.monthly_budget_usd} />
        </section>

        {admin && (
          <section className="card space-y-4">
            <h2 className="font-medium">Organization and AI</h2>
            <form className="flex flex-col gap-2" onSubmit={(e) => {
              e.preventDefault();
              const form = new FormData(e.currentTarget);
              act(() => api("/organization", "PATCH", {
                name: form.get("name"), default_provider: form.get("default_provider"),
                default_model: form.get("default_model"), member_permissions: form.getAll("permissions"),
                monthly_budget_usd: Number(form.get("monthly_budget_usd")), monthly_token_quota: Number(form.get("monthly_token_quota")),
              }), "Organization saved", org.reload);
            }}>
              <input className="input" name="name" defaultValue={o.name} aria-label="Organization name" required />
              <select className="input" name="default_provider" defaultValue={o.default_provider} aria-label="Default provider">
                <option value="">Automatic provider</option>
                {Object.keys(o.configured_keys).map((p) => <option key={p}>{p}</option>)}
              </select>
              <input className="input" name="default_model" defaultValue={o.default_model} placeholder="Default model (optional)" />
              <label>Monthly budget in USD (0 = no limit)
                <input className="input mt-1" name="monthly_budget_usd" type="number" min={0} step="any" defaultValue={o.monthly_budget_usd} />
              </label>
              <label>Monthly token quota (0 = no limit)
                <input className="input mt-1" name="monthly_token_quota" type="number" min={0} step={1} defaultValue={o.monthly_token_quota} />
              </label>
              <fieldset className="flex flex-wrap gap-3">
                <legend className="mb-1 text-zinc-500">Members may</legend>
                {o.available_permissions.map((p) => (
                  <label key={p}><input type="checkbox" name="permissions" value={p} defaultChecked={o.member_permissions.includes(p)} /> {p}</label>
                ))}
              </fieldset>
              <button className="btn self-start">Save organization</button>
            </form>
            {Object.entries(o.configured_keys).map(([provider, source]) => (
              <form key={provider} className="flex gap-2" onSubmit={(e) => {
                const form = e.currentTarget;
                const { api_key } = fields(e);
                act(() => api("/organization/provider-key", "PUT", { provider, api_key }), api_key ? "Key saved" : "Key removed", org.reload, () => form.reset());
              }}>
                <input className="input" name="api_key" type="password" autoComplete="off" aria-label={`${provider} API key`}
                  placeholder={`${provider} key (${source ? `using ${source} key` : "not set"}); empty removes yours`} />
                <button className="btn">Save</button>
              </form>
            ))}
          </section>
        )}

        <section className="card">
          <h2 className="mb-2 font-medium">Members</h2>
          {members.data?.members.map((m) => (
            <div key={m.id} className="flex items-center gap-2 py-1">
              <span className="mr-auto truncate">{m.name}{!user.is_guest && ` (${m.email})`}</span>
              {admin ? (
                <select className="input w-auto!" value={m.role} aria-label="Role"
                  onChange={(e) => act(() => api(`/members/${m.id}`, "PATCH", { role: e.target.value }), "Role changed", members.reload)}>
                  {ROLES.map((r) => <option key={r}>{r}</option>)}
                </select>
              ) : <span className="text-zinc-500">{m.role}</span>}
              {admin && <button className="link" onClick={() => confirm("Remove this member?") && act(() => api(`/members/${m.id}`, "DELETE"), "Member removed", members.reload)}>Remove</button>}
            </div>
          ))}
          {members.data?.invitations.map((i) => (
            <div key={i.id} className="flex gap-2 py-1 text-zinc-500">
              <span className="mr-auto">{i.email} (invited as {i.role})</span>
              <button className="link" onClick={() => act(() => api(`/invitations/${i.id}`, "DELETE"), "Invitation cancelled", members.reload)}>Cancel</button>
            </div>
          ))}
          {admin && !user.is_guest && (
            <form className="mt-2 flex gap-2" onSubmit={(e) => {
              const body = fields(e);
              act(async () => setSecret((await api<{ invite_link: string }>("/members/invite", "POST", body)).invite_link), "Invitation created. Share the link below.", members.reload);
            }}>
              <input className="input" name="email" type="email" placeholder="Invite by email" required />
              <select className="input w-auto!" name="role" aria-label="Role">{ROLES.map((r) => <option key={r}>{r}</option>)}</select>
              <button className="btn">Invite</button>
            </form>
          )}
          <form className="mt-2 flex gap-2" onSubmit={(e) => {
            const body = fields(e);
            act(async () => {
              const created = await api<{ id: string }>("/organizations", "POST", body);
              setOrg(created.id);
              window.location.reload();
            });
          }}>
            <input className="input" name="name" placeholder="New organization name" required />
            <button className="btn">Create</button>
          </form>
        </section>

        {admin && (
          <section className="card">
            <h2 className="mb-2 font-medium">API tokens (for the MCP server)</h2>
            {tokens.data?.map((t) => (
              <div key={t.id} className="flex gap-2 py-1">
                <span className="mr-auto">{t.name} ({t.prefix}…)</span>
                <button className="link" onClick={() => confirm("Revoke this token?") && act(() => api(`/api-tokens/${t.id}`, "DELETE"), "Token revoked", tokens.reload)}>Revoke</button>
              </div>
            ))}
            <form className="mt-2 flex gap-2" onSubmit={(e) => {
              const body = fields(e);
              act(async () => setSecret((await api<{ token: string }>("/api-tokens", "POST", body)).token), "Copy the token now; it is shown only once.", tokens.reload);
            }}>
              <input className="input" name="name" placeholder="Token name" required />
              <button className="btn">Create token</button>
            </form>
          </section>
        )}
        {secret && <pre className="card overflow-x-auto">{secret}</pre>}

        <section className="card">
          <h2 className="mb-2 font-medium">Active sessions</h2>
          {sessions.data?.map((s) => (
            <div key={s.id} className="flex gap-2 py-1">
              <span className="mr-auto truncate" title={s.user_agent}>{s.ip} · {new Date(s.last_used_at).toLocaleString()} · {s.user_agent}</span>
              {s.current ? <span className="text-zinc-500">This device</span> : (
                <button className="link" onClick={() => act(() => api(`/auth/sessions/${s.id}`, "DELETE"), "Session revoked", sessions.reload)}>Revoke</button>
              )}
            </div>
          ))}
        </section>
      </div>
    </main>
  );
}

function Meter({ label, used, limit }: { label: string; used: number; limit: number }) {
  const share = limit ? Math.min(1, used / limit) : 0;
  return (
    <div>
      <p className="flex justify-between"><span>{label}</span><span className="text-zinc-500">{used.toLocaleString()}{limit ? ` of ${limit.toLocaleString()}` : " (no limit)"}</span></p>
      {!!limit && (
        <div className="mt-1 h-2 rounded-full bg-zinc-500/15">
          <div className={`h-full rounded-full ${share >= 0.8 ? "bg-red-500" : "bg-indigo-500"}`} style={{ width: `${share * 100}%` }} />
        </div>
      )}
      {share >= 0.8 && <p className="mt-1 text-red-600">{share >= 1 ? "Limit reached: AI requests are blocked." : "Over 80% used."}</p>}
    </div>
  );
}
