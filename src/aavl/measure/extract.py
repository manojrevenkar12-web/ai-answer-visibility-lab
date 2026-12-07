"""Brand-mention extraction from answer text: where measurement error starts.

`exact` matches the canonical name only, the way most trackers start. `alias` adds an
alias table, typo tolerance for long names, and a deny-list for look-alike companies.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

import numpy as np


class Extractor:
    def __init__(self, brands: list[str], aliases: dict[str, list[str]], confusers: dict[str, str], mode: str = "alias"):
        self.brands = brands
        self.mode = mode
        self.deny = set(confusers.values())
        self.patterns = []
        for b in brands:
            names = [b] + (aliases.get(b, []) if mode == "alias" else [])
            self.patterns.append([re.compile(r"(?<![\w.])" + re.escape(n) + r"(?![\w.])") for n in names])

        self._cache: dict[str, np.ndarray] = {}

    def __call__(self, text: str) -> np.ndarray:
        hit = self._cache.get(text)
        if hit is not None:
            return hit
        out = self._extract(text)
        self._cache[text] = out
        return out

    def _extract(self, text: str) -> np.ndarray:
        out = np.zeros(len(self.brands), dtype=bool)
        spans = [s.strip(" .") for s in text.split(":", 1)[-1].split(";")]
        for s in spans:
            if self.mode == "alias" and s in self.deny:
                continue
            core = s[:-2] if s.endswith("'s") else s
            for b, pats in enumerate(self.patterns):
                exact = any(p.search(s) for p in pats)
                # typo tolerance only for longer names, where one dropped letter is still unambiguous
                fuzzy = self.mode == "alias" and len(self.brands[b]) >= 6 and SequenceMatcher(None, core, self.brands[b]).ratio() >= 0.9
                if exact or fuzzy:
                    out[b] = True
        return out
