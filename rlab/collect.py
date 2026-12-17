"""Gather unit outputs into results/units.jsonl and results/exclusions.json."""
from __future__ import annotations

import json
from collections import Counter, defaultdict

from rlab import config


def load_units(paths, include_dev=None):
    include_dev = config.include_dev() if include_dev is None else include_dev
    units, excl = [], defaultdict(Counter)
    for p in paths.units.rglob("*.json"):
        try:
            d = json.loads(p.read_text())
        except Exception:
            excl["_unreadable"]["files"] += 1
            continue
        g = str(d.get("spec", {}).get("group", "?"))
        if d.get("spec", {}).get("dev") and not include_dev:
            continue
        if d.get("error"):
            excl[g]["error_after_retry" if d.get("retried") else "error_unretried"] += 1
            continue
        units.append(d)
    return units, {k: dict(v) for k, v in excl.items()}


def main():
    st, paths = config.study(), config.Paths.resolve()
    units, excl = load_units(paths)
    (paths.results / "units.jsonl").write_text("".join(json.dumps(u) + "\n" for u in units))
    (paths.results / "exclusions.json").write_text(json.dumps(excl, indent=1))
    proj = config.project()
    if hasattr(proj, "collect"):
        proj.collect(units, st, paths)
    print(f"{len(units)} units collected; exclusions: {excl}")


if __name__ == "__main__":
    main()
