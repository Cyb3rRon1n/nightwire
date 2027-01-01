import test from "node:test";
import assert from "node:assert/strict";
import { portraitFor } from "../../src/lib/nightwire/portrait.ts";

test("one letter a word: Noa's empty frame does not say NO", () => {
  assert.equal(portraitFor("netrunner", "Noa").initials, "N");
  assert.equal(portraitFor("solo", "Captain  Ide").initials, "CI");
  assert.equal(portraitFor("solo", " ").initials, "?");
});
