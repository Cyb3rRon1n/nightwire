"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { mediaUrl } from "@/lib/nightwire/media";
import { clips, spans, wordAt, type Span, type Word } from "@/lib/nightwire/reading";

export type Reading = { line: number; at: Span | null };

// Reads story lines aloud, one after the other: by hand from a line's button, or by itself for every new line.
export function useReader(log: string[], auto: boolean) {
  const audio = useRef<HTMLAudioElement>(null);
  const queue = useRef<number[]>([]);
  const words = useRef<Span[]>([]);
  const heard = useRef(log.length);  // what was already there when the player opened the page stays quiet
  const now = useRef<number | null>(null);
  const [reading, setReading] = useState<Reading | null>(null);

  const stop = useCallback(() => {
    queue.current = [];
    now.current = null;
    audio.current?.pause();
    setReading(null);
  }, []);

  const play = useCallback((line: number, lines: string[]) => {
    const src = clips(lines).get(line), el = audio.current;
    if (!src || !el) return stop();
    now.current = line;
    words.current = [];
    setReading({ line, at: null });
    el.src = mediaUrl(src);
    el.play().catch(() => { if (now.current === line) stop(); });  // the browser wants a tap first, or the clip is gone
    fetch(mediaUrl(src.replace(/\.wav$/, ".json")))
      .then((r) => (r.ok ? r.json() : []))
      .then((w: Word[]) => { if (now.current === line) words.current = spans(lines[line], w); })
      .catch(() => { /* the line is still lit as a whole */ });
  }, [stop]);

  useEffect(() => {
    const from = heard.current;
    heard.current = log.length;
    if (!auto) return;
    const fresh = [...clips(log)].filter(([, src]) => log.lastIndexOf(`[audio: ${src}]`) >= from).map(([line]) => line);
    if (!fresh.length) return;
    queue.current.push(...fresh);
    if (now.current === null) play(queue.current.shift()!, log);
  }, [log, auto, play]);

  // Follow the clip word by word; the audio element's own time events come only four times a second.
  const line = reading?.line;
  useEffect(() => {
    if (line === undefined) return;
    let frame = 0, last = -1;
    const tick = () => {
      const i = wordAt(words.current, audio.current?.currentTime ?? 0);
      if (i !== last && words.current[i]) {
        last = i;
        setReading({ line, at: words.current[i] });
      }
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [line]);

  const next = () => {
    const following = queue.current.shift();
    if (following === undefined) stop();
    else play(following, log);
  };
  const toggle = (at: number) => {
    if (now.current === at) return stop();
    queue.current = [];
    play(at, log);
  };
  return { audio, reading, next, stop, toggle };
}
