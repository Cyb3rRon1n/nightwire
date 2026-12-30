"use client";

import { useEffect, useRef, useState } from "react";
import { mediaUrl } from "@/lib/nightwire/media";
import { clampCrop, cropBox, FRAME, START, type Crop } from "@/lib/nightwire/crop";
import type { CharacterSheet, ClientMessage } from "@/lib/nightwire/protocol";

interface Photo { url: string; image: HTMLImageElement }

function openPhoto(file: File): Promise<Photo> {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const image = new Image();
    image.onload = () => resolve({ url, image });
    image.onerror = () => { URL.revokeObjectURL(url); reject(new Error("not a picture")); };
    image.src = url;
  });
}

// Only the part inside the frame leaves the player's device.
function cut({ image }: Photo, crop: Crop): string {
  const box = cropBox(image.naturalWidth, image.naturalHeight, crop);
  const canvas = document.createElement("canvas");
  canvas.width = FRAME.width;
  canvas.height = FRAME.height;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("canvas 2d context unavailable");
  ctx.drawImage(image, box.left, box.top, box.width, box.height, 0, 0, FRAME.width, FRAME.height);
  return canvas.toDataURL("image/jpeg", 0.9);
}

function Cropper({ photo, crop, onChange }: { photo: Photo; crop: Crop; onChange: (c: Crop) => void }) {
  const frame = useRef<HTMLDivElement>(null);
  const drag = useRef<{ x: number; y: number } | null>(null);
  const { naturalWidth: w, naturalHeight: h } = photo.image;
  const box = cropBox(w, h, crop);
  const set = (c: Crop) => { onChange(clampCrop(w, h, c)); };
  const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] } as Record<string, [number, number]>;
  return (
    <div className="nw-crop">
      <div ref={frame} className="nw-crop-frame" tabIndex={0} role="group" aria-label="Your photo. Drag it, or use the arrow keys, to put one face in the frame."
        onKeyDown={(e) => {
          const by = step[e.key];
          if (!by) return;
          e.preventDefault();
          set({ ...crop, x: crop.x + by[0] * 0.05 * box.width / w, y: crop.y + by[1] * 0.05 * box.height / h });
        }}
        onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); drag.current = { x: e.clientX, y: e.clientY }; }}
        onPointerMove={(e) => {
          if (!drag.current || !frame.current) return;
          const size = frame.current.clientWidth;
          const dx = (e.clientX - drag.current.x) / size * box.width / w;
          const dy = (e.clientY - drag.current.y) / size * box.width / h;
          drag.current = { x: e.clientX, y: e.clientY };
          set({ ...crop, x: crop.x - dx, y: crop.y - dy });
        }}
        onPointerUp={() => { drag.current = null; }} onPointerCancel={() => { drag.current = null; }}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={photo.url} alt="" draggable={false}
          style={{ width: `${w / box.width * 100}%`, left: `${-box.left / box.width * 100}%`, top: `${-box.top / box.height * 100}%` }} />
      </div>
      <label>Zoom
        <input type="range" min={1} max={6} step={0.05} value={crop.zoom} onChange={(e) => set({ ...crop, zoom: Number(e.target.value) })} />
      </label>
      <small>Drag the photo so only your face and shoulders are in the frame. Someone else in the picture? Zoom in until they are out.</small>
    </div>
  );
}

// Seconds go up on their own, so a slow step never looks frozen.
function Working({ step, photo, whole }: { step: string; photo: boolean; whole: boolean }) {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const started = Date.now();
    const timer = setInterval(() => setSeconds(Math.floor((Date.now() - started) / 1000)), 1000);
    return () => clearInterval(timer);
  }, []);
  return (
    <div className="nw-working">
      <p role="status"><b>{step}…</b></p>
      <div className="nw-working-bar" aria-hidden="true"><i /></div>
      <p>{seconds} seconds so far. {whole ? "All three take about three minutes" : photo ? "All three take about three minutes" : "All three take about a minute"}, and each one shows up here as soon as it is done.</p>
    </div>
  );
}

// The portrait step, on the first screen and later under Status: with or without the player's own face.
export function PortraitMaker({ character, errorSeq, send, step }: {
  character: CharacterSheet;
  errorSeq: number;
  send: (msg: ClientMessage) => void;
  step: string | null | undefined; // what the server is doing now, in words
}) {
  const [photo, setPhoto] = useState<Photo | null>(null);
  const [crop, setCrop] = useState<Crop>(START);
  const [problem, setProblem] = useState("");
  const portrait = character.portrait_path ?? null;
  const drawings = character.portraits?.length ? character.portraits : portrait ? [portrait] : [];
  // Between the tap and the server's first word. An error, a new drawing or the first step ends it.
  const [asked, setAsked] = useState<{ drawings: string; errorSeq: number } | null>(null);
  const drawn = [...drawings, character.figure?.front, character.figure?.side, character.figure?.back].join();
  const waiting = asked !== null && asked.drawings === drawn && asked.errorSeq === errorSeq;
  const busy = !!step || waiting;

  // Never wait forever: a request can be lost if the phone drops its connection.
  useEffect(() => {
    if (!busy) return;
    const timer = setTimeout(() => {
      setAsked(null);
      setProblem("This is taking longer than it should. If nothing appears soon, reload the page and try again.");
    }, 240_000);
    return () => clearTimeout(timer);
  }, [busy, step]);
  useEffect(() => () => { if (photo) URL.revokeObjectURL(photo.url); }, [photo]);

  async function pick(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    setProblem("");
    try {
      setPhoto(await openPhoto(file));
      setCrop(START);
    } catch {
      setProblem("That file couldn’t be opened as a picture. Try a JPG or PNG.");
    }
  }

  return (
    <div className="nw-portrait-maker">
      {busy && <Working step={step ?? "Getting the drawing tools ready"} photo={!!photo} whole={!!step?.startsWith("Your whole")} />}
      {portrait && (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={mediaUrl(portrait)} alt={`Portrait of ${character.name}`} className="nw-portrait-big" />
      )}
      {drawings.length > 1 && (
        <div className="nw-drawings" role="group" aria-label="Your drawings">
          <p>Tap the one you want. All of them stay here, and you can change your mind later.</p>
          {drawings.map((path, i) => (
            <button key={path} type="button" aria-pressed={path === portrait} aria-label={`Drawing ${i + 1}`} disabled={busy}
              onClick={() => send({ type: "choose_portrait", path })}>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={mediaUrl(path)} alt="" />
            </button>
          ))}
        </div>
      )}
      {!busy && (<>
      <p>Want your own face in the game? Add one clear photo of yourself, looking at the camera. It’s used once for the portrait and not kept.</p>
      {photo && <Cropper photo={photo} crop={crop} onChange={setCrop} />}
      <div className="flex items-center gap-3">
        <label className="nw-photo-pick">
          {photo ? "Change photo" : "Add a photo"}
          <input type="file" accept="image/*" onChange={pick} className="sr-only" />
        </label>
        {photo && <button type="button" className="underline" onClick={() => setPhoto(null)}>Remove</button>}
      </div>
      {problem && <p className="nw-text-danger" role="alert">{problem}</p>}
        <button type="button" className="nw-photo-pick"
          onClick={() => {
            send({ type: "approve_character", ...(photo ? { reference_photos: [cut(photo, crop)] } : {}) });
            setProblem("");
            setAsked({ drawings: drawn, errorSeq });
          }}>
          {drawings.length ? "Draw three more" : photo ? "Draw me from this photo" : "Draw three without a photo"}
        </button>
      </>)}
      {portrait && <Figure character={character} busy={busy} send={(outfit) => {
        send({ type: "draw_figure", outfit });
        setProblem("");
        setAsked({ drawings: drawn, errorSeq });
      }} />}
    </div>
  );
}

const VIEWS = [["front", "Front"], ["side", "Side"], ["back", "Back"]] as const;

// For players who want to spend more time on who they are: the whole figure, in their own clothes. Story pictures then use it.
function Figure({ character, busy, send }: { character: CharacterSheet; busy: boolean; send: (outfit: string) => void }) {
  const [outfit, setOutfit] = useState("");
  const figure = character.figure?.of === character.portrait_path ? character.figure : undefined;
  return (
    <section className="nw-figure" aria-label="Your whole character">
      <h3>{figure ? "Your whole character" : "Finish your character (optional)"}</h3>
      {figure && (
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
      {!busy && (<>
        <p>{figure ? "Pictures in the story now show you in these clothes. Want something else on?" : "Draws you from head to boots, front, side and back, from the drawing you picked. Pictures in the story then show you in these clothes. About three minutes."}</p>
        <label>What do you wear?
          <input type="text" className="nw-field" maxLength={120} value={outfit} onChange={(e) => setOutfit(e.target.value)}
            placeholder="long grey raincoat, black jeans, red scarf" />
        </label>
        <button type="button" className="nw-photo-pick" onClick={() => send(outfit)}>{figure ? "Draw me again" : "Draw my whole character"}</button>
      </>)}
    </section>
  );
}
