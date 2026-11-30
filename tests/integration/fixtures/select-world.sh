# Sourced by the MariaDB test image after it imports the seed into tmpfs.
# The fixture has no houses at the original world's tile coordinates.
if [ "${JAMERA_TEST_WORLD:-full}" = small ]; then
    docker_process_sql --database="$MARIADB_DATABASE" -e 'DELETE FROM map_store'
fi
