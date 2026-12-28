import assert from "node:assert/strict";
import test from "node:test";
import { BUILDS } from "../../src/lib/nightwire/builds.ts";

// The server's own numbers (ruleset/chargen.py, ruleset/skills.py): 10 each, +1 for the role's own, 12 to spend, 14 at most; 8 skill points.
test("every ready-made build spends exactly the points the server allows", () => {
  assert.deepEqual(Object.keys(BUILDS).sort(), ["fixer", "netrunner", "solo", "techie"]);
  for (const [role, b] of Object.entries(BUILDS)) {
    const sum = (o: Record<string, number>) => Object.values(o).reduce((a, n) => a + n, 0);
    assert.equal(sum(b.attributes), 61 + 12, role);
    assert.ok(Object.values(b.attributes).every((n) => n >= 10 && n <= 14), role);
    assert.equal(sum(b.skills), 8, role);
    assert.ok(Object.values(b.skills).every((n) => n <= 3), role);
  }
});
