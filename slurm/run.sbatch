#!/usr/bin/env bash
# Unit array for one group. Usage: sbatch --export=ALL,GROUP=g --array=0-$((N-1)) slurm/run.sbatch
#SBATCH --job-name=rlab-run
#SBATCH --nodes=1 --ntasks=1 --cpus-per-task=2 --mem=4G
#SBATCH --output=logs/%x-%A_%a.out
source "$(dirname "$0")/_common.sh"
: "${GROUP:?set GROUP}"
CHUNK=$(( ${CHUNK_OFFSET:-0} + SLURM_ARRAY_TASK_ID ))
$PY -m rlab.run --group "$GROUP" --chunk "$CHUNK" --concurrency "${UNIT_CONCURRENCY:-1}"
