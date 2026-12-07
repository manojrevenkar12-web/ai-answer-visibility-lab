"""A simulated market of AI answer engines with known truth.

Brands are mentioned in answers at random, so one call says little. Whether a brand is
mentioned depends on the prompt (topic, intent, persona, and a prompt-specific effect),
the engine, the engine's current model version, slow trends, and content launches by the
brand and its competitors. Real users ask some prompts far more than others, and those
volumes shift with the season. The true visibility of a brand on an engine in a week is
the volume-weighted chance that an answer mentions it. Every measurement design sees the
same answers for the same (engine, prompt, day, sample) call.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]

INTENT_TEMPLATES = {
    "informational": ["what is the best tool for {t}", "how do teams handle {t}", "explain options for {t}"],
    "comparison": ["compare tools for {t}", "which is better for {t}", "alternatives for {t}"],
    "transactional": ["buy software for {t}", "pricing of tools with {t}", "free trial for {t}"],
    "troubleshooting": ["fix problems with {t}", "why is {t} not working", "help setting up {t}"],
}


def load_config(path: Path | None = None) -> dict:
    return json.loads((path or ROOT / "configs" / "world.json").read_text())


def sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-x))


@dataclass(frozen=True)
class Launch:
    brand: int
    topic: int
    day: int
    lift: float  # logit lift once ramped up


@dataclass(frozen=True)
class Answer:
    mentioned: np.ndarray  # bool[B], what the engine actually said
    tokens: int  # answer length, a fingerprint of the model version
    text: str  # what the collector stores and the extractor reads


class World:
    def __init__(self, seed: int, cfg: dict | None = None):
        self.cfg = cfg or load_config()
        self.seed = seed
        c = self.cfg
        rng = np.random.default_rng([seed, 1])
        self.brands: list[str] = c["brands"]
        self.client = self.brands.index(c["client"])
        self.topics: list[str] = c["topics"]
        self.intents: list[str] = c["intents"]
        self.personas: list[str] = c["personas"]
        self.engines: list[dict] = c["engines"]
        self.days: int = c["days"]
        self.weeks: int = self.days // 7
        B, T, I, R, E = len(self.brands), len(self.topics), len(self.intents), len(self.personas), len(self.engines)
        self.B, self.T, self.E = B, T, E

        # prompt universe: topic x intent x persona x paraphrase
        grid = [(t, i, r, k) for t in range(T) for i in range(I) for r in range(R) for k in range(c["paraphrases"])]
        self.topic = np.array([g[0] for g in grid])
        self.intent = np.array([g[1] for g in grid])
        self.persona = np.array([g[2] for g in grid])
        self.P = len(grid)
        self.texts = [
            INTENT_TEMPLATES[self.intents[i]][k % 3].format(t=self.topics[t]) + f" as a {self.personas[r]}"
            for t, i, r, k in grid
        ]
        D = c["embedding_dim"]
        tc, ic, rc = rng.normal(size=(T, D)), rng.normal(size=(I, D)), rng.normal(size=(R, D))
        self.embedding = tc[self.topic] + 0.6 * ic[self.intent] + 0.4 * rc[self.persona] + 0.5 * rng.normal(size=(self.P, D))

        ef = c["effects"]
        brand = rng.normal(0, ef["brand_sd"], B)
        brand_topic = rng.normal(0, ef["brand_topic_sd"], (T, B))
        brand_intent = rng.normal(0, ef["brand_intent_sd"], (I, B))
        brand_persona = rng.normal(0, ef["brand_persona_sd"], (R, B))
        engine_brand = rng.normal(0, ef["engine_brand_sd"], (E, B))
        prompt_brand = rng.normal(0, ef["prompt_brand_sd"], (self.P, B))
        base = ef["base_logit"] + brand[None, :] + brand_topic[self.topic] + brand_intent[self.intent] + brand_persona[self.persona] + prompt_brand
        self.static = base[None, :, :] + engine_brand[:, None, :]  # (E, P, B)
        self.trend = rng.normal(0, ef["trend_sd"], B)  # logit change over the whole period

        # engine model updates: a new version shifts brands differently and changes answer length
        self.update_days: list[list[int]] = []
        self.version_shift: list[np.ndarray] = []
        self.version_offset: list[np.ndarray] = []
        self.version_tokens: list[np.ndarray] = []
        for e, eng in enumerate(self.engines):
            n = eng["updates"]
            days = sorted(int(d) for d in rng.choice(np.arange(16, self.days - 16, 7), size=n, replace=False) + rng.integers(0, 7, n))
            self.update_days.append(days)
            self.version_shift.append(np.vstack([np.zeros(B), rng.normal(0, ef["version_brand_sd"], (n, B))]).cumsum(axis=0))
            self.version_offset.append(np.concatenate([[0.0], rng.normal(0, ef["version_offset_sd"], n)]).cumsum())
            self.version_tokens.append(eng["answer_tokens"] * np.concatenate([[1.0], np.exp(rng.normal(0, 0.18, n))]).cumprod())

        # true volumes of real users' prompts, with a seasonal swing per topic
        v = c["volume"]
        log_vol = rng.normal(0, v["sd"], self.P) + rng.normal(0, 0.8, T)[self.topic]
        phase = rng.uniform(0, 2 * np.pi, T)
        season = v["season_amplitude"] * np.sin(2 * np.pi * np.arange(self.weeks)[:, None] / self.weeks + phase[None, :])
        raw = np.exp(log_vol[None, :] + season[:, self.topic])
        self.volume = raw / raw.sum(axis=1, keepdims=True)  # (W, P)
        self.observed_volume = np.exp(log_vol + rng.normal(0, v["observed_noise_sd"], self.P))  # a noisy keyword-volume proxy
        # the same proxy refreshed weekly (seasonal, still noisy)
        self.observed_volume_weekly = raw * np.exp(rng.normal(0, v["observed_noise_sd"], (self.weeks, self.P)))

        # content launches
        L = c["launches"]
        self.launches: list[Launch] = []
        client_topics = rng.choice(T, size=L["client"], replace=False)
        for t in client_topics:
            self.launches.append(Launch(self.client, int(t), int(rng.integers(35, self.days - 35)), float(rng.choice(L["lift_choices"]))))
        others = [b for b in range(B) if b != self.client]
        for _ in range(L["competitor"]):
            self.launches.append(Launch(int(rng.choice(others)), int(rng.integers(T)), int(rng.integers(14, self.days - 14)), float(rng.choice(L["lift_choices"][1:]))))
        self.ramp = L["ramp_days"]
        self.spill = L["competitor_spillover"]
        self.surface = c["surface"]
        self.aliases = c["aliases"]
        self.confusers = c["confusers"]
        self._answers: dict[tuple, Answer] = {}
        self._p: dict[tuple, np.ndarray] = {}

    # ---- truth -------------------------------------------------------------
    def version(self, e: int, day: int) -> int:
        return int(sum(day >= d for d in self.update_days[e]))

    def launch_effect(self, day: int, include_client: bool = True) -> np.ndarray:
        """Logit change per (prompt, brand) from launches ramped in by this day."""
        out = np.zeros((self.P, self.B))
        for ln in self.launches:
            if not include_client and ln.brand == self.client:
                continue
            ramp = np.clip((day - ln.day) / self.ramp, 0.0, 1.0)
            if ramp <= 0 or ln.lift == 0:
                continue
            in_topic = self.topic == ln.topic
            out[in_topic, ln.brand] += ln.lift * ramp
            others = np.arange(self.B) != ln.brand
            out[np.ix_(in_topic, others)] += self.spill * ln.lift * ramp
        return out

    def p_mention(self, e: int, day: int, include_client: bool = True) -> np.ndarray:
        key = (e, day, include_client)
        hit = self._p.get(key)
        if hit is not None:
            return hit
        ver = self.version(e, day)
        eta = (
            self.static[e]
            + self.version_shift[e][ver][None, :]
            + self.version_offset[e][ver]
            + self.trend[None, :] * day / self.days
            + self.launch_effect(day, include_client)
        )
        self._p[key] = sigmoid(eta)
        return self._p[key]

    def week_days(self, w: int) -> range:
        return range(7 * w, 7 * w + 7)

    def true_visibility(self, e: int, w: int, include_client: bool = True, mask: np.ndarray | None = None) -> np.ndarray:
        """Volume-weighted chance an answer mentions each brand, on engine e in week w."""
        p = np.mean([self.p_mention(e, d, include_client) for d in self.week_days(w)], axis=0)
        vol = self.volume[w] if mask is None else self.volume[w] * mask
        return vol @ p / vol.sum()

    def update_weeks(self, e: int) -> set[int]:
        return {d // 7 for d in self.update_days[e]}

    # ---- the engines ----------------------------------------------------------
    def answer(self, e: int, p: int, day: int, k: int = 0) -> Answer:
        key = (e, p, day, k)
        hit = self._answers.get(key)
        if hit is not None:
            return hit
        r = np.random.default_rng([self.seed, 7, e, p, day, k])
        mentioned = r.random(self.B) < self.p_mention(e, day)[p]
        ver = self.version(e, day)
        tokens = int(r.poisson(self.version_tokens[e][ver]) + 22 * mentioned.sum())
        forms = []
        s = self.surface
        for b in np.flatnonzero(mentioned):
            name = self.brands[b]
            u = r.random()
            if u < s["canonical"]:
                forms.append(name)
            elif u < s["canonical"] + s["alias"]:
                forms.append(str(r.choice(self.aliases[name])))
            elif u < s["canonical"] + s["alias"] + s["typo"]:
                i = int(r.integers(1, len(name) - 1))
                forms.append(name[:i] + name[i + 1 :])
            elif u < s["canonical"] + s["alias"] + s["typo"] + s["possessive"]:
                forms.append(name + "'s")
            else:
                forms.append(name[:4].upper() + " suite")  # a nickname no alias table has yet
        for brand, confuser in self.confusers.items():
            if r.random() < s["confuser_rate"]:
                forms.append(confuser)
        r.shuffle(forms)
        text = "Options worth a look: " + "; ".join(forms) + "." if forms else "It depends on your team's needs."
        ans = Answer(mentioned, tokens, text)
        self._answers[key] = ans
        return ans
