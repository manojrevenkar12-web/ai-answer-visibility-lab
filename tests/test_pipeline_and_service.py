import json

from dagster import materialize
from fastapi.testclient import TestClient

from aavl.lab.study import _check, _metric
from aavl.lab.tracking import log_results
from aavl.pipelines.dagster_defs import WeekConfig, panel, raw_answers, visibility
from aavl.service.app import app


def test_dagster_assets_materialise(tmp_path):
    cfg = {"seed": 2, "week": 0, "root": str(tmp_path)}
    res = materialize([panel, raw_answers, visibility], run_config={"ops": {k: {"config": cfg} for k in ("panel", "raw_answers", "visibility")}})
    assert res.success
    vis = res.output_for_node("visibility")
    assert set(vis) == {"chat-assistant", "answer-search", "search-overview"}
    assert (tmp_path / "visibility-week0.json").exists()
    assert WeekConfig().week == 0


def test_api():
    c = TestClient(app)
    assert c.get("/health").json() == {"ok": True}
    series = c.get("/visibility", params={"seed": 3}).json()
    assert len(series) == 3 and len(series[0]["weeks"]) == 16
    pt = series[0]["weeks"][4]
    assert pt["lo"] <= pt["estimate"] <= pt["hi"]
    assert isinstance(c.get("/alerts", params={"seed": 3}).json(), list)
    lifts = c.get("/lift", params={"seed": 3}).json()
    assert any(x["placebo"] for x in lifts)
    assert c.get("/visibility", params={"design": "nope"}).status_code == 404
    assert "aavl_runs_total 1" in c.get("/metrics").text


def test_claim_metrics():
    s = {"a": {"x": 2.0}, "b": {"x": 4.0}}
    assert _metric("x:a / x:b", s) == 0.5 and _metric("x:b - x:a", s) == 2.0
    assert _check(0.5, "<=", 0.6) and not _check(0.5, ">", 0.6)


def test_mlflow_tracking(tmp_path, monkeypatch):
    monkeypatch.setenv("MLFLOW_TRACKING_URI", tmp_path.as_uri())
    from aavl.world.sim import ROOT

    designs = json.loads((ROOT / "results" / "dev.json").read_text())["summary"]
    assert log_results("dev") == len(designs)
    assert any(tmp_path.iterdir())
