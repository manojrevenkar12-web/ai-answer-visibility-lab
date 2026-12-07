"""Weekly measurement as Dagster assets: plan -> collect -> estimate -> alerts and lift reports.

`dagster dev -m aavl.pipelines.dagster_defs` shows the graph; CI materialises it on a small world.
"""

import json
import os
import tempfile

import numpy as np
from dagster import AssetExecutionContext, Config, Definitions, asset

from ..infra.collector import SimEngineClient, drain, plan_week
from ..infra.queue import LocalQueue
from ..infra.store import LocalStore
from ..measure.design import DesignConfig, Tracker
from ..measure.extract import Extractor
from ..world.sim import World


class WeekConfig(Config):
    seed: int = 1
    week: int = 0
    root: str = os.path.join(tempfile.gettempdir(), "aavl-data")


@asset
def panel(config: WeekConfig) -> list[int]:
    """Clustered, volume-weighted prompt panel for the week."""
    w = World(config.seed)
    return [int(p) for p in Tracker(w, DesignConfig("platform")).panel]


@asset
def raw_answers(context: AssetExecutionContext, config: WeekConfig, panel: list[int]) -> dict:
    """Ask every engine; raw answers land in the store partitioned by engine and day."""
    w = World(config.seed)
    q = LocalQueue()
    q.send(plan_week(w, panel, config.week, calls=2))
    stats = drain(q, SimEngineClient(w), LocalStore(config.root), Extractor(w.brands, w.aliases, w.confusers))
    context.log.info(f"collected {stats.done} answers, {stats.failed} failed")
    return {"done": stats.done, "failed": stats.failed}


@asset
def visibility(config: WeekConfig, panel: list[int], raw_answers: dict) -> dict:
    """Mention rate per engine and brand from the stored answers (unweighted panel mean)."""
    w = World(config.seed)
    store = LocalStore(config.root)
    out = {}
    for e in w.engines:
        rows = [r for d in range(7 * config.week, 7 * config.week + 7) for r in store.get(e["name"], d)]
        rate = {b: float(np.mean([b in r["mentions"] for r in rows])) if rows else 0.0 for b in w.brands}
        out[e["name"]] = rate
    os.makedirs(config.root, exist_ok=True)
    with open(os.path.join(config.root, f"visibility-week{config.week}.json"), "w") as f:
        json.dump(out, f)
    return out


defs = Definitions(assets=[panel, raw_answers, visibility])
