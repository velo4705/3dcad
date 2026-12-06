#!/bin/sh
# Author a measured DXF from a dimension spec, using the project's Python env.
# Usage: author.sh spec.json out.dxf
set -eu
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
. "$script_dir/_env.sh"
exec "$python_bin" "$script_dir/author_dxf.py" "$@"
