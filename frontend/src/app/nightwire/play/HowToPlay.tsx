"use client";

import * as Dialog from "@radix-ui/react-dialog";

// One screen a newcomer can read in half a minute (beginner playtest 2026-12-27).
export function HowToPlay({ goal, code }: { goal?: string; code: string }) {
  return (
    <Dialog.Root>
      <Dialog.Trigger asChild><button type="button" className="nw-chip">How to play</button></Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50" style={{ background: "rgba(7,8,11,.94)" }} />
        <Dialog.Content aria-describedby={undefined} className="nw-play nw-help fixed inset-0 z-50 overflow-y-auto p-5">
          <div className="mx-auto flex max-w-xl flex-col gap-4">
            <div className="flex items-center justify-between">
              <Dialog.Title className="nw-speaker" style={{ color: "var(--nw-cyan)" }}>How to play</Dialog.Title>
              <Dialog.Close className="nw-chip">Close</Dialog.Close>
            </div>
            {goal && <p><b>Your goal now</b>{goal}</p>}
            <p><b>Play</b>Tap a suggestion, or type anything your character does or says. The story answers.</p>
            <p><b>Do and Say</b>Do is an action, Say is out loud. A thought works in Do as well: “I wonder who she is.”</p>
            <p><b>Read aloud</b>Turn it on and every new line is read to you. The arrow after a line reads just that one.</p>
            <p><b>Bigger text</b>Menu, then Text size. It remembers.</p>
            <p><b>Rolls</b>Risky moves roll a die. The percentage on a suggestion is your chance: green is a safe bet, red a long shot.</p>
            <p><b>Your character</b>Change your hair and clothes there, or tap a thing you carry to use it, show it or give it away. Phone has your messages.</p>
            <p><b>Stuck?</b>Type “help”. It never costs you a turn.</p>
            <p><b>City words</b>Chrome: machine parts in a body. Chrome-ya: a back-alley clinic that fits them. Torite: the crews who take them back when you don’t pay. In the story, tap a word with dots under it to see what it means.</p>
            <p><b>Play with friends</b>Give them this game code: <strong style={{ color: "var(--nw-gold)" }}>{code}</strong></p>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
