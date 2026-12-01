#!/usr/bin/env bash
# Exercise both sanitizer output channels across two separate process lifetimes.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
export JAMERA_SANITIZER_LOG_DIR="$scratch/reports"
mkdir "$JAMERA_SANITIZER_LOG_DIR"
wrapper="$here/integration/fixtures/sanitizer-entrypoint.sh"
cat > "$scratch/overflow.c" <<'PROBE'
#include <limits.h>
int main(void) {
    volatile int value = INT_MAX;
    return value + 1;
}
PROBE
cc -fsanitize=undefined -fno-sanitize-recover=all "$scratch/overflow.c" -o "$scratch/probe"
bash "$wrapper" true
bash "$here/check-sanitizer-reports.sh" "$JAMERA_SANITIZER_LOG_DIR"
if bash "$wrapper" "$scratch/probe"; then exit 1; fi
bash "$wrapper" true
if bash "$here/check-sanitizer-reports.sh" "$JAMERA_SANITIZER_LOG_DIR" > "$scratch/result"; then exit 1; fi
grep -q 'runtime error: signed integer overflow' "$scratch/result"
# Bionic UBSan also writes to stderr even when a log_path was supplied.
mkdir "$scratch/stderr-only"
JAMERA_SANITIZER_LOG_DIR="$scratch/stderr-only" bash "$wrapper" sh -c 'echo "sample.cpp:1: runtime error: missing return" >&2'
if bash "$here/check-sanitizer-reports.sh" "$scratch/stderr-only" > "$scratch/result"; then exit 1; fi
grep -q 'runtime error: missing return' "$scratch/result"
