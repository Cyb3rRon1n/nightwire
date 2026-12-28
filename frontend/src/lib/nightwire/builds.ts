// Ready-made points per role, so a newcomer can play without touching 20 buttons (beginner playtest 2026-12-27: Sam
// skipped them and nearly every roll said 10-20%). They spend the whole budget; "Fine-tune" can still change them.
export interface Build { attributes: Record<string, number>; skills: Record<string, number> }

export const BUILDS: Record<string, Build> = {
  solo: {
    attributes: { body: 14, reflexes: 14, tech: 10, cool: 12, intellect: 12, presence: 11 },
    skills: { ranged_combat: 3, melee: 2, athletics: 1, stealth: 1, perception: 1 },
  },
  netrunner: {
    attributes: { body: 10, reflexes: 12, tech: 14, cool: 12, intellect: 14, presence: 11 },
    skills: { hacking: 3, perception: 2, engineering: 1, stealth: 1, deduction: 1 },
  },
  techie: {
    attributes: { body: 12, reflexes: 12, tech: 14, cool: 11, intellect: 12, presence: 12 },
    skills: { engineering: 3, perception: 2, hacking: 1, demolitions: 1, athletics: 1 },
  },
  fixer: {
    attributes: { body: 11, reflexes: 12, tech: 10, cool: 14, intellect: 12, presence: 14 },
    skills: { persuasion: 3, streetwise: 2, perception: 1, stealth: 1, intimidation: 1 },
  },
};
