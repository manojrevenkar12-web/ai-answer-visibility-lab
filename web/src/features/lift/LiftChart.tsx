import type { Report } from "../../data/types";

export function LiftChart({ report }: { report: Report }) {
  const rows = report.series.platform.lifts;
  if (!rows.length) return <p className="muted">No launches in this market.</p>;
  const vals = rows.flatMap((r) => [r.lo ?? 0, r.hi ?? 0, r.truth]);
  const lo = Math.min(-0.05, ...vals);
  const hi = Math.max(0.05, ...vals);
  const x = (v: number) => `${((v - lo) / (hi - lo)) * 100}%`;
  return (
    <section className="block" aria-labelledby="lift-title">
      <h2 id="lift-title">Did the launch work?</h2>
      <p className="muted">
        Each planned launch, measured against control topics over the same weeks, and three placebo launches that never happened. The tick is the true lift.
      </p>
      <ul className="lift">
        {rows.map((r) => {
          const label = `${report.series.topics[r.topic]}${r.placebo ? " (placebo)" : ""}`;
          const claim = r.lo !== null && r.hi !== null && (r.lo > 0 || r.hi < 0);
          return (
            <li key={`${r.topic}-${r.day}`} className="lift__row">
              <span>
                {label}
                <span className="small muted"> day {r.day}</span>
              </span>
              <span className="lift__track" aria-label={`${label}: estimate ${((r.estimate ?? 0) * 100).toFixed(1)} points, true ${(r.truth * 100).toFixed(1)}`}>
                <span className="lift__zero" style={{ left: x(0) }} />
                {r.lo !== null && r.hi !== null && <span className="lift__ci" style={{ left: x(r.lo), width: `calc(${x(r.hi)} - ${x(r.lo)})` }} />}
                {r.estimate !== null && <span className="lift__dot" style={{ left: x(r.estimate) }} />}
                <span className="lift__truth" style={{ left: x(r.truth) }} />
              </span>
              <span className="small">{r.confounded ? "abstained: competitor moved" : claim ? `${r.estimate! > 0 ? "+" : ""}${(100 * r.estimate!).toFixed(1)} pts` : "no clear lift"}</span>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
