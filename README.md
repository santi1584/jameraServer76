# jameraServer76

A Tibia 7.6 OpenTibia server (C++ source in `source 7.6/`, game data in
`data/`), forked from the 2017 "Jamera OldSchool" server and maintained as a
local development target. It ships the original map, monsters, items, NPCs
and quests, plus a few protocol additions such as the NPC shop window (see
`docs/protocol/`).

This fork serves the **otclient-web** browser client: the server speaks the
7.6 wire protocol on port 7171 and the web client connects to it.

## Quick start

The server runs only through Docker. Full details, hardening notes and
troubleshooting are in [`docker/README.md`](docker/README.md).

```bash
cd docker
mkdir -p backups              # writable by the backup/migration user
docker compose up --build      # first build takes a few minutes
```

On first boot MariaDB loads `ot_teste3.sql` (an anonymized copy of the
original world: houses, guilds and characters intact, personal data
removed), then the server starts on `127.0.0.1:7171`.

## Dev login

| Account | Password |
| ------- | -------- |
| `1`     | `1`      |

Account 1 owns the god character **GOD Bruno**. It is seeded by the SQL
dump, so no manual setup is needed. To reset the world to this state, run
`docker compose down -v && docker compose up` from `docker/`.

These credentials, and the database credentials in `config.lua` and
`docker/docker-compose.yml`, are for local development only. Don't expose
the server beyond `localhost`.

## Customizing: `overrides/`

Changes to the server go in `overrides/` as full-file copies, so the
upstream `source 7.6/` and `data/` trees stay untouched. The Docker build
lays `overrides/source/` and `overrides/data/` over them before compiling.
See [`overrides/README.md`](overrides/README.md) for the workflow and
`overrides/diff.sh` for a diff of everything customized.

## Layout

- `source 7.6/`: C++ server source (built inside Docker)
- `data/`: game data (map, monsters, NPCs, spells, scripts)
- `config.lua`: server config; `docker/entrypoint.sh` rewrites its SQL
  settings from the compose environment at startup
- `ot_teste3.sql`: database schema and seed data
- `overrides/`: local customizations layered over `source 7.6/` and `data/`
- `docker/`: Dockerfile, compose stack and docs
- `docs/`: protocol notes
- `tests/`: Lua tests (`tests/run-lua-tests.sh`) and end-to-end tests that
  boot the server in Docker and drive it over TCP
  (`tests/run-integration-tests.sh`, see
  [`tests/integration/README.md`](tests/integration/README.md))

## License

GPL; see `General Public License.TXT`.
