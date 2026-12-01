#!/usr/bin/env bash
set -euo pipefail

root=${1:?supply the sanitizer report directory}
shopt -s nullglob
stderr_files=("$root"/run.*/stderr)
if ((${#stderr_files[@]} == 0)); then
  echo "No instrumented process stderr was captured" >&2
  exit 1
fi
status=0
for stderr in "${stderr_files[@]}"; do
  for report in "${stderr%/stderr}"/{asan,ubsan}.*; do
    cat -- "$report"
    status=1
  done
  if grep -Eq 'runtime error:|AddressSanitizer:|LeakSanitizer:|UndefinedBehaviorSanitizer:' "$stderr"; then
    cat -- "$stderr"
    status=1
  fi
done
exit "$status"
