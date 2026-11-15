#!/bin/bash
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
#SBATCH --export=NIL

# One reviewed Mbpp/4 A/B pilot; submit with the prepared run_id as --job-name.
set -euo pipefail
umask 077
source_root=${1:?Verified source checkout required}
input_dir=${2:?Prepared public inputs required}
inference_python=${3:?Installed inference interpreter required}
mode=${4:-initial}
args=()
case "$mode" in
    initial) ;;
    continuation) args+=(--continuation) ;;
    development) args+=(--development) ;;
    *) printf 'Unknown pilot mode\n' >&2; exit 1 ;;
esac
[[ -d "$source_root" && -O "$source_root" && ! -L "$source_root" ]]
[[ $source_root == /home/hice1/fbrunner3/python-test-anchoring/* && $source_root == "$(cd -- "$source_root" && pwd -P)" ]]
[[ $inference_python == /home/hice1/fbrunner3/python-test-anchoring/setup-*/inference/bin/python ]]
export PATH="$(dirname "$inference_python"):/opt/slurm/current/bin:/usr/bin:/bin"
export LC_ALL=C TZ=UTC PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
unset PYTHONPATH PYTHONHOME
mkdir -- "$source_root/runtime-home"
export HOME="$source_root/runtime-home"
cd -- "$source_root"
exec "$inference_python" -s -m scripts.pilot.one_task run --root "$source_root" --inputs "$input_dir" "${args[@]}"
