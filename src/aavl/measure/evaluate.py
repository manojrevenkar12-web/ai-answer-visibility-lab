"""Score a measurement run against the world's truth."""

from __future__ import annotations

import numpy as np

from ..world.sim import World
from .design import Run


def truth_table(w: World) -> np.ndarray:
    return np.array([[w.true_visibility(e, wk) for wk in range(w.weeks)] for e in range(w.E)])  # (E, W, B)


def true_lift(w: World, topic: int, day: int) -> float:
    """Client's topic visibility with its launch minus without, averaged over the post window and engines."""
    lw = day // 7
    post = [lw + 2, lw + 3, lw + 4]
    mask = (w.topic == topic).astype(float)
    vals = []
    for e in range(w.E):
        for wk in post:
            if wk >= w.weeks:
                continue
            on = w.true_visibility(e, wk, True, mask)[w.client]
            off = w.true_visibility(e, wk, False, mask)[w.client]
            vals.append(on - off)
    return float(np.mean(vals)) if vals else 0.0


def ndcg(rank: list[int], relevance: np.ndarray, k: int = 5) -> float:
    gains = relevance[rank[:k]]
    disc = 1 / np.log2(np.arange(2, k + 2))
    ideal = np.sort(relevance)[::-1][:k]
    best = (ideal * disc).sum()
    return float((gains * disc).sum() / best) if best > 0 else 1.0


def true_opportunity(w: World) -> np.ndarray:
    W = w.weeks
    out = np.zeros(w.T)
    for t in range(w.T):
        mask = (w.topic == t).astype(float)
        vis = np.mean([w.true_visibility(e, wk, True, mask) for e in range(w.E) for wk in range(W - 4, W)], axis=0)
        share = np.mean([w.volume[wk][w.topic == t].sum() for wk in range(W - 4, W)])
        out[t] = share * max(np.delete(vis, w.client).max() - vis[w.client], 0.0)
    return out


def score(w: World, run: Run, truth: np.ndarray | None = None, shift_pts: float = 0.04) -> dict:
    truth = truth_table(w) if truth is None else truth
    E, W, _ = truth.shape
    err = run.est - truth
    cover = (np.abs(err) <= 1.96 * run.se).mean()

    # alerts against real week-over-week shifts
    real = {}
    for e in range(E):
        upd = w.update_weeks(e)
        for wk in range(1, W):
            d = truth[e, wk] - truth[e, wk - 1]
            # an update late in week w-1 shows up partly in that week and partly in week w
            cause = "engine update" if (wk in upd or wk - 1 in upd) else "brand"
            for b in np.flatnonzero(np.abs(d) >= shift_pts):
                real[(e, wk, int(b))] = (float(d[b]), cause)
    tp = [a for a in run.alerts if (a.engine, a.week, a.brand) in real and np.sign(a.delta) == np.sign(real[(a.engine, a.week, a.brand)][0])]
    precision = len(tp) / len(run.alerts) if run.alerts else 1.0
    recall = len(tp) / len(real) if real else 1.0
    cause_ok = np.mean([a.cause == real[(a.engine, a.week, a.brand)][1] for a in tp]) if tp else 0.0
    false_alerts_per_week = (len(run.alerts) - len(tp)) / (W - 1)

    # launch lift
    lift_rows = []
    for li in run.lifts:
        truth_l = 0.0 if li.placebo else true_lift(w, li.topic, li.day)
        lift_rows.append((li, truth_l))
    real_l = [(li, t) for li, t in lift_rows if not li.placebo]
    est_l = [(li, t) for li, t in real_l if li.estimate is not None and not li.confounded]
    abstain = np.mean([li.confounded for li, _ in real_l if li.estimate is not None]) if real_l else 0.0
    missing = 1 - len(est_l) / len(real_l) if real_l else 0.0
    sq = [(li.estimate - t) ** 2 for li, t in est_l]
    covered = [li.lo <= t <= li.hi for li, t in est_l]
    sign_ok = [
        (abs(t) < 0.005 and li.lo <= 0 <= li.hi) or (abs(t) >= 0.005 and np.sign(li.estimate) == np.sign(t) and not (li.lo <= 0 <= li.hi)) for li, t in est_l
    ]
    plac = [li for li, _ in lift_rows if li.placebo and li.estimate is not None and not li.confounded]
    placebo_fp = np.mean([not (li.lo <= 0 <= li.hi) for li in plac]) if plac else None

    return {
        "vis_mae_pts": float(100 * np.abs(err).mean()),
        "vis_bias_pts": float(100 * err.mean()),
        "ci_coverage": float(cover),
        "alerts": len(run.alerts),
        "alert_precision": float(precision),
        "alert_recall": float(recall),
        "cause_accuracy": float(cause_ok),
        "false_alerts_per_week": float(false_alerts_per_week),
        "real_shifts": len(real),
        "lift_rmse_pts": float(100 * np.sqrt(np.mean(sq))) if sq else None,
        "lift_coverage": float(np.mean(covered)) if covered else None,
        "lift_right_call": float(np.mean(sign_ok)) if sign_ok else 0.0,
        "lift_missing": float(missing),
        "lift_abstain": float(abstain),
        "placebo_false_positive": None if placebo_fp is None else float(placebo_fp),
        "topic_ndcg5": ndcg(run.topic_rank, true_opportunity(w)),
        "calls_per_week": run.calls / W,
        "usd_per_month": run.usd / W * 4.33,
        "extraction_error": run.extraction_errors,
    }
