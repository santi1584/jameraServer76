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
dump, so no manual setup is needed. On a disposable dev stack,
`docker compose down -v && docker compose up` from `docker/` deletes the
database volume and all saved progress, then recreates the seeded world.
Use migrations to upgrade a database you want to keep.

These credentials, and the database credentials in `config.lua` and
`docker/docker-compose.yml`, are for local development only. Don't expose
the server beyond `localhost`.

## Editing the server

Edit C++ in `source 7.6/` and game data in `data/`. First check whether
the same relative path exists under `overrides/source/` or `overrides/data/`.
If it does, edit the overlay copy, since that is what Docker puts in the
image. See the [overlay guide](overrides/README.md) and [repository
conventions](AGENTS.md).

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
