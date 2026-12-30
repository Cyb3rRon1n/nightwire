import type { Suggestion } from "./protocol.ts";

const label = (s: string) => s.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());

export function chipTag(s: Suggestion): string | null {
  if (!s.skill || !s.difficulty || s.chance === null) return null;
  return `${label(s.skill)} · ${s.chance}% chance`;
}

export function chipTitle(s: Suggestion): string | undefined {
  return s.skill && s.attribute ? `${label(s.attribute)} + ${label(s.skill)}${s.difficulty ? `, ${s.difficulty}` : ""}` : undefined;
}

// Red for a long shot, through amber, to green for a safe bet; the number beside it says the same without colour.
export const chanceColour = (chance: number): string => `hsl(${Math.round(Math.min(100, Math.max(0, chance)) * 1.3)} 85% 68%)`;
