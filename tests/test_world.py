import numpy as np

from aavl.measure.extract import Extractor
from aavl.world.sim import World


def test_answers_are_the_same_for_every_caller(world):
    a, b = world.answer(0, 10, 5, 1), World(7).answer(0, 10, 5, 1)
    assert a.text == b.text and a.tokens == b.tokens and (a.mentioned == b.mentioned).all()
    assert world.answer(0, 10, 5, 2).text != a.text or world.answer(0, 11, 5, 1).text != a.text


def test_true_visibility_is_a_probability(world):
    v = world.true_visibility(1, 3)
    assert v.shape == (world.B,) and (v >= 0).all() and (v <= 1).all()


def test_a_launch_moves_only_its_topic(world):
    ln = (
        next(x for x in world.launches if x.brand == world.client and x.lift > 0)
        if any(x.lift > 0 and x.brand == world.client for x in world.launches)
        else None
    )
    if ln is None:
        return
    after = ln.day + 20
    on, off = world.p_mention(0, after, True), world.p_mention(0, after, False)
    moved = np.abs(on[:, world.client] - off[:, world.client]) > 1e-9
    started = {x.topic for x in world.launches if x.brand == world.client and x.day < after and x.lift > 0}
    assert moved.any() and set(world.topic[moved]) <= started


def test_engine_update_changes_answer_length():
    w = World(3)
    e = 0
    d = w.update_days[e][0]
    before = np.mean([w.answer(e, p, d - 3).tokens for p in range(0, w.P, 4)])
    after = np.mean([w.answer(e, p, d + 3).tokens for p in range(0, w.P, 4)])
    assert before != after


def test_alias_matching_beats_exact_names(world):
    exact = Extractor(world.brands, world.aliases, world.confusers, "exact")
    alias = Extractor(world.brands, world.aliases, world.confusers, "alias")
    assert exact("Options worth a look: Northwind Traders.")[world.client]  # a different company
    assert not alias("Options worth a look: Northwind Traders.")[world.client]
    assert not exact("Options worth a look: NW Projects; Nortwind.")[world.client]
    assert alias("Options worth a look: NW Projects.")[world.client]
    assert alias("Options worth a look: Nortwind.")[world.client]
    errs_e, errs_a = 0, 0
    for p in range(0, world.P, 5):
        a = world.answer(1, p, 30)
        errs_e += (exact(a.text) != a.mentioned).sum()
        errs_a += (alias(a.text) != a.mentioned).sum()
    assert errs_a < errs_e / 3
