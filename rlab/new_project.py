"""Start a new project from this template:  python -m rlab.new_project ../my-study --name my-study

Copies the template (everything except runs, results, .git) to the target, vendoring the
rlab package so the new repo has no dependency on this one. Then edit project/__init__.py.
"""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from rlab import config

SKIP = {".git", "runs", "results", "data", "endpoints", "logs", "artifact", "__pycache__", ".smoke", ".jobids", "cluster.env"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("target")
    ap.add_argument("--name", required=True, help="study name (used in configs/study.toml and the artifact name)")
    args = ap.parse_args()
    src, dst = config.ROOT, Path(args.target).resolve()
    if dst.exists() and any(dst.iterdir()):
        raise SystemExit(f"{dst} exists and is not empty")
    shutil.copytree(src, dst, ignore=lambda d, names: [n for n in names if n in SKIP or n.endswith(".pyc") or n.endswith(".sif") or n.endswith(".zip")])
    st = (dst / "configs" / "study.toml")
    st.write_text(st.read_text().replace('name = "hello"', f'name = "{args.name}"', 1))
    (dst / "paper" / "fig").mkdir(parents=True, exist_ok=True)
    print(f"new project at {dst}\n  1. edit project/__init__.py (generate, units, run_unit, analyze, figures)\n  2. edit configs/study.toml and claims.toml\n  3. cp cluster.env.example cluster.env; make env; make smoke")


if __name__ == "__main__":
    main()
