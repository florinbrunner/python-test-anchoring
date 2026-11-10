#!/bin/zsh
set -eu
project_dir="$(cd -- "$(dirname -- "$0")/../.." && pwd)"
cd -- "$project_dir"
python_bin="$project_dir/.venv/bin/python"
if [[ ! -x "$python_bin" ]]; then
  python_bin="$(command -v python3)"
fi
exec "$python_bin" -m scripts.human_review --open --data-dir "$project_dir/.agent-state/human-reviews"
