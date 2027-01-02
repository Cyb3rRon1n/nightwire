"use client";

import { Fragment, useEffect, useRef, useState } from "react";
import type { CharacterSheet, ClientMessage, RedactedCharacter, RollResult, StateView, Suggestion } from "@/lib/nightwire/protocol";
import { portraitFor } from "@/lib/nightwire/portrait";
import { mediaUrl, serverUrl } from "@/lib/nightwire/media";
import { AUDIO_LINE, IMAGE_LINE, MOMENT_LINE, ROLL_LINE, ROLL_PENDING_LINE, classifyLine, groupStarts, isPlayerFacing, momentCaption, pickBackdrop, sceneImages, speakerKey, stageSpeaker } from "@/lib/nightwire/feed";
import { chanceColour, chipTag, chipTitle } from "@/lib/nightwire/chips";
import { npcColour, npcPortrait } from "@/lib/nightwire/npcColour";
import { PendingRollCard, RollResultCard } from "../RollCard";
import { ChromeOfferCard } from "../ChromeOfferCard";
import { browserStore, readFlag, writeFlag } from "@/lib/nightwire/safeStorage";
import { clips } from "@/lib/nightwire/reading";
import { firstWords, type CityWord } from "@/lib/nightwire/cityWords";
import { FloorPlan } from "./FloorPlan";
import { RateTurn } from "./RateTurn";
import { StandIn } from "./StandIn";
import { useReader, type Reading } from "./useReader";

// Client-side text transform only, no protocol-level mode field - same
// pattern as open-dungeon's own Do/Say/Story composer (frontend/src/app/page.tsx).
type ComposerMode = "do" | "say";

const COMPOSER_MODES: Array<{ value: ComposerMode; label: string; placeholder: string }> = [
  { value: "do", label: "Do", placeholder: "What do you do?" },
  { value: "say", label: "Say", placeholder: "What do you say?" },
];

// server/narration.py rejects actions over 1000 characters, and the Say
// wrapper below adds up to 12 ('> You say ""'), so the box stops at 980.
const MAX_INPUT = 980;
const COUNTER_FROM = 800;
const READ_KEY = "nightwire-read-aloud";

function formatComposerInput(mode: ComposerMode, text: string): string {
  const trimmed = text.trim();
  if (mode === "do") return `> ${trimmed}`;
  const quoted = /^["'].*["']$/.test(trimmed) ? trimmed : `"${trimmed}"`;
  return `> You say ${quoted}`;
}

const isAiOf = (view: StateView, pid: string) =>
  (view.characters[pid] as { lifepath?: string } | undefined)?.lifepath === "tsukumogami";

const reducedMotion = () => typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

// A real portrait when the viewer may see one (their own character only;
// teammates' portrait_path is redacted server-side, see server/views.py),
// initials otherwise. A city person has their approved portrait, a stranger a plain figure.
function SpeakerAvatar({ name, character, colour, look }: { name: string; character?: CharacterSheet | RedactedCharacter | null; colour: string; look?: "female" | "male" }) {
  const portraitPath = character && "portrait_path" in character ? character.portrait_path : null;
  // NPCs have no sheet: an approved design's portrait if there is one, served by the game server.
  const npcArt = character ? null : npcPortrait(name);
  const frame = { border: `1.5px solid ${colour}` };
  if (portraitPath || npcArt) {
    // eslint-disable-next-line @next/next/no-img-element
    return <img src={portraitPath ? mediaUrl(portraitPath) : serverUrl(npcArt!)} alt="" className="nw-face" style={frame} />;
  }
  if (!character) return <StandIn look={look} colour={colour} />;
  const { initials } = portraitFor(character?.role ?? name, name);
  return (
    <span className="nw-face flex items-center justify-center text-sm font-semibold" style={{ ...frame, color: colour, background: "#0b0d11" }}>
      {initials}
    </span>
  );
}

// Visual-novel stage (2026-12-02): the NPC who spoke last this turn, larger than the line icon. The approved dark
// portrait, not the mood faces: those are drawn on light grey and stood out as white cards over the night (owner 2026-12-28).
function StagePortrait({ name, compact }: { name: string; compact: boolean }) {
  const [broken, setBroken] = useState<string[]>([]);
  const src = [npcPortrait(name)].find((p) => p && !broken.includes(p));
  if (!src) return null;
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img key={src} src={serverUrl(src)} alt="" aria-hidden="true" onError={() => setBroken((b) => [...b, src])}
      className={compact ? "nw-stage nw-stage-compact" : "nw-stage"} style={{ borderColor: npcColour(name) }} />
  );
}

// Keeps the old image under the new one until it has loaded, then fades it in.
function SceneBackdrop({ src }: { src: string }) {
  const [shown, setShown] = useState(src);
  const [incoming, setIncoming] = useState<string | null>(null);
  if (src !== shown && src !== incoming) setIncoming(src); // derived state, set during render
  const settle = () => {
    if (incoming) setShown(incoming);
    setIncoming(null);
  };
  return (
    <>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img className="nw-scene-bg" src={shown} alt="" />
      {incoming && (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          className="nw-scene-bg"
          src={incoming}
          alt=""
          style={{ opacity: 0 }}
          onLoad={(e) => {
            if (reducedMotion()) settle();
            else e.currentTarget.style.opacity = "1";
          }}
          onTransitionEnd={settle}
        />
      )}
    </>
  );
}

// The bottom, unless that would push the player's newest own line up under the fade at the top of the feed: then
// stop with that line just below the fade, so a long reply is read from its start (playthrough 2026-11-07).
const FADE = 36;
function newestTarget(el: HTMLDivElement): number {
  const bottom = el.scrollHeight - el.clientHeight;
  // A roll or an offer waits for a tap: its button sat under the edge of a phone (test game 2026-12-29).
  if (el.querySelector(".nw-btn-primary")) return bottom;
  const own = el.querySelectorAll<HTMLElement>(".nw-line-own, [data-own], .nw-roll-card");
  const last = own[own.length - 1];
  if (!last) return bottom;
  return Math.min(bottom, Math.max(0, last.offsetTop - FADE));
}

const AWAY_MS = 6 * 3600 * 1000;

export function FeedPanel({ view, playerId, send, error, errorSeq, sceneArt, chips = true, dev = false, onOpenGallery, onOpenPhone, compact = false, draft = null, onDraftTaken }: {
  view: StateView;
  playerId: string;
  send: (msg: ClientMessage) => void;
  error: string | null;
  errorSeq: number;
  sceneArt: boolean;
  chips: boolean;
  dev?: boolean;
  onOpenGallery: (index: number) => void;
  onOpenPhone: () => void;
  compact?: boolean;
  draft?: { text: string; seq: number } | null;  // a travel line from the district map's Go
  onDraftTaken?: () => void;
}) {
  const [composerMode, setComposerMode] = useState<ComposerMode>("do");
  // Half a sentence was gone after a look at the map (rough test 2027-01-02).
  const typedKey = `nightwire-typed:${view.session_id}:${playerId}`;
  const [composerText, setComposerText] = useState(() => browserStore.getItem(typedKey) ?? "");
  useEffect(() => { browserStore.setItem(typedKey, composerText); }, [typedKey, composerText]);
  const [sending, setSending] = useState(false);
  const [sent, setSent] = useState("");  // shown at once, until the story answers (playtest: the phone looked dead while waiting)
  const [askBack, setAskBack] = useState(false);  // "Take back" was tapped once
  const askedAt = useRef<number | undefined>(undefined);  // view.answered and errorSeq when the message went out
  const errorAt = useRef(errorSeq);
  const [rolling, setRolling] = useState(false);
  const [combatActionPending, setCombatActionPending] = useState(false);
  const listRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  // The story opens ready to type: the box was 18 Tabs away (keyboard test 2027-01-02). Not on a phone, where its keyboard would cover the story.
  useEffect(() => { if (matchMedia("(pointer: fine)").matches) inputRef.current?.focus({ preventScroll: true }); }, []);
  const ideasRef = useRef<HTMLDivElement>(null);
  const [pinned, setPinned] = useState(true);
  const pinnedRef = useRef(true);
  const [unseen, setUnseen] = useState(false);
  // The district map's Go fills the box (React's "adjust state when a prop changes"); the player still sends it.
  const [draftSeq, setDraftSeq] = useState(0);
  if (draft && draft.seq !== draftSeq) {
    setDraftSeq(draft.seq);
    setComposerText(draft.text);
    setComposerMode("do");
  }
  useEffect(() => {
    if (!draftSeq) return;
    inputRef.current?.focus();
    onDraftTaken?.();
  }, [draftSeq]); // eslint-disable-line react-hooks/exhaustive-deps -- once per new draft, not per parent render

  // The only signal a sent action resolved is the next broadcast this
  // connection receives - the protocol has no per-request ack. Key on
  // errorSeq, not error: a repeated identical error string is Object.is-equal.
  useEffect(() => {
    /* eslint-disable react-hooks/set-state-in-effect -- syncing to an
     * external system (websocket broadcasts), not derivable during render. */
    if (view.answered === undefined || view.answered !== askedAt.current || errorSeq !== errorAt.current) setSending(false);
    setRolling(false);
    setCombatActionPending(false);
    /* eslint-enable react-hooks/set-state-in-effect */
  }, [view, errorSeq]);

  // A message lost to a dropped connection must not lock the box for good.
  useEffect(() => {
    if (!sending) return;
    const t = setTimeout(() => setSending(false), 120_000);
    return () => clearTimeout(t);
  }, [sending]);

  const myRollPending = Boolean(view.pending_rolls?.[playerId]);
  // Stick to the newest line unless the player has scrolled up to read.
  useEffect(() => {
    const el = listRef.current;
    if (!el) return;
    if (pinned || myRollPending) el.scrollTop = newestTarget(el);  // a roll waits for them, wherever they were reading
    else setUnseen(true); // eslint-disable-line react-hooks/set-state-in-effect -- reacting to new socket lines
  }, [view.log.length, sending, myRollPending]); // eslint-disable-line react-hooks/exhaustive-deps -- only new lines matter

  // A picture lands under a story the player is still reading: say it is there.
  const momentCount = view.moments?.length ?? 0;
  const seenMoments = useRef(momentCount);
  useEffect(() => {
    if (momentCount > seenMoments.current) setUnseen(true);
    seenMoments.current = momentCount;
  }, [momentCount]);

  // Images load after the jump to the bottom and push the newest lines out of
  // view, so a loading image re-pins the feed if the player was at the bottom.
  const sizeRef = useRef("");
  function stickToBottom() {
    const el = listRef.current;
    if (!el || !pinnedRef.current) return;
    sizeRef.current = `${el.scrollHeight} ${el.clientHeight}`;
    el.scrollTop = newestTarget(el);
  }

  // Bigger letters, a turned phone, a longer answer in the box: the story fell several turns back (zoom test 2027-01-02).
  useEffect(() => {
    const el = listRef.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const watch = new ResizeObserver(stickToBottom);
    watch.observe(el);
    if (el.firstElementChild) watch.observe(el.firstElementChild);
    return () => watch.disconnect();
  }, []);

  function onScroll() {
    const el = listRef.current;
    if (!el) return;
    // The story grew under them (a picture, bigger letters): nobody scrolled away, though it stopped following (zoom test 2027-01-02).
    if (pinnedRef.current && sizeRef.current !== `${el.scrollHeight} ${el.clientHeight}`) return stickToBottom();
    // At the bottom, or parked at the newest-line stop: both count as following the conversation.
    const atBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 48 || Math.abs(el.scrollTop - newestTarget(el)) < 4;
    pinnedRef.current = atBottom;
    setPinned(atBottom);
    if (atBottom) setUnseen(false);
  }

  const [aloud, setAloud] = useState(() => readFlag(browserStore, READ_KEY, false));
  const { audio: readerAudio, reading, next: readNext, stop: stopReading, toggle: toggleLine } = useReader(view.log, aloud);
  const voiced = clips(view.log);
  function toggleAloud() {
    writeFlag(browserStore, READ_KEY, !aloud);
    if (aloud) stopReading();
    setAloud(!aloud);
  }
  const lineProps = (i: number) => ({ "data-reading": reading?.line === i || undefined });
  // Tab stops only at the newest turn: the suggestions lay behind every line of the story (keyboard test 2027-01-02).
  const stop = (i: number) => (i < lastOwn ? -1 : undefined);
  const voice = (i: number) => voiced.has(i) && <VoiceButton playing={reading?.line === i} tab={stop(i)} onClick={() => toggleLine(i)} />;

  const me = view.characters[playerId];
  const goal = view.active_objectives[0];
  const lastRollIndex = view.log.findLastIndex((l) => ROLL_LINE.test(l));
  const entries = view.log.map((line) => classifyLine(line, view, playerId));
  // Images and rolls end a speaker's run; lines that render nothing (or only an audio player) don't.
  const starts = groupStarts(entries.map((entry, i) => {
    const line = view.log[i];
    if (IMAGE_LINE.test(line) || MOMENT_LINE.test(line) || ROLL_LINE.test(line)) return null;
    if (AUDIO_LINE.test(line) || ROLL_PENDING_LINE.test(line) || (entry.kind === "meta" && !isPlayerFacing(entry.text))) return undefined;
    return speakerKey(entry);
  }));
  const images = sceneImages(view.log);
  const cityWords = firstWords(entries.map((e) => (e.kind === "narration" || e.kind === "speaking" ? e.text : null)));
  const lastOwn = entries.findLastIndex((e) => e.kind === "own");
  // How many scene images existed when the player got here: newer ones replace the place's approved art.
  const [arrival, setArrival] = useState({ location: view.location, images: images.length });
  if (arrival.location !== view.location) setArrival({ location: view.location, images: images.length }); // derived state, set during render
  const pick = pickBackdrop(images, view.location_art ?? null, arrival.images);
  const art = pick && (pick.kind === "place" ? serverUrl(pick.path) : mediaUrl(pick.path));
  const backdrop = sceneArt && art && !compact;
  const onStage = (backdrop || (compact && sceneArt && art)) ? stageSpeaker(view.log, view, playerId) : null;
  let imageIndex = -1;

  function handleSendAction(event: React.FormEvent) {
    event.preventDefault();
    if (!composerText.trim() || sending) return;
    stopReading();  // the player moves on
    send({ type: "action", text: formatComposerInput(composerMode, composerText) });
    askedAt.current = view.answered;
    errorAt.current = errorSeq;
    setSent(composerText.trim());
    setComposerText("");
    setSending(true);
    setPinned(true);
    pinnedRef.current = true;
    if (inputRef.current) inputRef.current.style.height = "auto";
  }

  function sendChip(s: Suggestion) {
    if (sending) return;
    stopReading();
    send({ type: "action", text: s.text, chip: s.id });
    askedAt.current = view.answered;
    errorAt.current = errorSeq;
    setSent(s.text);
    setSending(true);
    setPinned(true);
    pinnedRef.current = true;
    inputRef.current?.focus();
  }

  function takeBack() {
    if (sending) return;
    setAskBack(false);
    stopReading();
    send({ type: "action", text: "undo" });
    askedAt.current = view.answered;
    errorAt.current = errorSeq;
    setSent("undo");
    setSending(true);
    setPinned(true);
    pinnedRef.current = true;
    inputRef.current?.focus();
  }

  // A spot on the floor plan is the suggestion with the same words; without one it is sent as if typed.
  function actOnPlan(text: string) {
    const chip = view.suggestions?.find((s) => s.text === text);
    if (chip) return sendChip(chip);
    if (sending) return;
    stopReading();
    send({ type: "action", text: `> ${text}` });
    askedAt.current = view.answered;
    errorAt.current = errorSeq;
    setSent(text);
    setSending(true);
  }

  function combat(message: ClientMessage) {
    send(message);
    setCombatActionPending(true);
  }

  // Back after hours or days: one more suggestion, never a pop-up (owner's pick: nothing opens by itself).
  const seenKey = `nightwire-seen:${view.session_id}:${playerId}`;
  const [away, setAway] = useState(() => { const at = Number(browserStore.getItem(seenKey)); return at > 0 && Date.now() - at > AWAY_MS; });
  useEffect(() => { browserStore.setItem(seenKey, String(Date.now())); }, [seenKey, view.log.length]);

  // On phones they sit at the end of the story, so the story has the screen (owner's go-ahead 2026-12-28).
  const suggestions = chips && !sending && !myRollPending && (view.suggestions?.length ?? 0) > 0 && (
          <div ref={ideasRef} className="nw-suggestions" role="group" aria-label="Suggested actions">
            {away && (
              <button type="button" className="nw-suggestion" title="A short reminder. It costs no turn." onClick={() => { setAway(false); actOnPlan("Where was I?"); }}>
                <span>Where was I?</span>
                <span className="nw-suggestion-tag">Reminder</span>
              </button>
            )}
            {view.suggestions!.map((s) => {
              const tag = chipTag(s);
              return (
                <button key={s.id} type="button" className="nw-suggestion" title={chipTitle(s)} data-odds={tag ? true : undefined} data-said={s.text.startsWith("“") || undefined}
                  style={tag ? { "--odds": chanceColour(s.chance!) } as React.CSSProperties : undefined} onClick={() => sendChip(s)}>
                  <span>{s.text}</span>
                  {s.goal && <span className="nw-suggestion-tag" data-difficulty="moderate">Goal</span>}
                  {tag && <span className="nw-suggestion-tag nw-odds">{tag}</span>}
                </button>
              );
            })}
          </div>
        );

  // After a long answer a phone showed no suggestion, and nothing said they were further down (screen test 2027-01-01).
  const [ideasBelow, setIdeasBelow] = useState(false);
  const hasIdeas = compact && Boolean(suggestions);
  useEffect(() => {
    const el = ideasRef.current;
    if (!hasIdeas || !el) return;
    const watch = new IntersectionObserver(([e]) => setIdeasBelow(!e.isIntersecting), { root: listRef.current });
    watch.observe(el);
    return () => {
      watch.disconnect();
      setIdeasBelow(false);
    };
  }, [hasIdeas]);

  return (
    <section aria-label="Conversation" className="relative flex h-full min-h-0 flex-col overflow-hidden">
      {backdrop && <SceneBackdrop src={art} />}
      {backdrop && <div className="nw-scene-scrim" aria-hidden="true" />}

      {compact && sceneArt && art && (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={art} alt="" className="nw-strip w-full shrink-0 object-cover" style={{ height: 118, borderBottom: "1.5px solid var(--nw-frame-cool)" }} />
      )}
      {onStage && <StagePortrait name={onStage.name} compact={compact} />}
      <div className={(backdrop ? "nw-scene-title" : `nw-scene-title nw-scene-title-plain${compact && sceneArt && art ? " nw-scene-title-over" : ""}`) + (onStage && backdrop ? " nw-scene-title-staged" : onStage && compact ? " nw-scene-title-beside" : "")}>
        <h1>{view.location ?? "Kuroshio"}</h1>
        {goal && <p className="nw-goal"><b>Goal</b> {goal}</p>}
        {view.episode?.clock && <p className="nw-goal"><b>Clock</b> {view.episode.clock}</p>}
        {!view.episode?.plan && !!view.episode?.parts?.length && (
          <ul className="nw-jobs" aria-label="Jobs to share">
            {view.episode.parts.map((p) => <li key={p.label} data-done={p.by ? true : undefined}>{p.by ? "✓" : "○"} {p.label}{p.by && <small> {p.by}</small>}</li>)}
          </ul>
        )}
      </div>

      <div ref={listRef} role="log" aria-label="Story" onScroll={onScroll} className="nw-feed relative min-h-0 flex-1 overflow-y-auto px-4 pb-4 sm:px-8">
        {view.log.map((line, i) => {
          if (ROLL_PENDING_LINE.test(line)) return null;
          const rollMatch = line.match(ROLL_LINE);
          if (rollMatch) {
            try {
              const roll = JSON.parse(rollMatch[1]) as RollResult;
              return <RollResultCard key={i} roll={roll} animate={i === lastRollIndex} isAi={isAiOf(view, roll.player_id)} />;
            } catch {
              return <p key={i} className="nw-hud text-xs" style={{ color: "#9aa3ad" }}>{line}</p>;
            }
          }
          const imageMatch = line.match(IMAGE_LINE);
          if (imageMatch) {
            const counted = ++imageIndex;
            const index = view.images?.includes(imageMatch[1]) ? view.images.indexOf(imageMatch[1]) : counted;
            return (
              <button key={i} type="button" className="nw-scene-frame" tabIndex={stop(i)} onClick={() => onOpenGallery(index)} aria-label={`Open scene image ${index + 1} in the gallery`}>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={mediaUrl(imageMatch[1])} alt="" loading="lazy" className="block w-full" onLoad={stickToBottom} />
              </button>
            );
          }
          const momentMatch = line.match(MOMENT_LINE);
          if (momentMatch) {
            const at = (view.moments ?? []).findIndex((m) => m.path === momentMatch[1]);
            const caption = at >= 0 ? momentCaption(view.moments![at]) : "A moment";
            const big = view.moments?.[at];
            return (
              <figure key={i} className={big?.title ? "nw-moment nw-cinema" : big?.eyes ? "nw-moment nw-eyes" : "nw-moment"}>
                <button type="button" tabIndex={stop(i)} onClick={() => onOpenGallery((view.images?.length ?? images.length) + Math.max(at, 0))} aria-label={`Open the picture: ${caption}`}>
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={mediaUrl(momentMatch[1])} alt="" loading="lazy" onLoad={stickToBottom} />
                  {big?.title && <span className="nw-cinema-title"><b>{big.title}</b>{big.line && <i>{big.line}</i>}</span>}
                </button>
                <figcaption className="nw-moment-caption">{big?.title ? momentCaption({ ...big, title: "" }) : caption}</figcaption>
              </figure>
            );
          }
          if (ROLL_LINE.test(view.log[i + 1] ?? "") && / rolls .+ vs /.test(line)) return null;  // the card below says the same
          if (AUDIO_LINE.test(line)) return null;  // its button sits on the line it reads

          const entry = entries[i];
          if (entry.kind === "own") {
            return (
              <div key={i} className="nw-line-own">
                {starts[i] ? <SpeakerAvatar name={me.name} character={me} colour="var(--nw-cyan)" /> : <span className="nw-avatar-gap" />}
                <div>
                  {starts[i] && <div className="nw-speaker" style={{ color: "var(--nw-cyan)" }}>{me.name}</div>}
                  <div className="nw-speech" style={{ color: "#c9f6f7" }}>{entry.text.replace(/^You say "([\s\S]*)"$/, "“$1”")}</div>
                  {i === lastOwn && view.can_take_back && !sending && (
                    <div className="nw-takeback">
                      {askBack && <button type="button" onClick={() => setAskBack(false)}>Keep it</button>}
                      <button type="button" data-sure={askBack || undefined} onClick={askBack ? takeBack : () => setAskBack(true)}>{askBack ? "Yes, take it back" : "Take back"}</button>
                    </div>
                  )}
                </div>
              </div>
            );
          }
          if (entry.kind === "speaking") {
            const teammate = entry.character !== null;
            const colour = teammate ? "var(--nw-cyan)" : npcColour(entry.name);
            return (
              <div key={i} {...lineProps(i)} className={teammate ? "nw-line-own nw-line-teammate" : "nw-line-npc"}>
                {starts[i] ? <SpeakerAvatar name={entry.name} character={entry.character} colour={colour} look={view.speakers?.[entry.name.toLowerCase()]} /> : <span className="nw-avatar-gap" />}
                <div>
                  {starts[i] && <div className="nw-speaker" style={{ color: colour }}>{entry.name}</div>}
                  <div className="nw-speech" style={{ color: teammate ? "#c9f6f7" : colour }}><Words text={entry.text} skip={line.length - entry.text.length} reading={reading} line={i} known={cityWords.get(i)} tab={stop(i)} />{voice(i)}</div>
                </div>
              </div>
            );
          }
          if (entry.kind === "meta" && !isPlayerFacing(entry.text)) return null;
          if (entry.kind === "meta" && (entry.text.startsWith("[ooc question: ") || entry.text.startsWith("[ooc: "))) {
            const question = entry.text.startsWith("[ooc question: ");
            return (
              <p key={i} className="nw-ooc" data-own={question || undefined}>
                <span className="nw-ooc-label">{question ? "You asked" : "Game"}</span>
                {entry.text.slice(question ? "[ooc question: ".length : "[ooc: ".length, -1).split(" ¶ ").map((part, n) => <span key={n} className="block">{part}</span>)}
              </p>
            );
          }
          if (entry.kind === "meta" && entry.text.startsWith("[phone: ")) {
            const [who, ...rest] = entry.text.slice("[phone: ".length, -1).split(": ");
            return (
              <button key={i} type="button" className="nw-sms" tabIndex={stop(i)} onClick={onOpenPhone} title="Open your phone">
                <SpeakerAvatar name={who} colour="var(--nw-gold)" look={view.speakers?.[who.toLowerCase()]} />
                <span className="nw-sms-body">
                  <span className="nw-sms-from">{who} <i>text message</i></span>
                  <span className="nw-sms-bubble">{rest.join(": ")}</span>
                </span>
              </button>
            );
          }
          if (entry.kind === "meta" && entry.text.startsWith("[ending: ")) {
            const [title, text] = entry.text.slice("[ending: ".length, -1).split(" | ");
            return (
              <section key={i} className="nw-ending" aria-label="The end of the night">
                <small>{view.episode?.title}</small>
                <h2>{title}</h2>
                <p>{text}</p>
              </section>
            );
          }
          if (entry.kind === "meta" && entry.text.startsWith("[felt: ")) {
            return <p key={i} className="nw-felt">{entry.text.slice("[felt: ".length, -1)}</p>;
          }
          const notice = entry.kind === "meta" && ["[torite: ", "[selfhood: ", "[utsusemi: "].find((p) => entry.text.startsWith(p));
          if (notice) {
            return (
              <p key={i} className="nw-system">
                {notice === "[selfhood: " ? `Selfhood ${entry.text.slice(notice.length, -1)}` : entry.text.slice(notice.length, -1)}
              </p>
            );
          }
          if (entry.kind === "meta") return <p key={i} className="nw-hud text-center text-xs" style={{ color: "#9aa3ad" }}>{entry.text.slice(1, -1)}</p>;
          return <p key={i} {...lineProps(i)} className="nw-line-narrator"><Words text={entry.text} reading={reading} line={i} known={cityWords.get(i)} tab={stop(i)} />{voice(i)}</p>;
        })}
        {!sending && <RateTurn view={view} send={send} dev={dev} />}
        {view.pending_chrome_offers?.[playerId] && (
          <ChromeOfferCard
            chromeId={view.pending_chrome_offers[playerId]}
            isAi={isAiOf(view, playerId)}
            onAccept={() => send({ type: "accept_chrome" })}
            onDecline={() => send({ type: "decline_chrome" })}
          />
        )}
        {Object.values(view.pending_rolls ?? {}).map((roll) => (
          <PendingRollCard
            key={roll.player_id}
            roll={roll}
            isMine={roll.player_id === playerId}
            isAi={isAiOf(view, playerId)}
            onRoll={(overclock) => {
              setRolling(true);
              send({ type: "roll", ...(overclock ? { overclock } : {}) });
            }}
            rolling={rolling}
          />
        ))}
        {sending && me && (
          <div className="nw-line-own">
            <SpeakerAvatar name={me.name} character={me} colour="var(--nw-cyan)" />
            <div>
              <div className="nw-speaker" style={{ color: "var(--nw-cyan)" }}>{me.name}</div>
              <div className="nw-speech" style={{ color: "#c9f6f7" }}>{sent}</div>
            </div>
          </div>
        )}
        {/* A new game's opening takes a while to write: say so instead of showing an empty page. */}
        {(sending || (view.log.length === 0 && !error)) && (
          <div className="nw-typing" role="status" aria-live="polite">
            <span>{sending ? "THE STORY CONTINUES" : "YOUR STORY IS BEING WRITTEN"}</span><i /><i /><i />
          </div>
        )}
        {view.drawing && !sending && (
          <div className="nw-typing" role="status" aria-live="polite"><span>A PICTURE IS DEVELOPING</span><i /><i /><i /></div>
        )}
        {view.episode?.plan && !sending && !myRollPending && <FloorPlan plan={view.episode.plan} onAct={actOnPlan} />}
        {view.crime_scene && !sending && !myRollPending && <FloorPlan plan={view.crime_scene} title={view.crime_scene.title} found={view.crime_scene.found} onAct={actOnPlan} />}
        {compact && suggestions}
      </div>

      <audio ref={readerAudio} onEnded={readNext} />
      <form onSubmit={handleSendAction} className="nw-composer relative flex shrink-0 flex-col gap-2">
        {(unseen || ideasBelow) && (
          <button
            type="button"
            className="nw-new-lines"
            onClick={() => {
              const el = listRef.current;
              if (el) el.scrollTop = el.scrollHeight;
            }}
          >
            {!unseen ? "IDEAS" : MOMENT_LINE.test(view.log.at(-1) ?? "") ? "NEW PICTURE" : "NEW LINES"} ↓
          </button>
        )}
        {error && <p className="text-sm" style={{ color: "#ff8a80" }}>{error}</p>}
        {!compact && suggestions}
        <div className="flex flex-wrap items-center gap-2">
          {COMPOSER_MODES.map((m) => (
            <button key={m.value} type="button" aria-pressed={composerMode === m.value} onClick={() => setComposerMode(m.value)} className="nw-chip">
              {m.label}
            </button>
          ))}
          <button type="button" className="nw-chip" disabled={view.drawing} title="A picture of you, here and now" onClick={() => send({ type: "picture" })}>Photo</button>
          <button type="button" className="nw-chip" aria-pressed={aloud} title="Read every new line aloud, by itself" onClick={toggleAloud}>Read aloud</button>
          <span className="flex-1" />
          {view.in_combat ? (
            <>
              <span className="nw-hud text-xs" style={{ color: "#9aa3ad" }}>{view.is_your_turn ? "YOUR TURN" : `${view.current_turn ?? "…"}'S TURN`}</span>
              {view.is_your_turn && (
                <button type="button" onClick={() => combat({ type: "advance_turn" })} disabled={combatActionPending} className="nw-chip">End turn</button>
              )}
              <button type="button" onClick={() => combat({ type: "end_combat" })} disabled={combatActionPending} className="nw-chip" style={{ borderColor: "var(--nw-red)", color: "#ff8a80" }}>End combat</button>
            </>
          ) : null}
        </div>
        <div className="flex items-end gap-2">
          <span aria-hidden="true" className="nw-prompt">&gt;</span>
          <textarea
            ref={inputRef}
            id="nw-action"
            rows={1}
            maxLength={MAX_INPUT}
            value={composerText}
            aria-label="Your action"
            onChange={(e) => {
              setComposerText(e.target.value);
              e.target.style.height = "auto";
              e.target.style.height = `${e.target.scrollHeight}px`; // CSS max-height caps it at 4 lines
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                e.currentTarget.form?.requestSubmit();
              }
            }}
            placeholder={myRollPending ? "Roll first" : COMPOSER_MODES.find((m) => m.value === composerMode)?.placeholder}
            disabled={myRollPending}
          />
          <button type="submit" className="nw-send" disabled={sending || myRollPending || !composerText.trim()}>SEND</button>
        </div>
        {composerText.length > COUNTER_FROM && (
          <p className="nw-hud text-right text-xs" style={{ color: composerText.length >= MAX_INPUT ? "#ff8a80" : "#9aa3ad" }}>
            {composerText.length} / {MAX_INPUT}
          </p>
        )}
      </form>
    </section>
  );
}


// The line as it is read: the word being said is lit. `skip` is the "Name: " the clip's text doesn't show.
function Words({ text, reading, line, skip = 0, known, tab }: { text: string; reading: Reading | null; line: number; skip?: number; known?: CityWord[]; tab?: number }) {
  const at = reading?.line === line ? reading.at : null;
  if (!at || at.from < skip) {
    if (!known) return text;
    return <>{known.map((w, n) => <Fragment key={w.from}>{text.slice(known[n - 1]?.to ?? 0, w.from)}<Meaning word={text.slice(w.from, w.to)} meaning={w.meaning} tab={tab} /></Fragment>)}{text.slice(known[known.length - 1].to)}</>;
  }
  const [from, to] = [at.from - skip, at.to - skip];
  return <>{text.slice(0, from)}<mark className="nw-word">{text.slice(from, to)}</mark>{text.slice(to)}</>;
}

// A word of the city, explained in place when tapped: no pop-up to close, and a screen reader meets the meaning right after it.
function Meaning({ word, meaning, tab }: { word: string; meaning: string; tab?: number }) {
  const [open, setOpen] = useState(false);
  return <><button type="button" className="nw-cityword" tabIndex={tab} aria-expanded={open} title="What is this?" onClick={() => setOpen(!open)}>{word}</button>{open && <span className="nw-meaning" role="note"> ({meaning})</span>}</>;
}

// A small play button at the end of a voiced line: the browser's full audio player between every paragraph broke the scene
// (playthrough 2026-11-07), and a row of its own under each line took a third of a phone's screen (2026-12-29).
function VoiceButton({ playing, tab, onClick }: { playing: boolean; tab?: number; onClick: () => void }) {
  return <button type="button" className="nw-voice" tabIndex={tab} aria-label={playing ? "Stop reading" : "Read this line aloud"} onClick={onClick}>{playing ? "■" : "▶"}</button>;
}
