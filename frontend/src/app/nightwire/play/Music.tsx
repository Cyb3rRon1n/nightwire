"use client";

import { useEffect, useRef } from "react";
import { serverUrl } from "@/lib/nightwire/media";
import type { Ambience, Track } from "@/lib/nightwire/protocol";

const VOLUME = 0.16;
const UNDER_A_VOICE = 0.05;
const FADE = 2.5; // seconds between two tracks
const PLAY_MS = 130_000, QUIET_MS = 100_000;

// Each layer is the same hiss through a filter: [kind, cut-off in Hz, loudness, swells per second (0 = steady)].
type Layer = [BiquadFilterType, number, number, number];
const PLACES: Record<Ambience, Layer[]> = {
  rain: [["highpass", 2600, 0.05, 0.07], ["bandpass", 900, 0.06, 0]],
  sea: [["lowpass", 260, 0.9, 0.09], ["bandpass", 700, 0.07, 0.13]],
  indoors: [["lowpass", 170, 0.45, 0], ["bandpass", 420, 0.035, 0.05]], // the room's hum, and rain through a wall
  tunnel: [["lowpass", 110, 0.9, 0.04], ["bandpass", 240, 0.05, 0.11]],
};

function playPlace(audio: AudioContext, out: AudioNode, place: Ambience): () => void {
  const hiss = audio.createBuffer(1, audio.sampleRate * 5, audio.sampleRate);
  const data = hiss.getChannelData(0);
  for (let i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1;
  const source = audio.createBufferSource(), fade = audio.createGain(), swells: OscillatorNode[] = [];
  source.buffer = hiss;
  source.loop = true;
  fade.gain.setValueAtTime(0, audio.currentTime);
  fade.gain.linearRampToValueAtTime(1, audio.currentTime + FADE);
  fade.connect(out);
  for (const [type, cut, loud, swell] of PLACES[place]) {
    const filter = audio.createBiquadFilter(), level = audio.createGain();
    filter.type = type;
    filter.frequency.value = cut;
    level.gain.value = loud;
    source.connect(filter).connect(level).connect(fade);
    if (swell) {
      const wave = audio.createOscillator(), depth = audio.createGain();
      wave.frequency.value = swell;
      depth.gain.value = loud * 0.5;
      wave.connect(depth).connect(level.gain);
      wave.start();
      swells.push(wave);
    }
  }
  source.start();
  return () => {
    if (audio.state === "closed") return;
    fade.gain.cancelScheduledValues(audio.currentTime);
    fade.gain.setTargetAtTime(0, audio.currentTime, FADE / 3);
    [source, ...swells].forEach((n) => n.stop(audio.currentTime + FADE * 2));
  };
}

// The place's music, very low. Web Audio rather than <audio loop>, which leaves a gap at the seam.
export function Music({ track, ambience, on }: { track: Track | undefined; ambience: Ambience | undefined; on: boolean }) {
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

  useEffect(() => {
    const audio = ctx.current, out = master.current;
    if (!on || !ambience || !audio || !out) return;
    const stop = playPlace(audio, out, ambience);
    return stop;
  }, [on, ambience]);

  return null;
}
