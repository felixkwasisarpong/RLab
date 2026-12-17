"""Progress by group from the results directory alone.  python -m rlab.status [--watch 60]"""
from __future__ import annotations

import argparse
import json
import os
import time

from rlab import config
from rlab.plan import all_units


def table():
    st, paths, proj = config.study(), config.Paths.resolve(), config.project()
    metric = getattr(proj, "status_metric", None)  # optional: (doc) -> float|None, shown as a running mean
    rows = {}
    for s in all_units(st, paths):
        r = rows.setdefault(str(s["group"]), {"total": 0, "done": 0, "error": 0, "m_sum": 0.0, "m_n": 0})
        r["total"] += 1
        p = config.unit_path(paths, s)
        if not p.exists():
            continue
        try:
            d = json.loads(p.read_text())
        except Exception:
            continue
        if d.get("error") and not d.get("retried"):
            r["error"] += 1
            continue
        r["done"] += 1
        if metric and d.get("result") is not None:
            v = metric(d)
            if v is not None:
                r["m_sum"] += v
                r["m_n"] += 1
    name = getattr(proj, "STATUS_METRIC_NAME", "metric")
    lines = [f"{'group':<14}{'done':>7}{'total':>7}{'err':>5}{'%':>7}  {name:>12}"]
    for g, r in sorted(rows.items()):
        pct = 100 * r["done"] / r["total"] if r["total"] else 0
        m = f"{r['m_sum'] / r['m_n']:.3f}" if r["m_n"] else "-"
        lines.append(f"{g:<14}{r['done']:>7}{r['total']:>7}{r['error']:>5}{pct:>7.1f}  {m:>12}")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--watch", type=int, default=0)
    args = ap.parse_args()
    while True:
        if args.watch:
            os.system("clear")
        print(time.strftime("%Y-%m-%d %H:%M:%S"))
        print(table())
        if not args.watch:
            break
        time.sleep(args.watch)


if __name__ == "__main__":
    main()
