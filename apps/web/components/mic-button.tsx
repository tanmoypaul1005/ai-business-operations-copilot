"use client";

import { Mic, Square } from "lucide-react";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";

// TypeScript's DOM types don't include the Web Speech API
type Recognition = {
  lang: string; continuous: boolean; interimResults: boolean;
  onresult: (e: { resultIndex: number; results: SpeechRecognitionResultList }) => void;
  onerror: (e: { error: string }) => void;
  onend: () => void;
  start(): void; stop(): void; abort(): void;
};
type SpeechWindow = { SpeechRecognition?: new () => Recognition; webkitSpeechRecognition?: new () => Recognition };

const engine = () => (window as unknown as SpeechWindow).SpeechRecognition ?? (window as unknown as SpeechWindow).webkitSpeechRecognition;
const subscribe = () => () => {};

const ERRORS: Record<string, string> = {
  "not-allowed": "Microphone access is blocked. Allow it in your browser settings.",
  "audio-capture": "No microphone found.",
  "no-speech": "No speech heard. Check that the right microphone is selected and not muted.",
  network: "Voice input needs an internet connection.",
  "language-not-supported": "Your browser doesn't support this voice language.",
};

/** Dictation through the browser's speech recognition. Renders nothing where it is unsupported (e.g. Firefox). */
export function MicButton({ onText, onError }: { onText: (text: string) => void; onError: (message: string) => void }) {
  const supported = useSyncExternalStore(subscribe, () => !!engine(), () => false);
  const [lang, setLang] = useState("bn-BD");
  const [listening, setListening] = useState(false);
  const [heard, setHeard] = useState(""); // words not yet final
  const active = useRef<Recognition | null>(null);

  // unmounting (e.g. the message was sent) discards anything still being recognised
  useEffect(() => () => {
    if (active.current) active.current.onresult = () => {};
    active.current?.abort();
  }, []);

  function toggle() {
    if (listening) return active.current?.stop();
    const Engine = engine();
    if (!Engine) return;
    const r = (active.current = new Engine());
    r.lang = lang;
    r.continuous = true;
    r.interimResults = true;
    r.onresult = (e) => {
      const results = Array.from(e.results).slice(e.resultIndex);
      const join = (final: boolean) => results.filter((x) => x.isFinal === final).map((x) => x[0].transcript).join(" ").trim();
      if (join(true)) onText(join(true));
      setHeard(join(false));
    };
    r.onerror = (e) => {
      if (e.error !== "aborted") onError(ERRORS[e.error] ?? "Voice input failed.");
    };
    r.onend = () => { setListening(false); setHeard(""); };
    onError("");
    r.start();
    setListening(true);
  }

  if (!supported) return null;
  return (
    <>
      {listening && <span className="max-w-48 truncate text-xs text-zinc-500" aria-live="polite">{heard || "Listening…"}</span>}
      <select className="input w-24! py-1.5! text-xs!" value={lang} disabled={listening} onChange={(e) => setLang(e.target.value)} aria-label="Voice language">
        <option value="bn-BD">বাংলা</option>
        <option value="en-US">English</option>
      </select>
      <button type="button" className={`icon-btn ${listening ? "animate-pulse text-red-500!" : ""}`} onClick={toggle}
        aria-pressed={listening} aria-label={listening ? "Stop voice input" : "Start voice input"} title={listening ? "Stop listening" : "Speak"}>
        {listening ? <Square size={16} /> : <Mic size={16} />}
      </button>
    </>
  );
}
