// node tools/review/session.test.mjs : the sitting helpers in inbox.html (extracted by text)
import {readFileSync} from "node:fs"; import assert from "node:assert";
const src = readFileSync(new URL("./inbox.html", import.meta.url), "utf8");
const a = src.indexOf("const verdictOf"), b = src.indexOf("let BASE");
const isDone = r => !!(r?.verdict || (r && !r.parts && r.note));
const {sittingOf, showDone} = new Function("isDone", src.slice(a, b) + "; return {sittingOf, showDone};")(isDone);
const r = sittingOf(new Set(["a", "b", "c", "d"]), {a: {verdict: "keep"}, b: {verdict: "fix", note: "x"}, c: {parts: {u: {verdict: "redo"}, v: {verdict: "keep"}}, verdict: "redo"}});
assert.deepEqual(r, {n: 3, counts: {keep: 1, fix: 1, redo: 1, reject: 0}});
assert(!showDone(0, 0, 0) && !showDone(5, 0, 3) && showDone(20, 0, 3) && !showDone(20, 20, 3) && showDone(25, 20, 0) && showDone(3, 0, 0));
console.log("ok");
// hidden-until-answered: viewOpen
const viewOpen = new Function(src.slice(src.indexOf("const viewOpen"), src.indexOf("const opened")) + "; return viewOpen;")();
assert(!viewOpen(false, new Set(), "a") && viewOpen(true, new Set(), "a") && viewOpen(false, new Set(["a"]), "a") && !viewOpen(false, new Set(["b"]), "a"));
console.log("ok reveal");
// swipe: swipeOf
const swipeOf = new Function(src.slice(src.indexOf("const swipeOf"), src.indexOf("// One touch on the one-at-a-time")) + "; return swipeOf;")();
assert(swipeOf(90, 10) === "keep" && swipeOf(-90, -10) === "reject" && swipeOf(79, 0) === null && swipeOf(100, 60) === null && swipeOf(100, 50) === null && swipeOf(0, 200) === null && swipeOf(80, 39) === "keep");
console.log("ok swipe");
