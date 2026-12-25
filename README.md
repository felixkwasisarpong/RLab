# rlab

A research template, not a framework. You clone it per project, implement four functions,
and inherit everything that is the same in every study: Slurm arrays with resumable per-unit
outputs, W&B tracking that works on nodes without internet, a frozen analysis, paper tables
bound to the statistics, and artifact packaging.

It is framework-agnostic because it never touches a tensor: a unit of work can be a Monte
Carlo draw (the included hello-world), one LLM episode, one training run, one image.

## Requirements

- Python 3.11 or newer and GNU Make 4 or newer. On macOS, install a current Python and
  GNU Make, then use `gmake` in place of `make`. Use `PYTHON=python3.12` (or the name of
  your installed Python) with `make env` if `python3` is older than 3.11.
- The local smoke run needs no Slurm account, cluster configuration, or API keys.
- Cluster runs need Slurm and a configured `cluster.env`. Remote commands also need Git,
  SSH, and `rsync`. `latexmk` is optional for the PDF; Apptainer is optional for containers.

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
make smoke      whole pipeline locally, no Slurm (optionally restrict groups or dev units)
```

`make all` waits for the Slurm generation job to finish successfully, then plans units and
submits serve → run → analyze jobs. Analysis runs after the submitted array jobs finish and
records failed units as exclusions. `make generate` alone submits a job without waiting;
run `make plan` only after its inputs exist. Rerun `make run` after a unit failure: only
missing units are submitted.

If a group needs more than `MAX_ARRAY` tasks, `make run` submits multiple arrays, each
with at most that many tasks. Set `MAX_ARRAY` within your cluster's array-task limit.
When `EGRESS_PARTITION=login`, `make run` processes egress groups in the foreground and
returns after they finish. This lets `make all` submit analysis with those outputs present.
Set an egress partition to schedule these groups through Slurm instead.

## Start a project

```bash
python -m rlab.new_project ../my-study --name my-study
cd ../my-study
# edit project/__init__.py, configs/study.toml, claims.toml, paper/main.tex
make env && make smoke
```

Use Python 3.11+ for `rlab.new_project` as well. For example, on macOS with Python 3.12
and GNU Make installed, use `python3.12 -m rlab.new_project ...` and then
`gmake PYTHON=python3.12 env && gmake smoke` in the new project. `make env` creates a
virtual environment at `~/.venvs/rlab` by default; set `VENV` to use another path.

The smoke run starts from a clean `.smoke/` directory each time. Check
`.smoke/results/stats.json` and `.smoke/results/units.jsonl` for results, `paper/fig/` for
figures, `paper/generated/` for tables, and `artifact/smoke-artifact.zip` for the package.
Set `units.smoke_groups` or `units.smoke_dev_only` in `configs/study.toml` to limit the
smoke run; the included study runs all units, including its dev units.

Before a cluster run, copy `cluster.env.example` to `cluster.env` and set the partitions,
account, modules, and scratch path for your site. Put any API keys in
`~/.config/rlab/keys.env` using `keys.env.example` as a guide; keep them out of Git.

## The paper end

`claims.toml` lists every number the paper states, each with a dotted path into
`results/stats.json`, a format and the command that reproduces it. `make paper` writes
`paper/generated/claims.tex` (one `\newcommand` per claim), one `table_<id>.tex` per table, and
`docs/ARTIFACT.md` (the claims-to-commands appendix artifact committees ask for), and refuses to
build if any path is missing. The rule: no literal result numbers in the tex, ever.

## Pre-registration and freezing

With `analysis.freeze = true`, `results/stats.json` is written once. The analysis command
refuses to overwrite it unless you run `python -m rlab.analyze --force`. Before changing a
pre-registered parameter or forcing a new analysis, record the change in
[`docs/DEVIATIONS.md`](docs/DEVIATIONS.md) and link your study's pre-registration there.
This is a documented research procedure; the code does not verify log entries or lock
configuration values.

## Layout

```
rlab/        generic layer (config, plan, run, collect, analyze, figures, paper, artifact, status, tracking, stats)
project/     the four functions (hello-world: Monte Carlo pi)
configs/     study.toml (rlab sections + your own)
slurm/       stage / serve / run sbatch templates, all reading cluster.env
paper/       main.tex, generated/, fig/
claims.toml  numbers in the paper -> paths in stats.json
tests/       template tests; `make test`
docs/        artifact appendix and deviations log
```

## Links

For each new study, add links to its issue tracker, pre-registration, W&B project, and
published artifact here.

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
