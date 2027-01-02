import { useState } from "react";
import { thingLines } from "@/lib/nightwire/things";
import { portraitFor } from "@/lib/nightwire/portrait";
import type { CharacterSheet as Sheet } from "@/lib/nightwire/protocol";
import { SKILLS, skillCap } from "./SkillPicker";
import { ATTRIBUTES, ATTRIBUTE_MILESTONE_MAX } from "./AttributePicker";
import { chromeById, humanityTier, selfhoodTier } from "./chrome";

type SheetActions = {
  onAllocateSkill: (skill: string) => void;
  onAllocateAttribute: (attribute: string) => void;
  onRemoveChrome: (item: string) => void;
  onSay: (text: string) => void; // fills the action box, never sends
};

const bonus = (score: number) => Math.floor((score - 10) / 2);
const signed = (n: number) => (n < 0 ? `−${-n}` : `+${n}`);
const title = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

function healthWord(share: number): string {
  return share >= 1 ? "Unhurt" : share > 0.7 ? "Scratched" : share > 0.3 ? "Hurt" : share > 0 ? "Badly hurt" : "Down";
}

// The top of the sheet, like the header of a paper one: name, who they are, how they are. Over the big picture once there is one.
export function SheetHead({ character, standing }: { character: Sheet; standing?: string }) {
  const { initials } = portraitFor(character.role, character.name);
  const share = character.max_health ? character.health / character.max_health : 0;
  return (
    <header className="nw-cs-head">
      {!character.portrait_path && (
        <span className="nw-cs-face nw-cs-noface" aria-hidden="true">{initials}</span>
      )}
      <div className="min-w-0 flex-1">
        <h2 className="nw-cs-name">{character.name}</h2>
        <p className="nw-cs-who">{title(character.role)}, {character.lifepath}{standing ? ` · ${standing}` : ""}</p>
        <div className="nw-cs-bar" role="meter" aria-label="Health" aria-valuenow={character.health} aria-valuemin={0} aria-valuemax={character.max_health}>
          <div style={{ width: `${Math.max(0, share) * 100}%`, background: share > 0.7 ? "#5fbf8f" : share > 0.3 ? "var(--nw-gold)" : "var(--nw-red)" }} />
        </div>
        <p className="nw-cs-note">
          <strong>{healthWord(share)}</strong> · health {character.health} of {character.max_health}{character.armor > 0 ? ` · armor ${character.armor}` : ""}
          {character.conditions.length > 0 && ` · ${character.conditions.join(", ")}`}
        </p>
        {toSpend(character) > 0 && (
          <button type="button" className="nw-cs-tospend" onClick={() => document.getElementById(character.unspent_skill_points > 0 ? "nw-skills" : "nw-attributes")?.scrollIntoView({ block: "start" })}>
            {toSpend(character)} point{toSpend(character) === 1 ? "" : "s"} to spend ↓
          </button>
        )}
      </div>
    </header>
  );
}

// Points lay unspent for nights: the only word of them was halfway down the page.
export const toSpend = (c: Sheet | undefined) => (c ? c.unspent_skill_points + c.unspent_attribute_points : 0);

// Laid out like a paper sheet (owner 2026-12-29: it began as a tabletop game with character sheets): boxes with the number
// you add to the dice, skills as dots with what they are for, then what you carry.
export function SheetBody({ character, around, onAllocateSkill, onAllocateAttribute, onRemoveChrome, onSay }: { character: Sheet; around: string[] } & SheetActions) {
  const isAi = character.lifepath === "tsukumogami";
  const points = character.unspent_skill_points;
  const more = character.unspent_attribute_points;
  const total = (s: (typeof SKILLS)[number]) => (character.skills[s.name] ?? 0) + bonus(character.attributes[s.governingAttribute] ?? 10);
  const skills = [...SKILLS].sort((a, b) => total(b) - total(a));
  const trained = skills.filter((s) => (character.skills[s.name] ?? 0) > 0);
  const others = points > 0 ? skills.filter((s) => !trained.includes(s)) : [];  // thirteen rows stood between a player and their things
  const row = (s: (typeof SKILLS)[number]) => {
    const rank = character.skills[s.name] ?? 0;
    const score = character.attributes[s.governingAttribute] ?? 10;
    return (
      <li key={s.name}>
        <div className="min-w-0 flex-1">
          <b>{s.label}</b> <span role="img" aria-label={`Level ${rank} of 5`} className="nw-cs-dots">{"●".repeat(rank)}{"○".repeat(Math.max(0, 5 - rank))}</span>
          <small>{s.description}</small>
        </div>
        <span className="nw-cs-total" title={`${s.label} ${rank} and ${title(s.governingAttribute)} ${signed(bonus(score))}`}>{signed(total(s))}</span>
        {points > 0 && (
          <button type="button" className="nw-cs-plus" aria-label={`Raise ${s.label}`} disabled={rank >= skillCap(score)} onClick={() => onAllocateSkill(s.name)}>+</button>
        )}
      </li>
    );
  };
  const plainBody = !isAi && !character.bodiless && character.chrome.length === 0 && character.installments_owed === 0 && character.humanity >= 100;
  return (
    <>
      <section aria-label="What you carry">
        <h3 className="nw-panel-heading">What you carry</h3>
        {character.inventory.length === 0 ? <p className="nw-cs-note">Empty pockets.</p> : (
          <Things items={character.inventory} around={around} onSay={onSay} />
        )}
      </section>

      <section id="nw-attributes" aria-label="Attributes">
        <h3 className="nw-panel-heading">Attributes</h3>
        {more > 0 && <p className="nw-cs-spend">You can raise {more === 1 ? "one of these" : `these ${more} times`}.</p>}
        <div className="nw-cs-stats">
          {ATTRIBUTES.map((a) => {
            const score = character.attributes[a.name] ?? 10;
            return (
              <div key={a.name} className="nw-cs-stat">
                <span>{a.label}</span>
                <b>{signed(bonus(score))}</b>
                <small>{score}</small>
                {more > 0 && (
                  <button type="button" className="nw-cs-plus" aria-label={`Raise ${a.label}`} disabled={score >= ATTRIBUTE_MILESTONE_MAX} onClick={() => onAllocateAttribute(a.name)}>+</button>
                )}
              </div>
            );
          })}
        </div>
      </section>

      <section id="nw-skills" aria-label="Skills">
        <h3 className="nw-panel-heading">What you are good at</h3>
        {points > 0 && <p className="nw-cs-spend">You learned something: {points} point{points === 1 ? "" : "s"} to spend. Tap + on a skill.</p>}
        {trained.length === 0 ? <p className="nw-cs-note">Nothing trained yet.</p> : <ul className="nw-cs-skills">{trained.map(row)}</ul>}
        {others.length > 0 && (
          <details className="nw-cs-more" open={trained.length === 0}>
            <summary>Learn something new ({others.length})</summary>
            <ul className="nw-cs-skills">{others.map(row)}</ul>
          </details>
        )}
        <p className="nw-cs-note">On a risky move you roll a ten-sided die and add the number on the right.</p>
      </section>

      <section aria-label={isAi ? "Shell and selfhood" : "Chrome and humanity"}>
        <h3 className="nw-panel-heading">{isAi ? "Shell and selfhood" : "Chrome and humanity"}</h3>
        {plainBody ? <p className="nw-cs-note">No machine parts, and nothing owed for them. Humanity 100.</p> : (
          <div className="text-sm">
            <div className="nw-cs-bar" role="meter" aria-label={isAi ? "Selfhood" : "Humanity"} aria-valuenow={character.humanity} aria-valuemin={0} aria-valuemax={100}>
              <div style={{ width: `${character.humanity}%`, background: "var(--nw-cyan)" }} />
            </div>
            <p className="nw-cs-note">{isAi ? `Selfhood ${character.humanity} · ${selfhoodTier(character.humanity)}` : `Humanity ${character.humanity} · ${humanityTier(character.humanity)}`}</p>
            {character.bodiless && <p className="mt-1"><strong>No body.</strong> Living in a nearby machine</p>}
            {!character.bodiless && character.chrome.length > 0 && (
          <ul className="mt-1 flex flex-col gap-1">
            {character.chrome.map((id) => {
              const c = chromeById(id);
              return (
                <li key={id} className="flex items-center justify-between gap-2">
                  <span>
                    {c ? `${c.name} — ${c.effect}` : id}
                    {character.throttled === id && <strong className="ml-1">[Throttled]</strong>}
                    {character.pending_repo === id && <strong className="ml-1">[Repo crew coming]</strong>}
                  </span>
                  <button type="button" className="nw-btn-ghost text-xs" onClick={() => {
                      const name = c ? c.name : id;
                      if (window.confirm(isAi ? `Remove ${name}? The installments stay owed.` : `Remove ${name}? You get back half its humanity cost; the installments stay owed.`)) onRemoveChrome(id);
                    }}
                  >
                    Remove
                  </button>
                </li>
              );
            })}
          </ul>
            )}
            {character.pending_repo === "shell" && <p className="mt-1"><strong>The repo crew is coming for your shell</strong></p>}
            {character.installments_owed > 0 && (
              <p className="mt-1">
                Payments owed: {character.installments_owed}{" "}
                <span role="img" aria-label={`Repo clock ${character.repo_clock} of 6`}>{Array.from({ length: 6 }, (_, i) => (i < character.repo_clock ? "●" : "○")).join(" ")}</span>
              </p>
            )}
          </div>
        )}
      </section>
    </>
  );
}

// Tap a thing, then what to do with it. With a mouse it can also be dragged onto one of those, or straight into the action box.
function Things({ items, around, onSay }: { items: string[]; around: string[]; onSay: (text: string) => void }) {
  const [picked, setPicked] = useState<string | null>(null);
  const count = (item: string) => items.filter((i) => i === item).length;
  const open = picked !== null && items.includes(picked) ? picked : null;
  return (
    <>
      <ul className="nw-cs-gear">{[...new Set(items)].map((item) => (
        <li key={item}>
          <button type="button" draggable aria-pressed={item === open} onClick={() => setPicked(item === open ? null : item)}
            onDragStart={(e) => { e.dataTransfer.setData("text/plain", thingLines(item, [])[0].text); setPicked(item); }}>{item}{count(item) > 1 && ` ×${count(item)}`}</button>
        </li>
      ))}</ul>
      {open ? (
        <div className="nw-cs-acts" role="group" aria-label={`What to do with: ${open}`}>
          {thingLines(open, around).map((t) => (
            <button key={t.text} type="button" onClick={() => { onSay(t.text); setPicked(null); }}
              onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); onSay(t.text); setPicked(null); }}>{t.label}</button>
          ))}
        </div>
      ) : <p className="nw-cs-note">Tap one to use it, show it or give it away.</p>}
    </>
  );
}
