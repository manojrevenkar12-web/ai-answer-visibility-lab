import boto3
from moto import mock_aws

from aavl.infra.collector import SimEngineClient, drain, plan_week
from aavl.infra.queue import CollectJob, LocalQueue, SqsQueue
from aavl.infra.store import LocalStore, S3Store
from aavl.measure.extract import Extractor


def test_local_drain_stores_and_acks(world, tmp_path):
    q = LocalQueue()
    jobs = plan_week(world, [0, 1, 2], week=0, calls=2)
    q.send(jobs)
    stats = drain(q, SimEngineClient(world), LocalStore(tmp_path), Extractor(world.brands, world.aliases, world.confusers))
    assert stats.done == len(jobs) == 18 and not q.inflight
    rows = [r for e in world.engines for d in range(7) for r in LocalStore(tmp_path).get(e["name"], d)]
    assert len(rows) == 18 and all("mentions" in r for r in rows)


class Flaky(SimEngineClient):
    def ask(self, engine, prompt_id, prompt, day, sample):
        if prompt_id == 1:
            raise TimeoutError("engine timed out")
        return super().ask(engine, prompt_id, prompt, day, sample)


def test_failed_calls_are_not_acked(world, tmp_path):
    q = LocalQueue()
    q.send(plan_week(world, [0, 1], week=0, calls=1))
    stats = drain(q, Flaky(world), LocalStore(tmp_path), Extractor(world.brands, world.aliases, world.confusers))
    assert stats.failed == 3 and stats.done == 3 and len(q.inflight) == 3


@mock_aws
def test_sqs_and_s3_round_trip(world):
    sqs = boto3.client("sqs", region_name="eu-central-1")
    s3 = boto3.client("s3", region_name="eu-central-1")
    url = sqs.create_queue(QueueName="collect")["QueueUrl"]
    s3.create_bucket(Bucket="answers", CreateBucketConfiguration={"LocationConstraint": "eu-central-1"})
    q, store = SqsQueue(url, sqs), S3Store("answers", s3)
    jobs = plan_week(world, list(range(4)), week=1, calls=1)
    assert q.send(jobs) == len(jobs) == 12
    stats = drain(q, SimEngineClient(world), store, Extractor(world.brands, world.aliases, world.confusers))
    assert stats.done == 12
    assert sqs.get_queue_attributes(QueueUrl=url, AttributeNames=["ApproximateNumberOfMessages"])["Attributes"]["ApproximateNumberOfMessages"] == "0"
    rows = [r for e in world.engines for d in range(7, 14) for r in store.get(e["name"], d)]
    assert len(rows) == 12
    assert isinstance(jobs[0], CollectJob)
