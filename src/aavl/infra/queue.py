"""Collection jobs travel over a queue: SQS in production, an in-memory queue in tests and the lab."""

from __future__ import annotations

import json
from collections import deque
from dataclasses import asdict, dataclass
from typing import Protocol


@dataclass(frozen=True)
class CollectJob:
    engine: str
    prompt_id: int
    prompt: str
    day: int
    sample: int


class JobQueue(Protocol):
    def send(self, jobs: list[CollectJob]) -> int: ...
    def receive(self, max_jobs: int = 10) -> list[tuple[str, CollectJob]]: ...
    def ack(self, receipt: str) -> None: ...


class LocalQueue:
    def __init__(self):
        self._q: deque[tuple[str, CollectJob]] = deque()
        self._n = 0
        self.inflight: dict[str, CollectJob] = {}

    def send(self, jobs: list[CollectJob]) -> int:
        for j in jobs:
            self._n += 1
            self._q.append((f"r{self._n}", j))
        return len(jobs)

    def receive(self, max_jobs: int = 10) -> list[tuple[str, CollectJob]]:
        out = []
        while self._q and len(out) < max_jobs:
            r, j = self._q.popleft()
            self.inflight[r] = j
            out.append((r, j))
        return out

    def ack(self, receipt: str) -> None:
        self.inflight.pop(receipt, None)


class SqsQueue:
    """SQS-backed queue. Messages are batched 10 at a time; unacked messages reappear after the visibility timeout."""

    def __init__(self, queue_url: str, client=None):
        import boto3

        self.url = queue_url
        self.sqs = client or boto3.client("sqs")

    def send(self, jobs: list[CollectJob]) -> int:
        sent = 0
        for i in range(0, len(jobs), 10):
            batch = [{"Id": str(k), "MessageBody": json.dumps(asdict(j))} for k, j in enumerate(jobs[i : i + 10])]
            res = self.sqs.send_message_batch(QueueUrl=self.url, Entries=batch)
            sent += len(res.get("Successful", []))
            if res.get("Failed"):
                raise RuntimeError(f"SQS rejected {len(res['Failed'])} messages")
        return sent

    def receive(self, max_jobs: int = 10) -> list[tuple[str, CollectJob]]:
        res = self.sqs.receive_message(QueueUrl=self.url, MaxNumberOfMessages=min(max_jobs, 10), WaitTimeSeconds=1)
        return [(m["ReceiptHandle"], CollectJob(**json.loads(m["Body"]))) for m in res.get("Messages", [])]

    def ack(self, receipt: str) -> None:
        self.sqs.delete_message(QueueUrl=self.url, ReceiptHandle=receipt)
