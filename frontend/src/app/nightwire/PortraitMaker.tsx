"use client";

import { useEffect, useState } from "react";
import { mediaUrl } from "@/lib/nightwire/media";
import type { CharacterSheet, ClientMessage } from "@/lib/nightwire/protocol";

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

// The portrait step, on the first screen and later under Status: with or without the player's own face.
export function PortraitMaker({ character, errorSeq, send }: {
  character: CharacterSheet;
  errorSeq: number;
  send: (msg: ClientMessage) => void;
}) {
  const [photo, setPhoto] = useState<string | null>(null);
  const [problem, setProblem] = useState("");
  // Done when the portrait changes or an error arrives; other updates (the opening scene) don't count.
  const [asked, setAsked] = useState<{ portrait: string | null; errorSeq: number } | null>(null);
  const portrait = character.portrait_path ?? null;
  const busy = asked !== null && asked.portrait === portrait && asked.errorSeq === errorSeq;

  // Never wait forever: a request can be lost if the phone drops its connection.
  useEffect(() => {
    if (!busy) return;
    const timer = setTimeout(() => {
      setAsked(null);
      setProblem("That took too long. Please try again.");
    }, 240_000);
    return () => clearTimeout(timer);
  }, [busy]);

  async function pick(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    setProblem("");
    try {
      setPhoto(await fileToResizedDataUrl(file, 1024));
    } catch {
      setProblem("That file couldn’t be opened as a picture. Try a JPG or PNG.");
    }
  }

  return (
    <div className="nw-portrait-maker">
      {portrait && (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={mediaUrl(portrait)} alt={`Portrait of ${character.name}`} className="nw-portrait-big" />
      )}
      <p>Want your own face in the game? Add one clear photo of yourself, looking at the camera. It’s used once for the portrait and not kept.</p>
      <div className="flex items-center gap-3">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        {photo && <img src={photo} alt="Your photo" className="size-20 rounded object-cover" />}
        <label className="nw-photo-pick">
          {photo ? "Change photo" : "Add a photo"}
          <input type="file" accept="image/*" onChange={pick} disabled={busy} className="sr-only" />
        </label>
        {photo && !busy && <button type="button" className="underline" onClick={() => setPhoto(null)}>Remove</button>}
      </div>
      {problem && <p className="nw-text-danger" role="alert">{problem}</p>}
      <button type="button" className="nw-photo-pick" disabled={busy}
        onClick={() => {
          send({ type: "approve_character", ...(photo ? { reference_photos: [photo] } : {}) });
          setProblem("");
          setAsked({ portrait, errorSeq });
        }}>
        {busy ? "Drawing you… about a minute" : portrait ? "Draw it again" : photo ? "Draw me from this photo" : "Draw one without a photo"}
      </button>
    </div>
  );
}
