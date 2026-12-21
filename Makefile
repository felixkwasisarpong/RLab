# rlab: Slurm-native research pipeline. `make help` lists targets.
# cluster.env is read by the shell inside each recipe (never parsed by Make). Every recipe
# starts with $(LOAD). Groups and their placement (cpu|gpu|egress|local) come from the
# project's unit specs, so nothing here is project-specific.
ifeq ($(filter oneshell,$(.FEATURES)),)
$(error This Makefile needs GNU Make 4 or newer. macOS ships 3.81: run "brew install make" and use "gmake" instead of "make")
endif
SHELL := /bin/bash
.ONESHELL:
.SHELLFLAGS := -eu -o pipefail -c
.DEFAULT_GOAL := help
ROOT := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
VENV ?= $(HOME)/.venvs/rlab
PYTHON ?= python3
PY := $(shell [ -x "$(VENV)/bin/python" ] && echo "$(VENV)/bin/python" || echo $(PYTHON))

define LOAD
cd "$(ROOT)"; export RLAB_ROOT="$(ROOT)"
[ -f cluster.env ] && source cluster.env || true
export RLAB_SCRATCH="$${SCRATCH:-$(ROOT)/runs}" UNITS_PER_CHUNK="$${UNITS_PER_CHUNK:-40}" UNIT_CONCURRENCY="$${UNIT_CONCURRENCY:-1}"
export WANDB_DIR="$$RLAB_SCRATCH/wandb"; mkdir -p "$$WANDB_DIR" logs
[ -f "$$HOME/.config/rlab/keys.env" ] && { set -a; source "$$HOME/.config/rlab/keys.env"; set +a; } || true
ACCT=""; [ -n "$${SLURM_ACCOUNT:-}" ] && ACCT="--account=$$SLURM_ACCOUNT"
MAIL=""; [ -n "$${MAIL_USER:-}" ] && MAIL="--mail-type=END,FAIL --mail-user=$$MAIL_USER"
groups() { ls "$$RLAB_SCRATCH/results/chunks" 2>/dev/null | sed 's/\.json$$//' || true; }
where() { $(PY) -c "import json; c=json.load(open('$$RLAB_SCRATCH/results/chunks/$$1.json')); print(c[0][0].get('where','cpu') if c and c[0] else 'cpu')"; }
nchunks() { $(PY) -c "import json; print(len(json.load(open('$$RLAB_SCRATCH/results/chunks/$$1.json'))))"; }
record_job() { printf '%s\n' "$$1" | tee -a .jobids; [ -z "$${RLAB_JOBIDS:-}" ] || printf '%s\n' "$$1" >> "$$RLAB_JOBIDS"; }
endef

help: ## list targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-12s\033[0m %s\n",$$1,$$2}'

env: ## venv with pinned requirements
	@$(PYTHON) -c 'import sys; sys.exit("rlab needs Python 3.11 or newer; set PYTHON=python3.12 (or another installed version)") if sys.version_info < (3, 11) else None'
	$(PYTHON) -m venv "$(VENV)" && "$(VENV)/bin/python" -m pip install -q -U pip && "$(VENV)/bin/python" -m pip install -q -r requirements.txt && echo "venv ready: $(VENV)"

container: ## build apptainer/rlab.sif
	apptainer build apptainer/rlab.sif apptainer/rlab.def

generate: ## [CPU job] project.generate()
	$(LOAD)
	jid=$$(sbatch $$ACCT $$MAIL -p "$$CPU_PARTITION" --parsable --export=ALL,STAGE=generate slurm/stage.sbatch); record_job "generate - $$jid"

generate-wait: ## [CPU job] generate inputs and wait for success (used by make all)
	$(LOAD)
	jid=$$(sbatch --wait $$ACCT $$MAIL -p "$$CPU_PARTITION" --parsable --export=ALL,STAGE=generate slurm/stage.sbatch); record_job "generate - $$jid"

generate-local: ## project.generate() here
	$(LOAD)
	$(PY) -c "from rlab import config; config.project().generate(config.study(), config.Paths.resolve())"

plan: ## manifest + chunks of pending units
	$(LOAD)
	$(PY) -m rlab.plan --pending

serve: plan ## [GPU jobs] one server per gpu-tagged group (project.serve_command)
	$(LOAD)
	for g in $$(groups); do
	  [ "$$(where $$g)" = gpu ] || continue
	  jid=$$(sbatch $$ACCT $$MAIL -p "$$GPU_PARTITION" --gres="$$GPU_GRES" --time="$$SERVE_WALLTIME" --parsable --export=ALL,GROUP=$$g slurm/serve.sbatch)
	  record_job "serve $$g $$jid"
	done

run: plan ## [array jobs] every pending unit; gpu groups chained to their server; egress groups on EGRESS_PARTITION
	$(LOAD)
	for g in $$(groups); do
	  n=$$(nchunks $$g); [ "$$n" -gt 0 ] || continue
	  w=$$(where $$g); dep=""; part="$$CPU_PARTITION"
	  case "$$w" in
	    gpu) sj=$$(grep "^serve $$g " "$${RLAB_JOBIDS:-.jobids}" 2>/dev/null | tail -1 | awk '{print $$3}' || true); [ -n "$$sj" ] && dep="--dependency=after:$$sj" ;;
	    egress) part="$$EGRESS_PARTITION" ;;
	    local) echo "run $$g: local group, use 'make run-local GROUP=$$g'"; continue ;;
	  esac
	  if [ "$$w" = egress ] && [ "$$part" = login ]; then
	    echo "run $$g: $$n chunks on the login node (waiting; logs/run-$$g-local.out)"
	    WANDB_MODE="$${WANDB_MODE:-offline}" $(PY) -m rlab.run --group "$$g" --all --concurrency "$$UNIT_CONCURRENCY" 2>&1 | tee "logs/run-$$g-local.out"
	    continue
	  fi
	  max=$${MAX_ARRAY:-200}; [[ "$$max" =~ ^[1-9][0-9]*$$ ]] || { echo "MAX_ARRAY must be a positive integer" >&2; exit 1; }
	  offset=0
	  while [ "$$offset" -lt "$$n" ]; do
	    count=$$max; remaining=$$(( n - offset ))
	    if [ "$$remaining" -lt "$$count" ]; then count=$$remaining; fi
	    last=$$(( count - 1 ))
	    jid=$$(sbatch $$ACCT $$MAIL -p "$$part" --time="$$RUN_WALLTIME" $$dep --parsable --export=ALL,GROUP=$$g,CHUNK_OFFSET=$$offset --array=0-$$last slurm/run.sbatch)
	    record_job "run $$g $$jid (chunks $$offset-$$(( offset + last )) of $$n)"
	    offset=$$(( offset + count ))
	  done
	done

run-local: ## one group on this machine: make run-local GROUP=<name>
	$(LOAD)
	$(PY) -m rlab.plan --pending --only "$(GROUP)" && $(PY) -m rlab.run --group "$(GROUP)" --all --concurrency "$$UNIT_CONCURRENCY"

collect: ## units -> results/units.jsonl (local)
	$(LOAD)
	$(PY) -m rlab.collect

analyze: ## [CPU job] collect + frozen analyze + figures + paper, after every run job
	$(LOAD)
	dep=$$(grep '^run ' "$${RLAB_JOBIDS:-.jobids}" 2>/dev/null | awk '{print $$3}' | paste -sd: - || true)
	jid=$$(sbatch $$ACCT $$MAIL -p "$$CPU_PARTITION" --parsable $${dep:+--dependency=afterany:$$dep} --export=ALL,STAGE="collect analyze figures paper" slurm/stage.sbatch); record_job "analyze - $$jid"

analyze-local: ## collect + frozen analyze here
	$(LOAD)
	$(PY) -m rlab.collect && $(PY) -m rlab.analyze

figures: ## project.figures(stats)
	$(LOAD)
	$(PY) -m rlab.figures

paper: ## claims.toml -> generated tex + ARTIFACT.md, then latexmk if present
	$(LOAD)
	$(PY) -m rlab.paper
	if command -v latexmk >/dev/null 2>&1 && [ -f paper/main.tex ]; then (cd paper && latexmk -pdf -interaction=nonstopmode -quiet main.tex >/dev/null && echo "paper/main.pdf built"); else echo "latexmk not found; generated tex is in paper/generated"; fi

artifact: ## zip code + data + units + results + figures with hashes
	$(LOAD)
	$(PY) -m rlab.artifact

sync: ## upload offline W&B runs (run where there is internet)
	$(LOAD)
	WANDB_MODE=online $(PY) -m wandb sync --sync-all --include-offline "$$WANDB_DIR" 2>&1 | tail -20

sync-loop: ## keep syncing every 10 min (nohup on the login node)
	$(LOAD)
	while true; do WANDB_MODE=online $(PY) -m wandb sync --sync-all --include-offline "$$WANDB_DIR" >/dev/null 2>&1 || true; sleep 600; done

status: ## progress by group, from disk
	$(LOAD)
	$(PY) -m rlab.status

watch: ## progress every 60 s
	$(LOAD)
	$(PY) -m rlab.status --watch 60

all: ## generate inputs, then submit serve, run, and analyze jobs
	jobids=$$(mktemp .jobids.XXXXXX)
	trap 'rm -f "$$jobids"' EXIT
	export RLAB_JOBIDS="$$jobids"
	$(MAKE) generate-wait
	$(MAKE) serve
	$(MAKE) run
	$(MAKE) analyze
	@echo "submitted; job ids in .jobids; 'make watch' to follow"

smoke: ## whole pipeline locally; optionally restrict groups or dev units in study.toml
	cd "$(ROOT)"; export RLAB_ROOT="$(ROOT)" RLAB_SCRATCH="$(ROOT)/.smoke" RLAB_INCLUDE_DEV=1 UNIT_CONCURRENCY=4
	export WANDB_MODE="$${WANDB_MODE:-offline}" WANDB_DIR="$(ROOT)/.smoke/wandb" WANDB_SILENT=true
	rm -rf "$(ROOT)/.smoke" paper/generated; mkdir -p "$$WANDB_DIR"
	$(PY) -c "from rlab import config; config.project().generate(config.study(), config.Paths.resolve())"
	sg=$$($(PY) -c "from rlab import config; u=config.study().get('units',{}); print(' '.join(u.get('smoke_groups',[])))")
	dv=$$($(PY) -c "from rlab import config; u=config.study().get('units',{}); print('--dev-only' if u.get('smoke_dev_only') else '')")
	$(PY) -m rlab.plan --chunk 10 $$dv $${sg:+--only $$sg}
	for g in $$(ls .smoke/results/chunks | sed 's/\.json$$//'); do $(PY) -m rlab.run --group $$g --all --concurrency 4; done
	$(PY) -m rlab.collect
	$(PY) -m rlab.analyze
	$(PY) -m rlab.figures
	$(PY) -m rlab.paper
	if command -v latexmk >/dev/null 2>&1 && [ -f paper/main.tex ]; then (cd paper && latexmk -pdf -interaction=nonstopmode -quiet main.tex >/dev/null && echo "paper/main.pdf built"); fi
	$(PY) -m rlab.status
	$(PY) -m rlab.artifact --name smoke-artifact --no-units
	echo "SMOKE OK"

clean-smoke: ## remove smoke outputs
	rm -rf "$(ROOT)/.smoke" artifact/smoke-artifact.zip paper/generated paper/main.pdf

test: ## unit tests
	$(PY) -m pytest -q tests 2>/dev/null || $(PY) tests/test_template.py

.PHONY: help env container generate generate-wait generate-local plan serve run run-local collect analyze analyze-local figures paper artifact sync sync-loop status watch all smoke clean-smoke test

# ---------------------------------------------------------------------------------------
# Remote: run from your laptop. Git is the transport; nothing is copied by hand.
# Needs deploy.env (see deploy.env.example) and an ssh alias that reaches the cluster.
define RLOAD
cd "$(ROOT)"; [ -f deploy.env ] || { echo "no deploy.env; cp deploy.env.example deploy.env and edit"; exit 1; }
source deploy.env; : "$${HPC_HOST:?}" "$${HPC_DIR:?}" "$${HPC_CLUSTER:?}"
REMOTE_URL=$$(git remote get-url "$${GIT_REMOTE:-origin}" 2>/dev/null || echo "")
endef

push: ## commit nothing, just push the current branch
	$(RLOAD)
	git push "$${GIT_REMOTE:-origin}" "$${GIT_BRANCH:-main}"

bootstrap-remote: ## first time on a cluster: clone, pick clusters/<name>.env, make env
	$(RLOAD)
	ssh "$$HPC_HOST" "set -e; if [ ! -d $$HPC_DIR/.git ]; then git clone -b $${GIT_BRANCH:-main} '$$REMOTE_URL' $$HPC_DIR; fi; cd $$HPC_DIR; ln -sf clusters/$$HPC_CLUSTER.env cluster.env; source cluster.env; module load \$$MODULES >/dev/null 2>&1 || true; make env; mkdir -p ~/.config/rlab; [ -f ~/.config/rlab/keys.env ] || { cp keys.env.example ~/.config/rlab/keys.env; chmod 600 ~/.config/rlab/keys.env; echo 'EDIT ~/.config/rlab/keys.env on the cluster'; }; make smoke | tail -3"

deploy: push ## push, then on the cluster: git pull && make all
	$(RLOAD)
	ssh "$$HPC_HOST" "set -e; cd $$HPC_DIR; git pull --ff-only; ln -sf clusters/$$HPC_CLUSTER.env cluster.env; make all"

deploy-run: push ## push, then only resubmit pending units (after a failure)
	$(RLOAD)
	ssh "$$HPC_HOST" "set -e; cd $$HPC_DIR; git pull --ff-only; make run"

remote-status: ## make status on the cluster, plus the queue
	$(RLOAD)
	ssh "$$HPC_HOST" "cd $$HPC_DIR && make status && (squeue -u \$$USER -o '%.10i %.12j %.8T %.10M %.6D %R' 2>/dev/null | head -20 || true)"

remote-sync: ## upload the cluster's offline W&B runs from its login node
	$(RLOAD)
	ssh "$$HPC_HOST" "cd $$HPC_DIR && make sync"

remote-logs: ## last lines of the newest job logs on the cluster
	$(RLOAD)
	ssh "$$HPC_HOST" "cd $$HPC_DIR && ls -t logs | head -5 | while read f; do echo \"== \$$f\"; tail -5 logs/\$$f; done"

fetch: ## pull frozen results + figures back to runs/remote so `make paper` works here
	$(RLOAD)
	source "clusters/$$HPC_CLUSTER.env"; RS=$$(ssh "$$HPC_HOST" "echo $$SCRATCH")
	mkdir -p runs/remote/results paper/fig
	rsync -az "$$HPC_HOST:$$RS/results/*.json*" runs/remote/results/ 2>/dev/null || true
	rsync -az "$$HPC_HOST:$$HPC_DIR/paper/fig/" paper/fig/ 2>/dev/null || true
	echo "fetched to runs/remote; build the paper with: RLAB_SCRATCH=\$$PWD/runs/remote make paper"

.PHONY: push bootstrap-remote deploy deploy-run remote-status remote-sync remote-logs fetch
