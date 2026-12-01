#!/usr/bin/env bash
# Upgrade and restore the anonymized seed in private, disposable containers.
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
work=$(mktemp -d)
name="jamera-migration-test-$$"
image=mariadb:10.6
password=test-only

cleanup() {
    docker rm -f "$name" >/dev/null 2>&1 || true
    docker network rm "$name" >/dev/null 2>&1 || true
    rm -rf "$work"
}
trap cleanup EXIT
if [[ ! -f docker/migrate.sh ]]; then
    echo "missing startup migration runner" >&2
    exit 1
fi
mkdir "$work/backups" "$work/sql"
cp docker/migrations/*.sql "$work/sql/"
files=("$work/sql/"*.sql)
latest=${#files[@]}
next=$((latest + 1))
printf -v probe '%s/%04d-test.sql' "$work/sql" "$next"
docker network create --internal "$name" >/dev/null
docker run -d --name "$name" --network "$name" --tmpfs /var/lib/mysql \
    -e MARIADB_DATABASE=ot_teste3 -e MARIADB_USER=otserv \
    -e MARIADB_PASSWORD="$password" -e MARIADB_ROOT_PASSWORD="$password" \
    -v "$root/ot_teste3.sql:/docker-entrypoint-initdb.d/01-schema.sql:ro" "$image" >/dev/null

sql() {
    docker exec -i -e MYSQL_PWD="$password" "$name" mariadb -h127.0.0.1 -uroot -NB "$@"
}
for ((i=0; i<90; i++)); do
    if sql ot_teste3 -e 'SELECT COUNT(*) FROM players' >/dev/null 2>&1; then break; fi
    sleep 1
done
players=$(sql ot_teste3 -e 'SELECT COUNT(*) FROM players')
[[ "$players" == 273 ]]
saved_state() {
    # Compare existing values, including binary item attributes, without
    # depending on column order or printing any account/player records.
    sql "$1" -e '
        SELECT id, SHA2(BINARY password, 256) FROM accounts ORDER BY id;
        SELECT id, account_id, HEX(name), posx, posy, posz, level, health
          FROM players ORDER BY id;
        SELECT player_id, sid, pid, itemtype, count, HEX(attributes)
          FROM player_items ORDER BY player_id, sid;
        SELECT id, owner, paid, warnings, lastwarning FROM houses ORDER BY id;
        SELECT house_id, HEX(data) FROM map_store ORDER BY house_id, HEX(data);
    ' | sha256sum
}
original=$(saved_state ot_teste3)
run_migrations() {
    docker run --rm --network "$name" --user "$(id -u):$(id -g)" --read-only --tmpfs /tmp --cap-drop ALL \
        -e MARIADB_DATABASE=ot_teste3 -e MARIADB_USER=otserv -e MARIADB_PASSWORD="$password" \
        -e BACKUP_HOST="$name" -e BACKUP_DIR="${1:-/backups}" \
        -v "$root/docker/migrate.sh:/migrate.sh:ro" -v "$root/docker/backup.sh:/backup.sh:ro" \
        -v "$work/sql:/migrations:ro" -v "$work/backups:/backups" \
        --entrypoint bash "$image" /migrate.sh
}
if run_migrations /read-only; then echo "advanced without a backup" >&2; exit 1; fi
[[ -z $(sql ot_teste3 -e "SHOW TABLES LIKE 'schema_migrations'") ]]
run_migrations & first=$!
run_migrations & second=$!
wait "$first"
wait "$second"
run_migrations
[[ $(sql ot_teste3 -e 'SELECT version FROM schema_migrations ORDER BY version') == "$(seq 1 "$latest")" ]]
[[ $(sql ot_teste3 -e 'SELECT COUNT(*) FROM players') == "$players" ]]
[[ $(saved_state ot_teste3) == "$original" ]]
[[ $(sql ot_teste3 -e 'SELECT COUNT(*) FROM accounts WHERE password_scheme <> 0 OR password_scheme IS NULL') == 0 ]]

mapfile -t dumps < <(find "$work/backups" -name '*.sql.gz')
[[ ${#dumps[@]} == 1 ]]
sql -e 'CREATE DATABASE restored'
gzip -dc "${dumps[0]}" | sql restored
[[ $(sql restored -e 'SELECT COUNT(*) FROM players') == "$players" ]]
[[ $(saved_state restored) == "$original" ]]
[[ -z $(sql restored -e "SHOW TABLES LIKE 'schema_migrations'") ]]

# The pre-migration archive can be restored by an older binary.
[[ -z $(sql restored -e "SHOW TABLES LIKE 'jamera_%_settings'") ]]
# All following mutations use synthetic owners on this disposable seeded database.
sql ot_teste3 -e "INSERT INTO accounts (id,password) VALUES (3967600,'fixture'),(3967601,'fixture');
  INSERT INTO players (id,name,account_id,group_id,conditions,rank_id,town_id) VALUES
  (3967600,'Settings Fixture A',3967600,1,'',0,3),(3967601,'Settings Fixture B',3967601,1,'',0,3);"
for scope in account character; do
    table="jamera_${scope}_settings"
    owner="${scope}_id"
    sql ot_teste3 -e "INSERT INTO $table ($owner,document) VALUES
      (3967600,UNHEX('7b2278223a22c3a9227d')),(3967601,REPEAT('y',4096));"
    [[ $(sql ot_teste3 -e "SELECT HEX(document) FROM $table WHERE $owner=3967600") == 7B2278223A22C3A9227D ]]
    [[ $(sql ot_teste3 -e "SELECT OCTET_LENGTH(document) FROM $table WHERE $owner=3967601") == 4096 ]]
    stamp=$(sql ot_teste3 -e "SELECT updated_at FROM $table WHERE $owner=3967600")
    sql ot_teste3 -e "UPDATE $table SET document=0x00275C0AFFC3A9 WHERE $owner=3967600"
    [[ $(sql ot_teste3 -e "SELECT updated_at>'$stamp' FROM $table WHERE $owner=3967600") == 1 ]]
    if sql ot_teste3 -e "SET SESSION sql_mode=''; UPDATE $table SET document=REPEAT('x',4097) WHERE $owner=3967601"; then
        echo "Stored oversized $scope document" >&2; exit 1
    fi
    [[ $(sql ot_teste3 -e "SELECT document=REPEAT('y',4096) FROM $table WHERE $owner=3967601") == 1 ]]
done
# Restore the *upgraded*, populated state as well as the pre-migration archive above.
settings_state() {
    sql "$1" -e 'SELECT account_id,HEX(document),updated_at FROM jamera_account_settings ORDER BY account_id;
                 SELECT character_id,HEX(document),updated_at FROM jamera_character_settings ORDER BY character_id;' | sha256sum
}
sql -e 'CREATE DATABASE settings_restored'
mkdir "$work/backups/populated"
docker run --rm --network "$name" --user "$(id -u):$(id -g)" --read-only --tmpfs /tmp --cap-drop ALL \
    -e MARIADB_DATABASE=ot_teste3 -e MARIADB_USER=otserv -e MARIADB_PASSWORD="$password" \
    -e BACKUP_HOST="$name" -v "$work/backups/populated:/backups" -v "$root/docker/backup.sh:/backup.sh:ro" \
    --entrypoint sh "$image" /backup.sh once
populated=("$work/backups/populated/"*.sql.gz)
[[ ${#populated[@]} == 1 && -s "${populated[0]}" ]]
gzip -dc "${populated[0]}" | sql settings_restored
[[ $(settings_state ot_teste3) == "$(settings_state settings_restored)" ]]
sql ot_teste3 -e 'DELETE FROM players WHERE id=3967600 AND account_id=3967600'
[[ $(sql ot_teste3 -e 'SELECT COUNT(*) FROM jamera_character_settings') == 1 ]]
[[ $(sql ot_teste3 -e 'SELECT COUNT(*) FROM jamera_account_settings') == 2 ]]
sql ot_teste3 -e 'DELETE FROM accounts WHERE id IN (3967600,3967601)'
[[ $(sql ot_teste3 -e 'SELECT COUNT(*) FROM jamera_character_settings') == 0 ]]
[[ $(sql ot_teste3 -e 'SELECT COUNT(*) FROM jamera_account_settings') == 0 ]]
[[ $(saved_state ot_teste3) == "$original" ]]

# MariaDB commits DDL implicitly. Retry the first statement after a later
# statement fails, and only record the version after the whole file succeeds.
printf '%s\n' 'CREATE TABLE IF NOT EXISTS migration_probe (id INT PRIMARY KEY);' \
    'SELECT * FROM deliberately_missing_test_table;' > "$probe"
if run_migrations; then echo "marked failed migration successful" >&2; exit 1; fi
[[ $(sql ot_teste3 -e 'SELECT MAX(version) FROM schema_migrations') == "$latest" ]]
sed -i '/deliberately_missing_test_table/d' "$probe"
echo 'SET autocommit=0;' >> "$probe"
run_migrations
[[ $(sql ot_teste3 -e 'SELECT MAX(version) FROM schema_migrations') == "$next" ]]
echo '-- changed history' >> "$probe"
if run_migrations; then echo "accepted checksum drift" >&2; exit 1; fi
mv "$probe" "$probe.hidden"
if run_migrations; then echo "accepted a newer schema" >&2; exit 1; fi
echo "PASS: seed and restored copy each contain $players players"
