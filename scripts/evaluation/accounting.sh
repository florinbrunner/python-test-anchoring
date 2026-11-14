#!/bin/bash
# After termination, retain ordinary Slurm accounting once; never control a job.
set -euo pipefail
umask 077
export PATH=/opt/slurm/current/bin:/usr/bin:/bin
evaluation_job=${1:?Pass the exact recorded evaluation job ID}
[[ $evaluation_job =~ ^[1-9][0-9]*$ ]]
evaluation_logs=/home/hice1/fbrunner3/python-test-anchoring/logs
set -o noclobber
sacct --clusters ice-slurm --jobs "$evaluation_job" --parsable2 \
  --format=JobIDRaw,JobName,User,Account,Partition,State,ExitCode,ElapsedRaw,TimelimitRaw,AllocTRES,Start,End \
  > "$evaluation_logs/evaluation-$evaluation_job.accounting.txt" \
  2> "$evaluation_logs/evaluation-$evaluation_job.accounting.err"
