// Somebody without a picture yet: a plain figure, so the player sees that a person is talking (owner, 2026-12-29).
const HAIR = {
  female: "M24 9c-8 0-12 6-12 14 0 8-1 13-3 17h30c-2-4-3-9-3-17 0-8-4-14-12-14Z",
  male: "M24 9c-7 0-11 4-11 11h22c0-7-4-11-11-11Z",
};

export function StandIn({ look, colour, className = "nw-face" }: { look?: "female" | "male"; colour: string; className?: string }) {
  return (
    <svg viewBox="0 0 48 48" className={className} aria-hidden="true" style={{ border: `1.5px solid ${colour}`, background: "#0b0d11" }}>
      {look === "female" && <path d={HAIR.female} fill={colour} opacity=".38" />}
      <path d="M4 48c1-10 8-14 14-15v-4h12v4c6 1 13 5 14 15Z" fill={colour} opacity=".55" />
      <ellipse cx="24" cy="21" rx="8.5" ry="10.5" fill={colour} opacity=".8" />
      {look === "male" && <path d={HAIR.male} fill="#0b0d11" opacity=".55" />}
      {look === "female" && <path d="M15 22c0-8 4-12 9-12s9 4 9 12c-3-1-6-4-7-7-2 4-7 6-11 7Z" fill="#0b0d11" opacity=".5" />}
    </svg>
  );
}
