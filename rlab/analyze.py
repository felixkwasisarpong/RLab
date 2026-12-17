"""Call the project's analyze(units) once and freeze results/stats.json.

The file is never overwritten without --force, and --force is meant to come with a dated
entry in the pre-registration's deviations log. Top-level scalars go to W&B as the summary.
"""
from __future__ import annotations

import argparse
import json
import sys

from rlab import config
from rlab.collect import load_units
from rlab.tracking import Tracker


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    st, paths = config.study(), config.Paths.resolve()
    out = paths.results / "stats.json"
    if out.exists() and not args.force and st.get("analysis", {}).get("freeze", True):
        sys.exit(f"{out} exists and is frozen. Re-run with --force only with a deviations-log entry.")
    units, excl = load_units(paths)
    stats = config.project().analyze(units, st, paths)
    stats.setdefault("_meta", {})["exclusions"] = excl
    stats["_meta"]["n_units"] = len(units)
    out.write_text(json.dumps(stats, indent=1, default=float))
    scalars = {k: v for k, v in stats.items() if isinstance(v, (int, float, bool, str))}
    tr = Tracker(st).start(name="analysis", group="analysis", job_type="analysis", config={"n_units": len(units)}, tags=["frozen"])
    tr.summary(scalars)
    tr.artifact(out, "stats", "results")
    tr.alert("Analysis frozen", json.dumps(scalars)[:500])
    tr.finish()
    print(json.dumps(scalars, indent=1, default=float))


if __name__ == "__main__":
    main()
