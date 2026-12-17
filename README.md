# rlab

A research template, not a framework. You clone it per project, implement four functions,
and inherit everything that is the same in every study: Slurm arrays with resumable per-unit
outputs, W&B tracking that works on nodes without internet, a frozen analysis, paper tables
bound to the statistics, and artifact packaging.

It is framework-agnostic because it never touches a tensor: a unit of work can be a Monte
Carlo draw (the included hello-world), one LLM episode, one training run, one image.

## The contract (`project/__init__.py`)

```python
def generate(study, paths): ...            # make inputs under paths.data
def units(study, paths): ...               # yield {"group": ..., "key": ..., ...}  (+ dev, where)
def run_unit(spec, study, paths): ...      # one unit -> JSON-serialisable dict; raise on failure
def analyze(units, study, paths): ...      # -> dict, frozen as results/stats.json
# optional: figures, collect, track_unit, status_metric, serve_command
```

`group` is what progress is reported by (a model, a dataset, a seed family); `key` is unique
within it. `where` places a group: `cpu` (default), `gpu` (served by `serve_command` in a GPU
job; units wait for its endpoint), `egress` (needs internet: runs on `EGRESS_PARTITION`), or
`local` (your laptop, `make run-local`).

## Pipeline

```
make generate   project.generate()                         [CPU job]
make plan       expand units() into a manifest and chunks  (pending only)
make serve      one long-lived process per gpu group       [GPU jobs]
make run        every pending unit as Slurm arrays         [array jobs]
make collect    units -> results/units.jsonl
make analyze    collect + frozen stats.json + figures + paper [CPU job, after run]
make paper      claims.toml -> generated tex + docs/ARTIFACT.md, latexmk if present
make artifact   zip with MANIFEST.json and SHA256SUMS
make status     progress by group from disk; make watch repeats it
make sync       upload W&B offline runs from a host with internet
make smoke      whole pipeline locally on the dev set, no Slurm
```

`make all` submits generate → serve → run → analyze as a dependency chain. Rerun `make run`
after any failure: only missing units are submitted.

## Start a project

```bash
python -m rlab.new_project ../my-study --name my-study
cd ../my-study
# edit project/__init__.py, configs/study.toml, claims.toml, paper/main.tex
cp cluster.env.example cluster.env; mkdir -p ~/.config/rlab && cp keys.env.example ~/.config/rlab/keys.env
make env && make smoke
```

## The paper end

`claims.toml` lists every number the paper states, each with a dotted path into
`results/stats.json`, a format and the command that reproduces it. `make paper` writes
`paper/generated/claims.tex` (one `\newcommand` per claim), one `table_<id>.tex` per table, and
`docs/ARTIFACT.md` (the claims-to-commands appendix artifact committees ask for), and refuses to
build if any path is missing. The rule: no literal result numbers in the tex, ever.

## Pre-registration and freezing

`results/stats.json` is written once. Changing a locked parameter, or re-running the analysis,
requires a dated row in the study's deviations log first (`/deviation` skill). That is what
makes a pre-registration mean something after the fact.

## Layout

```
rlab/        generic layer (config, plan, run, collect, analyze, figures, paper, artifact, status, tracking, stats)
project/     the four functions (hello-world: Monte Carlo pi)
configs/     study.toml (rlab sections + your own)
slurm/       stage / serve / run sbatch templates, all reading cluster.env
paper/       main.tex, generated/, fig/
claims.toml  numbers in the paper -> paths in stats.json
tests/       template tests; `make test`
```

## Links

Add your tracker, pre-registration and W&B project here.

## Running on a cluster without copying anything

Git is the transport. Once per cluster:

```bash
cp deploy.env.example deploy.env       # ssh alias, remote dir, which clusters/<name>.env to use
git remote add origin <your private repo>; git push -u origin main
make bootstrap-remote                   # clone on the cluster, link cluster.env, make env, make smoke
# then put API keys in ~/.config/rlab/keys.env on the cluster (once)
```

Every run after that is one command from your laptop:

```bash
make deploy          # push; on the cluster: git pull && make all   (the whole Slurm chain)
make remote-status   # progress by group + your queue
make remote-sync     # push the cluster's offline W&B runs to wandb.ai
make fetch           # bring results/stats.json and figures back; RLAB_SCRATCH=$PWD/runs/remote make paper
```

How the running jobs talk back: W&B (one run per chunk, running metrics via
`track_unit`, the frozen summary from `analysis`), `make remote-status` (reads the results
directory, no scheduler needed), and `make fetch` for the numbers the paper binds to.

`clusters/<name>.env` is the committed, secret-free cluster configuration; the remote gets it
as a symlink, so you never edit files on the cluster.
