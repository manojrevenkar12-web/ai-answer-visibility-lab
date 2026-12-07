import { motion, useReducedMotion } from "framer-motion";
import { useState } from "react";
import type { Report } from "../../data/types";
import "./visibility.css";

const W = 760;
const H = 300;
const PAD = { l: 44, r: 16, t: 16, b: 30 };

export function VisibilityChart({ report }: { report: Report }) {
  const s = report.series;
  const [engine, setEngine] = useState(0);
  const [hover, setHover] = useState<number | null>(null);
  const reduce = useReducedMotion();
  const truth = s.truth[engine];
  const plat = s.platform.est[engine];
  const se = s.platform.se[engine];
  const naive = s.naive_tracker.est[engine];
  const weeks = truth.length;
  if (!weeks) return <p className="muted">No weekly series in the results yet.</p>;

  const all = [...truth, ...naive, ...plat.map((v, i) => v + 1.96 * se[i]), ...plat.map((v, i) => v - 1.96 * se[i])];
  const ymax = Math.min(1, Math.ceil((Math.max(...all) + 0.02) * 20) / 20);
  const ymin = Math.max(0, Math.floor((Math.min(...all) - 0.02) * 20) / 20);
  const x = (i: number) => PAD.l + (i / (weeks - 1)) * (W - PAD.l - PAD.r);
  const y = (v: number) => PAD.t + (1 - (v - ymin) / (ymax - ymin)) * (H - PAD.t - PAD.b);
  const line = (vs: number[]) => vs.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("");
  const band =
    plat.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(Math.min(1, v + 1.96 * se[i])).toFixed(1)}`).join("") +
    plat
      .map((v, i) => [i, v] as const)
      .reverse()
      .map(([i, v]) => `L${x(i).toFixed(1)},${y(Math.max(0, v - 1.96 * se[i])).toFixed(1)}`)
      .join("") +
    "Z";
  const ticks = Array.from({ length: Math.round((ymax - ymin) / 0.05) + 1 }, (_, i) => ymin + i * 0.05);
  const alerts = s.platform.alerts.filter((a) => a.engine === engine && a.brand === 0);
  const naiveAlerts = s.naive_tracker.alerts.filter((a) => a.engine === engine && a.brand === 0).length;
  const pct = (v: number) => `${(100 * v).toFixed(1)}%`;

  return (
    <section className="vis" aria-labelledby="vis-title">
      <div className="vis__head">
        <h2 id="vis-title">{s.client}'s visibility, week by week</h2>
        <div role="group" aria-label="Answer engine" className="seg">
          {s.engines.map((name, i) => (
            <button key={name} aria-pressed={i === engine} onClick={() => setEngine(i)}>
              {name}
            </button>
          ))}
        </div>
      </div>
      <p className="muted">
        Share of answers that mention {s.client} on one held-out market (seed {report.seed}). The platform's estimate carries its 95% interval; the naive tracker's line is what a fixed list of
        hand-picked prompts reports.
      </p>
      <div className="vis__frame">
        <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${s.client} visibility on ${s.engines[engine]}: truth, platform estimate and naive tracker`} onMouseLeave={() => setHover(null)}>
          {ticks.map((t) => (
            <g key={t}>
              <line x1={PAD.l} x2={W - PAD.r} y1={y(t)} y2={y(t)} className="grid" />
              <text x={PAD.l - 8} y={y(t) + 4} className="tick" textAnchor="end">
                {Math.round(100 * t)}%
              </text>
            </g>
          ))}
          {Array.from({ length: weeks }, (_, i) => (
            <text key={i} x={x(i)} y={H - 10} className="tick" textAnchor="middle">
              {i % 2 === 0 ? i : ""}
            </text>
          ))}
          {s.updates[engine].map((wk) => (
            <g key={`u${wk}`}>
              <line x1={x(wk)} x2={x(wk)} y1={PAD.t} y2={H - PAD.b} className="update" />
              <text x={x(wk) + 4} y={PAD.t + 10} className="tick">
                model update
              </text>
            </g>
          ))}
          <motion.g key={engine} initial={reduce ? false : { opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.3 }}>
            <path d={band} className="band" />
            <path d={line(naive)} className="naive" />
            {naive.map((v, i) => (
              <circle key={i} cx={x(i)} cy={y(v)} r={2.6} className="naive-dot" />
            ))}
            <path d={line(truth)} className="truth" />
            <path d={line(plat)} className="platform" />
            {alerts.map((a) => (
              <path key={`a${a.week}`} d={`M${x(a.week)},${y(plat[a.week]) - 14} l-5,-8 h10 z`} className={a.cause === "engine update" ? "alert alert--engine" : "alert"}>
                <title>{`Alert, week ${a.week}: ${(100 * a.delta).toFixed(1)} pts, cause: ${a.cause}`}</title>
              </path>
            ))}
          </motion.g>
          {Array.from({ length: weeks }, (_, i) => (
            <rect key={`h${i}`} x={x(i) - (W - PAD.l - PAD.r) / (weeks - 1) / 2} y={PAD.t} width={(W - PAD.l - PAD.r) / (weeks - 1)} height={H - PAD.t - PAD.b} fill="transparent" onMouseEnter={() => setHover(i)} />
          ))}
          {hover !== null && <line x1={x(hover)} x2={x(hover)} y1={PAD.t} y2={H - PAD.b} className="cross" />}
        </svg>
      </div>
      <p className="vis__readout small" aria-live="polite">
        {hover === null
          ? "Point at a week to compare the three numbers."
          : `Week ${hover}: truth ${pct(truth[hover])}, platform ${pct(plat[hover])} (${pct(Math.max(0, plat[hover] - 1.96 * se[hover]))} to ${pct(plat[hover] + 1.96 * se[hover])}), naive ${pct(naive[hover])}`}
      </p>
      <ul className="legend small">
        <li><i className="sw sw--truth" />Truth</li>
        <li><i className="sw sw--platform" />Platform estimate</li>
        <li><i className="sw sw--band" />Its 95% interval</li>
        <li><i className="sw sw--naive" />Naive tracker</li>
        <li><i className="sw sw--alert" />Platform alert ({alerts.length} here; naive raised {naiveAlerts})</li>
      </ul>
    </section>
  );
}
