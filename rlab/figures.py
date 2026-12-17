"""Call the project's figures(stats) and log the PNGs to W&B."""
from __future__ import annotations

import json

from rlab import config
from rlab.tracking import Tracker


def main():
    st, paths, proj = config.study(), config.Paths.resolve(), config.project()
    stats = json.loads((paths.results / "stats.json").read_text())
    if not hasattr(proj, "figures"):
        print("project has no figures(); nothing to draw")
        return
    import matplotlib

    matplotlib.use("Agg")
    proj.figures(stats, st, paths)
    pngs = sorted(paths.figures.glob("*.png"))
    tr = Tracker(st).start(name="figures", group="analysis", job_type="figures", config={})
    tr.images(pngs)
    tr.artifact(paths.figures, "figures", "figures")
    tr.finish()
    print(f"{len(pngs)} figures -> {paths.figures}")


if __name__ == "__main__":
    main()
