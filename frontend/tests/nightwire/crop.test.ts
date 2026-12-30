import assert from "node:assert/strict";
import test from "node:test";
import { clampCrop, cropBox, FRAME, START } from "../../src/lib/nightwire/crop.ts";

test("the crop has the portrait's shape and never leaves the photo", () => {
  for (const [w, h] of [[4000, 3000], [3000, 4000], [500, 500]]) {
    for (const crop of [START, { zoom: 3, x: 0, y: 0 }, { zoom: 99, x: 1, y: 1 }, { zoom: 0.1, x: 2, y: -3 }]) {
      const c = clampCrop(w, h, crop);
      const b = cropBox(w, h, c);
      assert.ok(Math.abs(b.width / b.height - FRAME.width / FRAME.height) < 1e-6);
      assert.ok(b.left >= -1e-6 && b.top >= -1e-6 && b.left + b.width <= w + 1e-6 && b.top + b.height <= h + 1e-6);
    }
  }
});

test("zooming in on one side of a group photo leaves the other side out", () => {
  const c = clampCrop(4000, 3000, { zoom: 2, x: 0.8, y: 0.4 });
  assert.ok(cropBox(4000, 3000, c).left > 2000);
});
