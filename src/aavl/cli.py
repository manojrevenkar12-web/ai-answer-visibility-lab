"""python -m aavl.cli dev | heldout [--force reason] | readme | track"""

from __future__ import annotations

import sys

from .lab.study import run_dev, run_heldout


def main(argv: list[str]) -> None:
    cmd = argv[0] if argv else ""
    if cmd == "dev":
        out = run_dev()
        s = out["summary"]
        for k in ("naive_tracker", "platform"):
            print(k, {m: s[k][m] for m in ("vis_mae_pts", "ci_coverage", "alert_precision", "alert_recall", "lift_rmse_pts", "topic_ndcg5")})
    elif cmd == "heldout":
        force = argv[argv.index("--force") + 1] if "--force" in argv else None
        out = run_heldout(force)
        for c in out["claims"]:
            print("HELD" if c["held"] else "MISS", c["id"], c["observed"])
    elif cmd == "readme":
        from .lab.report import render

        render()
    elif cmd == "track":
        from .lab.tracking import log_results

        log_results(argv[1] if len(argv) > 1 else "dev")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
