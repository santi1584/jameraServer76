# Sourced by the MariaDB test image after it imports the seed into tmpfs.
# The fixture has no houses at the original world's tile coordinates.
if [ "${JAMERA_TEST_WORLD:-full}" = small ]; then
    docker_process_sql --database="$MARIADB_DATABASE" -e 'DELETE FROM map_store'
    docker_process_sql --database="$MARIADB_DATABASE" -e \
        'UPDATE players SET posx=140, posy=141, posz=7 WHERE (id=9520 AND account_id=7600) OR (id IN (9822,9823) AND account_id=7601)'
    docker_process_sql --database="$MARIADB_DATABASE" -e \
        'UPDATE players SET posx=114, posy=115, posz=7 WHERE id=9530 AND account_id=7600'
    docker_process_sql --database="$MARIADB_DATABASE" -e \
        'UPDATE players SET posx=139, posy=115, posz=7 WHERE id=9540 AND account_id=7601'
fi
