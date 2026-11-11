#!/usr/bin/env bash
# Run manually in an authenticated PACE shell. No SSH, submission or installation.
# Observe the original attempt; empty or failed observations never prove absence.
set -u
export PATH=/usr/bin:/bin LC_ALL=C TZ=UTC
umask 077

if [[ $(uname -s) != Linux || $(id -u) != 3030262 ]]; then
    printf '%s\n' 'Stop: this script requires the fbrunner3 PACE Linux account.' >&2
    exit 2
fi
for tool in timeout mktemp stat head sha256sum find; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        printf 'Stop: required standard command is unavailable: %s\n' "$tool" >&2
        exit 2
    fi
done

course_root=/home/hice1/fbrunner3/python-test-anchoring
attempt_root=$course_root/logs/launch-c79f0912-ff96-48b9-9d9d-8b9bd02ae9e0
journals_readable=true
for directory in /home/hice1/fbrunner3 "$course_root" "$course_root/logs" "$attempt_root"; do
    if [[ ! -d $directory || -L $directory ]]; then
        printf 'Skip journal reads: missing or symlinked original directory: %s\n' "$directory" >&2
        journals_readable=false
    fi
done

evidence_dir=$(mktemp -d /tmp/team18-status-c79f0912ff96.XXXXXX) || exit 2
printf 'Evidence directory: %s\n' "$evidence_dir"
{
    date -u '+observed_utc=%Y-%m-%dT%H:%M:%SZ'
    printf 'original_journal_directories_readable=%s\n' "$journals_readable"
    printf '%s\n' 'attempt=c79f0912-ff96-48b9-9d9d-8b9bd02ae9e0' \
        'job_name=team18-cpu-c79f0912ff96' 'cluster=ice-slurm' \
        'principal=fbrunner3 uid=3030262' \
        'accounting_start_utc=2026-11-10T18:00:00' \
        'accounting_end_utc=2026-11-12T00:00:00' \
        'Evidence only: no job-state or installation-success conclusion.' \
        'Each stdout/stderr is file-size bounded; journal reads stop at 65536 bytes.'
} > "$evidence_dir/context.txt"

capture() {
    local label=$1 seconds=$2 result
    shift 2
    printf '%q ' "$@" > "$evidence_dir/$label.command"
    printf '\n' >> "$evidence_dir/$label.command"
    (
        ulimit -f 64 || exit 2
        timeout --kill-after=2s "${seconds}s" "$@" \
            > "$evidence_dir/$label.stdout" 2> "$evidence_dir/$label.stderr"
    )
    result=$?
    printf '%s\n' "$result" > "$evidence_dir/$label.exit"
    printf '%s exit=%s\n' "$label" "$result"
    # Continue to the next independent observation even after failure or timeout.
    return 0
}

read_journal() {
    local label=$1 source_file=$2
    printf '%s\n' "$source_file" > "$evidence_dir/$label.path"
    if [[ ! -f $source_file || -L $source_file ]]; then
        printf '%s\n' 'Missing, nonregular or symlinked; no content read.' \
            > "$evidence_dir/$label.unavailable"
        return 0
    fi
    capture "$label-stat" 5 stat --printf='type=%F uid=%u mode=%a bytes=%s mtime=%y\n' -- "$source_file"
    capture "$label-read" 5 head -c 65536 -- "$source_file"
}

capture squeue-version 5 /opt/slurm/current/bin/squeue --version
capture sacct-version 5 /opt/slurm/current/bin/sacct --version
capture squeue 30 /opt/slurm/current/bin/squeue --noheader --clusters=ice-slurm \
    --user=fbrunner3 --states=all \
    --Format=JobID:32,Name:64,UserName:32,UserID:16,Cluster:32,State:32 \
    --name=team18-cpu-c79f0912ff96
capture sacct 30 /opt/slurm/current/bin/sacct --noheader --parsable2 --allocations \
    --duplicates --clusters=ice-slurm --uid=3030262 --name=team18-cpu-c79f0912ff96 \
    --starttime=2026-11-10T18:00:00 --endtime=2026-11-12T00:00:00 \
    --format=JobIDRaw%32,JobID%32,JobName%100,User%32,UID,Cluster%32,State%64,ExitCode,End,Submit

if [[ $journals_readable == true ]]; then
    read_journal intent "$course_root/logs/launch-intent-c79f0912-ff96-48b9-9d9d-8b9bd02ae9e0.json"
    for journal in submission-started sbatch-response job pre-submit-admission release-started release-authority; do
        read_journal "$journal" "$attempt_root/$journal.json"
    done
    capture attempt-directories 5 find "$course_root" -mindepth 1 -maxdepth 1 -type d -name 'attempt-*' -print
fi

sha256sum "$evidence_dir"/* > "$evidence_dir/SHA256SUMS"
printf '\nRetained observations: %s\n' "$evidence_dir"
printf '%s\n' 'Keep this directory until the lead archives and reconciles it. Do not submit or release a job.'
