# AGENTS.md

Rules for anyone (person or agent) changing this repository.

## Invariants

1. **Same answers for every design.** `World.answer(engine, prompt, day, sample)` is a pure
   function of the seed and those four keys. A design changes which calls it makes, never
   what a call returns.
2. **Truth stays in the world.** Designs read answers, the noisy volume proxy, prompt texts,
   topics and embeddings. They never read `p_mention`, true volumes, update days or launch
   lifts. Only `measure/evaluate.py` and the lab may.
3. **Held-out runs once.** Seeds in `configs/lab.json` `heldout_seeds` are only run by
   `python -m aavl.cli heldout`, which refuses a second run without `--force "<reason>"`.
   Claims in `configs/claims.json` are committed before that run and never edited after it.
4. **Results are generated.** `results/*.json`, `README.md` and `web/public/data/report.json`
   come from the CLI. Edit `docs/README.template.md`, not `README.md`.
5. **Settings live in config.** Designs and ablations are JSON in `configs/designs.json`.
6. **Say what is simulated.** Any new mechanic gets a line in the README's limits section.

## Commands

```bash
pip install -e ".[dev]"
pytest -q
cd src && python -m aavl.cli dev        # dev worlds, all designs (~2 min with 4 workers)
cd src && python -m aavl.cli readme     # README + console data
```
