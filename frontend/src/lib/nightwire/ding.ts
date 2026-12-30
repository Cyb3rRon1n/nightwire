// A phone on a counter: two soft notes, made here so there is no file to fetch.
export function ding(): void {
  try {
    const audio = new AudioContext();
    [[1318.5, 0], [1760, 0.13]].forEach(([pitch, at]) => {
      const note = audio.createOscillator(), level = audio.createGain(), from = audio.currentTime + at;
      note.type = "sine";
      note.frequency.value = pitch;
      level.gain.setValueAtTime(0, from);
      level.gain.linearRampToValueAtTime(0.12, from + 0.012);
      level.gain.exponentialRampToValueAtTime(0.0008, from + 0.5);
      note.connect(level).connect(audio.destination);
      note.start(from);
      note.stop(from + 0.55);
    });
    setTimeout(() => void audio.close(), 1200);
  } catch { /* no sound on this device */ }
}
