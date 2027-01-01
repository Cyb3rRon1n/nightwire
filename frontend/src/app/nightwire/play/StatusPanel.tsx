import { useState } from "react";
import type { CharacterSheet, ClientMessage, StateView } from "@/lib/nightwire/protocol";
import { SheetBody, SheetHead } from "../CharacterSheet";
import { browserStore } from "@/lib/nightwire/safeStorage";
import { LastNightOverlay } from "./LastNightOverlay";
import { PortraitMaker } from "../PortraitMaker";

const seenKey = (session: string) => `nightwire-last-night-seen:${session}`;

export function StatusPanel({ view, playerId, send, error, errorSeq }: { view: StateView; playerId: string; send: (msg: ClientMessage) => void; error: string | null; errorSeq: number }) {
  const me = view.characters[playerId] as CharacterSheet;
  // The chip is "new" in the new night's first stretch until this player opens it (spec 2026-11-24, last night).
  const [seen, setSeen] = useState(() => browserStore.getItem(seenKey(view.session_id)));
  const lastNight = view.last_night ?? null;
  const fresh = !!lastNight && view.clock?.stretch === "evening" && seen !== String(lastNight.night);
  return (
    // .nw-theme keeps the sheet's own (older) classes working inside the play screen.
    <aside aria-label="Character sheet" className="nw-side nw-theme flex flex-col gap-5 p-4" style={{ background: "#0b0d11" }}>
      <SheetHead character={me} standing={(view.climb ?? []).find((c) => c.name === me.name)?.rank}
        action={
          <details className="nw-fine">
            <summary>{me.portrait_path ? "Change your portrait" : "Give them a face"}</summary>
            {me.portrait_path && <p>New hair or clothes? Do it in the story: “I cut my hair short and dye it red.” “I put on a white suit.” It’s free, and your face stays the same.</p>}
            <PortraitMaker character={me} errorSeq={errorSeq} send={send} step={view.sketching} />
            {error && <p className="nw-text-danger mt-2 text-sm" role="alert">{error}</p>}
          </details>
        } />
      <section aria-label="Objectives">
        <h2 className="nw-panel-heading">What you are after</h2>
        {view.active_objectives.length === 0
          ? <p className="text-sm" style={{ color: "#9aa3ad" }}>None yet.</p>
          : <ul className="flex flex-col gap-1 text-sm">{view.active_objectives.map((o) => <li key={o}>◆ {o}</li>)}</ul>}
      </section>
      {(view.climb ?? []).map((c) => (
        <section key={c.name} aria-label={`${c.name}'s standing`}>
          <h2 className="nw-panel-heading">{c.name}&apos;s standing</h2>
          <p className="text-sm">
            <span role="img" aria-label={`Step ${c.rung} of ${c.of}`}>{Array.from({ length: c.of }, (_, i) => (i < c.rung ? "●" : "○")).join(" ")}</span>{" "}
            <strong>{c.rank.charAt(0).toUpperCase() + c.rank.slice(1)}</strong>{c.shaky ? ", but people doubt it" : ""}
          </p>
          <p className="text-sm" style={{ color: "#9aa3ad" }}>Sleeps: {c.bed}</p>
        </section>
      ))}
      {(view.venues ?? []).map((v) => (
        <section key={v.owner} aria-label={`${v.owner}'s own place`}>
          <h2 className="nw-panel-heading">{v.owner}&apos;s own place</h2>
          <p className="text-sm"><strong>{v.name}</strong>, {v.district}</p>
          <p className="text-sm" style={{ color: "#9aa3ad" }}>{v.regulars.length ? `Regulars: ${v.regulars.join(", ")}` : "No regulars yet."}</p>
        </section>
      ))}
      <SheetBody
        character={me}
        onAllocateSkill={(skill) => send({ type: "allocate_skill_points", skill, amount: 1 })}
        onAllocateAttribute={(attribute) => send({ type: "allocate_attribute_points", attribute, amount: 1 })}
        onRemoveChrome={(item) => send({ type: "remove_chrome", item })}
      />
      {(view.promises ?? []).length > 0 && (
        <section aria-label="Promises">
          <h2 className="nw-panel-heading">Promises</h2>
          <ul className="flex flex-col gap-1 text-sm">{[...view.promises].reverse().map((p) => (
            <li key={p.who + p.what}>◇ <strong>{p.who}</strong>: {p.what} <span style={{ color: "#9aa3ad" }}>· {ago(p.ago)}</span></li>
          ))}</ul>
        </section>
      )}
      {(view.people ?? []).length > 0 && (
        <section aria-label="People">
          <h2 className="nw-panel-heading">People</h2>
          <ul className="flex flex-col gap-1 text-sm">{view.people.map((p) => (
            <li key={p.name}>
              <strong>{p.name}</strong>, {p.who} <span style={{ color: "#9aa3ad" }}>· {p.place ? `${p.place} · ` : ""}{ago(p.ago)}</span>
              <div style={{ color: "#9aa3ad" }}>{p.what}</div>
            </li>
          ))}</ul>
        </section>
      )}
      {(view.street ?? []).length > 0 && (
        <section aria-label="Word on the street">
          <h2 className="nw-panel-heading">Word on the street</h2>
          <ul className="flex flex-col gap-1 text-sm">{view.street.map((w) => (
            <li key={w.district}>
              <strong>{w.district}</strong>
              {w.good && <div>▲ {w.good}</div>}
              {w.bad && <div>▼ {w.bad}</div>}
            </li>
          ))}</ul>
        </section>
      )}
      {(view.journal ?? []).length > 0 && (
        <details>
          <summary className="nw-panel-heading cursor-pointer">Journal ({view.journal.length})</summary>
          <ul className="mt-2 flex flex-col gap-1 text-sm">{view.journal.map((j, i) => (
            <li key={i}><span style={{ color: "#9aa3ad" }}>{j.kind}</span> · {j.text} <span style={{ color: "#9aa3ad" }}>· {ago(j.ago)}</span></li>
          ))}</ul>
        </details>
      )}
      {view.clock && (
        <p className="text-sm" aria-label="Time">
          <span className="nw-panel-heading">Now</span> Night {view.clock.night} · {view.clock.stretch}
          {lastNight && (
            <LastNightOverlay recap={lastNight}
              onOpen={() => { browserStore.setItem(seenKey(view.session_id), String(lastNight.night)); setSeen(String(lastNight.night)); }}
              trigger={
                <button type="button" className="nw-chip ml-2" aria-label={fresh ? "Last night, new" : "Last night"}>
                  {fresh && <span className="nw-new-dot" aria-hidden="true" />}Last night
                </button>
              } />
          )}
        </p>
      )}
      {view.here && (
        <p className="text-sm" aria-label="Here">
          <span className="nw-panel-heading">Here</span> {view.here.place}: {view.here.mood}{view.here.mark ? ` · ${view.here.mark}` : ""}
        </p>
      )}
      {(view.pressure ?? []).length > 0 && (
        <section aria-label="Pressure">
          <h2 className="nw-panel-heading">Pressure</h2>
          <ul className="flex flex-col gap-1 text-sm">{view.pressure.map((c) => (
            <li key={c.name}>
              {c.name}{" "}
              <span role="img" aria-label={`${c.name} ${c.filled} of ${c.size}`}>
                {Array.from({ length: c.size }, (_, i) => (i < c.filled ? "●" : "○")).join(" ")}
              </span>
            </li>
          ))}</ul>
        </section>
      )}
    </aside>
  );
}

function ago(turns: number): string {
  return turns === 0 ? "this turn" : turns === 1 ? "1 turn ago" : `${turns} turns ago`;
}
