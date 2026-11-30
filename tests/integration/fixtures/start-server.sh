#!/usr/bin/env bash
# Only the integration Compose file invokes this wrapper.
set -eu
case "${JAMERA_TEST_WORLD:-full}" in
    small) export OTSERV_CONFIG_OVERRIDES="${OTSERV_CONFIG_OVERRIDES:-}
Map = \"/test-world/world.otbm\"" ;;
    full) ;;
    *) echo "JAMERA_TEST_WORLD must be small or full" >&2; exit 2 ;;
esac
exec /app/entrypoint.sh
