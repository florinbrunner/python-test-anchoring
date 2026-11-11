#!/bin/bash
#SBATCH --partition=coc-cpu
#SBATCH --account=coc
#SBATCH --qos=coc-ice
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=00:30:00
#SBATCH --no-requeue
#SBATCH --export=NIL
# Submit manually once with --job-name=team18-install-UUIDPREFIX,
# --output=COURSE/logs/install-UUID/%j.out and --error=.../%j.err.
# Arguments: exact immutable install-UUID checkout, reviewed manifest SHA256.
set -euo pipefail
umask 077
export PATH=/usr/bin:/bin
unset PYTHONPATH PYTHONHOME
cd /
test "$#" -eq 2
exec /storage/pace-apps/spack/packages/linux-rhel9-x86_64_v3/gcc-11.3.1/python-3.11.9-3hh2x6apwv7ofr5ymaux56q7df3a6e22/bin/python3.11 \
  -I -S -B - "$1" "$2" <<'TEAM18_VERIFY_SOURCE'
import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path

root = Path(sys.argv[1])
expected = sys.argv[2]
if not re.fullmatch(r"[a-f0-9]{64}", expected) or root.resolve() != root:
    raise ValueError("Unexpected source root or manifest identity")

def read(path, limit):
    if not stat.S_ISREG(path.lstat().st_mode) or path.stat().st_size > limit:
        raise ValueError("Source must be a bounded regular file")
    return path.read_bytes()

raw = read(root / "records/compute/install-manifest.json", 65536)
if hashlib.sha256(raw).hexdigest() != expected:
    raise ValueError("Reviewed manifest changed before import")
manifest = json.loads(raw)
files = manifest["files"]
if type(files) is not dict or not 1 <= len(files) <= 100:
    raise ValueError("Invalid source inventory")
for name, digest in files.items():
    path = Path(name)
    if path.is_absolute() or ".." in path.parts or not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise ValueError("Invalid source identity")
    target = root / path
    if target.resolve() != target:
        raise ValueError("Source links are forbidden")
    if hashlib.sha256(read(target, 1000000)).hexdigest() != digest:
        raise ValueError("Reviewed source changed before import")
expected_files = {Path(name) for name in files} | {Path("records/compute/install-manifest.json")}
expected_dirs = {parent for name in expected_files for parent in name.parents} - {Path(".")}
seen = set()
for parent, children, names in os.walk(root, followlinks=False):
    for name in (*children, *names):
        path = Path(parent) / name
        relative = path.relative_to(root)
        if path.is_symlink() or relative not in expected_files | expected_dirs:
            raise ValueError("Unexplained source content before import")
        seen.add(relative)
        if len(seen) > 1000:
            raise ValueError("Source tree exceeds bound")
if seen != expected_files | expected_dirs:
    raise ValueError("Incomplete source tree before import")
sys.path.insert(0, str(root))
from scripts.slurm.install_course_cpu import main
sys.argv = [sys.argv[0], "run", "--manifest", str(root / "records/compute/install-manifest.json"),
            "--manifest-sha256", expected]
main()
TEAM18_VERIFY_SOURCE
