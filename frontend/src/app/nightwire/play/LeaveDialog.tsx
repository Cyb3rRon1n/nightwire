"use client";

import * as Dialog from "@radix-ui/react-dialog";

// Leaving ends the evening on something open, and says how to come back (narrator/hook.py).
export function LeaveDialog({ hook, name, code, onLeave }: { hook?: string; name: string; code: string; onLeave: () => void }) {
  return (
    <Dialog.Root>
      <Dialog.Trigger asChild><button type="button" className="nw-chip">Leave</button></Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50" style={{ background: "rgba(7,8,11,.94)" }} />
        <Dialog.Content aria-describedby={undefined} className="nw-play fixed inset-0 z-50 flex flex-col justify-center overflow-y-auto p-6">
          <div className="mx-auto flex max-w-xl flex-col gap-6">
            <Dialog.Title className="nw-speaker" style={{ color: "var(--nw-cyan)" }}>To be continued</Dialog.Title>
            {hook && <p className="nw-line-narrator">{hook}</p>}
            <p className="text-sm" style={{ color: "#9aa3ad" }}>Your game is kept. Come back with the name {name} and the code {code}.</p>
            <div className="flex flex-wrap gap-3">
              <Dialog.Close className="nw-btn-primary">Keep playing</Dialog.Close>
              <button type="button" className="nw-btn-ghost" onClick={onLeave}>Stop for tonight</button>
            </div>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
