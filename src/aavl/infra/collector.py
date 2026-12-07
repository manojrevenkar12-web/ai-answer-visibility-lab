"""The collection worker: pull jobs, ask the engine, extract mentions, store raw answers, ack.

Engine calls go through `EngineClient`. In the lab it is the simulated world; in production it
would be each answer engine's API with its own rate limit. A job is acked only after its
answer is stored, so a crashed worker's jobs come back on the queue.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from ..measure.extract import Extractor
from ..world.sim import World
from .queue import CollectJob, JobQueue
from .store import AnswerStore


class EngineClient(Protocol):
    def ask(self, engine: str, prompt_id: int, prompt: str, day: int, sample: int) -> tuple[str, int]: ...


class SimEngineClient:
    def __init__(self, world: World):
        self.w = world
        self.index = {e["name"]: i for i, e in enumerate(world.engines)}

    def ask(self, engine: str, prompt_id: int, prompt: str, day: int, sample: int) -> tuple[str, int]:
        a = self.w.answer(self.index[engine], prompt_id, day, sample)
        return a.text, a.tokens


def plan_week(world: World, panel: list[int], week: int, calls: int) -> list[CollectJob]:
    jobs = []
    for e in world.engines:
        for j, p in enumerate(panel):
            for k in range(calls):
                jobs.append(CollectJob(e["name"], int(p), world.texts[p], 7 * week + int((j + k * 7 / calls) % 7), k))
    return jobs


@dataclass
class WorkerStats:
    done: int = 0
    failed: int = 0


def drain(queue: JobQueue, client: EngineClient, store: AnswerStore, extractor: Extractor, batch: int = 10) -> WorkerStats:
    stats = WorkerStats()
    while True:
        msgs = queue.receive(batch)
        if not msgs:
            return stats
        by_part: dict[tuple[str, int], list[dict]] = {}
        receipts = []
        for receipt, job in msgs:
            try:
                text, tokens = client.ask(job.engine, job.prompt_id, job.prompt, job.day, job.sample)
            except Exception:  # leave it on the queue; it reappears after the visibility timeout
                stats.failed += 1
                continue
            mentions = [b for b, hit in zip(extractor.brands, extractor(text), strict=True) if hit]
            by_part.setdefault((job.engine, job.day), []).append(
                {"prompt_id": job.prompt_id, "sample": job.sample, "text": text, "tokens": tokens, "mentions": mentions}
            )
            receipts.append(receipt)
        for (engine, day), rows in by_part.items():
            store.put(engine, day, rows)
        for r in receipts:
            queue.ack(r)
            stats.done += 1
