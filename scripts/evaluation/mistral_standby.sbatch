#!/bin/bash
#SBATCH --job-name=team18-mistral-standby
#SBATCH --account=coc
#SBATCH --qos=coc-ice
#SBATCH --partition=coc-gpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32768M
#SBATCH --gres=gpu:a100:1
#SBATCH --time=04:00:00
#SBATCH --no-requeue
#SBATCH --export=NIL
#SBATCH --output=/home/hice1/fbrunner3/python-test-anchoring/logs/mistral-standby-%j.out
#SBATCH --error=/home/hice1/fbrunner3/python-test-anchoring/logs/mistral-standby-%j.err

set -euo pipefail
umask 077
unset PYTHONPATH PYTHONHOME
export PATH=/opt/slurm/current/bin:/usr/bin:/bin TZ=UTC LC_ALL=C SLURM_TIME_FORMAT=standard
inference_python=${1:?Pass the frozen course inference interpreter}
evaluation_checkout=${2:?Pass the reviewed standby checkout}
[[ $inference_python == /home/hice1/fbrunner3/python-test-anchoring/setup-*/inference/bin/python ]]
[[ $evaluation_checkout == /home/hice1/fbrunner3/python-test-anchoring/checkouts/evaluation-team18-mistral-mbpp-ab-20261130-standby ]]
export PATH="${inference_python%/*}:$PATH"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
export VLLM_NO_USAGE_STATS=1 DO_NOT_TRACK=1
cd "$evaluation_checkout"
exec "$inference_python" -s -B -m scripts.evaluation.run_mistral_standby --root "$evaluation_checkout"
