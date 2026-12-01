#!/bin/sh
# Freeze the clock so manual and scheduled attempts have the same timestamp.
set -eu
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/bin" "$work/backups"
cat > "$work/bin/date" <<'SH'
#!/bin/sh
echo 20260101T000000Z
SH
cat > "$work/bin/mariadb-dump" <<'SH'
#!/bin/sh
echo "-- $DUMP_LABEL"
[ "$DUMP_LABEL" != failed ] || exit 1
echo '-- Dump completed'
SH
chmod +x "$work/bin/"*
export PATH="$work/bin:$PATH" BACKUP_DIR="$work/backups"
export MARIADB_DATABASE=test MARIADB_USER=test MARIADB_PASSWORD=test BACKUP_KEEP=3
DUMP_LABEL=first sh docker/backup.sh once
if DUMP_LABEL=failed sh docker/backup.sh once; then exit 1; fi
first="$BACKUP_DIR/test-20260101T000000Z.sql.gz"
gzip -dc "$first" | grep -Fxq -- '-- first'
DUMP_LABEL=second sh docker/backup.sh once & second=$!
DUMP_LABEL=third sh docker/backup.sh once & third=$!
wait "$second"
wait "$third"
set -- "$BACKUP_DIR/"*.sql.gz
[ "$#" -eq 3 ]
gzip -dc "$@" | sort > "$work/lines"
for label in first second third; do grep -Fxq -- "-- $label" "$work/lines"; done
for label in fourth fifth; do
    BACKUP_KEEP=1 DUMP_LABEL="$label" sh docker/backup.sh once
    set -- "$BACKUP_DIR/"*.sql.gz
    [ "$#" -eq 1 ]
    gzip -dc "$1" | grep -Fxq -- "-- $label"
done
echo 'PASS: three complete same-second dumps survived one failed attempt'
