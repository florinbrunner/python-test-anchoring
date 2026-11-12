#!/bin/bash
#SBATCH --job-name=team18-pilot-183004000001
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
#SBATCH --hold
#SBATCH --export=NIL
#SBATCH --output=/home/hice1/fbrunner3/python-test-anchoring/logs/pilot-%j.out
#SBATCH --error=/home/hice1/fbrunner3/python-test-anchoring/logs/pilot-%j.err

# Preparation only. Submission/release require the reviewed run manifest.
# A held submission creates no GPU allocation until the lead releases that exact job.
set -euo pipefail
umask 077
unset PYTHONPATH PYTHONHOME
export PATH=/usr/bin:/bin
inference_python=${1:?Pass the actual frozen inference environment interpreter}
[[ $inference_python == /home/hice1/fbrunner3/python-test-anchoring/setup-*/inference/bin/python ]]
# Scope inference tools (including ninja) to this process and its children.
export PATH="${inference_python%/*}:/opt/slurm/current/bin:/usr/bin:/bin"
cd /home/hice1/fbrunner3/python-test-anchoring/checkouts/pilot-home-v1
exec "$inference_python" -s \
  -m scripts.slurm.pilot run \
  --root /home/hice1/fbrunner3/python-test-anchoring/checkouts/pilot-home-v1
