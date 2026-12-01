#!/usr/bin/env bash
# Keep stderr even if the runtime ignores log_path or Compose removes the container.
set -eu
report_dir=$(mktemp -d "${JAMERA_SANITIZER_LOG_DIR:-/sanitizer-reports}/run.$(hostname).XXXXXXXX")
# The test runner reads this stderr by container ID even after the process exits.
chmod 755 "$report_dir"
touch "$report_dir/stderr"
chmod 644 "$report_dir/stderr"
export ASAN_OPTIONS="log_path=$report_dir/asan"
export UBSAN_OPTIONS="log_path=$report_dir/ubsan:print_stacktrace=1:halt_on_error=1"
exec "$@" 2>"$report_dir/stderr"
