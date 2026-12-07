"""Dev study and the locked held-out run."""

from __future__ import annotations

import hashlib
import json
import warnings
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from ..measure.design import DesignConfig, Tracker
from ..measure.evaluate import score, true_lift, truth_table
from ..world.sim import ROOT, World

RESULTS = ROOT / "results"


def load(name: str) -> dict:
    return json.loads((ROOT / "configs" / name).read_text())


def all_designs() -> dict[str, DesignConfig]:
    d = load("designs.json")
    out = {k: DesignConfig(name=k, **v) for k, v in d["designs"].items()}
    out.update({k: DesignConfig(name=k, **v) for k, v in d["ablations"].items()})
    return out


def _tidy(x):
    if isinstance(x, dict):
        return {k: _tidy(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_tidy(v) for v in x]
    if isinstance(x, (float, np.floating)):
        return None if not np.isfinite(x) else round(float(x), 6)
    if isinstance(x, np.integer):
        return int(x)
    return x


def run_world(seed: int, shift_pts: float, keep_series: bool = False) -> dict:
    warnings.filterwarnings("ignore")
    w = World(seed)
    truth = truth_table(w)
    out = {"seed": seed, "designs": {}}
    for name, cfg in all_designs().items():
        run = Tracker(w, cfg).run()
        out["designs"][name] = score(w, run, truth, shift_pts)
        if keep_series and name in ("naive_tracker", "platform"):
            out.setdefault("series", {})[name] = {
                "est": run.est[:, :, w.client].tolist(),
                "se": run.se[:, :, w.client].tolist(),
                "alerts": [a.__dict__ for a in run.alerts],
                "lifts": [{**li.__dict__, "truth": 0.0 if li.placebo else true_lift(w, li.topic, li.day)} for li in run.lifts],
            }
    if keep_series:
        out["series"]["truth"] = truth[:, :, w.client].tolist()
        out["series"]["updates"] = [sorted(w.update_weeks(e)) for e in range(w.E)]
        out["series"]["engines"] = [e["name"] for e in w.engines]
        out["series"]["topics"] = w.topics
        out["series"]["client"] = w.brands[w.client]
    return out


def run_seeds(seeds: list[int], keep_first: bool = False) -> list[dict]:
    lab = load("lab.json")
    with ProcessPoolExecutor(max_workers=lab["workers"]) as ex:
        futs = [ex.submit(run_world, s, lab["shift_pts"], keep_first and i == 0) for i, s in enumerate(seeds)]
        return [f.result() for f in futs]


def aggregate(worlds: list[dict]) -> dict:
    names = list(worlds[0]["designs"])
    agg = {}
    for n in names:
        rows = [w["designs"][n] for w in worlds]
        agg[n] = {}
        for k in rows[0]:
            vals = [r[k] for r in rows if r[k] is not None and np.isfinite(r[k])]
            agg[n][k] = float(np.mean(vals)) if vals else None
    return agg


def run_dev() -> dict:
    lab = load("lab.json")
    worlds = run_seeds(lab["dev_seeds"])
    out = _tidy({"seeds": lab["dev_seeds"], "summary": aggregate(worlds), "worlds": worlds})
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "dev.json").write_text(json.dumps(out, indent=1) + "\n")
    return out


def _metric(expr: str, s: dict) -> float:
    def term(t: str) -> float:
        k, d = t.strip().split(":")
        return s[d][k]

    for op in (" - ", " / "):
        if op in expr:
            a, b = expr.split(op)
            return term(a) - term(b) if op == " - " else term(a) / term(b)
    return term(expr)


def _check(v: float, op: str, bar: float) -> bool:
    return {">=": v >= bar, "<=": v <= bar, ">": v > bar, "<": v < bar}[op]


def run_heldout(force: str | None) -> dict:
    path = RESULTS / "heldout.json"
    if path.exists() and not force:
        raise SystemExit("held-out results exist; the held-out worlds run once. Use --force '<reason>' and the reason is logged.")
    lab = load("lab.json")
    worlds = run_seeds(lab["heldout_seeds"], keep_first=True)
    summary = aggregate(worlds)
    claims = []
    for c in load("claims.json")["claims"]:
        v = _metric(c["metric"], summary)
        held = _check(v, c["op"], c["value"])
        v2 = None
        if "and" in c:
            v2 = _metric(c["and"]["metric"], summary)
            held = held and _check(v2, c["and"]["op"], c["and"]["value"])
        claims.append({**c, "observed": v, "observed_and": v2, "held": held})
    dev_hash = hashlib.sha256((RESULTS / "dev.json").read_bytes()).hexdigest()[:16]
    out = _tidy(
        {
            "seeds": lab["heldout_seeds"],
            "summary": summary,
            "claims": claims,
            "series": worlds[0]["series"],
            "series_seed": worlds[0]["seed"],
            "worlds": [{"seed": w["seed"], "designs": w["designs"]} for w in worlds],
            "dev_hash": dev_hash,
        }
    )
    path.write_text(json.dumps(out, indent=1) + "\n")
    with (ROOT / "docs" / "HELDOUT_LOG.md").open("a") as f:
        f.write(
            f"| held-out run | dev {dev_hash} | {sum(c['held'] for c in claims)}/{len(claims)} claims held | {'forced: ' + force if force else 'first run'} |\n"
        )
    return out
