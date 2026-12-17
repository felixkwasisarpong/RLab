"""Weights & Biases, optional and HPC-safe: offline on compute nodes, `make sync` later.
Every call is a no-op when disabled or when wandb is missing."""
from __future__ import annotations

import os
from pathlib import Path


class Tracker:
    def __init__(self, study: dict):
        cfg = study.get("wandb", {})
        self.enabled = bool(cfg.get("enabled", False) or os.environ.get("RLAB_WANDB") == "1")
        self.project = os.environ.get("WANDB_PROJECT", cfg.get("project") or study.get("study", {}).get("name", "rlab"))
        self.entity = os.environ.get("WANDB_ENTITY", cfg.get("entity") or None)
        self.run = None
        self._wandb = None
        if self.enabled:
            try:
                import wandb

                self._wandb = wandb
            except Exception:
                self.enabled = False

    def start(self, name, group, job_type, config, tags=()):
        if self.enabled:
            self.run = self._wandb.init(project=self.project, entity=self.entity, name=name, group=group, job_type=job_type,
                                        config=config, tags=list(tags), reinit=True,
                                        settings=self._wandb.Settings(start_method="thread"))
        return self

    def log(self, data, step=None):
        if self.run:
            self.run.log(data, step=step)

    def summary(self, data):
        if self.run:
            for k, v in data.items():
                self.run.summary[k] = v

    def table(self, name, columns, rows):
        if not self.run:
            return
        if os.environ.get("WANDB_MODE", "online") == "online":
            try:
                self.run.log({name: self._wandb.Table(columns=columns, data=rows)})
                return
            except Exception:
                pass
        import csv

        p = Path(self.run.dir) / f"{name}.csv"
        with open(p, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(columns)
            w.writerows(rows)
        self.artifact(p, f"{self.run.name}-{name}", "table")

    def images(self, paths):
        if self.run:
            self.run.log({p.stem: self._wandb.Image(str(p)) for p in paths if p.suffix == ".png"})

    def artifact(self, path, name, type_):
        if self.run:
            art = self._wandb.Artifact(name, type=type_)
            art.add_dir(str(path)) if path.is_dir() else art.add_file(str(path))
            self.run.log_artifact(art)

    def alert(self, title, text, level="INFO"):
        if self.run and os.environ.get("WANDB_MODE", "online") == "online":
            try:
                self.run.alert(title=title, text=text, level=getattr(self._wandb.AlertLevel, level))
            except Exception:
                pass

    def finish(self):
        if self.run:
            self.run.finish()
            self.run = None
