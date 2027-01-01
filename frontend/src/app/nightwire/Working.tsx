import { useEffect, useState } from "react";

// Seconds go up on their own, so a slow step never looks frozen.
export function Working({ step, note }: { step: string; note: string }) {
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
      <p>{seconds} seconds so far. {note}</p>
    </div>
  );
}
