"""The project contract. Replace this hello-world (Monte Carlo estimate of pi) with your study.

Required:
  generate(study, paths)                 make inputs under paths.data (datasets, scenarios, configs)
  units(study, paths) -> iterable[dict]  one spec per unit of work; each has `group` and `key`,
                                         optionally `dev` (excluded from analysis) and
                                         `where` in cpu | gpu | egress | local (default cpu)
  run_unit(spec, study, paths) -> dict   one unit; JSON-serializable result; raise on failure
  analyze(units, study, paths) -> dict   the frozen statistics; top-level scalars go to W&B

Optional:
  figures(stats, study, paths)           write PNG/PDF into paths.figures
  collect(units, study, paths)           extra aggregation after collect (e.g. cells.json)
  track_unit(doc) -> dict                per-unit metrics for the W&B chunk run
  status_metric(doc) -> float|None       one running number for `make status`; STATUS_METRIC_NAME names it
  serve_command(group, study) -> list    argv for a long-lived GPU process (vLLM, a simulator) for a `gpu` group
"""
from __future__ import annotations

import json
import math
import random

from rlab.stats import boot_ci

STATUS_METRIC_NAME = "pi_hat"


def generate(study, paths):
    cfg = study["hello"]
    plan = {"sample_sizes": cfg["sample_sizes"], "seeds": list(range(cfg["n_seeds"]))}
    (paths.data / "plan.json").write_text(json.dumps(plan))


def units(study, paths):
    plan = json.loads((paths.data / "plan.json").read_text())
    for n in plan["sample_sizes"]:
        for seed in plan["seeds"]:
            yield {"group": f"n{n}", "key": f"seed{seed}", "n": n, "seed": seed, "dev": seed >= study["hello"]["n_seeds"] - study["hello"]["n_dev"]}


def run_unit(spec, study, paths):
    rng = random.Random(study["study"]["seed"] * 1000 + spec["seed"])
    inside = sum(1 for _ in range(spec["n"]) if rng.random() ** 2 + rng.random() ** 2 <= 1.0)
    return {"pi_hat": 4 * inside / spec["n"], "n": spec["n"]}


def analyze(units, study, paths):
    A = study["analysis"]
    by_group = {}
    for u in units:
        by_group.setdefault(u["spec"]["group"], {})[u["spec"]["key"]] = u["result"]["pi_hat"]
    per = {}
    for g, vals in sorted(by_group.items(), key=lambda kv: int(kv[0][1:])):
        est = boot_ci(vals, n_resamples=A["bootstrap_resamples"], ci=A["ci"], seed=study["study"]["seed"])
        err = {k: abs(v - math.pi) for k, v in vals.items()}
        per[g] = {"n": int(g[1:]), "pi_hat": est, "abs_error": boot_ci(err, n_resamples=A["bootstrap_resamples"], ci=A["ci"]), "units": len(vals)}
    best = max(per, key=lambda g: per[g]["n"])
    return {"pi_estimate": per[best]["pi_hat"][0], "pi_ci_lo": per[best]["pi_hat"][1], "pi_ci_hi": per[best]["pi_hat"][2],
            "largest_n": per[best]["n"], "per_group": per}


def figures(stats, study, paths):
    import matplotlib.pyplot as plt

    per = stats["per_group"]
    ns = [per[g]["n"] for g in per]
    err = [per[g]["abs_error"][0] for g in per]
    lo = [per[g]["abs_error"][1] for g in per]
    hi = [per[g]["abs_error"][2] for g in per]
    fig, ax = plt.subplots(figsize=(5.2, 3.4))
    ax.errorbar(ns, err, yerr=[[e - l for e, l in zip(err, lo)], [h - e for e, h in zip(err, hi)]], fmt="o-", capsize=3, color="#1c6e7d")
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("samples per unit")
    ax.set_ylabel("|pi_hat - pi| (mean, 95% CI)")
    ax.set_title("Error falls like 1/sqrt(n)", loc="left", fontsize=11)
    fig.tight_layout()
    fig.savefig(paths.figures / "fig1_error.pdf")
    fig.savefig(paths.figures / "fig1_error.png", dpi=200)


def track_unit(doc):
    return {"pi_hat": doc["result"]["pi_hat"]}


def status_metric(doc):
    return doc["result"]["pi_hat"]
