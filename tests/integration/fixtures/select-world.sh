# Sourced by the MariaDB test image after it imports the seed into tmpfs.
# The fixture has no houses at the original world's tile coordinates.
if [ "${JAMERA_TEST_WORLD:-full}" = small ]; then
    docker_process_sql --database="$MARIADB_DATABASE" -e \
        'UPDATE players SET posx=126, posy=132, posz=7 WHERE id=9512 AND account_id=7600'
    docker_process_sql --database="$MARIADB_DATABASE" -e 'DELETE FROM map_store'
    docker_process_sql --database="$MARIADB_DATABASE" -e \
        'UPDATE players SET posx=140, posy=141, posz=7 WHERE (id=9520 AND account_id=7600) OR (id IN (9822,9823) AND account_id=7601)'
    docker_process_sql --database="$MARIADB_DATABASE" -e \
        'UPDATE players SET posx=114, posy=115, posz=7 WHERE id=9530 AND account_id=7600'
    docker_process_sql --database="$MARIADB_DATABASE" -e \
        'UPDATE players SET posx=139, posy=115, posz=7 WHERE id=9540 AND account_id=7601'
    docker_process_sql --database="$MARIADB_DATABASE" -e \
        'UPDATE players SET posx=114, posy=141, posz=7 WHERE id=9824 AND account_id=7601'
else
    # Five by five unobstructed ground tiles (item 724, speed 100). At the
    # temple, Quentin could step onto the measured return tile mid-trial.
    docker_process_sql --database="$MARIADB_DATABASE" -e \
        'UPDATE players SET posx=32328, posy=32217, posz=7 WHERE id=9512 AND account_id=7600'
fi
