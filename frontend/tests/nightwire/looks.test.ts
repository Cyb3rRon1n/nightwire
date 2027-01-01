import { test } from "node:test";
import assert from "node:assert/strict";
import { hairLine, hairParts } from "../../src/lib/nightwire/looks.ts";

test("cut and colour go out as one line and come back apart", () => {
  for (const [cut, colour, line] of [["", "", ""], ["long box braids", "", "long box braids"], ["tall mohawk, shaved at the sides", "green", "tall mohawk, shaved at the sides, dyed green"], ["", "red", "the same hair, dyed red"]]) {
    assert.equal(hairLine(cut, colour), line);
    assert.deepEqual(hairParts(line), { cut, colour });
  }
  assert.equal(hairLine("completely shaved head, bald", "pink"), "completely shaved head, bald");
  assert.deepEqual(hairParts(undefined), { cut: "", colour: "" });
});
