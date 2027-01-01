import { test } from "node:test";
import assert from "node:assert/strict";
import { thingLines } from "../../src/lib/nightwire/things.ts";

test("each thing says itself in plain words", () => {
  assert.deepEqual(thingLines("folding knife", ["Mama Sato"]).map((t) => t.text), ["I use my folding knife.", "I show Mama Sato my folding knife.", "I give Mama Sato my folding knife."]);
  assert.equal(thingLines("a little cash", ["customer"])[2].text, "I give the customer a little cash.");
  assert.equal(thingLines("Jun's sealed case", [])[0].text, "I use Jun's sealed case.");
});
