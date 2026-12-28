"use client";

import { useEffect, useState } from "react";
import { ReadyState } from "react-use-websocket";
import { useNightwireSocket } from "@/lib/nightwire/useNightwireSocket";
import type { CharacterSheet } from "@/lib/nightwire/protocol";
import { CHROME } from "./chrome";
import { SkillPicker, STARTING_SKILL_POINTS } from "./SkillPicker";
import { AttributePicker, attributeBudgetRemaining, startingAttributes } from "./AttributePicker";
import { PlayScreen } from "./play/PlayScreen";
import { browserStore } from "@/lib/nightwire/safeStorage";
import { normalizeId } from "@/lib/nightwire/ids";
import { BUILDS } from "@/lib/nightwire/builds";
import { serverUrl } from "@/lib/nightwire/media";

const LAST_GAME_KEY = "nightwire-last-game";
import "./theme.css";

const READY_STATE_LABEL: Record<ReadyState, string> = {
  [ReadyState.CONNECTING]: "Connecting…",
  [ReadyState.OPEN]: "Connected",
  [ReadyState.CLOSING]: "Closing…",
  [ReadyState.CLOSED]: "Disconnected",
  [ReadyState.UNINSTANTIATED]: "Idle",
};

// Downscales an uploaded reference photo client-side before sending it
// inline over the websocket - full phone-camera resolution buys nothing for
// a reference image and bloats the message (see docs/superpowers/specs/
// 2026-08-25-photo-reference-portrait-design.md).
async function fileToResizedDataUrl(file: File, maxDimension: number): Promise<string> {
  const bitmap = await createImageBitmap(file);
  const scale = Math.min(1, maxDimension / Math.max(bitmap.width, bitmap.height));
  const width = Math.round(bitmap.width * scale);
  const height = Math.round(bitmap.height * scale);
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("canvas 2d context unavailable");
  ctx.drawImage(bitmap, 0, 0, width, height);
  bitmap.close();
  return canvas.toDataURL("image/jpeg", 0.85);
}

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
  const [connectHint, setConnectHint] = useState("");
  const [startingChrome, setStartingChrome] = useState("");
  const [approvingPortrait, setApprovingPortrait] = useState(false);
  const [portraitSkipped, setPortraitSkipped] = useState(false);
  // The portrait question belongs to making a character: a returning player (refresh, new tab) goes straight
  // into the game (dry run 2026-11-06: a refresh asked again after the player had skipped it).
  const [justJoined, setJustJoined] = useState(false);
  const [referencePhotos, setReferencePhotos] = useState<string[]>([]);

  const { view, error, errorSeq, send, readyState } = useNightwireSocket(
    connected ? sessionId : null,
    connected ? playerId : null,
  );

  // The only signal a sent action actually resolved is the next broadcast
  // this connection receives - the protocol has no per-request ack. Key on
  // errorSeq, not error: a repeated identical error string is Object.is-equal
  // and would otherwise leave the button stuck at "Generating..." on retry.
  useEffect(() => {
    /* eslint-disable react-hooks/set-state-in-effect -- syncing to an
     * external system (websocket broadcasts), not derivable during render. */
    setApprovingPortrait(false);
    /* eslint-enable react-hooks/set-state-in-effect */
  }, [view, errorSeq]);

  // Remembered per browser, so a refresh goes straight back into the game (dry run 2026-11-06: a refresh lost
  // the session and asked for the IDs and the whole character form again).
  useEffect(() => {
    const invited = new URLSearchParams(window.location.search).get("game");  // a friend's link: /nightwire?game=neon-4821
    const saved = browserStore.getItem(LAST_GAME_KEY);
    /* eslint-disable react-hooks/set-state-in-effect -- reading the address and browser storage once after mount */
    if (invited) setSessionId(normalizeId(invited));
    if (!saved) return;
    try {
      const { session, player } = JSON.parse(saved) as { session: string; player: string };
      if (invited && normalizeId(invited) !== session) return;
      setSessionId(session); setPlayerId(player); setName(player); setConnected(true);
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
      character: { player_id: playerId, name, role, lifepath, skills, attributes, ...(startingChrome ? { starting_chrome: startingChrome } : {}), ...(presentation ? { presentation } : {}) },
    });
  }

  function handleApprovePortrait() {
    send({
      type: "approve_character",
      ...(referencePhotos.length > 0 ? { reference_photos: referencePhotos } : {}),
    });
    setApprovingPortrait(true);
  }

  async function handleReferencePhotosSelected(event: React.ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.target.files ?? []).slice(0, 2 - referencePhotos.length);
    event.target.value = "";
    for (const file of files) {
      try {
        const dataUrl = await fileToResizedDataUrl(file, 1024);
        setReferencePhotos((photos) => [...photos, dataUrl].slice(0, 2));
      } catch {
        // Unreadable/corrupt image - skip it, the upload is optional.
      }
    }
  }

  function handleRemoveReferencePhoto(index: number) {
    setReferencePhotos((photos) => photos.filter((_, i) => i !== index));
  }

  const me = view?.characters[playerId];
  const joined = Boolean(me && "player_id" in me);  // a view can arrive before this player has a character (a friend is playing)
  const inPlay = me && "player_id" in me && (me.portrait_path || portraitSkipped || !justJoined);
  if (view && inPlay) {
    return <PlayScreen view={view} playerId={playerId} send={send} readyLabel={READY_STATE_LABEL[readyState]} error={error} errorSeq={errorSeq} onLeave={handleLeave} />;
  }

  return (
    <main className="nw-theme mx-auto flex min-h-dvh w-full max-w-2xl flex-col gap-4 p-6 lg:max-w-3xl xl:max-w-4xl 2xl:max-w-5xl">
      <header className="nw-welcome">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={serverUrl("place-art/ikebe-low.jpg")} alt="" />
        <div>
          <h1 className="nw-heading text-3xl">Nightwire</h1>
          <p>A story you play by typing. You live in a neon city where everyone owes somebody.</p>
        </div>
      </header>

      {!connected ? (
        <form onSubmit={handleConnect} className="flex flex-col gap-4">
          <label className="nw-ask">
            What’s your name?
            <input className="nw-field" value={name} maxLength={30} autoComplete="off" onChange={(e) => setName(e.target.value)} />
          </label>
          <label className="nw-ask">
            Game code
            <small>From a friend? Type it here. Leave it empty to start a new game.</small>
            <input className="nw-field" value={sessionId} autoCapitalize="none" autoComplete="off" onChange={(e) => setSessionId(e.target.value)} />
          </label>
          <button type="submit" className="nw-btn-primary nw-big">Start</button>
          {connectHint && <p className="text-sm nw-text-danger" role="alert">{connectHint}</p>}
        </form>
      ) : (
        <>
          <p className="text-sm nw-text-muted">
            {readyState === ReadyState.OPEN ? `Game code: ${sessionId}` : READY_STATE_LABEL[readyState]} ·{" "}
            <button type="button" className="underline" onClick={handleLeave}>start over</button>
          </p>

          {!joined && (
            <div className="flex flex-col gap-5">
              <label className="nw-ask">
                Your character’s name
                <input className="nw-field" value={name} maxLength={30} onChange={(e) => setName(e.target.value)} />
              </label>
              <Choice legend="Who are you?" options={ROLES} value={role} onPick={pickRole} />
              <Choice legend="Where do you come from?" options={LIFEPATHS} value={lifepath} onPick={setLifepath} />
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

          {view && joined &&
            !(view.characters[playerId] as CharacterSheet).portrait_path &&
            !portraitSkipped && justJoined && (
              <div className="nw-divider flex flex-col gap-2 rounded-lg border p-3 text-sm">
                <p className="nw-text-body">You’re in, {name}. The story is being written now.</p>
                <button type="button" onClick={() => setPortraitSkipped(true)} disabled={approvingPortrait} className="nw-btn-primary nw-big">Start playing</button>
                <details className="nw-fine">
                <summary>Make a portrait first (optional)</summary>
                <p className="my-2 text-sm nw-text-muted">You can also do this later, under Status.</p>
                <div className="flex flex-col gap-1">
                  <label className="nw-hud text-xs nw-text-muted">
                    Optional — upload 1–2 photos of yourself to guide your portrait&apos;s likeness. Photos are sent once to generate your portrait and are not stored.
                  </label>
                  <input
                    type="file"
                    accept="image/png,image/jpeg,image/webp"
                    multiple
                    onChange={handleReferencePhotosSelected}
                    disabled={approvingPortrait || referencePhotos.length >= 2}
                    className="nw-field text-xs"
                  />
                  {referencePhotos.length > 0 && (
                    <div className="flex gap-2">
                      {referencePhotos.map((photo, i) => (
                        <div key={i} className="relative">
                          {/* eslint-disable-next-line @next/next/no-img-element */}
                          <img src={photo} alt="" className="size-14 rounded object-cover" />
                          <button
                            type="button"
                            onClick={() => handleRemoveReferencePhoto(i)}
                            className="nw-btn-ghost absolute -right-1 -top-1 flex size-4 items-center justify-center rounded-full p-0 text-[10px] leading-none"
                          >
                            ×
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
                <button type="button" onClick={handleApprovePortrait} disabled={approvingPortrait} className="nw-btn-ghost mt-2">
                  {approvingPortrait ? "Making your portrait…" : "Make my portrait"}
                </button>
                </details>
              </div>
            )}

        </>
      )}
    </main>
  );
}

function Choice({ legend, options, value, onPick }: {
  legend: string;
  options: Array<{ value: string; label: string; description: string }>;
  value: string;
  onPick: (value: string) => void;
}) {
  return (
    <fieldset className="nw-choice">
      <legend>{legend}</legend>
      {options.map((o) => (
        <button key={o.value} type="button" aria-pressed={value === o.value} onClick={() => onPick(o.value)}>
          <b>{o.label}</b>
          <span>{o.description}</span>
        </button>
      ))}
    </fieldset>
  );
}
