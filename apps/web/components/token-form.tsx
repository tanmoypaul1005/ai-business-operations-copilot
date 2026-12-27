"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { api } from "@/lib/api";

/** A small public form that posts to the API, optionally with the token from the emailed link. */
export function TokenForm({ title, path, button, done, field, withToken = true }: {
  title: string; path: string; button: string; done: string; field?: "email" | "password"; withToken?: boolean;
}) {
  const [message, setMessage] = useState("");

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    if (withToken) body.token = new URLSearchParams(window.location.search).get("token") ?? "";
    try {
      await api(path, "POST", body);
      setMessage(done);
    } catch (err) {
      setMessage((err as Error).message);
    }
  }

  return (
    <main className="m-auto w-full max-w-sm p-6">
      <h1 className="mb-6 text-2xl font-semibold">{title}</h1>
      <form onSubmit={submit} className="flex flex-col gap-3">
        {field && <input className="input" name={field} type={field} required minLength={field === "password" ? 10 : undefined}
          placeholder={field === "email" ? "Email" : "New password (10+ characters)"} />}
        <button className="btn">{button}</button>
      </form>
      {message && <p role="status" className="mt-3 text-sm">{message}</p>}
      <Link href="/login" className="mt-4 block text-sm underline">Go to sign in</Link>
    </main>
  );
}
