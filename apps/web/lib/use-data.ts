"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";

/** Loads a GET endpoint (null skips it); `reload` fetches it again after a change. */
export function useData<T>(path: string | null) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [version, setVersion] = useState(0);
  const [waiting] = useState<(() => void)[]>(() => []);

  useEffect(() => {
    if (!path) return;
    let stale = false; // a slower, older request must not overwrite a newer one
    api<T>(path)
      .then((d) => { if (!stale) { setData(d); setError(""); } })
      .catch((e) => { if (!stale) setError(e.message); })
      .finally(() => { if (!stale) waiting.splice(0).forEach((done) => done()); });
    return () => { stale = true; };
  }, [path, version, waiting]);

  const reload = useCallback(() => new Promise<void>((done) => {
    if (!path) return done();
    waiting.push(done);
    setVersion((v) => v + 1);
  }), [path, waiting]);

  return { data: path ? data : null, error, reload, setError };
}
