"use client";

import { useRef, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { mediaUrl } from "@/lib/nightwire/media";

// One picture filling the screen, or all of them as small ones. A tapped picture opens big: it used to open this page with
// every picture small (owner, 2026-12-29). Radix gives Escape-to-close and the focus trap; it only returns focus to its own
// Trigger, and this opens from the menu or a story picture, so the opener is remembered here.
export function GalleryOverlay({ images, captions = {}, openIndex, onClose }: { images: string[]; captions?: Record<string, string>; openIndex: number | null; onClose: () => void }) {
  const opener = useRef<HTMLElement | null>(null);
  const [big, setBig] = useState<number | null>(null);
  const [opened, setOpened] = useState<number | null>(null);
  if (openIndex !== opened) { setOpened(openIndex); setBig(openIndex); }  // derived state, set during render
  const newestFirst = images.map((src, i) => ({ src, i })).reverse();
  const step = (by: number) => setBig((at) => (at === null ? at : Math.min(images.length - 1, Math.max(0, at + by))));
  const src = big !== null ? images[big] : undefined;
  return (
    <Dialog.Root open={openIndex !== null} onOpenChange={(open) => { if (!open) onClose(); }}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50" style={{ background: "rgba(7,8,11,.94)" }} />
        <Dialog.Content className={`nw-play fixed inset-0 z-50 ${src ? "nw-lightbox" : "overflow-y-auto p-4 sm:p-6"}`} style={{ background: "rgba(7,8,11,.97)" }} aria-describedby={undefined}
          onKeyDown={(e) => { if (e.key === "ArrowLeft") step(-1); if (e.key === "ArrowRight") step(1); }}
          onOpenAutoFocus={() => { opener.current = document.activeElement as HTMLElement | null; }}
          onCloseAutoFocus={(e) => { e.preventDefault(); opener.current?.focus(); }}
        >
          <div className={src ? "nw-lightbox-top" : "mb-4 flex items-center justify-between"}>
            <Dialog.Title className="nw-speaker" style={{ color: "var(--nw-cyan)" }}>{src ? `${big! + 1} of ${images.length}` : `Gallery · ${images.length}`}</Dialog.Title>
            <span className="flex gap-2">
              {src && images.length > 1 && <button type="button" className="nw-chip" onClick={() => setBig(null)}>All pictures</button>}
              <Dialog.Close className="nw-chip">Close</Dialog.Close>
            </span>
          </div>
          {src ? (
            <>
              <figure className="nw-lightbox-picture">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img key={src} src={mediaUrl(src)} alt={captions[src] ?? `Scene image ${big! + 1}`} onClick={onClose} />
              </figure>
              <div className="nw-lightbox-foot">
                <button type="button" className="nw-chip" disabled={big === 0} onClick={() => step(-1)} aria-label="Earlier picture">‹</button>
                <span className="nw-moment-caption">{captions[src]}</span>
                <button type="button" className="nw-chip" disabled={big === images.length - 1} onClick={() => step(1)} aria-label="Later picture">›</button>
              </div>
            </>
          ) : (
            <div className="grid gap-4" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(min(100%, 360px), 1fr))" }}>
              {newestFirst.map(({ src: small, i }) => (
                <figure key={i}>
                  <button type="button" className="block w-full" style={{ cursor: "zoom-in" }} onClick={() => setBig(i)} aria-label={`See it big: ${captions[small] ?? `scene image ${i + 1}`}`}>
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img src={mediaUrl(small)} alt="" className="w-full" style={{ border: "1.5px solid var(--nw-frame-cool)" }} />
                  </button>
                  {captions[small] && <figcaption className="nw-moment-caption">{captions[small]}</figcaption>}
                </figure>
              ))}
            </div>
          )}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
