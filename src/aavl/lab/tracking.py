"""Log a study's per-design metrics to MLflow (a local file store unless MLFLOW_TRACKING_URI is set)."""

from __future__ import annotations

import json
import os

from ..world.sim import ROOT


def log_results(which: str = "dev") -> int:
    os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
    os.environ.setdefault("MLFLOW_ALLOW_FILE_STORE", "true")  # local file store for the lab; point MLFLOW_TRACKING_URI at a server in production
    import mlflow

    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", (ROOT / "mlruns").as_uri()))
    mlflow.set_experiment(f"aavl-{which}")
    data = json.loads((ROOT / "results" / f"{which}.json").read_text())
    n = 0
    for design, metrics in data["summary"].items():
        with mlflow.start_run(run_name=design):
            mlflow.log_param("design", design)
            mlflow.log_param("seeds", ",".join(map(str, data["seeds"])))
            mlflow.log_metrics({k: v for k, v in metrics.items() if v is not None})
            n += 1
    return n
