"""Package the artifact: code, configs, claims, paper sources + generated tables, figures,
results, and (unless --no-units) every raw unit, with MANIFEST.json and SHA256SUMS."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import zipfile
from datetime import datetime, timezone

from rlab import config
from rlab.tracking import Tracker

CODE_DIRS = ["rlab", "project", "configs", "slurm", "apptainer", "tests", "docs"]
CODE_FILES = ["README.md", "Makefile", "requirements.txt", "cluster.env.example", "keys.env.example", "claims.toml", "LICENSE"]


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git_commit(root):
    try:
        return subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:
        return "unknown"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default=None)
    ap.add_argument("--no-units", action="store_true")
    args = ap.parse_args()
    st, paths = config.study(), config.Paths.resolve()
    name = args.name or f"{st['study']['name']}-artifact"
    root = paths.root
    extra_dirs = st.get("artifact", {}).get("code_dirs", [])
    files = []
    for d in CODE_DIRS + extra_dirs:
        if (root / d).exists():
            files += [p for p in (root / d).rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"]
    files += [root / f for f in CODE_FILES if (root / f).exists()]
    files += [p for p in (paths.paper).rglob("*") if p.is_file() and p.suffix in (".tex", ".bib", ".cls", ".sty", ".md") and "fig" not in p.parts]
    data = [p for p in paths.data.rglob("*") if p.is_file()] + list(paths.results.glob("*.json*")) + list(paths.figures.glob("*"))
    if not args.no_units:
        data += list(paths.units.rglob("*.json"))
    manifest = {"name": name, "built_at": datetime.now(timezone.utc).isoformat(), "git_commit": git_commit(root),
                "config_sha256": {p.name: sha256(p) for p in (root / "configs").glob("*.toml")},
                "claims_sha256": sha256(root / "claims.toml") if (root / "claims.toml").exists() else None,
                "counts": {"code_files": len(files), "data_files": len(data)}}
    out = paths.artifact / f"{name}.zip"
    sums = []
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in files:
            rel = p.relative_to(root)
            z.write(p, f"{name}/{rel}")
            sums.append((sha256(p), str(rel)))
        for p in data:
            rel = p.relative_to(paths.scratch) if paths.scratch in p.parents else p.relative_to(root)
            z.write(p, f"{name}/{rel}")
            sums.append((sha256(p), str(rel)))
        z.writestr(f"{name}/MANIFEST.json", json.dumps(manifest, indent=1))
        z.writestr(f"{name}/SHA256SUMS", "".join(f"{h}  {n}\n" for h, n in sums))
    print(f"wrote {out} ({out.stat().st_size / 1e6:.1f} MB); sha256 {sha256(out)}")
    tr = Tracker(st).start(name=name, group="analysis", job_type="artifact", config=manifest)
    tr.artifact(out, name, "artifact")
    tr.finish()


if __name__ == "__main__":
    main()
