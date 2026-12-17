"""Config (stdlib TOML), paths, and the project module. Everything reads this."""
from __future__ import annotations

import importlib
import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(os.environ.get("RLAB_ROOT", Path(__file__).resolve().parents[1]))


def load_toml(name: str) -> dict:
    with open(ROOT / "configs" / name, "rb") as f:
        return tomllib.load(f)


def study() -> dict:
    return load_toml("study.toml")


def include_dev() -> bool:
    return os.environ.get("RLAB_INCLUDE_DEV", "0") == "1"


def project():
    """The project's module: generate(), units(), run_unit(), analyze(), optional figures()."""
    name = os.environ.get("RLAB_PROJECT", study().get("study", {}).get("project", "project"))
    return importlib.import_module(name)


@dataclass(frozen=True)
class Paths:
    root: Path
    scratch: Path
    data: Path
    results: Path
    units: Path
    endpoints: Path
    logs: Path
    figures: Path
    paper: Path
    artifact: Path

    @staticmethod
    def resolve() -> "Paths":
        scratch = Path(os.environ.get("RLAB_SCRATCH", ROOT))
        p = Paths(root=ROOT, scratch=scratch, data=scratch / "data", results=scratch / "results",
                  units=scratch / "results" / "units", endpoints=scratch / "endpoints", logs=scratch / "logs",
                  figures=ROOT / "paper" / "fig", paper=ROOT / "paper", artifact=ROOT / "artifact")
        for d in (p.data, p.results, p.units, p.endpoints, p.logs, p.figures, p.artifact, p.paper / "generated"):
            d.mkdir(parents=True, exist_ok=True)
        return p


def unit_path(paths: Paths, spec: dict) -> Path:
    """Deterministic output path for a unit: results/units/<group>/<key>.json.
    `group` is what you want progress reported by (a model, a dataset, a seed family);
    `key` is unique within the group."""
    return paths.units / str(spec["group"]) / f"{spec['key']}.json"
