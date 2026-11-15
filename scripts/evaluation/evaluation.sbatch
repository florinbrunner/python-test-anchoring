#!/bin/bash
#SBATCH --job-name=team18-evaluation
#SBATCH --account=coc
#SBATCH --qos=coc-ice
#SBATCH --partition=coc-gpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32768M
#SBATCH --gres=gpu:a100:1
#SBATCH --time=01:00:00
#SBATCH --no-requeue
#SBATCH --dependency=singleton
#SBATCH --export=NIL
#SBATCH --output=/home/hice1/fbrunner3/python-test-anchoring/logs/evaluation-%j.out
#SBATCH --error=/home/hice1/fbrunner3/python-test-anchoring/logs/evaluation-%j.err

# Preparation only. Version 2 requires frozen preauthorization before submission.
# For a version-1 exact-ID record, submit with sbatch --hold and bind before release.
set -euo pipefail
umask 077
unset PYTHONPATH PYTHONHOME
export PATH=/opt/slurm/current/bin:/usr/bin:/bin
inference_python=${1:?Pass the frozen course inference interpreter}
evaluation_checkout=${2:?Pass the reviewed course evaluation checkout}
[[ $inference_python == /home/hice1/fbrunner3/python-test-anchoring/setup-*/inference/bin/python ]]
[[ $evaluation_checkout == /home/hice1/fbrunner3/python-test-anchoring/checkouts/evaluation-* ]]
export PATH="${inference_python%/*}:$PATH"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
export VLLM_NO_USAGE_STATS=1 DO_NOT_TRACK=1
printf 'Evaluation job: %s cluster: %s checkout: %s\n' "$SLURM_JOB_ID" "$SLURM_CLUSTER_NAME" "$evaluation_checkout"
scontrol --clusters "$SLURM_CLUSTER_NAME" --oneliner show job "$SLURM_JOB_ID"
cd "$evaluation_checkout"
exec "$inference_python" -s -m scripts.evaluation.run run --root "$evaluation_checkout"
