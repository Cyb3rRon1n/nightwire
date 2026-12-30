import type { FloorPlanView } from "@/lib/nightwire/protocol";

// The table seen from above: rooms as zones, everybody as a marker, and the things that can be done as buttons in their room.
export function FloorPlan({ plan, onAct, title, found }: { plan: FloorPlanView; onAct: (text: string) => void; title?: string; found?: string[] }) {
  const pct = (n: number, of: number) => `${(n / of) * 100}%`;
  return (
    <section className="nw-plan-card" aria-label={title ?? "Floor plan"}>
      {title && <h2>{title}</h2>}
      <div className="nw-plan">
      {plan.rooms.map((r) => (
        <div key={r.name} className="nw-plan-room" data-low={r.h < 3 || undefined} style={{ left: pct(r.x, 12), top: pct(r.y, 8), width: pct(r.w, 12), height: pct(r.h, 8) }}>
          <small>{r.name}</small>
          <div className="nw-plan-people">
            {plan.people.filter((p) => p.room === r.name).map((p) => <span key={p.name} title={p.name} className="nw-plan-person">{p.name.slice(0, 3)}</span>)}
          </div>
          {plan.spots.filter((s) => s.room === r.name).map((s) => s.done
            ? <span key={s.label} className="nw-plan-spot" data-done>✓ {s.label}</span>
            : <button key={s.label} type="button" className="nw-plan-spot" onClick={() => onAct(s.do)}>{s.label}</button>)}
        </div>
      ))}
      </div>
      {!!found?.length && (
        <details className="nw-plan-found">
          <summary>What you found ({found.length} of {plan.spots.length})</summary>
          <ul>{found.map((f) => <li key={f}>{f}</li>)}</ul>
        </details>
      )}
    </section>
  );
}
