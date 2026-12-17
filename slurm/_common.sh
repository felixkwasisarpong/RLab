#!/usr/bin/env bash
# Sourced by every sbatch script: loads cluster.env and keys, modules or container, W&B offline.
set -euo pipefail
RLAB_ROOT="${RLAB_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
export RLAB_ROOT
# shellcheck disable=SC1091
source "$RLAB_ROOT/cluster.env"
export RLAB_SCRATCH="${SCRATCH}"
export HF_HOME UNITS_PER_CHUNK UNIT_CONCURRENCY
mkdir -p "$RLAB_SCRATCH"/{data,results,endpoints,logs,wandb}
[ -f "$HOME/.config/rlab/keys.env" ] && { set -a; source "$HOME/.config/rlab/keys.env"; set +a; }
if [ -n "${MODULES:-}" ]; then module purge >/dev/null 2>&1 || true; module load $MODULES; fi
if [ "${USE_CONTAINER:-0}" = "1" ]; then
  PY="apptainer exec --nv --bind $RLAB_ROOT,$RLAB_SCRATCH $RLAB_ROOT/apptainer/rlab.sif python"
else
  # shellcheck disable=SC1091
  source "$VENV/bin/activate"; PY="python"
fi
export PY
export WANDB_DIR="$RLAB_SCRATCH/wandb" WANDB_MODE="${WANDB_MODE:-offline}" WANDB_SILENT=true WANDB_CONSOLE=off
cd "$RLAB_ROOT"
echo "[rlab] $(date -Is) host=$(hostname) job=${SLURM_JOB_ID:-local} task=${SLURM_ARRAY_TASK_ID:-} root=$RLAB_ROOT scratch=$RLAB_SCRATCH"
