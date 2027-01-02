import type { CharacterSheet, Moment, RedactedCharacter, StateView } from "./protocol";

// Every spoken/acted log line is server-authored as "{who}: {text}" - either
// a real player_id for the player's own typed action (server/narration.py's
// `session.log.append(f"{player_id}: {action_text}")`) or an in-fiction
// character name for narrator-voiced dialogue (same file's segment loop:
// `f"{segment.speaker}: {segment.text}"`, speaker "narrator" itself getting
// no prefix at all - that's plain prose, the "narration" case below). A
// short "word(s): " prefix is dialogue by construction: the system prompt
// reserves the unprefixed form for the narrator's own prose, so this is
// safe to match on shape without a new protocol field for known speakers.
// Case isn't a signal here - the model doesn't always capitalize a
// role-based NPC name (observed live: "fixer: Rook, you don't just...").
// A sentence with a colon is nobody: "One thing will not leave you alone: …" (live, 2027-01-02). Same rule in narrator/suggestions.py.
export const SPEAKER_LINE = /^(?!You )(?![^:]* (?:is|has|will|sweeps) )((?:(?:Mr|Ms|Mrs|Dr)\. )?[A-Za-zÀ-ž][A-Za-zÀ-ž0-9'’ -]{0,39}): ([\s\S]+)$/;

// Reuses the same [tag: value] bracket convention tool results already use
// in session.log - no new StateView field for image lines.
export const IMAGE_LINE = /^\[image: (.+)\]$/;
// A picture of a player in the story (server/moments.py); its caption comes from StateView.moments.
export const MOMENT_LINE = /^\[moment: (.+)\]$/;
export const ROLL_LINE = /^\[roll: (.+)\]$/;
export const ROLL_PENDING_LINE = /^\[roll pending: .+\]$/;
// Same bracket-tag convention as IMAGE_LINE above, for synthesized narration audio.
export const AUDIO_LINE = /^\[audio: (.+)\]$/;
// Catch-all for every other bracket-tagged system line ([initiative: ...],
// [tool: ...], [tool error: ...], [audio error: ...]) - rendered as compact
// HUD meta text instead of narration prose.
export const BRACKET_LINE = /^\[.+\]$/;

export type LogEntry =
  | { kind: "own"; text: string }
  | { kind: "speaking"; text: string; name: string; character: CharacterSheet | RedactedCharacter | null }
  | { kind: "meta"; text: string }
  | { kind: "narration"; text: string };

export function classifyLine(line: string, view: StateView, playerId: string): LogEntry {
  for (const [pid, character] of Object.entries(view.characters)) {
    const prefix = `${pid}: `;
    if (line.startsWith(prefix)) {
      // Player actions are stored as "> I wait." or '> You say "hi"' (FeedPanel's composer).
      const text = line.slice(prefix.length).replace(/^>\s*/, "");
      return pid === playerId ? { kind: "own", text } : { kind: "speaking", text, name: character.name, character };
    }
  }
  if (BRACKET_LINE.test(line)) return { kind: "meta", text: line };
  const match = line.match(SPEAKER_LINE);
  if (match) {
    const [, name, text] = match;
    const own = view.characters[playerId];
    if (own && own.name === name) return { kind: "own", text };
    const teammate = Object.entries(view.characters).find(([pid, c]) => pid !== playerId && c.name === name);
    return { kind: "speaking", text, name, character: teammate ? teammate[1] : null };
  }
  return { kind: "narration", text: line };
}

// The faces the cast sheets draw (tools/export_character_art.py MOODS); the narrator tags each NPC line with one.
export const MOODS = ["neutral", "smile", "angry", "surprised", "sad", "smirk"] as const;
export type Mood = (typeof MOODS)[number];
const MOOD_LINE = /^\[mood: (\w+)\]$/;

// Who stands on the stage (stage portraits, 2026-12-02): the last NPC to speak since the player's own latest action,
// with the mood the server logged right after their line ("[mood: smile]"); neutral when it gave none.
export function stageSpeaker(log: string[], view: StateView, playerId: string): { name: string; mood: Mood } | null {
  for (let i = log.length - 1; i >= 0; i--) {
    const entry = classifyLine(log[i], view, playerId);
    if (entry.kind === "own") return null;
    if (entry.kind === "speaking" && entry.character === null) {
      const tag = log[i + 1]?.match(MOOD_LINE)?.[1];
      return { name: entry.name, mood: (MOODS as readonly string[]).includes(tag ?? "") ? (tag as Mood) : "neutral" };
    }
  }
  return null;
}

// Grouping key for messenger labels: speech from one speaker in a row shows
// the name and avatar once. Everything else breaks no group and starts none.
export function speakerKey(entry: LogEntry): string | null {
  if (entry.kind === "own") return "own";
  if (entry.kind === "speaking") return `npc:${entry.name.toLowerCase()}`;
  return null;
}

// true where a line needs its speaker label: the first line of each run.
// null entries (narration, rolls, images) end the run; undefined entries
// (lines that render nothing, or audio players) are skipped over.
export function groupStarts(keys: (string | null | undefined)[]): boolean[] {
  let previous: string | null = null;
  return keys.map((key) => {
    if (key === undefined) return false;
    const starts = key !== null && key !== previous;
    previous = key;
    return starts;
  });
}

export function sceneImages(log: string[]): string[] {
  return log.flatMap((line) => {
    const match = line.match(IMAGE_LINE);
    return match ? [match[1]] : [];
  });
}

// Bracket lines are mostly for the server and its logs (tool results, errors,
// prompts, referee notes), and remember_npc results would even leak NPC
// secrets. Show only the ones written for players; the rest stay hidden.
const PLAYER_FACING = ["[initiative: ", "[chrome installed: ", "[chrome removed: ", "[torite: ", "[selfhood: ", "[utsusemi: ", "[ooc question: ", "[ooc: ", "[phone: ", "[felt: ", "[ending: "];

export function isPlayerFacing(line: string): boolean {
  return PLAYER_FACING.some((prefix) => line.startsWith(prefix));
}

export type Backdrop = { kind: "scene" | "place"; path: string } | null;

// What sits behind the conversation: a scene image generated since the player
// arrived here wins; before that, the approved art for the place; with neither,
// the newest scene image from anywhere (or nothing).
export function pickBackdrop(images: string[], locationArt: string | null, imagesAtArrival: number): Backdrop {
  const latest = images.at(-1);
  if (latest && images.length > imagesAtArrival) return { kind: "scene", path: latest };
  if (locationArt) return { kind: "place", path: locationArt };
  return latest ? { kind: "scene", path: latest } : null;
}

export function momentCaption(m: Moment): string {
  const people = m.eyes ? m.with : m.with ? `${m.who} and ${m.with}` : m.who; // through the player's own eyes: only who they see
  return [m.title, people, m.place, `Night ${m.night}`].filter(Boolean).join(" · ");
}
