# ai-answer-visibility-lab

How often does ChatGPT-style search mention your brand, and did last month's content
change it? Answer engines give a different answer every time you ask, they quietly change
models, and real users ask some questions far more than others. So one week's mention rate
can be noise, a model update, or a real effect of your own content. This lab measures brand
visibility in AI answers with numbers that come with honest error bars, alerts that say why
something moved, and launch-lift estimates checked against control topics.

Everything runs on simulated answer engines with known truth, so every number below is
checked against what really happened. See [Limits](#limits).

![Console: the client's visibility on one engine, the truth, the platform's estimate with its interval, and the naive tracker](docs/screenshots/visibility.png)

## Results on held-out worlds

Five simulated markets the designs never saw during development, run once behind a lock
(dev results {{dev_hash}}). Each market has 8 brands, 720 prompts across 12 topics, 4 intents
and 5 personas, 3 answer engines with model updates, and 16 weeks of content launches.
The naive tracker and the platform spend the same main-panel budget of about 350 calls per
engine per week. The platform also runs small targeted panels around planned launches,
which is why its spend is higher.

{{scoreboard}}

- Weekly visibility is off by **{{mae_platform}} points** instead of **{{mae_naive}}**, and the
  platform's 95% intervals contain the truth **{{cov_platform}}** of the time (naive: {{cov_naive}}).
- The naive tracker raises **{{fa_naive}} false alerts a week**; the platform **{{fa_platform}}**. The
  naive tracker does catch more of the real shifts, but most of its alerts are noise. At this
  budget the platform misses many of the smaller weekly shifts.
- Content-opportunity ranking (which topics to write for): NDCG@5 **{{ndcg_platform}}** against **{{ndcg_naive}}**.
- **{{held}}** pre-registered claims held.

## How it works

```mermaid
flowchart LR
  U[Prompt universe<br/>topics x intents x personas] --> C[Cluster embeddings<br/>into 24 strata]
  V[Keyword-volume proxy] --> S
  C --> S[Sample prompts per stratum<br/>by volume, rotate 25% weekly]
  S --> Q[SQS: collection jobs]
  Q --> W[Workers ask each engine]
  W --> R[(S3: raw answers)]
  R --> X[Extract brand mentions<br/>aliases, typos, look-alikes]
  X --> E[Stratified estimate<br/>+ prompt-level intervals]
  E --> A[Alerts: change test<br/>+ answer fingerprints]
  E --> L[Launch lift: diff-in-diff<br/>vs control topics + placebos]
  E --> T[Topic opportunities]
```

- **Which prompts.** The prompt universe is clustered on embeddings; each cluster is a
  stratum weighted by a noisy keyword-volume proxy, and prompts are drawn inside it in
  proportion to volume. A quarter of the panel rotates each week, so coverage grows over time.
- **Intervals over prompts, not calls.** Two calls of the same prompt are not independent:
  the prompt itself pushes a brand up or down. Intervals resample prompts within strata.
  Treating calls as independent gives intervals that are too narrow and more false alerts.
- **Why it moved.** An engine update changes the shape of answers (their length, how many
  brands they list). A Kolmogorov–Smirnov test on length and a Welch test on listings flag
  the engine-week; brand moves in a flagged week are labelled "engine update" and get a lower
  alert bar, because many brands are expected to move at once.
- **Did the launch work.** For each planned content launch the platform asks 24 prompts in the
  launched topic and 24 in control topics, three weeks before and three weeks after. The
  estimate is the difference in differences, with a bootstrap over prompts. If a competitor
  jumped in the same topic and window, the platform abstains instead of crediting the
  client. Placebo launches on untouched topics check that it does not see lifts that are not there.
- **Reading the answers.** Brands appear as aliases ("NW Projects"), typos ("Nortwind"),
  possessives and new nicknames, next to look-alike companies ("Northwind Traders"). An alias
  table, typo tolerance for longer names and a deny-list get under 1% of brand-answer pairs
  wrong; exact-name matching gets about 6% wrong, mostly missed mentions, which drags
  visibility down.

## Console

![Console overview: visibility with intervals, held-out scoreboard, launch lift against the truth, claims](docs/screenshots/overview.png)

## Production path

- `aavl/infra/queue.py`: collection jobs on **SQS** (batched sends, ack only after the answer
  is stored, so a crashed worker's jobs come back), with an in-memory queue for the lab.
- `aavl/infra/store.py`: raw answers as JSON lines on **S3**, partitioned by engine and day.
- `aavl/infra/collector.py`: the worker; engine calls sit behind one interface, so the
  simulated engines and real APIs are interchangeable. Tested against SQS and S3 with moto.
- `aavl/pipelines/dagster_defs.py`: the weekly run as **Dagster** assets (panel, raw answers,
  visibility); CI materialises them.
- `aavl/lab/tracking.py`: every design's metrics logged to **MLflow**.
- `aavl/service/app.py`: **FastAPI** with Pydantic models for visibility with intervals,
  alerts with causes, launch lift and Prometheus metrics. There is also a Dockerfile.

## What each part is worth

Each row changes one thing in the platform and reruns the same held-out worlds.

{{ablations}}

- Exact-name matching is the most expensive shortcut. It biases visibility down by about
  3 points and its intervals stop covering the truth.
- Volume weights cost a little bias (the proxy is noisy) but without them the topic ranking
  falls apart and intervals miss more often.
- Fingerprints beat a cross-brand rule at naming the cause by a wide margin.
- Two choices I expected to help did not. Pairing prompts week over week lost to
  plain week-on-week differences on dev, so the platform does not pair. Asking 35 prompts
  10 times each made weekly numbers worse than asking 175 prompts twice. Prompt choice
  matters more than repeated calls.

## Claims

Written into `configs/claims.json` after the dev study and before the held-out run:
**{{held}} held**.

{{claims}}

The miss: launch-lift error was 65% of the naive tracker's, not under 50%. The naive tracker's
error is also flattering. It could only measure launches in topics its hand-picked prompts
happened to cover, which was about a quarter of them.

## Limits

- The answer engines are simulated. A brand's mention chance is a logistic model of the
  prompt, topic, intent, persona, engine, model version, trend and launches, plus a
  prompt-specific effect. Real engines have more structure: retrieval, citations,
  personalisation and geography.
- The keyword-volume proxy is truth plus log-normal noise. Real proxies can be biased, not
  just noisy.
- Launch lift is measured against other topics of the same brand. A shock specific to one
  topic that is not a competitor launch would still bias it.
- With about 350 calls per engine per week, small weekly shifts are hard to see. That is a
  budget limit, not a modelling one.

## Run it

```bash
pip install -e ".[dev]"
pytest -q                                   # 16 tests
cd src && python -m aavl.cli dev            # {{dev_worlds}} dev worlds, every design (~2 min)
python -m aavl.cli heldout                  # refuses: held-out already ran (docs/HELDOUT_LOG.md)
python -m aavl.cli readme                   # regenerate this README and the console data
python -m aavl.cli track                    # log metrics to MLflow
uvicorn aavl.service.app:app                # GET /visibility?seed=1, /alerts, /lift, /metrics
dagster dev -m aavl.pipelines.dagster_defs  # the weekly pipeline
cd ../web && npm ci && npm run dev          # the console
```

## Layout

```
src/aavl/world/      simulated engines, prompts, volumes, launches, answer text
src/aavl/measure/    extraction, designs (panels, estimates, alerts, lift), evaluation against truth
src/aavl/infra/      SQS queue, S3 store, collection worker
src/aavl/pipelines/  Dagster assets
src/aavl/lab/        study, held-out lock, report, MLflow tracking
src/aavl/service/    FastAPI
web/                 React console
configs/             world, designs and ablations, lab, claims
results/             dev and held-out results (generated)
docs/adr/            design decisions
```
