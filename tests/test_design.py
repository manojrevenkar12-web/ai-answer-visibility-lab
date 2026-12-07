import numpy as np

from aavl.measure.design import DesignConfig, Tracker
from aavl.measure.evaluate import ndcg, score, truth_table
from aavl.world.sim import World

NAIVE = DesignConfig(
    "naive", panel="naive", n_prompts=50, calls_per_prompt_week=7, ci="call", change="threshold", cause="none", extractor="exact", lift="before_after"
)


def test_same_main_panel_budget():
    w = World(5)
    naive, plat = Tracker(w, NAIVE), Tracker(w, DesignConfig("platform"))
    assert abs(len(naive.panel) * 7 - len(plat.panel) * 2) / (len(naive.panel) * 7) < 0.1


def test_platform_beats_the_naive_tracker():
    w = World(5)
    truth = truth_table(w)
    n = score(w, Tracker(w, NAIVE).run(), truth)
    p = score(w, Tracker(w, DesignConfig("platform")).run(), truth)
    assert p["vis_mae_pts"] < n["vis_mae_pts"]
    assert p["ci_coverage"] > n["ci_coverage"]
    assert p["false_alerts_per_week"] < n["false_alerts_per_week"]
    assert p["topic_ndcg5"] >= n["topic_ndcg5"]


def test_panel_sampling_is_reproducible():
    w = World(5)
    a = Tracker(w, DesignConfig("platform")).panel
    b = Tracker(w, DesignConfig("platform")).panel
    assert (np.sort(a) == np.sort(b)).all()


def test_ndcg():
    rel = np.array([0.0, 3.0, 2.0, 1.0])
    assert ndcg([1, 2, 3, 0], rel, 3) == 1.0
    assert ndcg([0, 3, 2, 1], rel, 3) < 0.7
