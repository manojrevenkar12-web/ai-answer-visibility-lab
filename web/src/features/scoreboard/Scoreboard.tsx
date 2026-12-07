import type { Metrics } from "../../data/types";

type Row = [string, keyof Metrics, (v: number | null) => string];
const pct = (v: number | null) => (v === null ? "–" : `${Math.round(100 * v)}%`);
const num = (d: number) => (v: number | null) => (v === null ? "–" : v.toFixed(d));

const ROWS: Row[] = [
  ["Error in weekly visibility (pts)", "vis_mae_pts", num(1)],
  ["95% intervals that contain the truth", "ci_coverage", pct],
  ["Alerts that are real shifts", "alert_precision", pct],
  ["Real shifts alerted", "alert_recall", pct],
  ["False alerts per week", "false_alerts_per_week", num(2)],
  ["Cause named right", "cause_accuracy", pct],
  ["Launches it could measure", "lift_missing", (v) => (v === null ? "–" : `${Math.round(100 * (1 - v))}%`)],
  ["Launch lift error on those (pts)", "lift_rmse_pts", num(1)],
  ["Topic ranking (NDCG@5)", "topic_ndcg5", num(2)],
  ["Spend per month (USD)", "usd_per_month", num(0)],
];

export function Scoreboard({ summary }: { summary: Record<string, Metrics> }) {
  const cols = [
    ["naive_tracker", "Naive tracker"],
    ["platform", "Platform"],
    ["platform_half_budget", "Half the prompts"],
  ] as const;
  return (
    <section className="block" aria-labelledby="sb-title">
      <h2 id="sb-title">Five held-out markets</h2>
      <p className="muted">Means over five simulated markets, run once. Same main-panel budget for the naive tracker and the platform.</p>
      <table>
        <thead>
          <tr>
            <th>Measure</th>
            {cols.map(([k, l]) => (
              <th key={k} className="num">
                {l}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {ROWS.map(([label, key, fmt]) => (
            <tr key={key}>
              <td>{label}</td>
              {cols.map(([k]) => (
                <td key={k} className={k === "platform" ? "num strong" : "num"}>
                  {fmt(summary[k]?.[key] as number | null)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
