// The story says "torite" and "status light" and never explains them (the narrator is told not to). The first time one
// shows up it can be tapped. Same meanings as [glossary] in narrator/worlds/kuroshio.toml.
const MEANING: Record<string, string> = {
  "chrome-ya": "a back-alley clinic that fits chrome, or its doctor",
  chrome: "machine parts in a body, mostly bought on credit",
  "status light": "the small light on chrome: green is paid, amber is late, red is overdue. Mentioning it is rude",
  torite: "the crews who take chrome back when it isn’t paid for",
  giri: "a favour you owe and have to return",
  keiretsu: "one of the five company houses that run the city",
  oyabun: "the boss of a yakuza clan",
  yomi: "the deep net, where what is left of the dead lingers",
  "going to the lantern": "dying",
  tsukumogami: "an old machine that woke up",
  utsusemi: "a rented body that an AI wears",
  noren: "the short curtain in a shop’s doorway",
  enka: "old, sad Japanese ballads",
  pachinko: "a noisy gambling machine full of steel balls",
  izakaya: "a small pub that serves food",
};
const ANY = new RegExp(`(?<![\\w-])(?:${Object.keys(MEANING).join("|")})s?(?![\\w-])`, "gi");

export type CityWord = { from: number; to: number; meaning: string };
const key = (word: string) => { const w = word.toLowerCase(); return w in MEANING ? w : w.replace(/s$/, ""); };

/** Per line, the words that appear there for the first time in the story. Names ("the Yomi Line", "Old Hara's Chrome-ya") stay plain. */
export function firstWords(lines: (string | null)[]): Map<number, CityWord[]> {
  const seen = new Set<string>();
  const out = new Map<number, CityWord[]>();
  lines.forEach((text, i) => {
    for (const m of text?.matchAll(ANY) ?? []) {
      const word = key(m[0]);
      if (seen.has(word) || /^ Line\b/.test(text!.slice(m.index + m[0].length))) continue;
      seen.add(word);
      out.set(i, [...(out.get(i) ?? []), { from: m.index, to: m.index + m[0].length, meaning: MEANING[word] }]);
    }
  });
  return out;
}
