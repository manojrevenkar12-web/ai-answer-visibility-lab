"""Measurement designs: which prompts to ask, how often, and how to turn answers into
visibility numbers, alerts and lift estimates.

The naive tracker is what many teams start with: a hand-picked list of prompts asked
once a day, mentions found by exact name, a fixed threshold for alerts, and before/after
comparisons for content launches. The platform clusters the prompt universe, samples
prompts by stratum and volume, resamples prompts (not calls) for its intervals, pairs
prompts week over week, reads engine fingerprints to tell model updates from brand
shifts, and estimates launch lift against control topics.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy import stats
from sklearn.cluster import KMeans

from ..world.sim import World
from .extract import Extractor


@dataclass(frozen=True)
class DesignConfig:
    name: str
    panel: str = "clustered"  # clustered | naive
    n_prompts: int = 175
    calls_per_prompt_week: int = 2
    clusters: int = 24
    volume_weights: bool = True
    rotation: float = 0.25  # share of the panel replaced each week, within strata
    ci: str = "prompt"  # prompt | call
    change: str = "unpaired"  # unpaired | paired | threshold (paired lost to unpaired on dev)
    threshold: float = 0.03  # for change == threshold
    alert_z: float = 3.0
    min_effect: float = 0.02
    update_z: float = 2.0  # alert bar in an engine-week whose answers changed shape
    cause: str = "fingerprint"  # fingerprint | cross_brand | none
    extractor: str = "alias"  # alias | exact
    lift: str = "did"  # did | before_after | panel_before_after
    lift_prompts: int = 24
    lift_calls: int = 2
    placebos: int = 3


@dataclass
class Alert:
    engine: int
    week: int
    brand: int
    delta: float
    cause: str


@dataclass
class LiftEstimate:
    topic: int
    day: int
    estimate: float | None
    lo: float | None
    hi: float | None
    placebo: bool = False
    confounded: bool = False  # a competitor moved in the same topic and window: no call


@dataclass
class Run:
    design: str
    est: np.ndarray  # (E, W, B)
    se: np.ndarray  # (E, W, B)
    alerts: list[Alert]
    lifts: list[LiftEstimate]
    topic_rank: list[int]
    calls: int
    usd: float
    extraction_errors: float
    fingerprint_flags: set[tuple[int, int]] = field(default_factory=set)


def naive_panel(w: World, rng: np.random.Generator, n: int) -> np.ndarray:
    """A marketer's list: their favourite topics, buying intent, their own persona."""
    fav = rng.choice(w.T, size=3, replace=False)
    score = (
        np.isin(w.topic, fav) * 2.0
        + (np.array(w.intents)[w.intent] == "transactional") * 1.0
        + (np.array(w.personas)[w.persona] == "project manager") * 0.8
        + rng.normal(0, 0.6, w.P)
    )
    return np.argsort(-score)[:n]


class Tracker:
    def __init__(self, world: World, cfg: DesignConfig):
        self.w = world
        self.cfg = cfg
        self.rng = np.random.default_rng([world.seed, 99, sum(map(ord, cfg.panel)), cfg.n_prompts])
        self.extract = Extractor(world.brands, world.aliases, world.confusers, cfg.extractor)
        self.calls = 0
        self.usd = 0.0
        self.err = []
        if cfg.panel == "clustered":
            km = KMeans(n_clusters=cfg.clusters, n_init=4, random_state=world.seed).fit(world.embedding)
            self.stratum = km.labels_
            vol = world.observed_volume if cfg.volume_weights else np.ones(world.P)
            self.weight = np.array([vol[self.stratum == h].sum() for h in range(cfg.clusters)])
            self.weight = self.weight / self.weight.sum()
            self.vol = vol
            alloc = np.maximum(2, np.round(self.weight * cfg.n_prompts)).astype(int)
            self.alloc = alloc
            self.panel = np.concatenate([self._draw(h, alloc[h], exclude=set()) for h in range(cfg.clusters)])
        else:
            self.stratum = np.zeros(world.P, dtype=int)
            self.weight = np.array([1.0])
            self.vol = np.ones(world.P)
            self.panel = naive_panel(world, self.rng, cfg.n_prompts)

    def _draw(self, h: int, n: int, exclude: set[int]) -> np.ndarray:
        cand = np.array([p for p in np.flatnonzero(self.stratum == h) if p not in exclude])
        if len(cand) == 0:
            return np.array([], dtype=int)
        pr = self.vol[cand] / self.vol[cand].sum()
        return self.rng.choice(cand, size=min(n, len(cand)), replace=False, p=pr)

    def _rotate(self):
        if self.cfg.panel != "clustered" or self.cfg.rotation <= 0:
            return
        keep = []
        for h in range(self.cfg.clusters):
            mine = self.panel[self.stratum[self.panel] == h]
            n_new = int(round(len(mine) * self.cfg.rotation))
            if n_new == 0 or len(mine) < 2:
                keep.append(mine)
                continue
            stay = self.rng.choice(mine, size=len(mine) - n_new, replace=False)
            new = self._draw(h, n_new, exclude=set(self.panel.tolist()))
            keep.append(np.concatenate([stay, new]))
        self.panel = np.concatenate(keep).astype(int)

    def _ask(self, e: int, prompts: np.ndarray, w_idx: int, calls: int) -> dict[int, list[tuple[np.ndarray, int]]]:
        """Ask each prompt `calls` times spread over the week; returns extracted mentions and lengths."""
        out: dict[int, list] = {}
        price = self.w.engines[e]["usd_per_call"]
        for j, p in enumerate(prompts):
            res = []
            for k in range(calls):
                day = 7 * w_idx + int((j + k * 7 / calls) % 7)
                a = self.w.answer(e, int(p), day, k)
                got = self.extract(a.text)
                self.err.append(float(np.mean(got != a.mentioned)))
                res.append((got, a.tokens))
            out[int(p)] = res
            self.calls += calls
            self.usd += calls * price
        return out

    # ---- estimation ----------------------------------------------------------
    def _weights(self, wk: int) -> np.ndarray:
        if self.cfg.panel != "clustered" or not self.cfg.volume_weights:
            return self.weight
        vol = self.w.observed_volume_weekly[wk]
        wts = np.array([vol[self.stratum == h].sum() for h in range(self.cfg.clusters)])
        return wts / wts.sum()

    def _estimate(self, means: dict[int, np.ndarray], ncalls: int) -> tuple[np.ndarray, np.ndarray]:
        B = self.w.B
        if self.cfg.panel != "clustered":
            y = np.array(list(means.values()))
            v = y.mean(axis=0)
            return v, np.sqrt(np.maximum(v * (1 - v), 1e-6) / ncalls)
        est = np.zeros(B)
        var = np.zeros(B)
        for h in range(self.cfg.clusters):
            ys = np.array([m for p, m in means.items() if self.stratum[p] == h])
            if len(ys) == 0:
                continue
            est += self.weight[h] * ys.mean(axis=0)
            if self.cfg.ci == "prompt":
                s2 = ys.var(axis=0, ddof=1) if len(ys) > 1 else np.full(B, 0.25)
                var += self.weight[h] ** 2 * s2 / len(ys)
        if self.cfg.ci == "call":
            var = np.maximum(est * (1 - est), 1e-6) / ncalls
        return est, np.sqrt(var)

    def _change(self, cur: dict[int, np.ndarray], prev: dict[int, np.ndarray], est, se, pest, pse):
        if self.cfg.change != "paired" or self.cfg.panel != "clustered":
            return est - pest, np.sqrt(se**2 + pse**2)
        B = self.w.B
        d = np.zeros(B)
        var = np.zeros(B)
        wsum = 0.0
        for h in range(self.cfg.clusters):
            both = [p for p in cur if p in prev and self.stratum[p] == h]
            if not both:
                continue
            diffs = np.array([cur[p] - prev[p] for p in both])
            d += self.weight[h] * diffs.mean(axis=0)
            wsum += self.weight[h]
            s2 = diffs.var(axis=0, ddof=1) if len(diffs) > 1 else np.full(B, 0.25)
            var += self.weight[h] ** 2 * s2 / len(diffs)
        return d / max(wsum, 1e-9), np.sqrt(var) / max(wsum, 1e-9)

    # ---- lift -------------------------------------------------------------------
    def _lift(self, topic: int, day: int, placebo: bool) -> LiftEstimate:
        w = self.w
        cfg = self.cfg
        lw = day // 7
        pre = [lw - 3, lw - 2, lw - 1]
        post = [lw + 2, lw + 3, lw + 4]
        if pre[0] < 0 or post[-1] >= w.weeks:
            return LiftEstimate(topic, day, None, None, None, placebo)
        if cfg.lift == "before_after":
            mine = [p for p in self.panel if w.topic[p] == topic]
            if not mine:
                return LiftEstimate(topic, day, None, None, None, placebo)
            vals = []
            for e in range(w.E):
                before = np.mean([self.history[(e, wk)][p][w.client] for wk in pre for p in mine])
                after = np.mean([self.history[(e, wk)][p][w.client] for wk in post for p in mine])
                vals.append(after - before)
            v = float(np.mean(vals))
            n = len(mine) * 7 * 3 * w.E
            se = float(np.sqrt(0.25 / n * 2))
            return LiftEstimate(topic, day, v, v - 1.96 * se, v + 1.96 * se, placebo)
        lr = np.random.default_rng([w.seed, 11, topic, day])
        in_t = np.flatnonzero(w.topic == topic)
        pt = lr.choice(in_t, size=min(cfg.lift_prompts, len(in_t)), replace=False, p=self.vol[in_t] / self.vol[in_t].sum())
        client_topics = {ln.topic for ln in w.launches if ln.brand == w.client}
        ctrl_pool = np.flatnonzero(~np.isin(w.topic, list(client_topics | {topic})))
        pc = lr.choice(ctrl_pool, size=cfg.lift_prompts, replace=False, p=self.vol[ctrl_pool] / self.vol[ctrl_pool].sum())
        use_ctrl = cfg.lift == "did"
        groups = [pt, pc] if use_ctrl else [pt]
        # per engine, per prompt: post mean minus pre mean for the client
        deltas = []
        all_brand = []
        for g in groups:
            per_prompt = np.zeros((len(g), w.E))
            per_brand = np.zeros((len(g), w.E, w.B))
            for e in range(w.E):
                pre_m = {p: [] for p in g}
                post_m = {p: [] for p in g}
                for wk in pre + post:
                    ans = self._ask(e, g, wk, cfg.lift_calls)
                    for p, res in ans.items():
                        (pre_m if wk in pre else post_m)[p].extend(r[0] for r in res)
                for i, p in enumerate(g):
                    per_brand[i, e] = np.mean(post_m[p], axis=0) - np.mean(pre_m[p], axis=0)
                per_prompt[:, e] = per_brand[:, e, w.client]
            deltas.append(per_prompt.mean(axis=1))
            all_brand.append(per_brand.mean(axis=1))
        point = deltas[0].mean() - (deltas[1].mean() if use_ctrl else 0.0)
        boots = []
        br = np.random.default_rng([w.seed, 13, topic, day])
        for _ in range(400):
            a = deltas[0][br.integers(0, len(deltas[0]), len(deltas[0]))].mean()
            b = deltas[1][br.integers(0, len(deltas[1]), len(deltas[1]))].mean() if use_ctrl else 0.0
            boots.append(a - b)
        lo, hi = np.percentile(boots, [2.5, 97.5])
        # a competitor that jumped in this topic over the same window moves everyone's share:
        # the client's change cannot be credited to its own launch
        confounded = False
        if use_ctrl:
            comp = all_brand[0].mean(axis=0) - all_brand[1].mean(axis=0)
            comp_se = np.sqrt(all_brand[0].var(axis=0, ddof=1) / len(all_brand[0]) + all_brand[1].var(axis=0, ddof=1) / len(all_brand[1]))
            others = [b for b in range(w.B) if b != w.client]
            confounded = bool(any(comp[b] > 0.03 and comp[b] / max(comp_se[b], 1e-9) > 2.5 for b in others))
        return LiftEstimate(topic, day, float(point), float(lo), float(hi), placebo, confounded)

    # ---- the weekly loop --------------------------------------------------------------
    def run(self) -> Run:
        w = self.w
        cfg = self.cfg
        E, W, B = w.E, w.weeks, w.B
        est = np.zeros((E, W, B))
        se = np.zeros((E, W, B))
        alerts: list[Alert] = []
        flags: set[tuple[int, int]] = set()
        self.history: dict[tuple[int, int], dict[int, np.ndarray]] = {}
        tokens_hist: dict[tuple[int, int], np.ndarray] = {}
        listed_hist: dict[tuple[int, int], np.ndarray] = {}
        for wk in range(W):
            if wk > 0:
                self._rotate()
            for e in range(E):
                ans = self._ask(e, self.panel, wk, cfg.calls_per_prompt_week)
                means = {p: np.mean([r[0] for r in res], axis=0) for p, res in ans.items()}
                self.history[(e, wk)] = means
                tokens_hist[(e, wk)] = np.array([r[1] for res in ans.values() for r in res])
                listed_hist[(e, wk)] = np.array([r[0].sum() for res in ans.values() for r in res])
                self.weight = self._weights(wk)
                est[e, wk], se[e, wk] = self._estimate(means, len(self.panel) * cfg.calls_per_prompt_week)
                if wk == 0:
                    continue
                if cfg.cause == "fingerprint":
                    # an engine update changes the shape of answers: their length and how many brands they list
                    p_len = stats.ks_2samp(tokens_hist[(e, wk)], tokens_hist[(e, wk - 1)]).pvalue
                    p_listed = stats.ttest_ind(listed_hist[(e, wk)], listed_hist[(e, wk - 1)], equal_var=False).pvalue
                    if min(p_len, p_listed) < 1e-4:
                        flags.add((e, wk))
                if cfg.change == "threshold":
                    delta = est[e, wk] - est[e, wk - 1]
                    hits = np.flatnonzero(np.abs(delta) >= cfg.threshold)
                else:
                    delta, dse = self._change(means, self.history[(e, wk - 1)], est[e, wk], se[e, wk], est[e, wk - 1], se[e, wk - 1])
                    z = np.abs(delta) / np.maximum(dse, 1e-9)
                    if cfg.cause == "cross_brand" and np.mean(z >= 2.0) >= 0.5:
                        flags.add((e, wk))
                    # once the engine itself is known to have changed, many brands are expected to move:
                    # a lower bar finds them without raising false alerts in ordinary weeks
                    bar = cfg.update_z if (e, wk) in flags else cfg.alert_z
                    hits = np.flatnonzero((z >= bar) & (np.abs(delta) >= cfg.min_effect))
                for b in hits:
                    cause = "engine update" if (e, wk) in flags else ("brand" if cfg.cause != "none" else "unknown")
                    alerts.append(Alert(e, wk, int(b), float(delta[b]), cause))

        lifts = [self._lift(ln.topic, ln.day, False) for ln in w.launches if ln.brand == w.client]
        if cfg.lift == "did" or cfg.lift == "panel_before_after":
            client_topics = [ln.topic for ln in w.launches if ln.brand == w.client]
            pr = np.random.default_rng([w.seed, 17])
            free = [t for t in range(w.T) if t not in client_topics]
            for t in pr.choice(free, size=cfg.placebos, replace=False):
                lifts.append(self._lift(int(t), int(pr.integers(35, w.days - 35)), True))

        # topic opportunity: volume share x gap to the strongest competitor, last four weeks
        last = range(W - 4, W)
        topic_score = np.zeros(w.T)
        vol = self.vol
        for t in range(w.T):
            rows = []
            for e in range(E):
                for wk in last:
                    ys = [m for p, m in self.history[(e, wk)].items() if w.topic[p] == t]
                    if ys:
                        rows.append(np.mean(ys, axis=0))
            if not rows:
                continue
            ys = np.mean(rows, axis=0)
            gap = np.delete(ys, w.client).max() - ys[w.client]
            n_in = sum(1 for p in self.panel if w.topic[p] == t)
            share = vol[w.topic == t].sum() / vol.sum() if cfg.panel == "clustered" else n_in / len(self.panel)
            topic_score[t] = share * max(gap, 0.0)
        rank = [int(t) for t in np.argsort(-topic_score)]
        return Run(cfg.name, est, se, alerts, lifts, rank, self.calls, self.usd, float(np.mean(self.err)), flags)
