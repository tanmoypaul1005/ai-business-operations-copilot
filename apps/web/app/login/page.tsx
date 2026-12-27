"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { api, setOrg } from "@/lib/api";

export default function Login() {
  const [register, setRegister] = useState(false);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setMessage("");
    const body = Object.fromEntries(new FormData(e.currentTarget));
    try {
      const res = await api<{ verification_required?: boolean }>(`/auth/${register ? "register" : "login"}`, "POST", body);
      if (res.verification_required) setMessage("Check your email to verify your account, then sign in.");
      // full load, so no state from the previous (guest) session survives
      else {
        setOrg("");
        // eslint-disable-next-line @next/next/no-location-assign-relative-destination
        window.location.assign("/overview");
      }
    } catch (err) {
      setMessage((err as Error).message);
    }
    setBusy(false);
  }

  return (
    <main className="m-auto w-full max-w-sm p-6">
      <h1 className="mb-6 text-2xl font-semibold">{register ? "Create account" : "Sign in"}</h1>
      <form onSubmit={submit} className="flex flex-col gap-3">
        {register && (
          <>
            <input className="input" name="name" placeholder="Your name" required />
            <input className="input" name="organization_name" placeholder="Organization name" required />
          </>
        )}
        <input className="input" name="email" type="email" placeholder="Email" required />
        <input className="input" name="password" type="password" placeholder="Password" minLength={register ? 10 : 1} required />
        {register && <p className="text-xs text-zinc-500">At least 10 characters.</p>}
        <button className="btn" disabled={busy}>{busy ? "Please wait…" : register ? "Register" : "Sign in"}</button>
      </form>
      {message && <p role="alert" className="mt-3 text-sm text-red-600">{message}</p>}
      <Link href="/forgot-password" className="mb-1 block text-sm underline">Forgot password?</Link>
      <button className="mt-4 text-sm underline" onClick={() => { setRegister(!register); setMessage(""); }}>
        {register ? "I already have an account" : "Create a new account"}
      </button>
      <Link href="/overview" className="mt-3 block text-sm text-zinc-500 underline">
        Continue without an account
      </Link>
    </main>
  );
}
