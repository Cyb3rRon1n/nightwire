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
// pick the better of two: knockout / pairStep
const {knockout, pairStep, pairLine, pairPool} = new Function(src.slice(src.indexOf("const pairNext"), src.indexOf("// pairEnd")) + "; return {knockout, pairStep, pairLine, pairPool};")();
const run = (ids, pick = c => c[0], cancelAt = -1) => { let s = knockout(ids), seen = []; while (s.cur) { if (seen.length === cancelAt) return {cancelled: true, seen}; seen.push([...s.cur]); s = pairStep(s, pick(s.cur)); } return {seen, winner: s.winner, made: s.made}; };
let r2 = run([0, 1], c => c[1]); assert.deepEqual(r2.seen, [[0, 1]]); assert(r2.winner === 1 && r2.made === 1);
let r3 = run([0, 1, 2]); assert.deepEqual(r3.seen, [[0, 1], [0, 2]]); assert(r3.winner === 0);  // 2 has a bye into the final
assert.deepEqual(run([0, 1, 2], c => c[1]).seen, [[0, 1], [1, 2]]);
let r8 = run([0, 1, 2, 3, 4, 5, 6, 7], c => c[1]); assert.deepEqual(r8.seen, [[0, 1], [2, 3], [4, 5], [6, 7], [1, 3], [5, 7], [3, 7]]);
assert(r8.winner === 7 && r8.made === 7);
for (const n of [2, 3, 5, 8, 9]) assert(run([...Array(n).keys()]).made === n - 1);  // always n-1 choices
assert(run([0, 1, 2, 3], c => c[0], 1).cancelled);  // cancel half-way: nothing returned, state just dropped
const s0 = knockout([0, 1, 2]), s1 = pairStep(s0, 0); assert(s0.cur[1] === 1 && s0.made === 0 && s1 !== s0);  // pure: input untouched
assert(pairStep(s0, 9) === s0);  // not one of the pair: no change
assert(pairLine(["A", "B", "C", "D"], 1) === "Save: keep B, reject A C D" && pairLine(["1", "2"], 0, true) === "Save: pick 1");
console.log("ok pairs");
// who may enter the knockout: pictures with no owner answer (carried keeps out), never on character cards; under 2 = no button
const car = new Set(["c1", "c2"]);
assert.deepEqual(pairPool("still", ["a", "c1", "b", "c2"], car), ["a", "b"]);  // carried keeps excluded
assert.deepEqual(pairPool("character", ["a", "b", "d"], new Set()), []);  // character cards: no button
assert(pairPool("still", ["a", "c1", "c2"], car).length < 2);  // one eligible: no button
assert(pairPool("still", ["a", "b"], new Set()).length >= 2);
assert(!showDone(3, 3, 0) && showDone(4, 3, 0));  // closed with nothing left: stays closed until another answer
console.log("ok pool");
// controller: a press maps to the key once, never while held; nothing on the list answers a card
const {PAD, padKeys} = new Function(src.slice(src.indexOf("const PAD ="), src.indexOf("// padEnd")) + "; return {PAD, padKeys};")();
const pad = (...on) => Array.from({length: 17}, (_, i) => on.includes(i));
assert.deepEqual(padKeys("view", pad(), pad(0)), ["k"]); assert.deepEqual(padKeys("view", pad(0), pad(0)), []); assert.deepEqual(padKeys("view", pad(0), pad()), []);
assert.deepEqual(padKeys("typing", pad(), pad(0, 2, 3)), []); assert.deepEqual(padKeys("typing", pad(), pad(1)), ["Escape"]);
assert(!Object.values(PAD.list).some(k => "kxrdfaK".includes(k)));
console.log("ok controller");
