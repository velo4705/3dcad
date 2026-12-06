#!/bin/sh
# Headless PNG preview wrapper for the OpenCode skill.
# Usage: preview.sh <mesh.glb|obj|stl> <out.png> [--result result.json]
set -eu
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
. "$script_dir/_env.sh"
exec "$python_bin" "$script_dir/render_preview.py" "$@"
