"""README dashboard and console data, generated from results. Nothing is typed by hand."""

from __future__ import annotations

import json

from ..world.sim import ROOT

LABEL = {
    "naive_tracker": "Naive tracker",
    "platform": "**Platform**",
    "platform_half_budget": "Platform, half the prompts",
    "exact_name_matching": "Exact-name matching",
    "no_volume_weights": "No volume weights",
    "call_level_intervals": "Intervals over calls, not prompts",
    "cross_brand_cause_rule": "Cause from cross-brand moves, not fingerprints",
    "no_control_topics": "Lift without control topics",
    "few_prompts_many_calls": "35 prompts asked 10 times, not 175 asked twice",
    "paired_week_changes": "Week changes on paired prompts only",
}


def f(x, d=2, pct=False, unit=""):
    if x is None:
        return "–"
    return f"{100 * x:.0f}%" if pct else f"{x:.{d}f}{unit}"


def scoreboard(s: dict) -> str:
    rows = [
        ("Error in weekly visibility (pts)", "vis_mae_pts", lambda v: f(v, 1)),
        ("Bias (pts)", "vis_bias_pts", lambda v: f(v, 1)),
        ("95% intervals that contain the truth", "ci_coverage", lambda v: f(v, pct=True)),
        ("Alerts that are real shifts", "alert_precision", lambda v: f(v, pct=True)),
        ("Real shifts (≥4 pts) alerted", "alert_recall", lambda v: f(v, pct=True)),
        ("False alerts per week", "false_alerts_per_week", lambda v: f(v, 2)),
        ("Cause named right (engine update or brand)", "cause_accuracy", lambda v: f(v, pct=True)),
        ("Launches it could measure", "lift_missing", lambda v: f(1 - v, pct=True)),
        ("Launch lift error (pts)", "lift_rmse_pts", lambda v: f(v, 1)),
        ("Right call on measured launches", "lift_right_call", lambda v: f(v, pct=True)),
        ("Lift claimed for a launch that never happened", "placebo_false_positive", lambda v: f(v, pct=True)),
        ("Topic-opportunity ranking (NDCG@5)", "topic_ndcg5", lambda v: f(v, 2)),
        ("Answer-engine calls per week", "calls_per_week", lambda v: f(v, 0)),
        ("Spend per month (USD)", "usd_per_month", lambda v: "$" + f(v, 0)),
    ]
    cols = ["naive_tracker", "platform", "platform_half_budget"]
    out = ["| | Naive tracker | **Platform** | Platform, half the prompts |", "|---|--:|--:|--:|"]
    for label, k, fmt in rows:
        out.append(f"| {label} | " + " | ".join(fmt(s[c][k]) for c in cols) + " |")
    return "\n".join(out)


def ablations(s: dict) -> str:
    base = s["platform"]
    out = [
        "| Changed from the platform | Error (pts) | Bias (pts) | Interval coverage | Alert precision | Alert recall"
        " | Cause right | False alerts / wk | Lift error (pts) | Placebo lifts | NDCG@5 |",
        "|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|",
    ]
    for k in ["platform"] + [k for k in s if k not in ("naive_tracker", "platform", "platform_half_budget")]:
        v = s[k]
        name = "*Nothing (platform)*" if k == "platform" else LABEL.get(k, k)
        cells = [
            f(v["vis_mae_pts"], 1),
            f(v["vis_bias_pts"], 1),
            f(v["ci_coverage"], pct=True),
            f(v["alert_precision"], pct=True),
            f(v["alert_recall"], pct=True),
            f(v["cause_accuracy"], pct=True),
            f(v["false_alerts_per_week"], 2),
            f(v["lift_rmse_pts"], 1),
            f(v["placebo_false_positive"], pct=True),
            f(v["topic_ndcg5"], 2),
        ]
        out.append(f"| {name} | " + " | ".join(cells) + " |")
    del base
    return "\n".join(out)


def claims(h: dict) -> str:
    out = ["| | Claim (written before the held-out run) | Observed |", "|---|---|--:|"]
    for c in h["claims"]:
        v = c["observed"]
        obs = f"{v:.2f}" if abs(v) < 100 else f"{v:.0f}"
        out.append(f"| {'✅' if c['held'] else '❌'} | {c['text']} | {obs} |")
    return "\n".join(out)


def render() -> None:
    h = json.loads((ROOT / "results" / "heldout.json").read_text())
    dev = json.loads((ROOT / "results" / "dev.json").read_text())
    s = h["summary"]
    vars_ = {
        "scoreboard": scoreboard(s),
        "ablations": ablations(s),
        "claims": claims(h),
        "held": f"{sum(c['held'] for c in h['claims'])}/{len(h['claims'])}",
        "mae_naive": f(s["naive_tracker"]["vis_mae_pts"], 1),
        "mae_platform": f(s["platform"]["vis_mae_pts"], 1),
        "fa_naive": f(s["naive_tracker"]["false_alerts_per_week"], 1),
        "fa_platform": f(s["platform"]["false_alerts_per_week"], 2),
        "cov_platform": f(s["platform"]["ci_coverage"], pct=True),
        "cov_naive": f(s["naive_tracker"]["ci_coverage"], pct=True),
        "ndcg_platform": f(s["platform"]["topic_ndcg5"], 2),
        "ndcg_naive": f(s["naive_tracker"]["topic_ndcg5"], 2),
        "dev_hash": h["dev_hash"],
        "dev_worlds": str(len(dev["seeds"])),
    }
    t = (ROOT / "docs" / "README.template.md").read_text()
    for k, v in vars_.items():
        t = t.replace("{{" + k + "}}", v)
    if "{{" in t:
        raise SystemExit("unfilled placeholder in README template")
    (ROOT / "README.md").write_text(t)
    web = ROOT / "web" / "public" / "data"
    web.mkdir(parents=True, exist_ok=True)
    (web / "report.json").write_text(json.dumps({"summary": s, "claims": h["claims"], "series": h["series"], "seed": h["series_seed"]}) + "\n")
