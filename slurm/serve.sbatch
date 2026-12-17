#!/usr/bin/env bash
# A long-lived GPU process for one group (vLLM, a simulator), from the project's serve_command().
# Usage: sbatch --export=ALL,GROUP=open1 slurm/serve.sbatch
# Writes endpoints/<group>.json when the health URL answers; unit jobs poll for it.
#SBATCH --job-name=rlab-serve
#SBATCH --nodes=1 --ntasks=1 --cpus-per-task=8 --mem=64G
#SBATCH --output=logs/%x-%j.out
source "$(dirname "$0")/_common.sh"
: "${GROUP:?set GROUP}"
PORT=$((20000 + RANDOM % 20000)); HOSTIP=$(hostname -i | awk '{print $1}')
export RLAB_SERVE_PORT="$PORT"
CMD=$($PY -c "from rlab import config; import shlex; print(' '.join(shlex.quote(a) for a in config.project().serve_command('$GROUP', config.study())))")
HEALTH=$($PY -c "from rlab import config; p=config.project(); print(getattr(p,'SERVE_HEALTH','/v1/models'))")
rm -f "$RLAB_SCRATCH/endpoints/$GROUP.json"
echo "[rlab] serving $GROUP: $CMD"
bash -c "$CMD" > "logs/serve-$GROUP-$SLURM_JOB_ID.log" 2>&1 &
SPID=$!
for i in $(seq 1 120); do
  if curl -sf "http://127.0.0.1:$PORT$HEALTH" >/dev/null 2>&1; then
    echo "{\"base_url\": \"http://$HOSTIP:$PORT\", \"job\": \"$SLURM_JOB_ID\", \"group\": \"$GROUP\"}" > "$RLAB_SCRATCH/endpoints/$GROUP.json"
    echo "[rlab] endpoint ready http://$HOSTIP:$PORT"; break
  fi
  sleep 10
done
[ -f "$RLAB_SCRATCH/endpoints/$GROUP.json" ] || { echo "[rlab] server failed to start"; kill $SPID; exit 1; }
trap 'rm -f "$RLAB_SCRATCH/endpoints/$GROUP.json"; kill $SPID' EXIT
wait $SPID
