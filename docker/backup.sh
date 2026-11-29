#!/bin/sh
# Database backup loop for the db-backup compose service.
#
# Dumps the game database with mariadb-dump into $BACKUP_DIR as
# <db>-<UTC timestamp>.sql.gz, keeps the newest $BACKUP_KEEP files and
# deletes the rest. Runs one dump shortly after start, then one every
# $BACKUP_INTERVAL seconds. `backup.sh once` takes a single dump and exits
# (used for manual backups and by tests/test-db-backup.sh).
#
# Environment:
#   MARIADB_DATABASE / MARIADB_USER / MARIADB_PASSWORD   credentials (required)
#   BACKUP_HOST      DB host                      (default 172.28.0.10)
#   BACKUP_DIR       output directory             (default /backups)
#   BACKUP_KEEP      number of dumps to keep      (default 7)
#   BACKUP_INTERVAL  seconds between dumps        (default 86400)
#   BACKUP_DELAY     seconds before first dump    (default 30)
set -u

HOST="${BACKUP_HOST:-172.28.0.10}"
DIR="${BACKUP_DIR:-/backups}"
KEEP="${BACKUP_KEEP:-7}"
INTERVAL="${BACKUP_INTERVAL:-86400}"
DELAY="${BACKUP_DELAY:-30}"
DB="${MARIADB_DATABASE:?MARIADB_DATABASE is required}"
export MYSQL_PWD="${MARIADB_PASSWORD:?MARIADB_PASSWORD is required}"

case "$KEEP" in ''|*[!0-9]*|0) echo "backup: BACKUP_KEEP must be a positive integer" >&2; exit 2;; esac

log() { echo "[backup] $(date -u +%Y-%m-%dT%H:%M:%SZ) $*"; }

prune() {
	# Names embed a sortable UTC timestamp, so lexical order is age order.
	ls -1 "$DIR"/"$DB"-*.sql.gz 2>/dev/null | sort -r | awk -v keep="$KEEP" 'NR > keep' |
	while IFS= read -r old; do
		log "removing old backup $old"
		rm -f -- "$old"
	done
}

dump_once() {
	out="$DIR/$DB-$(date -u +%Y%m%dT%H%M%SZ).sql"
	if mariadb-dump -h "$HOST" -u "$MARIADB_USER" --single-transaction --routines \
		--default-character-set=utf8mb4 "$DB" > "$out" &&
		tail -n 1 "$out" | grep -q '^-- Dump completed' &&
		gzip -f "$out"; then
		log "wrote $out.gz ($(wc -c < "$out.gz") bytes)"
		prune
	else
		log "ERROR: dump failed, discarding partial file" >&2
		rm -f -- "$out" "$out.gz"
		return 1
	fi
}

if [ "${1:-}" = "once" ]; then
	dump_once
	exit $?
fi

log "keeping $KEEP backups in $DIR, every ${INTERVAL}s, first in ${DELAY}s"
sleep "$DELAY"
while :; do
	dump_once || true
	sleep "$INTERVAL"
done
