"""HTTP API over the lab: visibility with intervals, alerts with causes, launch lift.

GET  /health
GET  /engines
GET  /visibility?seed=1&design=platform     weekly client visibility per engine, with 95% intervals
GET  /alerts?seed=1&design=platform
GET  /lift?seed=1&design=platform
GET  /report                                 held-out summary
GET  /metrics                                Prometheus text
"""

from __future__ import annotations

import json
import warnings
from functools import lru_cache

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from ..lab.study import all_designs
from ..measure.design import Run, Tracker
from ..world.sim import ROOT, World

warnings.filterwarnings("ignore")
app = FastAPI(title="AI answer visibility", version="0.1.0")
COUNTS = {"runs_total": 0, "engine_calls_total": 0}


class WeekPoint(BaseModel):
    week: int
    estimate: float
    lo: float
    hi: float


class EngineSeries(BaseModel):
    engine: str
    brand: str
    weeks: list[WeekPoint]


class AlertOut(BaseModel):
    engine: str
    week: int
    brand: str
    change_pts: float
    cause: str


class LiftOut(BaseModel):
    topic: str
    launch_day: int
    estimate_pts: float | None
    lo_pts: float | None
    hi_pts: float | None
    placebo: bool
    confounded: bool


@lru_cache(maxsize=16)
def _run(seed: int, design: str) -> tuple[World, Run]:
    designs = all_designs()
    if design not in designs:
        raise HTTPException(404, f"unknown design {design}; try one of {sorted(designs)}")
    if not 0 <= seed <= 10_000:
        raise HTTPException(422, "seed must be between 0 and 10000")
    w = World(seed)
    run = Tracker(w, designs[design]).run()
    COUNTS["runs_total"] += 1
    COUNTS["engine_calls_total"] += run.calls
    return w, run


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.get("/engines")
def engines() -> list[str]:
    return [e["name"] for e in World(0).engines]


@app.get("/visibility", response_model=list[EngineSeries])
def visibility(seed: int = Query(1), design: str = Query("platform")):
    w, run = _run(seed, design)
    b = w.client
    return [
        EngineSeries(
            engine=eng["name"],
            brand=w.brands[b],
            weeks=[
                WeekPoint(
                    week=k,
                    estimate=float(run.est[e, k, b]),
                    lo=float(run.est[e, k, b] - 1.96 * run.se[e, k, b]),
                    hi=float(run.est[e, k, b] + 1.96 * run.se[e, k, b]),
                )
                for k in range(w.weeks)
            ],
        )
        for e, eng in enumerate(w.engines)
    ]


@app.get("/alerts", response_model=list[AlertOut])
def alerts(seed: int = Query(1), design: str = Query("platform")):
    w, run = _run(seed, design)
    return [AlertOut(engine=w.engines[a.engine]["name"], week=a.week, brand=w.brands[a.brand], change_pts=100 * a.delta, cause=a.cause) for a in run.alerts]


def _pts(x: float | None) -> float | None:
    return None if x is None else 100 * x


@app.get("/lift", response_model=list[LiftOut])
def lift(seed: int = Query(1), design: str = Query("platform")):
    w, run = _run(seed, design)
    return [
        LiftOut(
            topic=w.topics[li.topic],
            launch_day=li.day,
            estimate_pts=_pts(li.estimate),
            lo_pts=_pts(li.lo),
            hi_pts=_pts(li.hi),
            placebo=li.placebo,
            confounded=li.confounded,
        )
        for li in run.lifts
    ]


@app.get("/report")
def report() -> dict:
    p = ROOT / "results" / "heldout.json"
    if not p.exists():
        raise HTTPException(404, "run the held-out study first")
    return json.loads(p.read_text())["summary"]


@app.get("/metrics", response_class=PlainTextResponse)
def metrics() -> str:
    return "".join(f"# TYPE aavl_{k} counter\naavl_{k} {v}\n" for k, v in COUNTS.items())
