#!/usr/bin/env bash
# Count GCC's primary diagnostics in this make invocation, including all translation units.
set -euo pipefail
baseline=$1
shift
if [[ -z $baseline ]]; then
    exec "$@"
fi
expected=$(cat "$baseline")
[[ $expected =~ ^(0|[1-9][0-9]*)$ ]] || { echo "Invalid warning baseline in $baseline" >&2; exit 2; }
log=$(mktemp)
trap 'rm -f "$log"' EXIT
export LC_ALL=C
"$@" 2>&1 | tee "$log"
actual=$(awk '/^[^[:space:]].*: warning: / {total++} END {print total + 0}' "$log")
echo "GCC warnings for ${baseline##*/}: $actual (recorded $expected)"
if (( actual > expected )); then
    echo "Compiler warnings increased. Inspect the diagnostics above." >&2
    exit 1
elif (( actual < expected )); then
    echo "Compiler warnings fell. Lower $baseline to $actual." >&2
    exit 1
fi
