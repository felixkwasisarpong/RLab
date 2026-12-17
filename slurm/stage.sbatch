#!/usr/bin/env bash
# One CPU job for a pipeline stage. Usage: sbatch --export=ALL,STAGE=generate slurm/stage.sbatch
# STAGE: generate | collect | analyze | figures | paper   (several: STAGE="collect analyze figures")
#SBATCH --job-name=rlab-stage
#SBATCH --nodes=1 --ntasks=1 --cpus-per-task=4 --mem=8G --time=01:00:00
#SBATCH --output=logs/%x-%j.out
source "$(dirname "$0")/_common.sh"
: "${STAGE:?set STAGE}"
for s in $STAGE; do
  case "$s" in
    generate) $PY -c "from rlab import config; config.project().generate(config.study(), config.Paths.resolve())" ;;
    analyze)  $PY -m rlab.analyze ${FORCE:+--force} ;;
    *)        $PY -m rlab.$s ;;
  esac
done
