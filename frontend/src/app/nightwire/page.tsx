"use client";

import { useEffect, useRef, useState } from "react";
import { ReadyState } from "react-use-websocket";
import { useNightwireSocket } from "@/lib/nightwire/useNightwireSocket";
import type { CharacterSheet } from "@/lib/nightwire/protocol";
import { CHROME } from "./chrome";
import { SkillPicker, STARTING_SKILL_POINTS } from "./SkillPicker";
import { AttributePicker, attributeBudgetRemaining, startingAttributes } from "./AttributePicker";
import { PlayScreen } from "./play/PlayScreen";
import { keepTranslatedPagesLive } from "@/lib/nightwire/translated";
import { browserStore } from "@/lib/nightwire/safeStorage";
import { normalizeId } from "@/lib/nightwire/ids";
import { BUILDS } from "@/lib/nightwire/builds";
import { serverUrl } from "@/lib/nightwire/media";
import { CharacterLook } from "./CharacterLook";

const LAST_GAME_KEY = "nightwire-last-game";
import "./theme.css";

const READY_STATE_LABEL: Record<ReadyState, string> = {
  [ReadyState.CONNECTING]: "Connecting…",
  [ReadyState.OPEN]: "Connected",
  [ReadyState.CLOSING]: "Closing…",
  [ReadyState.CLOSED]: "Disconnected",
  [ReadyState.UNINSTANTIATED]: "Idle",
};

// Mirrors ruleset/roles.py and ruleset/lifepaths.py - same duplication
// pattern server/portrait.py's own _ROLE_VISUALS/_LIFEPATH_VISUALS already
// use for this exact key set, rather than a new REST endpoint for static
// reference data. Keep in sync if the ruleset's roster changes.
const ROLES: Array<{ value: string; label: string; description: string; primaryAttribute: string }> = [
  { value: "solo", label: "Solo", description: "The fighter. Good with guns and fists, hard to put down.", primaryAttribute: "reflexes" },
  { value: "netrunner", label: "Netrunner", description: "The hacker. Opens locks, steals data, turns machines against their owners.", primaryAttribute: "tech" },
  { value: "techie", label: "Techie", description: "The builder. Fixes, rigs and breaks anything with wires in it.", primaryAttribute: "tech" },
  { value: "fixer", label: "Fixer", description: "The talker. Makes deals, knows people, gets out of trouble with words.", primaryAttribute: "presence" },
];

// Mirrors narrator/worlds/aims.toml, and nights.toml for the one with an ending.
const AIMS: Array<{ value: string; label: string; description: string }> = [
  { value: "", label: "Surprise me", description: "Start with a small courier job and see where the night goes." },
  { value: "first-train", label: "One night with an ending", description: "A whole story in one sitting: get an old cook out of the city before the first train." },
  { value: "umeko", label: "A job for a crew", description: "Break an old robot out of a police lock-up. Best with two to four friends, and it works alone." },
  { value: "explore", label: "See the city", description: "Wander, look around, meet people. Nobody chases you with work." },
  { value: "detective", label: "Solve cases", description: "Ask questions, follow clues, find out what really happened." },
  { value: "soldier", label: "Serve in a unit", description: "Orders, patrols, a captain, and a rank to earn." },
  { value: "healer", label: "Help people", description: "Patch people up, sit with them, make the city a little kinder." },
  { value: "climb", label: "Start with nothing", description: "No home, no name, somebody else's debt. Work your way up." },
  { value: "own", label: "Run your own place", description: "Open a stall, a bar, a garage, anything. Name it and win regulars." },
  { value: "work", label: "An honest job", description: "Wash dishes, carry bowls, pour drinks. A small life in a big city." },
  { value: "crime", label: "Live by crime", description: "Steal, sneak, make a name with the wrong people." },
];
const LIFEPATHS: Array<{ value: string; label: string; description: string }> = [
  { value: "streetkid", label: "Streetkid", description: "Grew up on these streets. You know the gangs and how things really work." },
  { value: "corpo", label: "Corpo", description: "Came from a big company. You know its people, its secrets and its manners." },
  { value: "nomad", label: "Nomad", description: "Raised outside the city, on the road. Good with vehicles, loyal to family." },
  { value: "tsukumogami", label: "Tsukumogami", description: "An old machine that woke up, now walking the city in a rented body. The strangest way to play." },
];

const newCode = () => `${["neon", "rain", "lantern", "crane", "ramen", "static"][Math.floor(Math.random() * 6)]}-${1000 + Math.floor(Math.random() * 9000)}`;

export default function NightwirePage() {
  const [sessionId, setSessionId] = useState("");
  const [playerId, setPlayerId] = useState("");
  const [name, setName] = useState("");
  const [role, setRole] = useState("");
  const [lifepath, setLifepath] = useState("");
  const [aim, setAim] = useState("");
  const [presentation, setPresentation] = useState<"" | "feminine" | "masculine" | "androgynous">("");
  const [skills, setSkills] = useState<Record<string, number>>({});
  const [attributes, setAttributes] = useState<Record<string, number>>({});
  const primaryAttribute = ROLES.find((r) => r.value === role)?.primaryAttribute ?? null;
  const mergedAttributes = { ...startingAttributes(primaryAttribute), ...attributes };
  function pickRole(value: string) {  // the ready-made points for the role; fine-tuning starts from them
    setRole(value);
    setAttributes({ ...BUILDS[value].attributes });
    setSkills({ ...BUILDS[value].skills });
  }
  const [connected, setConnected] = useState(false);
  const [ready, setReady] = useState(false);  // before the page's code runs, Start reloaded it and wiped the name (slow phone test 2027-01-02)
  const [returning, setReturning] = useState(false);
  const nameRef = useRef<HTMLInputElement>(null);
  const [connectHint, setConnectHint] = useState("");
  const [startingChrome, setStartingChrome] = useState("");
  const [portraitSkipped, setPortraitSkipped] = useState(false);
  // The portrait question belongs to making a character: a returning player (refresh, new tab) goes straight
  // into the game (dry run 2026-11-06: a refresh asked again after the player had skipped it).
  const [justJoined, setJustJoined] = useState(false);

  const { view, error, errorSeq, send, readyState } = useNightwireSocket(
    connected ? sessionId : null,
    connected ? playerId : null,
  );

  // Remembered per browser, so a refresh goes straight back into the game (dry run 2026-11-06: a refresh lost
  // the session and asked for the IDs and the whole character form again).
  useEffect(keepTranslatedPagesLive, []);
  useEffect(() => {
    const invited = new URLSearchParams(window.location.search).get("game");  // a friend's link: /nightwire?game=neon-4821
    const saved = browserStore.getItem(LAST_GAME_KEY);
    /* eslint-disable react-hooks/set-state-in-effect -- reading the address and browser storage once after mount */
    setReady(true);
    if (nameRef.current?.value) setName(nameRef.current.value);  // typed while the page was still loading
    delete document.documentElement.dataset.nwBack;
    if (invited) setSessionId(normalizeId(invited));
    if (!saved) return;
    try {
      const { session, player, made } = JSON.parse(saved) as { session: string; player: string; made?: boolean };
      if (invited && normalizeId(invited) !== session) return;
      setSessionId(session); setPlayerId(player); setName(player); setConnected(true); setReturning(Boolean(made));
    } catch { /* ignore a damaged entry */ }
    /* eslint-enable react-hooks/set-state-in-effect */
  }, []);

  function handleConnect(event: React.FormEvent) {
    event.preventDefault();
    const session = normalizeId(sessionId) || newCode(), player = normalizeId(name);
    if (!player) {
      setConnectHint("Type a name first. Any name will do.");
      return;
    }
    setSessionId(session); setPlayerId(player); setConnectHint("");
    browserStore.setItem(LAST_GAME_KEY, JSON.stringify({ session, player }));
    setConnected(true);
  }

  function handleLeave() {
    browserStore.setItem(LAST_GAME_KEY, "");
    window.location.reload();
  }

  function handleJoin() {
    setJustJoined(true);
    send({
      type: "join",
      character: { player_id: playerId, name, role, lifepath, aim, skills, attributes, ...(startingChrome ? { starting_chrome: startingChrome } : {}), ...(presentation ? { presentation } : {}) },
    });
  }

  const me = view?.characters[playerId];
  const opening = returning && !view && !error;
  const joined = Boolean(me && "player_id" in me);  // a view can arrive before this player has a character (a friend is playing)
  useEffect(() => {  // from now on this browser comes back to a game, not to a form
    if (joined) browserStore.setItem(LAST_GAME_KEY, JSON.stringify({ session: sessionId, player: playerId, made: true }));
  }, [joined, sessionId, playerId]);
  useEffect(() => {  // the server answers a known player at once: silence means that game is gone, so the form comes back
    if (!opening || readyState !== ReadyState.OPEN) return;
    const wait = setTimeout(() => setReturning(false), 8000);
    return () => clearTimeout(wait);
  }, [opening, readyState]);
  const inPlay = me && "player_id" in me && (portraitSkipped || !justJoined);
  if (view && inPlay) {
    return <PlayScreen view={view} playerId={playerId} send={send} readyLabel={READY_STATE_LABEL[readyState]} error={error} errorSeq={errorSeq} onLeave={handleLeave} />;
  }

  return (
    <main className="nw-theme mx-auto flex min-h-dvh w-full max-w-2xl flex-col gap-4 p-6 lg:max-w-3xl xl:max-w-4xl 2xl:max-w-5xl">
      <header className="nw-welcome">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={serverUrl("place-art/ikebe-low.jpg")} alt="" fetchPriority="low" />
        <div>
          <h1 className="nw-heading text-3xl">Nightwire</h1>
          <p>A story you play by typing. You live in a neon city where everyone owes somebody.</p>
        </div>
      </header>

      {(!connected || opening) && (
        <p className="nw-opening" data-on={opening || undefined} role="status">
          Opening your game…{" "}
          {opening && <button type="button" className="underline" onClick={handleLeave}>start over</button>}
        </p>
      )}
      {opening ? null : !connected ? (
        <form onSubmit={handleConnect} className="nw-sign-in flex flex-col gap-4">
          <label className="nw-ask">
            What’s your name?
            <input ref={nameRef} className="nw-field" value={name} maxLength={30} autoComplete="off" onChange={(e) => setName(e.target.value)} />
          </label>
          <label className="nw-ask">
            Game code
            <small>From a friend? Type it here. Leave it empty to start a new game.</small>
            <input className="nw-field" value={sessionId} autoCapitalize="none" autoComplete="off" onChange={(e) => setSessionId(e.target.value)} />
          </label>
          <button type="submit" className="nw-btn-primary nw-big" disabled={!ready}>{ready ? "Start" : "One moment…"}</button>
          {connectHint && <p className="text-sm nw-text-danger" role="alert">{connectHint}</p>}
        </form>
      ) : (
        <>
          <p className="text-sm nw-text-muted">
            {readyState === ReadyState.OPEN ? `Game code: ${sessionId}` : READY_STATE_LABEL[readyState]} ·{" "}
            <button type="button" className="underline" onClick={handleLeave}>start over</button>
          </p>

          {!joined && (
            <div ref={arrive} tabIndex={-1} className="flex flex-col gap-5 outline-none">
              <label className="nw-ask">
                Your character’s name
                <input className="nw-field" value={name} maxLength={30} onChange={(e) => setName(e.target.value)} />
              </label>
              <Choice legend="Who are you?" options={ROLES} value={role} onPick={pickRole} />
              <Choice legend="Where do you come from?" options={LIFEPATHS} value={lifepath} onPick={setLifepath} />
              <Choice legend="What do you feel like doing? You can change your mind later." options={AIMS} value={aim} onPick={setAim} />
              {role && (
                <details className="nw-fine">
                  <summary>Fine-tune (optional)</summary>
                  <div className="mt-3 flex flex-col gap-4">
                    <p className="text-sm nw-text-muted">Your points are already spent to suit a {ROLES.find((r) => r.value === role)?.label}. Take some back with − to change them.</p>
                    <select className="nw-field" aria-label="Look" value={presentation} onChange={(e) => setPresentation(e.target.value as typeof presentation)}>
                      <option value="">Look: any</option>
                      <option value="feminine">Look: feminine</option>
                      <option value="masculine">Look: masculine</option>
                      <option value="androgynous">Look: androgynous</option>
                    </select>
                    <AttributePicker
                      attributes={attributes}
                      primaryAttribute={primaryAttribute}
                      remaining={attributeBudgetRemaining(mergedAttributes, primaryAttribute)}
                      onIncrement={(attrName) => setAttributes((a) => ({ ...a, [attrName]: (a[attrName] ?? mergedAttributes[attrName]) + 1 }))}
                      onDecrement={(attrName) => setAttributes((a) => ({ ...a, [attrName]: (a[attrName] ?? mergedAttributes[attrName]) - 1 }))}
                    />
                    <SkillPicker
                      skills={skills}
                      attributes={mergedAttributes}
                      remaining={STARTING_SKILL_POINTS - Object.values(skills).reduce((a, b) => a + b, 0)}
                      onIncrement={(name) => setSkills((s) => ({ ...s, [name]: (s[name] ?? 0) + 1 }))}
                      onDecrement={(name) => setSkills((s) => ({ ...s, [name]: Math.max(0, (s[name] ?? 0) - 1) }))}
                    />
                    <label className="nw-ask">
                      Chrome
                      <small>Machine parts in your body. They help, but cost some humanity, and you start in debt for them.</small>
                      <select className="nw-field" value={startingChrome} onChange={(e) => setStartingChrome(e.target.value)}>
                        <option value="">None</option>
                        {CHROME.map((c) => (
                          <option key={c.id} value={c.id}>
                            {`${c.name} — ${c.effect} · ${lifepath === "tsukumogami" ? "no selfhood cost" : `−${c.humanity} humanity`} · ${c.installments} payments owed`}
                          </option>
                        ))}
                      </select>
                    </label>
                    {(() => {
                      // Playthrough 2026-11-07: a character joined with every point unspent and failed roll after roll.
                      const left = attributeBudgetRemaining(mergedAttributes, primaryAttribute) + STARTING_SKILL_POINTS - Object.values(skills).reduce((a, b) => a + b, 0);
                      return left > 0 ? <p className="text-sm nw-text-warn" role="note">{`${left} points not spent yet. They make your rolls better.`}</p> : null;
                    })()}
                  </div>
                </details>
              )}
              <button type="button" onClick={handleJoin} className="nw-btn-primary nw-big"
                disabled={readyState !== ReadyState.OPEN || !name.trim() || !role || !lifepath}>
                {!role ? "Pick who you are" : !lifepath ? "Pick where you come from" : "Play"}
              </button>
            </div>
          )}

          {error && <p className="text-sm nw-text-danger">{error}</p>}

          {view && joined && !portraitSkipped && justJoined && (
            <div ref={arrive} tabIndex={-1} className="nw-divider flex flex-col gap-3 rounded-lg border p-3 text-sm outline-none">
              <p className="nw-text-body">You’re in, {name}. {view.log.every((l) => l.startsWith("[")) ? "The story is being written now." : "Your story is ready."}</p>
              <button type="button" onClick={() => setPortraitSkipped(true)} className="nw-btn-primary nw-big">Start playing</button>
              {!(view.characters[playerId] as CharacterSheet).portrait_path && <p className="nw-text-body">Or give them a face first: one photo of you, or none. Then pick hair and clothes.</p>}
              <CharacterLook character={view.characters[playerId] as CharacterSheet} errorSeq={errorSeq} send={send} step={view.sketching} drawing={!!view.drawing}
                onDone={() => setPortraitSkipped(true)}>
                {null}
              </CharacterLook>
            </div>
          )}

        </>
      )}
    </main>
  );
}

// Each step replaces the last, and the keyboard fell back to the top of the page (keyboard test 2027-01-02).
const arrive = (step: HTMLElement | null) => step?.focus({ preventScroll: true });

function Choice({ legend, options, value, onPick }: {
  legend: string;
  options: Array<{ value: string; label: string; description: string }>;
  value: string;
  onPick: (value: string) => void;
}) {
  // A picked question folds to its answer: fifteen cards were four phone screens of scrolling (screen review 2026-12-29).
  const [folded, setFolded] = useState(false);
  return (
    <fieldset className="nw-choice">
      <legend>{legend}</legend>
      {options.filter((o) => !folded || o.value === value).map((o) => (
        <button key={o.value} type="button" aria-pressed={value === o.value} aria-expanded={!folded} onClick={() => { onPick(o.value); setFolded(!folded || o.value !== value); }}>
          <b>{o.label}{folded && <i>Change</i>}</b>
          <span>{o.description}</span>
        </button>
      ))}
    </fieldset>
  );
}
