#!/bin/bash
#SBATCH --job-name=team18-cpu-setup
#SBATCH --account=coc
#SBATCH --partition=coc-cpu
#SBATCH --qos=coc-ice
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=8192M
#SBATCH --time=00:30:00
#SBATCH --no-requeue
#SBATCH --export=NIL

# Usage: sbatch --output=LOG --error=ERR install.sbatch SOURCE FRESH_PREFIX
# Trusted package setup only; this never imports a model or executes generated code.
set -euo pipefail
umask 077
export PATH=/usr/bin:/bin
export LC_ALL=C
export TZ=UTC
unset PYTHONPATH PYTHONHOME
: "${SLURM_JOB_ID:?Submit this script with sbatch}"
source_root=$(cd -- "${1:?Verified source bundle required}" && pwd -P)
attempt=${2:?Fresh course-owned prefix required}
course=/home/hice1/fbrunner3/python-test-anchoring
base_python=/storage/pace-apps/spack/packages/linux-rhel9-x86_64_v3/gcc-11.3.1/python-3.11.9-3hh2x6apwv7ofr5ymaux56q7df3a6e22/bin/python3.11
[[ -d "$course" && -O "$course" && ! -L "$course" ]]
[[ ${attempt%/*} == "$course" && ${attempt##*/} =~ ^setup-[A-Za-z0-9-]+$ ]]
(cd -- "$source_root" && sha256sum --check SHA256SUMS)
"$base_python" -I -S -c 'import sys; assert sys.version_info[:2] == (3, 11)'
# Exclusive creation protects every previous attempt, including partial installs.
mkdir -- "$attempt"
status=incomplete
finish() {
    code=$?
    trap - EXIT
    printf '{"status":"%s","exit_code":%d,"automatic_retry":false}\n' "$status" "$code" > "$attempt/outcome.json"
    exit "$code"
}
trap finish EXIT
mkdir -- "$attempt/home" "$attempt/tmp"
run_clean() {
    env -i PATH=/usr/bin:/bin HOME="$attempt/home" TMPDIR="$attempt/tmp" \
        LC_ALL=C TZ=UTC PIP_CONFIG_FILE=/dev/null PYTHONNOUSERSITE=1 \
        PYTHONDONTWRITEBYTECODE=1 "$@"
}
printf '%s\n' "job_id=$SLURM_JOB_ID" "cluster=${SLURM_CLUSTER_NAME:-unknown}" \
    "node=$(hostname)" "cpus=${SLURM_CPUS_PER_TASK:-unknown}" \
    "memory_mb=${SLURM_MEM_PER_NODE:-unknown}" "source=$source_root" \
    "prefix=$attempt" "started_utc=$(date -u +%FT%TZ)" > "$attempt/job.txt"
# Native quota remains authoritative. Keep its actual output/status, without a parser
# or a second invented quota, reserve, entry limit or per-wheel allocation estimate.
if /usr/bin/quota -u -v -w -f -- /home/hice1/fbrunner3 > "$attempt/quota-before.txt" 2>&1; then
    printf 'command_exit_code=0\n' >> "$attempt/quota-before.txt"
else
    printf 'command_exit_code=%d\n' "$?" >> "$attempt/quota-before.txt"
fi
df -Pk -- "$course" > "$attempt/filesystem-before.txt"
run_clean "$base_python" -I -m venv "$attempt/tools"
run_clean "$attempt/tools/bin/python" -I -m pip --isolated --disable-pip-version-check install \
    --index-url https://pypi.org/simple --require-hashes --only-binary=:all: \
    --no-deps --no-cache-dir --no-compile --force-reinstall --report "$attempt/installer-report.json" \
    -r "$source_root/requirements/installer.txt"
run_clean "$base_python" -I -m venv --without-pip "$attempt/inference"
run_clean "$attempt/tools/bin/python" -I -m pip --isolated --disable-pip-version-check \
    --python "$attempt/inference/bin/python" install --index-url https://pypi.org/simple \
    --require-hashes --only-binary=:all: --no-deps --no-cache-dir --no-compile \
    --report "$attempt/inference-report.json" -r "$source_root/requirements/inference.txt"
run_clean "$attempt/inference/bin/python" -I -S "$source_root/scripts/slurm/freeze_environment.py" \
    --prefix "$attempt/inference" --lock "$source_root/requirements/inference.txt" \
    --output "$attempt/environment.json"
run_clean "$attempt/inference/bin/python" -I -S -c \
    'import sys; print(sys.version); print(sys.executable); print(sys._base_executable)' \
    > "$attempt/interpreter.txt"
df -Pk -- "$course" > "$attempt/filesystem-after.txt"
status=installed_inventory_recorded
printf 'Environment inventory: %s/environment.json\n' "$attempt"
