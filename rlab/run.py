"""Run one chunk of units (a Slurm array task) or a whole group locally.

  python -m rlab.run --group open1 --chunk $SLURM_ARRAY_TASK_ID
  python -m rlab.run --group openai --all --concurrency 4

Idempotent: a unit whose output exists without error is skipped; one that errored is retried
once, then kept with retried=true and counted as an exclusion. Writes are atomic.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from rlab import config
from rlab.tracking import Tracker


def write_atomic(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc))
    os.replace(tmp, path)


def wait_for_endpoint(paths, name, timeout=1800):
    p = paths.endpoints / f"{name}.json"
    t0 = time.time()
    while not p.exists():
        if time.time() - t0 > timeout:
            sys.exit(f"endpoint {name} did not appear within {timeout}s")
        time.sleep(15)
    return json.loads(p.read_text())


def run_one(spec, st, paths, proj):
    out = config.unit_path(paths, spec)
    prior = None
    if out.exists():
        try:
            prior = json.loads(out.read_text())
            if prior.get("error") is None or prior.get("retried"):
                return "skip", None
        except Exception:
            prior = None
    t0 = time.time()
    try:
        result = proj.run_unit(spec, st, paths)
        doc = {"spec": spec, "result": result, "error": None}
    except Exception as e:
        doc = {"spec": spec, "result": None, "error": f"{type(e).__name__}: {e}\n{traceback.format_exc()[-2000:]}"}
    doc["seconds"] = round(time.time() - t0, 3)
    doc["finished_at"] = datetime.now(timezone.utc).isoformat()
    doc["slurm_job"] = os.environ.get("SLURM_JOB_ID")
    if prior is not None and prior.get("error"):
        doc["retried"] = True
        doc["first_error"] = prior["error"]
    write_atomic(out, doc)
    return ("error" if doc["error"] else "ok"), doc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--group", required=True)
    ap.add_argument("--chunk", type=int)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--concurrency", type=int, default=int(os.environ.get("UNIT_CONCURRENCY", 1)))
    args = ap.parse_args()
    st, paths, proj = config.study(), config.Paths.resolve(), config.project()
    chunks = json.loads((paths.results / "chunks" / f"{args.group}.json").read_text())
    todo = [s for c in chunks for s in c] if args.all else chunks[args.chunk]
    if todo and todo[0].get("where") == "gpu":
        wait_for_endpoint(paths, args.group)
    tr = Tracker(st).start(name=f"{args.group}-chunk{args.chunk if args.chunk is not None else 'all'}", group=args.group,
                           job_type="units", config={"group": args.group, "n_units": len(todo), "slurm_job": os.environ.get("SLURM_JOB_ID"),
                                                     "array_task": os.environ.get("SLURM_ARRAY_TASK_ID")})
    counts, rows, t0 = {"ok": 0, "skip": 0, "error": 0}, [], time.time()
    hook = getattr(proj, "track_unit", None)  # optional: project returns {metric: value} per unit for W&B
    with ThreadPoolExecutor(max_workers=max(1, args.concurrency)) as ex:
        for i, (status, doc) in enumerate(ex.map(lambda s: run_one(s, st, paths, proj), todo), 1):
            counts[status] += 1
            if doc:
                rows.append([doc["spec"]["key"], status, doc["seconds"], (doc["error"] or "")[:160]])
                extra = hook(doc) if (hook and doc["result"] is not None) else {}
                tr.log({"done": i, **counts, "unit_seconds": doc["seconds"], **extra}, step=i)
    tr.table("units", ["key", "status", "seconds", "error"], rows)
    tr.summary({**counts, "seconds": round(time.time() - t0)})
    n = counts["ok"] + counts["error"]
    if n and counts["error"] / n > 0.2:
        tr.alert("High error rate", f"{args.group} chunk {args.chunk}: {counts['error']} errors of {n}", "WARN")
    tr.finish()
    print(json.dumps({"group": args.group, "chunk": args.chunk, **counts, "seconds": round(time.time() - t0)}))


if __name__ == "__main__":
    main()
