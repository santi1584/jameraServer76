#!/usr/bin/env bash
# Invoked by the one-shot Compose migration service before otserv starts.
set -euo pipefail
umask 077
: "${MARIADB_DATABASE:?}" "${MARIADB_USER:?}" "${MARIADB_PASSWORD:?}" "${BACKUP_HOST:?}"
export MYSQL_PWD="$MARIADB_PASSWORD"
export LC_ALL=C
shopt -s nullglob
sources=(/migrations/*.sql)
fail() { echo "[migrate] $*" >&2; exit 1; }
(( ${#sources[@]} )) || fail "no migrations installed"
# Bind mounts can change during a long backup. Execute exactly the bytes hashed.
snapshot=$(mktemp -d)
trap 'rm -rf -- "$snapshot"' EXIT
cp -- "${sources[@]}" "$snapshot/"
files=("$snapshot/"*.sql)
for index in "${!files[@]}"; do
    printf -v prefix '%04d-' "$((index + 1))"
    [[ ${files[index]##*/} == "$prefix"*.sql ]] || fail "expected $prefix at ${files[index]}"
done

# Hold GET_LOCK on the same connection that executes SQL. Losing that
# connection aborts the run. A second upgrader rechecks the ledger after
# acquiring the lock, including if its predecessor died after a DDL commit.
coproc CLIENT { exec mariadb --protocol=tcp -h "$BACKUP_HOST" -u "$MARIADB_USER" \
    --database="$MARIADB_DATABASE" --batch --raw --skip-column-names --unbuffered --skip-reconnect; }
client_pid=$CLIENT_PID
trap 'kill "$client_pid" 2>/dev/null || true; wait "$client_pid" 2>/dev/null || true; rm -rf -- "$snapshot"' EXIT
exec {input}>&"${CLIENT[1]}" {output}<&"${CLIENT[0]}"

query() {
    local row
    rows=()
    printf '%s\n%s\n' "$1" "SELECT 'jamera_migration_query_finished';" >&"$input"
    while IFS= read -r row <&"$output"; do
        [[ "$row" != jamera_migration_query_finished ]] || return 0
        rows+=("$row")
    done
    fail "database session stopped before the statement completed"
}
while true; do
    query "SELECT GET_LOCK(CONCAT('jamera-schema-', MD5(DATABASE())), 30);"
    case "${rows[*]}" in
        1) break ;;
        0) echo "[migrate] waiting for another migration to finish" ;;
        *) fail "could not acquire the database migration lock" ;;
    esac
done
query "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name='schema_migrations';"
history=()
if [[ ${rows[*]} == 1 ]]; then
    query 'SELECT version, checksum FROM schema_migrations ORDER BY version;'
    history=("${rows[@]}")
fi
(( ${#history[@]} <= ${#files[@]} )) || fail "database has migrations newer than this build"
checksums=()
for index in "${!files[@]}"; do
    digest=$(sha256sum "${files[index]}")
    checksums+=("${digest%% *}")
    if (( index < ${#history[@]} )); then
        expected="$((index + 1))"$'\t'"${checksums[index]}"
        [[ ${history[index]} == "$expected" ]] || fail "migration history mismatch at version $((index + 1))"
    fi
done
if (( ${#files[@]} == ${#history[@]} )); then
    echo "[migrate] schema at version ${#files[@]}"
    exit 0
fi

backup_root="${BACKUP_DIR:-/backups}/pre-migration"
mkdir -p "$backup_root"
backup=$(mktemp -d "$backup_root/before-$((${#history[@]} + 1))-XXXXXXXX")
BACKUP_DIR="$backup" sh /backup.sh once
for ((index=${#history[@]}; index<${#files[@]}; index++)); do
    version=$((index + 1))
    echo "[migrate] applying ${files[index]##*/}"
    cat "${files[index]}" >&"$input"
    query ""
    query "INSERT INTO schema_migrations (version, checksum) VALUES ($version, '${checksums[index]}');"
    query "COMMIT;"
done
echo "[migrate] schema at version ${#files[@]}. Pre-migration backup in $backup"
