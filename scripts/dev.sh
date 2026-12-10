#!/usr/bin/env bash
# Run the local VisualIQ stack in the background: worker, backend, frontend.
#
#   ./scripts/dev.sh start      # start everything (default)
#   ./scripts/dev.sh stop       # stop what this script started
#   ./scripts/dev.sh restart
#   ./scripts/dev.sh status
#   ./scripts/dev.sh logs [name]
#
# Ports can be overridden: WORKER_PORT=8011 BACKEND_PORT=8001 FRONTEND_PORT=5174
# The Vite dev proxy follows BACKEND_PORT through VITE_PROXY_TARGET.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUN_DIR="${VISUALIQ_RUN_DIR:-/tmp/opencode/visualiq-dev}"
LOG_DIR="$RUN_DIR/logs"
WORKER_PORT="${WORKER_PORT:-8010}"
BACKEND_PORT="${BACKEND_PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-5173}"
READY_TIMEOUT="${READY_TIMEOUT:-60}"

mkdir -p "$LOG_DIR"

# On Nix the venv's native modules need libstdc++/zlib/libglvnd on the loader
# path. Always prepend the discovered 64-bit ones: a pre-existing value (from a
# shell profile or another tool) usually lacks them, which breaks the worker
# and backend while the Node frontend still starts.
elf64() {
  [[ -f "$1" ]] && [[ "$(od -An -t u1 -j 4 -N 1 "$1" | tr -d ' ')" == "2" ]]
}

pick_gcc_lib() {
  local path version best="" best_version=""
  while IFS= read -r path; do
    elf64 "$path/lib/libstdc++.so.6" || continue
    version="$(basename "$path" | grep -o 'gcc-[0-9][0-9.]*' | head -1 | cut -d- -f2)"
    if [[ -z "$best" ]] || [[ "$(printf '%s\n%s\n' "$best_version" "$version" | sort -V | tail -1)" == "$version" ]]; then
      best="$path/lib"
      best_version="$version"
    fi
  done < <(find /nix/store -maxdepth 1 -name '*-gcc-*-lib' 2>/dev/null)
  echo "$best"
}

pick_lib() {
  local pattern="$1" soname="$2" path
  while IFS= read -r path; do
    elf64 "$path/lib/$soname" && { echo "$path/lib"; return 0; }
  done < <(find /nix/store -maxdepth 1 -name "$pattern" 2>/dev/null | sort -r)
  echo ""
}

gcc_lib="$(pick_gcc_lib)"
zlib_lib="$(pick_lib '*-zlib-*' 'libz.so.1')"
glvnd_lib="$(pick_lib '*-libglvnd-*' 'libGL.so.1')"
export LD_LIBRARY_PATH="${gcc_lib}:${zlib_lib}:${glvnd_lib}${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

pid_file() { echo "$RUN_DIR/$1.pid"; }
log_file() { echo "$LOG_DIR/$1.log"; }

port_busy() {
  ss -ltn 2>/dev/null | awk '{print $4}' | grep -q ":$1\$"
}

pid_alive() {
  local file
  file="$(pid_file "$1")"
  [[ -f "$file" ]] || return 1
  local pid
  pid="$(cat "$file")"
  [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null
}

http_code() {
  curl -s -o /dev/null -w '%{http_code}' --max-time 2 "$1" 2>/dev/null || true
}

wait_ready() {
  local name="$1" url="$2" wanted="$3"
  local waited=0
  while (( waited < READY_TIMEOUT )); do
    [[ "$(http_code "$url")" == "$wanted" ]] && return 0
    sleep 1
    waited=$((waited + 1))
  done
  echo "  $name did not answer $url within ${READY_TIMEOUT}s (see $(log_file "$name"))"
  return 1
}

launch() {
  local name="$1" port="$2" dir="$3"
  shift 3
  if pid_alive "$name"; then
    echo "  $name already running (pid $(cat "$(pid_file "$name")"))"
    return 0
  fi
  if port_busy "$port"; then
    echo "  $name: port $port is already in use; set ${name^^}_PORT or stop the other process"
    return 1
  fi
  ( cd "$dir" && nohup "$@" >"$(log_file "$name")" 2>&1 & echo $! >"$(pid_file "$name")" )
  echo "  $name started on :$port (pid $(cat "$(pid_file "$name")"))"
}

start() {
  echo "Starting VisualIQ in $RUN_DIR"
  launch worker "$WORKER_PORT" "$ROOT/backend" \
    .venv/bin/uvicorn worker.app:app --host 127.0.0.1 --port "$WORKER_PORT" || true
  export PHOTOGRAMMETRY_WORKER_URL="http://127.0.0.1:$WORKER_PORT"
  launch backend "$BACKEND_PORT" "$ROOT/backend" \
    .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port "$BACKEND_PORT" || true
  unset PHOTOGRAMMETRY_WORKER_URL
  export VITE_PROXY_TARGET="http://127.0.0.1:$BACKEND_PORT"
  launch frontend "$FRONTEND_PORT" "$ROOT/frontend" \
    node ./node_modules/vite/bin/vite.js --host 127.0.0.1 --port "$FRONTEND_PORT" --strictPort || true
  unset VITE_PROXY_TARGET

  echo "Waiting for the services..."
  wait_ready worker "http://127.0.0.1:$WORKER_PORT/health" 200 || true
  wait_ready backend "http://127.0.0.1:$BACKEND_PORT/api/v1/health" 200 || true
  wait_ready frontend "http://127.0.0.1:$FRONTEND_PORT/" 200 || true
  echo
  status
  echo
  echo "Open http://127.0.0.1:$FRONTEND_PORT/app/hand-3d"
}

kill_tree() {
  local pid="$1" child
  for child in $(pgrep -P "$pid" 2>/dev/null || true); do
    kill_tree "$child"
  done
  kill "$pid" 2>/dev/null || true
}

stop() {
  local name pid
  for name in frontend backend worker; do
    if pid_alive "$name"; then
      pid="$(cat "$(pid_file "$name")")"
      echo "  stopping $name (pid $pid)"
      kill_tree "$pid"
      for _ in $(seq 1 10); do
        kill -0 "$pid" 2>/dev/null || break
        sleep 0.5
      done
      kill -9 "$pid" 2>/dev/null || true
    fi
    rm -f "$(pid_file "$name")"
  done
}

status() {
  local name port url pid state
  printf '%-9s %-6s %-8s %-6s %s\n' SERVICE PORT PID HTTP URL
  for entry in "worker $WORKER_PORT http://127.0.0.1:$WORKER_PORT/health" \
               "backend $BACKEND_PORT http://127.0.0.1:$BACKEND_PORT/api/v1/health" \
               "frontend $FRONTEND_PORT http://127.0.0.1:$FRONTEND_PORT/"; do
    read -r name port url <<<"$entry"
    if pid_alive "$name"; then
      pid="$(cat "$(pid_file "$name")")"
      state="$pid"
    elif port_busy "$port"; then
      pid="-"
      state="external"
    else
      pid="-"
      state="stopped"
    fi
    printf '%-9s %-6s %-8s %-6s %s\n' "$name" "$port" "$pid" "$(http_code "$url")" "$url"
  done
}

logs() {
  local name="${1:-}"
  if [[ -n "$name" ]]; then
    tail -n 50 -f "$(log_file "$name")"
  else
    tail -n 20 -f "$LOG_DIR"/*.log
  fi
}

command="${1:-start}"
case "$command" in
  start) start ;;
  stop) stop ;;
  restart) stop; start ;;
  status) status ;;
  logs) shift || true; logs "${1:-}" ;;
  *)
    echo "usage: $0 [start|stop|restart|status|logs [worker|backend|frontend]]" >&2
    exit 2
    ;;
esac
