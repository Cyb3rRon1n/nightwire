import test from "node:test";
import assert from "node:assert/strict";
import { ago, metLine } from "../../src/lib/nightwire/people.ts";

test("the people list speaks to the player", () => {
  assert.equal(metLine("spoke to Noa on their first night", "Noa"), "You met on your first night.");
  assert.equal(metLine("spoke to Kit on their first night", "Noa"), "Met Kit on their first night.");
  assert.equal(metLine('remembers Noa: "i ask the lady"', "Noa"), "Remembers you: “I ask the lady”");
  assert.equal(metLine('remembers Kit: "I sing"', "Noa"), "Remembers Kit: “I sing”");
  assert.equal(metLine("sat with them on a bad night", "Noa"), "Sat with them on a bad night");
  assert.deepEqual([ago(0), ago(1), ago(7)], ["just now", "one move ago", "7 moves ago"]);
});
