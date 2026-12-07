"""Raw answers are stored as JSON lines partitioned by engine and day: S3 in production, a folder locally."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Protocol


class AnswerStore(Protocol):
    def put(self, engine: str, day: int, rows: list[dict]) -> str: ...
    def get(self, engine: str, day: int) -> list[dict]: ...


def _key(engine: str, day: int) -> str:
    return f"answers/engine={engine}/day={day:03d}/part-0.jsonl"


class LocalStore:
    def __init__(self, root: str | Path):
        self.root = Path(root)

    def put(self, engine: str, day: int, rows: list[dict]) -> str:
        path = self.root / _key(engine, day)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")
        return str(path)

    def get(self, engine: str, day: int) -> list[dict]:
        path = self.root / _key(engine, day)
        return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []


class S3Store:
    def __init__(self, bucket: str, client=None):
        import boto3

        self.bucket = bucket
        self.s3 = client or boto3.client("s3")

    def put(self, engine: str, day: int, rows: list[dict]) -> str:
        key = _key(engine, day)
        existing = self.get(engine, day)
        body = "\n".join(json.dumps(r) for r in existing + rows) + "\n"
        self.s3.put_object(Bucket=self.bucket, Key=key, Body=body.encode())
        return f"s3://{self.bucket}/{key}"

    def get(self, engine: str, day: int) -> list[dict]:
        try:
            obj = self.s3.get_object(Bucket=self.bucket, Key=_key(engine, day))
        except self.s3.exceptions.NoSuchKey:
            return []
        return [json.loads(x) for x in obj["Body"].read().decode().splitlines() if x]
