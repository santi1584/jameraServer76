#!/usr/bin/env bash
# End-to-end tests: boot the server + MariaDB (docker/docker-compose.test.yml),
# drive it over TCP with tests/integration/tibia76.py, tear it down.
#
# Usage: tests/run-integration-tests.sh [pytest args...]
#
# Environment (all optional):
#   JAMERA_TEST_PORT            host port on 127.0.0.1 (default 17171)
#   JAMERA_TEST_SUBNET_PREFIX   first three octets of the stack's /24
#                               (default 172.29.<port % 256>)
#   JAMERA_TEST_PROJECT         compose project name (default jamera-it-<port>)
#   OTSERV_CONFIG_OVERRIDES     Lua appended to config.lua for the whole run
#   JAMERA_TEST_KEEP=1          leave the stack running afterwards
#   JAMERA_TEST_NO_BUILD=1      reuse the already built image
#   JAMERA_TEST_WORLD           small (default) or full
#   PYTHON                      interpreter with pytest (default python3)
#
# Several runs can share a machine as long as each uses its own port, e.g.
#   JAMERA_TEST_PORT=17172 tests/run-integration-tests.sh

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
COMPOSE_FILE="$ROOT/docker/docker-compose.test.yml"

export JAMERA_TEST_PORT="${JAMERA_TEST_PORT:-17171}"
export JAMERA_TEST_SUBNET_PREFIX="${JAMERA_TEST_SUBNET_PREFIX:-172.29.$((JAMERA_TEST_PORT % 256))}"
export JAMERA_TEST_PROJECT="${JAMERA_TEST_PROJECT:-jamera-it-${JAMERA_TEST_PORT}}"
export JAMERA_TEST_HOST=127.0.0.1
export JAMERA_TEST_COMPOSE_PROJECT="$JAMERA_TEST_PROJECT"
export JAMERA_TEST_COMPOSE_FILE="$COMPOSE_FILE"
export OTSERV_CONFIG_OVERRIDES="${OTSERV_CONFIG_OVERRIDES:-}"
PYTHON="${PYTHON:-python3}"
STARTUP_TIMEOUT="${JAMERA_TEST_STARTUP_TIMEOUT:-300}"
export JAMERA_TEST_WORLD="${JAMERA_TEST_WORLD:-small}"
case "$JAMERA_TEST_WORLD" in
  small|full) ;;
  *) echo "JAMERA_TEST_WORLD must be small or full" >&2; exit 2 ;;
esac

compose_files=(-f "$COMPOSE_FILE")
if [[ -n "${JAMERA_TEST_SANITIZER_REPORTS:-}" ]]; then
  export JAMERA_TEST_COMPOSE_OVERLAY="$ROOT/docker/docker-compose.sanitizer.yml"
fi
if [[ -n "${JAMERA_TEST_COMPOSE_OVERLAY:-}" ]]; then
  compose_files+=(-f "$JAMERA_TEST_COMPOSE_OVERLAY")
fi
compose() { docker compose -p "$JAMERA_TEST_PROJECT" "${compose_files[@]}" "$@"; }
log() { echo "[integration] $*"; }

if ! "$PYTHON" -c 'import pytest' 2>/dev/null; then
  echo "pytest not found for $PYTHON. Install it with:" >&2
  echo "  $PYTHON -m pip install -r tests/integration/requirements.txt" >&2
  exit 2
fi

cleanup() {
  local status=$?
  if [[ $status -ne 0 ]]; then
    log "FAILED (exit $status). Server and database logs:"
    compose logs --no-color --tail=300 otserv mariadb db-migrate || true
    local cid
    cid="$(compose ps -a -q otserv 2>/dev/null || true)"
    if [[ -n "$cid" ]]; then
      log "otserv container state: $(docker inspect "$cid" --format \
        'status={{.State.Status}} exit={{.State.ExitCode}} oom_killed={{.State.OOMKilled}}' 2>/dev/null || true)"
    fi
  fi
  if [[ "${JAMERA_TEST_KEEP:-0}" == "1" ]]; then
    log "leaving stack $JAMERA_TEST_PROJECT running (127.0.0.1:$JAMERA_TEST_PORT)"
  else
    log "tearing down $JAMERA_TEST_PROJECT"
    compose down -v --remove-orphans --timeout 3 >/dev/null 2>&1 || true
  fi
  exit $status
}
trap cleanup EXIT

log "project=$JAMERA_TEST_PROJECT port=127.0.0.1:$JAMERA_TEST_PORT subnet=$JAMERA_TEST_SUBNET_PREFIX.0/24"
# Start from a clean database even if an earlier run was interrupted.
compose down -v --remove-orphans --timeout 3 >/dev/null 2>&1 || true
if [[ "${JAMERA_TEST_NO_BUILD:-0}" == "1" ]]; then
  compose up -d --no-build
else
  compose up -d --build
fi

log "waiting for the game server to accept logins (up to ${STARTUP_TIMEOUT}s)..."
started=$(date +%s)
deadline=$(( started + STARTUP_TIMEOUT ))
until (cd "$ROOT/tests/integration" && "$PYTHON" -c '
import sys, conftest
conftest.wait_until_ready(conftest.HOST, conftest.PORT, 5)
' >/dev/null 2>&1); do
  if [[ -z "$(compose ps -q --status running otserv)" ]]; then
    log "otserv container is not running"
    exit 1
  fi
  if (( $(date +%s) > deadline )); then
    log "timed out waiting for the server"
    exit 1
  fi
done
server_id="$(compose ps -q otserv)"
ready_seconds=$(( $(date +%s) - started ))
map_time="$(compose logs --no-color otserv | sed -n 's/.*\(\[OTBM Loader\] Loading time.*\)/\1/p' | tail -1)"
memory="$(docker stats --no-stream --format '{{.MemUsage}}' "$server_id")"
log "world=$JAMERA_TEST_WORLD seconds from Compose startup completion to login=$ready_seconds"
log "$map_time; memory after login=$memory"
# PID 1 is the game after the entrypoint execs it. VmHWM includes map loading.
docker exec "$server_id" awk '/^VmRSS:|^VmHWM:/ { print "[integration] server " $0 }' /proc/1/status

cd "$ROOT/tests/integration"
"$PYTHON" -m pytest "$@"
