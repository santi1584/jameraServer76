#!/bin/sh
# End-to-end check of docker/backup.sh against throwaway MariaDB containers:
# load ot_teste3.sql, take a dump, check retention, restore the dump into a
# second fresh database and compare the row count of `players`.
# Needs only docker. Everything it creates is removed on exit and uses unique
# names, so it never touches a running compose stack.
set -eu
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
IMAGE=mariadb:10.6
docker run --rm --network none --user "$(id -u):$(id -g)" -v "$ROOT:/repo:ro" \
    -w /repo --entrypoint sh "$IMAGE" tests/test-backup-collision.sh
ID="dbbackup-test-$$"
NET="$ID-net"
SRC="$ID-src"
DST="$ID-dst"
WORK="$(mktemp -d)"
PASS=test-pass-not-for-prod
chmod 777 "$WORK"

src_id=
dst_id=
net_id=
cleanup() {
	for container in "$src_id" "$dst_id"; do
		if [ -n "$container" ]; then docker rm -f "$container" >/dev/null 2>&1 || true; fi
	done
	if [ -n "$net_id" ]; then docker network rm "$net_id" >/dev/null 2>&1 || true; fi
	rm -rf "$WORK"
}
trap cleanup EXIT

fail() { echo "FAIL: $*" >&2; exit 1; }

wait_ready() {
	i=0
	until docker exec "$1" mariadb -uotserv -p"$PASS" -e 'select 1' ot_teste3 >/dev/null 2>&1; do
		i=$((i + 1)); [ "$i" -lt 90 ] || { docker logs "$1" | tail -20; fail "$1 not ready"; }
		sleep 2
	done
}

net_id=$(docker network create "$NET")
# Override the image-declared data volume for both disposable databases.
src_id=$(docker create --name "$SRC" --network "$net_id" --tmpfs /var/lib/mysql \
	-e MARIADB_ROOT_PASSWORD="$PASS" -e MARIADB_DATABASE=ot_teste3 \
	-e MARIADB_USER=otserv -e MARIADB_PASSWORD="$PASS" \
	-v "$ROOT/ot_teste3.sql:/docker-entrypoint-initdb.d/01-schema.sql:ro" "$IMAGE")
docker start "$src_id" >/dev/null
# The init script runs on a temporary server first; wait until the real one
# (the one that has the data loaded) answers.
wait_ready "$src_id"
sleep 5
wait_ready "$src_id"

expected="$(docker exec "$src_id" mariadb -uotserv -p"$PASS" -N -e 'select count(*) from players' ot_teste3)"
[ "$expected" -gt 0 ] || fail "source players table is empty"
echo "source players rows: $expected"

run_backup() {
	docker run --rm --network "$net_id" --user "$(id -u):$(id -g)" \
		-e MARIADB_DATABASE=ot_teste3 -e MARIADB_USER=otserv -e MARIADB_PASSWORD="$PASS" \
		-e BACKUP_HOST="$SRC" -e BACKUP_KEEP=3 \
		-v "$ROOT/docker/backup.sh:/backup.sh:ro" -v "$WORK:/backups" \
		--cap-drop ALL --security-opt no-new-privileges:true --read-only \
		"$IMAGE" sh /backup.sh once
}

# Pre-seed old dumps so retention has something to delete.
for d in 20200101T000000Z 20200102T000000Z 20200103T000000Z; do
	echo "-- old" | gzip > "$WORK/ot_teste3-$d.sql.gz"
done

run_backup
sleep 1
run_backup

count="$(ls "$WORK"/ot_teste3-*.sql.gz | wc -l | tr -d ' ')"
[ "$count" = 3 ] || { ls "$WORK"; fail "expected 3 files after retention, found $count"; }
[ ! -e "$WORK/ot_teste3-20200101T000000Z.sql.gz" ] || fail "oldest file was not pruned"
[ ! -e "$WORK/ot_teste3-20200102T000000Z.sql.gz" ] || fail "second oldest file was not pruned"
[ -e "$WORK/ot_teste3-20200103T000000Z.sql.gz" ] || fail "kept pre-seeded file is gone"
ls "$WORK"/*.tmp >/dev/null 2>&1 && fail "leftover temp file"
echo "dump + retention OK: $(ls "$WORK" | tr '\n' ' ')"

latest="$(ls "$WORK"/ot_teste3-*.sql.gz | sort | tail -n 1)"
gzip -dc "$latest" | tail -n 1 | grep -q '^-- Dump completed' || fail "latest dump is incomplete"

# Restore into a second, fresh server (as root: triggers carry DEFINER=root).
dst_id=$(docker create --name "$DST" --network "$net_id" --tmpfs /var/lib/mysql \
	-e MARIADB_ROOT_PASSWORD="$PASS" -e MARIADB_DATABASE=ot_teste3 \
	-e MARIADB_USER=otserv -e MARIADB_PASSWORD="$PASS" "$IMAGE")
docker start "$dst_id" >/dev/null
wait_ready "$dst_id"; sleep 5; wait_ready "$dst_id"
gzip -dc "$latest" | docker exec -i "$dst_id" mariadb -uroot -p"$PASS" ot_teste3
actual="$(docker exec "$dst_id" mariadb -uotserv -p"$PASS" -N -e 'select count(*) from players' ot_teste3)"
[ "$actual" = "$expected" ] || fail "restored players rows $actual != $expected"
echo "restored players rows: $actual"
echo "PASS"
