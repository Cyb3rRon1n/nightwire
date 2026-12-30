import { AUDIO_LINE, BRACKET_LINE } from "./feed.ts";

export type Word = [word: string, start: number, end: number];
export type Span = { from: number; to: number; start: number };

// Which log line each voice clip reads: the clip is logged after its line (a mood tag may sit between them).
export function clips(log: string[]): Map<number, string> {
  const out = new Map<number, string>();
  log.forEach((line, i) => {
    const src = line.match(AUDIO_LINE)?.[1];
    if (!src) return;
    for (let at = i - 1; at >= 0; at--) {
      if (!BRACKET_LINE.test(log[at])) { out.set(at, src); return; }
    }
  });
  return out;
}

// Where each spoken word sits in the shown text. The voice engine may write a word its own way; those are skipped.
export function spans(text: string, words: Word[]): Span[] {
  const shown = text.toLowerCase();
  let at = 0;
  return words.flatMap(([word, start]) => {
    const from = shown.indexOf(word.toLowerCase(), at);
    if (from < 0 || from - at > 40) return [];
    at = from + word.length;
    return [{ from, to: at, start }];
  });
}

export const wordAt = (all: Span[], time: number): number => all.findLastIndex((s) => s.start <= time);
