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

dump_once() (
	umask 077
	export LC_ALL=C
	# Snapshot acquisition and pruning must agree on age. A slower earlier
	# dump cannot publish last and displace a newer one at BACKUP_KEEP=1.
	exec 9>>"$DIR/.backup.lock"
	flock -x 9 || return 1
	stage=$(mktemp -d "$DIR/.dump-XXXXXXXX") || return 1
	trap 'rm -rf -- "$stage"' EXIT
	trap 'exit 1' HUP INT TERM
	stamp=$(date -u +%Y%m%dT%H%M%SZ) || return 1
	if mariadb-dump -h "$HOST" -u "$MARIADB_USER" --single-transaction --routines \
		--default-character-set=utf8mb4 "$DB" > "$stage/dump.sql" &&
		tail -n 1 "$stage/dump.sql" | grep -q '^-- Dump completed' &&
		gzip "$stage/dump.sql"; then
		# A rename on the same filesystem exposes only a completed gzip stream.
		out="$DIR/$DB-$stamp.sql.gz"
		# Retention may already have pruned the unsuffixed or earlier files.
		# Fixed-width suffixes sort in publication order within one timestamp.
		serial=
		[ ! -e "$out" ] || serial=1
		for archive in "$DIR/$DB-$stamp"_????????.sql.gz; do
			[ -f "$archive" ] || continue
			digits=${archive%.sql.gz}
			digits=${digits##*_}
			case "$digits" in *[!0-9]*) continue ;; esac
			serial=$(expr "$digits" + 1) || return 1
		done
		if [ -n "$serial" ]; then
			out=$(printf '%s/%s-%s_%08d.sql.gz' "$DIR" "$DB" "$stamp" "$serial")
		fi
		mv -- "$stage/dump.sql.gz" "$out" || return 1
		log "wrote $out ($(wc -c < "$out") bytes)"
		prune
	else
		log "ERROR: dump failed, discarding partial file" >&2
		return 1
	fi
)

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
