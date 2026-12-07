# SKILLS.md

## Add a measurement design or ablation
Add an entry to `configs/designs.json` (fields of `DesignConfig` in `src/aavl/measure/design.py`),
a label in `LABEL` in `src/aavl/lab/report.py`, then `cd src && python -m aavl.cli dev`.

## Change the world
Edit `configs/world.json` or `src/aavl/world/sim.py`. Answers must stay a pure function of
(seed, engine, prompt, day, sample). Run `pytest -q`, then the dev study. Do not rerun held-out
for a world change without `--force` and a reason in `docs/HELDOUT_LOG.md`.

## Regenerate README and console data
`cd src && python -m aavl.cli readme`, then `cd web && npm run build`; screenshots with
`python docs/screenshots/shoot.py` while `npx vite preview --port 4340` runs in `web/`.

## Run the pipeline or the API locally
`dagster dev -m aavl.pipelines.dagster_defs`, or `uvicorn aavl.service.app:app --reload`.
