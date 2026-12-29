"use client";

import { useEffect, useRef } from "react";
import { serverUrl } from "@/lib/nightwire/media";
import type { Track } from "@/lib/nightwire/protocol";

const VOLUME = 0.16;
const UNDER_A_VOICE = 0.05;
const FADE = 2.5; // seconds between two tracks
const PLAY_MS = 130_000, QUIET_MS = 100_000;

// The place's music, very low. Web Audio rather than <audio loop>, which leaves a gap at the seam.
export function Music({ track, on }: { track: Track | undefined; on: boolean }) {
  const ctx = useRef<AudioContext | null>(null);
  const master = useRef<GainNode | null>(null);
  const src = track?.src, start = track?.start ?? 0, end = track?.end ?? 0, rests = track?.rests ?? true;

  useEffect(() => {
    if (!on) return;
    const audio = new AudioContext();
    const gain = audio.createGain();
    gain.gain.value = VOLUME;
    gain.connect(audio.destination);
    ctx.current = audio;
    master.current = gain;
    // Browsers keep sound off until the player touches the page.
    const wake = () => { if (audio.state === "suspended" && !document.hidden) void audio.resume(); };
    const hide = () => { if (document.hidden) void audio.suspend(); else void audio.resume(); };
    const voices = new Set<EventTarget>();
    const duck = (e: Event) => {
      if (!(e.target instanceof HTMLAudioElement)) return;
      if (e.type === "play") voices.add(e.target); else voices.delete(e.target);
      gain.gain.setTargetAtTime(voices.size ? UNDER_A_VOICE : VOLUME, audio.currentTime, 0.25);
    };
    const media = ["play", "pause", "ended"];
    window.addEventListener("pointerdown", wake);
    window.addEventListener("keydown", wake);
    document.addEventListener("visibilitychange", hide);
    media.forEach((m) => document.addEventListener(m, duck, true)); // media events don't bubble
    return () => {
      window.removeEventListener("pointerdown", wake);
      window.removeEventListener("keydown", wake);
      document.removeEventListener("visibilitychange", hide);
      media.forEach((m) => document.removeEventListener(m, duck, true));
      ctx.current = null;
      void audio.close();
    };
  }, [on]);

  useEffect(() => {
    const audio = ctx.current, out = master.current;
    if (!on || !src || !audio || !out) return;
    let gone = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let stop = () => {};
    fetch(serverUrl(src))
      .then((r) => (r.ok ? r.arrayBuffer() : Promise.reject(new Error(String(r.status)))))
      .then((data) => audio.decodeAudioData(data))
      .then((buffer) => {
        const play = () => {
          if (gone || audio.state === "closed") return;
          const node = audio.createBufferSource(), fade = audio.createGain();
          node.buffer = buffer;
          node.loop = true;
          node.loopStart = start;
          node.loopEnd = end;
          fade.gain.setValueAtTime(0, audio.currentTime);
          fade.gain.linearRampToValueAtTime(1, audio.currentTime + FADE);
          node.connect(fade).connect(out);
          node.start();
          stop = () => {
            stop = () => {};
            if (audio.state === "closed") return;
            fade.gain.cancelScheduledValues(audio.currentTime);
            fade.gain.setTargetAtTime(0, audio.currentTime, FADE / 3);
            node.stop(audio.currentTime + FADE * 2);
          };
          // A half-minute loop heard for an hour is a ringtone: play a while, then leave the city quiet for a while.
          if (rests) timer = setTimeout(() => { stop(); timer = setTimeout(play, QUIET_MS); }, PLAY_MS);
        };
        play();
      })
      .catch(() => { /* the game is fine without music */ });
    return () => { gone = true; clearTimeout(timer); stop(); };
  }, [on, src, start, end, rests]);

  return null;
}
