import { useRef, useState } from "react";
import { mediaUrl } from "@/lib/nightwire/media";
import { hairLine, hairParts } from "@/lib/nightwire/looks";
import type { CharacterSheet, ClientMessage } from "@/lib/nightwire/protocol";
import { CLOTHES, COLOURS, HAIR, type Sample } from "./looks";
import { PortraitMaker } from "./PortraitMaker";
import { Working } from "./Working";

type Spot = "hair" | "wear";

// The player's character, large, with their hair and clothes to tap (owner 2027-01-01: some players only want their face drawn,
// "then they can change things like their hairstyle and such"). `onDone` makes it the new player's steps: face, hair, clothes, play.
export function CharacterLook({ character, errorSeq, error, send, step, drawing, onDone, children }: {
  character: CharacterSheet;
  errorSeq: number;
  error?: string | null;
  send: (msg: ClientMessage) => void;
  step: string | null | undefined;
  drawing: boolean; // a picture is being made right now
  onDone?: () => void;
  children?: React.ReactNode; // over the picture, or in its place before there is one
}) {
  const [picked, setSpot] = useState<Spot | null | undefined>(undefined);
  const spot = picked === undefined ? (onDone ? "hair" : null) : picked;
  const portrait = character.portrait_path;
  const style = character.style ?? {};
  // Between the tap and the server's answer: a running turn can hold it up.
  const now = [portrait, style.hair, style.wear, style.draw, character.figure?.front].join();
  const [asked, setAsked] = useState<{ now: string; errorSeq: number; hair?: string; wear?: string } | null>(null);
  const sent = asked !== null && asked.now === now && asked.errorSeq === errorSeq;
  const figure = character.figure?.of === portrait ? character.figure : undefined;
  const shown = spot === "hair" ? portrait : figure?.front ?? portrait;
  const redrawing = !!style.draw;
  const facesComing = !!step?.startsWith("Drawing "); // more faces to choose from; the one in use stays until they tap another
  // What they want, shown at once. Two quick taps add up: "Braids" then "Pink" came back as only pink (live, 2027-01-01).
  const want = { hair: (sent ? asked.hair : undefined) ?? style.hair ?? "", wear: (sent ? asked.wear : undefined) ?? style.wear ?? "" };
  const hair = hairParts(want.hair);

  const stage = useRef<HTMLElement>(null);
  const change = (what: { hair?: string; wear?: string }) => {
    stage.current?.scrollIntoView({ behavior: "smooth", block: "nearest" }); // on a phone the choices are below the picture
    const next = { ...want, ...what };
    if (next.hair === want.hair && next.wear === want.wear) return;
    setAsked({ now, errorSeq, ...next });
    send({ type: "restyle", ...next, ...(portrait ? { from: portrait } : {}) });
  };
  const open = (next: Spot) => setSpot(spot === next && !onDone ? null : next);

  return (
    <div className="nw-look">
      {portrait ? (
        <section ref={stage} className="nw-look-stage" data-whole={shown !== portrait || undefined} aria-label="How you look">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={mediaUrl(shown ?? portrait)} alt={`${character.name}${style.hair ? `, hair: ${style.hair}` : ""}${style.wear ? `, wearing ${style.wear}` : ""}`} />
          <button type="button" className="nw-look-spot nw-look-hair" aria-pressed={spot === "hair"} onClick={() => open("hair")}>Hair</button>
          <button type="button" className="nw-look-spot nw-look-wear" aria-pressed={spot === "wear"} onClick={() => open("wear")}>Clothes</button>
          <div className="nw-look-who">{children}</div>
        </section>
      ) : children}

      {portrait && (redrawing || sent) && (
        <Working key={`${style.hair}|${style.wear}`} step={redrawing && drawing ? "Drawing your new look" : "Waiting for a quiet moment in the story"}
          note="About a minute once it starts. You can go on playing." />
      )}
      {portrait && step && <p className="nw-look-note" role="status">{step}. {facesComing ? "It will show up here to choose from." : ""} You can already pick hair and clothes.</p>}
      {error && <p className="nw-text-danger text-sm" role="alert">{error}</p>}

      {portrait && spot && (character.portraits?.length ?? 0) > 1 && (
        <div className="nw-drawings" role="group" aria-label="Your looks">
          <p>{onDone ? "Which one is you? Tap a face." : "Your looks. Tap one to have it back at once."}</p>
          {character.portraits!.map((path, i) => (
            <button key={path} type="button" aria-pressed={path === portrait} aria-label={`Look ${i + 1}`} disabled={(!!step && !facesComing) || redrawing}
              onClick={() => send({ type: "choose_portrait", path })}>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={mediaUrl(path)} alt="" />
            </button>
          ))}
        </div>
      )}
      {portrait && spot === "hair" && (
        <Picker asIs="Your own cut" title={onDone ? "Your face is ready. Now your hair" : "Hair"} samples={HAIR} first={mediaUrl(character.looks?.[portrait]?.of ?? portrait)}
          value={hair.cut} placeholder="long on one side, shaved on the other"
          onPick={(cut) => change({ hair: hairLine(cut, hair.colour) })}>
          <div className="nw-look-colours" role="group" aria-label="Hair colour">
            <button type="button" aria-pressed={!hair.colour} onClick={() => change({ hair: hair.cut })}>Your own colour</button>
            {COLOURS.map(([name, css]) => (
              <button key={name} type="button" aria-pressed={hair.colour === name.toLowerCase()} onClick={() => change({ hair: hairLine(hair.cut, name.toLowerCase()) })}>
                <i style={{ background: css }} aria-hidden="true" />{name}
              </button>
            ))}
          </div>
        </Picker>
      )}
      {portrait && spot === "wear" && (
        <>
          <Picker asIs="As first drawn" title={onDone ? "What do you wear?" : "Clothes"} samples={CLOTHES} first={mediaUrl(character.looks?.[portrait]?.of ?? portrait)}
            value={want.wear} placeholder="a red bomber jacket and a grey scarf" onPick={(wear) => change({ wear })} />
          <Figure character={character} figure={figure} busy={!!step || redrawing || sent} send={() => { setAsked({ now, errorSeq }); send({ type: "draw_figure" }); }} />
        </>
      )}
      {portrait && onDone && (spot === "wear"
        ? <button type="button" className="nw-btn-primary nw-big" onClick={onDone}>Start playing</button>
        : <button type="button" className="nw-btn-primary nw-big" onClick={() => setSpot("wear")}>Next: clothes</button>)}

      <details key="face" className="nw-fine" open={onDone && !portrait ? true : undefined}>
        <summary>{portrait ? "Use another face" : "Give them a face"}</summary>
        <PortraitMaker character={character} errorSeq={errorSeq} send={send} step={step} />
      </details>
    </div>
  );
}

function Picker({ asIs, title, samples, first, value, placeholder, onPick, children }: {
  asIs: string; title: string; samples: Sample[]; first: string | undefined; value: string; placeholder: string; onPick: (what: string) => void; children?: React.ReactNode;
}) {
  const [own, setOwn] = useState("");
  return (
    <section className="nw-look-picker" aria-label={title}>
      <h3>{title}</h3>
      <div className="nw-look-samples">
        {[{ label: asIs, what: "", src: first }, ...samples.map((s) => ({ ...s, src: s.picture.src }))].map((s) => (
          <button key={s.label} type="button" aria-pressed={s.what === value} onClick={() => onPick(s.what)}>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={s.src} alt="" loading="lazy" />
            <span>{s.label}</span>
          </button>
        ))}
      </div>
      {children}
      <form onSubmit={(e) => { e.preventDefault(); if (own.trim()) { onPick(own.trim()); setOwn(""); } }}>
        <label>Or say it yourself
          <input type="text" className="nw-field" maxLength={90} value={own} onChange={(e) => setOwn(e.target.value)} placeholder={placeholder} />
        </label>
        <button type="submit" className="nw-photo-pick" disabled={!own.trim()}>Change it</button>
      </form>
    </section>
  );
}

const VIEWS = [["front", "Front"], ["side", "Side"], ["back", "Back"]] as const;

// For players who want to spend more time on who they are: the whole figure, in the clothes they have on. Story pictures then use it.
function Figure({ character, figure, busy, send }: { character: CharacterSheet; figure: CharacterSheet["figure"]; busy: boolean; send: () => void }) {
  return (
    <section className="nw-figure" aria-label="From head to boots">
      {figure?.side && (
        <div className="nw-figure-views">
          {VIEWS.map(([key, label]) => figure[key] && (
            <figure key={key}>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={mediaUrl(figure[key])} alt={`${character.name}, ${label.toLowerCase()} view`} />
              <figcaption>{label}</figcaption>
            </figure>
          ))}
        </div>
      )}
      {!figure && !busy && (<>
        <p>Want to see yourself from head to boots? It takes about three minutes, and pictures in the story then use it.</p>
        <button type="button" className="nw-photo-pick" onClick={send}>Draw my whole character</button>
      </>)}
    </section>
  );
}
