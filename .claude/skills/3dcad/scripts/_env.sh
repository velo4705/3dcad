#!/bin/sh
# Shared environment setup for the skill's shell wrappers.
# Source this file, then use $project_root and $python_bin.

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

# Nix-style systems may need an explicit libstdc++ path for compiled wheels.
if ! "$python_bin" -c 'import numpy' >/dev/null 2>&1; then
  for lib_dir in /nix/store/*gcc*-lib/lib; do
    if [ -f "$lib_dir/libstdc++.so.6" ]; then
      LD_LIBRARY_PATH="${LD_LIBRARY_PATH:-$lib_dir}"
      export LD_LIBRARY_PATH
      break
    fi
  done
fi
