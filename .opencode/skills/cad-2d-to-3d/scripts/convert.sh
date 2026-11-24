#!/bin/sh
# Headless 2D -> 3D conversion wrapper for the OpenCode skill.
set -eu
. "$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)/_env.sh"
exec "$python_bin" "$project_root/scripts/convert_2d_to_3d.py" "$@"
