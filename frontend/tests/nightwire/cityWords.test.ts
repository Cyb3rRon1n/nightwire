import assert from "node:assert/strict";
import { test } from "node:test";
import { firstWords } from "../../src/lib/nightwire/cityWords.ts";

test("a city word is explained once, where it first appears", () => {
  const found = firstWords(["Her status light turns amber.", null, "The torite check every status light. Chrome-ya and chrome.", "Torites again."]);
  assert.deepEqual([...found.keys()], [0, 2]);
  assert.deepEqual(found.get(2)!.map((w) => w.meaning.slice(0, 12)), ["the crews wh", "a back-alley", "machine part"]);
});

test("the Yomi Line is a place, not the word", () => {
  assert.equal(firstWords(["The Yomi Line is shut."]).size, 0);
  assert.equal(firstWords(["She listens to Yomi."]).size, 1);
});
