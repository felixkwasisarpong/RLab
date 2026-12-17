"""Expand the project's unit specs into a manifest and per-group chunks for Slurm arrays.

  python -m rlab.plan --pending        only units with no valid output on disk (the default for `make run`)
  python -m rlab.plan --only groupA groupB

Each spec is a dict with at least `group` and `key`; the project decides the rest.
"""
from __future__ import annotations

import argparse
import json
import os

from rlab import config


def is_done(paths, spec) -> bool:
    p = config.unit_path(paths, spec)
    if not p.exists():
        return False
    try:
        d = json.loads(p.read_text())
        return d.get("error") is None or d.get("retried", False)
    except Exception:
        return False


def all_units(st, paths, only=None):
    proj = config.project()
    specs = list(proj.units(st, paths))
    if not config.include_dev():
        specs = [s for s in specs if not s.get("dev")]
    if only:
        specs = [s for s in specs if str(s["group"]) in only]
    return specs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pending", action="store_true")
    ap.add_argument("--only", nargs="*", default=None)
    ap.add_argument("--dev-only", action="store_true", help="only units marked dev (smoke tests)")
    ap.add_argument("--chunk", type=int, default=int(os.environ.get("UNITS_PER_CHUNK", 40)))
    args = ap.parse_args()
    st, paths = config.study(), config.Paths.resolve()
    specs = all_units(st, paths, args.only)
    if args.dev_only:
        specs = [s for s in specs if s.get("dev")]
    total = len(specs)
    if args.pending:
        specs = [s for s in specs if not is_done(paths, s)]
    (paths.results / "manifest.jsonl").write_text("".join(json.dumps(s) + "\n" for s in specs))
    cdir = paths.results / "chunks"
    cdir.mkdir(exist_ok=True)
    for f in cdir.glob("*.json"):
        f.unlink()
    by = {}
    for s in specs:
        by.setdefault(str(s["group"]), []).append(s)
    summary = {}
    for g, lst in by.items():
        chunks = [lst[i:i + args.chunk] for i in range(0, len(lst), args.chunk)]
        (cdir / f"{g}.json").write_text(json.dumps(chunks))
        summary[g] = {"units": len(lst), "chunks": len(chunks), "where": lst[0].get("where", "cpu")}
    print(json.dumps({"total_units": total, "to_run": len(specs), "per_group": summary}, indent=1))


if __name__ == "__main__":
    main()
