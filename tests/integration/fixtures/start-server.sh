#!/usr/bin/env bash
# Only the integration Compose file invokes this wrapper.
set -eu
# Keep daily maintenance enabled, away from the unrelated timers under test.
# Use the game's local clock and let an explicit test assignment take priority.
hour=$(date +%H)
export OTSERV_CONFIG_OVERRIDES="serverSaveHour = $(((10#$hour + 12) % 24))
${OTSERV_CONFIG_OVERRIDES:-}"
case "${JAMERA_TEST_WORLD:-full}" in
    small) export OTSERV_CONFIG_OVERRIDES="${OTSERV_CONFIG_OVERRIDES:-}
Map = \"/test-world/world.otbm\"" ;;
    full) ;;
    *) echo "JAMERA_TEST_WORLD must be small or full" >&2; exit 2 ;;
esac
exec /app/entrypoint.sh
