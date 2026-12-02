# jameraServer76 — dockerized

Builds the Tibia 7.6 server from source and runs it in a hardened Docker
container, so we can develop client software against a real wire-level 7.6
protocol target without running 2017-era server code directly on the host.

**Development use only.** Credentials below are intentionally trivial; do
not expose port 7171 to anything beyond `localhost`.

## What's running

The Compose stack runs these services on a bridge network:

- **`jamera-mariadb`** — MariaDB 10.6 holding accounts/characters/items.
  Schema and seed data (anonymized world plus the dev account) bootstrap
  from `../ot_teste3.sql` on first boot.
- **`jamera-otserv`** — the compiled `otserv` binary. Non-root, read-only
  root filesystem, no Linux capabilities, no-new-privileges. Listens on
  port 7171.
- **`db-migrate`** — checks the schema, backs up before pending changes,
  applies them, and exits before the server and daily backups start.

- **`jamera-db-backup`** — MariaDB 10.6 image running `backup.sh`: one
  database dump shortly after start, then one per day. See
  [Backups](#backups).

Only the otserv container's `7171` is exposed to the host, and only on
`127.0.0.1`. The mariadb port stays internal.

## Setup

Before rebuilding an existing world, read the [upgrade notes](../docs/upgrades.md).

You'll need [Docker Desktop](https://www.docker.com/products/docker-desktop/)
or a compatible engine. Tested on Intel macOS, should also work on Linux
and Apple-silicon macOS (via the amd64 emulation Docker Desktop provides).

```bash
git clone https://github.com/santi1584/jameraServer76.git
cd jameraServer76/docker
mkdir -p backups
docker compose up --build      # ~5–10 min first build
```

The first boot does a lot:
1. Builds the otserv image (compiles 72k LOC of C++; subsequent builds are
   cached and take <30 seconds unless source changes).
2. Pulls the mariadb image.
3. mariadb runs the SQL dump to create the schema and seed data.
4. db-migrate checks the healthy database. The game and daily backup service
   start once the check and any pending migrations finish.

You'll see otserv output ending with `Tibia World RPG OldSchool Server
Running...` once it's accepting connections.

## Verifying

```bash
# Simple TCP probe — server should accept the connection
nc -zv localhost 7171

# Watch the otserv logs
docker compose logs -f otserv
```

## Common operations

```bash
# Stop everything
docker compose down

# Stop and wipe the database (fresh accounts/characters next boot)
docker compose down -v

# Rebuild just the otserv image (if you edited the C++ source)
docker compose build otserv

# Logged build (for debug runs that need to capture output)
./build.sh   # tees stdout/stderr to build.log

# Shell into the running otserv container
docker compose exec otserv bash

# Shell into the mariadb container to inspect schema
docker compose exec mariadb mariadb -uotserv -pdev-otserv-pass-not-for-prod ot_teste3
```

## Backups

### Upgrading an existing volume

Before a rebuild, keep the current database volume and create `docker/backups/`
with write access for `BACKUP_UID` and `BACKUP_GID` (both default to 1000).
Have players log out and stop the old game process before a schema upgrade.
`docker compose up --build` starts the one-shot `db-migrate` service after
MariaDB is healthy. It checks ordered SQL files against `schema_migrations`
under a database lock. If any are pending, it takes a complete compressed
dump in a new directory under `backups/pre-migration/`. The normal daily
retention applies only to dumps in the top-level backup directory.

The server starts after the migration service succeeds. A failed backup or
SQL statement leaves startup blocked. Inspect `docker compose logs db-migrate`,
correct the cause and run `docker compose up` again. Previously completed
versions are checksum-verified on each run. A database newer than the checkout
requires a compatible checkout or a restore into a fresh volume.

Add SQL files to `docker/migrations/` in sequence (`0001-name.sql`, etc.).
Use additive operations that can be rerun after an interruption. MariaDB can
commit DDL before the rest of the file succeeds. Keep applied files immutable.
Version 1 adds only the migration ledger. Verify backups and restoration with
`bash tests/test-migrations.sh`.

### Daily backups

The `db-backup` service runs `mariadb-dump --single-transaction` (a
consistent snapshot, no table locks, the game keeps running) and writes
gzipped dumps to **`docker/backups/`** on the host (gitignored), named
`ot_teste3-<UTC timestamp>.sql.gz`. The first dump is taken 30 seconds
after the stack starts, then one every 24 hours. Only the newest 7 files
are kept; set `BACKUP_KEEP=14` (shell or `docker/.env`) to change that.
The server's own `DatabaseBackupAtSave` option no longer exists: backups
happen outside the game process.

Create the folder before the first `up` so it is owned by you rather than
root: `mkdir -p docker/backups`. The container runs as UID/GID 1000; if
yours differs on Linux, set `BACKUP_UID` / `BACKUP_GID`.

Take a backup by hand (also prunes to the retention limit):

```bash
docker compose exec db-backup sh /backup.sh once
ls -l backups/
```

Restore into a separate Compose project. Keep the current database volume
until you have verified the restored world. Use a checkout compatible with
the chosen snapshot. Run these commands in Bash from `docker/`. Set `dump`
to the actual daily archive or the archive inside the pre-migration directory
printed by `db-migrate`.

```bash
set -euo pipefail
dump=/path/to/selected.sql.gz
gzip -t "$dump"
gzip -dc "$dump" | tail -n 1 | grep -q '^-- Dump completed'
restore_project="jamera-restore-$(date -u +%Y%m%d%H%M%S)"
if docker volume inspect "${restore_project}_mariadb-data" >/dev/null 2>&1; then
  echo "Choose a fresh restore project name" >&2
  exit 1
fi
# Log players out first. The fixed container names must be free.
docker compose down
docker compose -p "$restore_project" up -d --wait mariadb
gzip -dc "$dump" | docker compose -p "$restore_project" exec -T mariadb \
  sh -c 'MYSQL_PWD="$MARIADB_ROOT_PASSWORD" exec mariadb -uroot "$MARIADB_DATABASE"'
docker compose -p "$restore_project" exec -T mariadb \
  sh -c 'MYSQL_PWD="$MARIADB_ROOT_PASSWORD" exec mariadb -uroot "$MARIADB_DATABASE" -e "SELECT COUNT(*) FROM players"'
```

Verify the count and a known character's saved position or inventory against
the intended snapshot. Once verified, use `docker compose -p "$restore_project"
up -d --build` and keep that project name for subsequent commands. The
original project's volume is still available if verification fails.

`tests/test-db-backup.sh` exercises dump, retention and restore against
throwaway containers (needs only Docker) and runs in CI.

## Logging in

The SQL dump seeds a dev account: account `1`, password `1` (passwords are
stored as plain text, which is fine for local dev only). It owns the god
character `GOD Bruno`. Every other account in the dump has been anonymized
and has a random password, so use account 1. `docker compose down -v`
followed by `up` restores this state.

## Security notes

- Compose publishes the game port on IPv4 loopback and leaves MariaDB
  unpublished. The services share a user-defined bridge. Containers can
  initiate outbound connections subject to the host's routing and firewall.
- otserv runs as UID 1000, `read_only: true`, `cap_drop: ALL`,
  `no-new-privileges:true`. Blast radius of a hypothetical compromise is
  constrained by filesystem permissions, dropped capabilities, and the host's
  network policy. The game has a writable tmpfs at `/tmp`.
- The repo ships no prebuilt binaries; the `otserv` binary is always
  compiled from `source 7.6/` inside the builder stage.
- `config.lua` ships only local-dev DB settings matching
  `docker-compose.yml`. `entrypoint.sh` still rewrites the `SQL_*` lines
  from the `OTSERV_SQL_*` env vars at startup, so the compose file stays
  the single source of truth for the DB address and credentials.

## Modernization patches

The source in `../source 7.6/` is patched in this fork to compile with
modern gcc/g++:

- `std::tr1::unordered_map/set` → `std::unordered_map/set` (and the
  matching header includes). libstdc++ stopped shipping `<tr1/*>` headers
  around gcc 9.
- `Game::findItemOfType` had a `return false;` for a `NULL` cylinder in
  a function that returns `Item*`. Modern gcc rejects the implicit
  bool→pointer conversion even with `-fpermissive`. Changed to
  `return NULL;`.

The Dockerfile passes `-std=c++14 -fpermissive
-Wno-deprecated-declarations` and `-pthread` so the rest of the 2017
source compiles cleanly against Ubuntu 18.04's toolchain.

CI pins the Ubuntu base by digest and caches both stages' layers in GitHub
Actions. A cold build still downloads Bionic packages. The integration job
loads the image archive from the build job and runs Compose with
`--no-build`, including when a test recreates the server. The archive is
kept for one day. After it expires, rerun the full workflow to build a new
archive. Local Compose builds use the local Docker cache.

## Troubleshooting

**`otserv` exits immediately with a SQL error.** mariadb wasn't ready
when otserv started. The compose file uses a healthcheck-gated
`depends_on`, so this shouldn't happen — if it does, inspect
`docker compose logs mariadb` first.

**Port 7171 already in use.** Another process is bound to it.
`lsof -i :7171` to find it. Either kill it or change the host port
mapping in `docker-compose.yml` (the `ports:` line; container side stays
7171).

**Build fails during compile.** The source is from 2017; modern gcc may
flag warnings as errors in stricter modes. The Dockerfile already passes
`-fpermissive -Wno-deprecated-declarations` to soften that. If you hit a
new failure, run `./build.sh` so the full output is captured to
`build.log`.

### Optional password conversion

After migration 0002, the game can convert a verified plain, MD5 or SHA1
credential to Argon2id when `upgradePasswordsToArgon2id = true`. The shipped
default is false. Converted accounts continue to authenticate with the
option off. Keep the migration backup and use a build with scheme-1 support
when restoring a database that contains converted accounts.

Conversion uses an InnoDB row lock on the account. A simultaneous password
reset can make the game ask the client to retry. Reset tools must update both
the password and its format marker in one database statement. A new credential
in the configured legacy format uses `password_scheme=0`. Keep access to
backups and database query logs restricted because they can contain stored
password verifiers.

## Optional Rust route library

The normal build uses the C++ pathfinder. To link and check the versioned Rust
interface, use the following commands from the repository root with the usual
database volume in place.

```sh
docker compose -f docker/docker-compose.yml build --build-arg RUST_ROUTE=1 otserv
docker compose -f docker/docker-compose.yml up -d --no-build
```

The build pins the head of upstream PR 1 at
`9cc63b45bce43c7d9e9665058fa2db327f2b37b8`. Startup prints the verified ABI
and exits before opening a database connection on mismatch. When a player
walks to a wall to hang an item, the optional build copies the 33×33 walk-cost
grid around the player and compares the Rust route with the C++ directions.
The game always follows the C++ answer. Monster searches use their existing
path. Destinations outside the snapshot produce an outside-window diagnostic.
An ABI error or a difference prints the endpoints and result to the server log.

Matching routes are quiet during ordinary play. For a targeted measurement,
set `JAMERA_ROUTE_PROFILE=1` in the game container's environment. Each match
then prints the grid size, route length, and snapshot and search times in
microseconds. Restart without the variable to resume quiet comparisons.

For development, substitute a local upstream checkout with the same workspace
layout. This command uses the host architecture. Set `--platform linux/amd64`
when building for the amd64 Compose service on a different architecture.

```sh
docker buildx build --build-context route-source=../otserver-rust \
  --build-arg RUST_ROUTE=1 --load -t jamera-route-local -f docker/Dockerfile .
```
