import { test } from "node:test";
import assert from "node:assert/strict";
import { clips, spans, wordAt } from "../../src/lib/nightwire/reading.ts";
import { chanceColour } from "../../src/lib/nightwire/chips.ts";

test("a clip belongs to the line above it, past its mood tag", () => {
  const log = ["Rain falls.", "[audio: a.wav]", "Jun: Page one.", "[mood: smile]", "[audio: b.wav]", "[felt: x]"];
  assert.deepEqual([...clips(log)], [[0, "a.wav"], [2, "b.wav"]]);
});

test("each spoken word is found in the text, repeats in order, strange ones skipped", () => {
  const text = "The tea, the price.";
  const all = spans(text, [["The", 0, 0.1], ["tea", 0.1, 0.3], ["zzz", 0.3, 0.4], ["the", 0.4, 0.5], ["price", 0.5, 0.9]]);
  assert.deepEqual(all.map((s) => text.slice(s.from, s.to)), ["The", "tea", "the", "price"]);
  assert.equal(wordAt(all, 0.45), 2);
  assert.equal(wordAt(all, -1), -1);
});

test("a poor chance is red, a good one green", () => {
  assert.equal(chanceColour(0), "hsl(0 85% 68%)");
  assert.equal(chanceColour(100), "hsl(130 85% 68%)");
});
