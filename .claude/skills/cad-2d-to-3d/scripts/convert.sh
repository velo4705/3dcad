#!/bin/sh
# Headless 2D -> 3D conversion wrapper for the OpenCode skill.
# Resolves the project root relative to this skill, so it works from any cwd.
set -eu

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
skill_dir=$(dirname -- "$script_dir")
project_root=$(CDPATH= cd -- "$skill_dir/../../.." && pwd)

python_bin=${VISUALIQ_PYTHON:-}
if [ -z "$python_bin" ] && [ -x "$project_root/backend/.venv/bin/python" ]; then
  python_bin="$project_root/backend/.venv/bin/python"
fi
if [ -z "$python_bin" ]; then
  python_bin=python3
fi

# Some Nix environments need an explicit libstdc++ path for compiled wheels
# (PyMuPDF, numpy). Auto-detect it only when a plain import fails.
if ! "$python_bin" -c 'import numpy' >/dev/null 2>&1; then
  for lib_dir in /nix/store/*gcc*-lib/lib; do
    if [ -f "$lib_dir/libstdc++.so.6" ]; then
      LD_LIBRARY_PATH="${LD_LIBRARY_PATH:-$lib_dir}"
      export LD_LIBRARY_PATH
      break
    fi
  done
fi

exec "$python_bin" "$project_root/scripts/convert_2d_to_3d.py" "$@"
