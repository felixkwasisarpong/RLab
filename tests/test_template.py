"""Template checks without Slurm or network. Run: make test"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["RLAB_ROOT"] = str(ROOT)


def test_paper_dig_and_format():
    from rlab.paper import dig, fmt, tex_escape

    s = {"a": {"b": [1.23456, {"c": 7}]}, "n": 12, "ok": True}
    assert dig(s, "a.b.0") == 1.23456
    assert dig(s, "a.b.1.c") == 7
    assert fmt(dig(s, "a.b.0"), ".2f") == "1.23"
    assert fmt(dig(s, "ok"), None) == "yes"
    assert tex_escape("50% & more_") == "50\\% \\& more\\_"


def test_run_unit_is_deterministic():
    import project

    st = {"study": {"seed": 1}}
    a = project.run_unit({"n": 1000, "seed": 3}, st, None)
    b = project.run_unit({"n": 1000, "seed": 3}, st, None)
    assert a == b and 2.5 < a["pi_hat"] < 3.8


def test_unit_path_is_deterministic():
    from rlab import config

    with tempfile.TemporaryDirectory() as d:
        os.environ["RLAB_SCRATCH"] = d
        p = config.Paths.resolve()
        assert config.unit_path(p, {"group": "g", "key": "k"}) == Path(d) / "results" / "units" / "g" / "k.json"
    os.environ.pop("RLAB_SCRATCH")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
