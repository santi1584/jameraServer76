# Rebuilding the server

Read the entries since your last rebuild before updating a running world.
Keep the MariaDB volume and verify a restorable backup first. The seed
dump initializes an empty volume. Keep the current volume when rebuilding.
`docker compose down -v` removes the volume and deletes saved progress.

| Change | What the operator or player will notice |
| --- | --- |
| [Town area export](protocol/town-areas.md) | Generate the web client's music zones offline with `python3 tools/export-town-areas.py --client-zones`. No rebuild is required. |
| [#52, combat and looting tests](https://github.com/santi1584/jameraServer76/pull/52) | CI checks that gold taken from a defeated monster survives logout. No operator action is required. |
| [NPC dialogue hints](protocol/npc-keywords.md) | Enable both `enableNpcKeywordHints` and capability negotiation, then restart to offer contextual NPC words to compatible clients. Both default to false. |
| [#51, NPC conversation tests](https://github.com/santi1584/jameraServer76/pull/51) | CI checks Quentin's greeting and reply on both maps. No operator or client action is required. |
| [#46, container and spell tests](https://github.com/santi1584/jameraServer76/pull/46) | No operator action is required. The integration suite now checks eating, container updates, ordinary chat and a light spell. |
| [#47, stock reconnect](https://github.com/santi1584/jameraServer76/pull/47) | An authenticated game login can replace the existing character connection. Serialize reconnect attempts and rebuild the client view from the login response. No new setting or wire message is required. |
| [#43, operator upgrade notes](https://github.com/santi1584/jameraServer76/pull/43) | Read this history before a manual rebuild. |
| [Held-walk test route](https://github.com/santi1584/jameraServer76/issues/121) | The walking test character starts away from moving NPCs. Existing gameplay and maps are unchanged. |
| [#85, item use during a step](https://github.com/santi1584/jameraServer76/pull/85) | An early movement request keeps the existing item-use deadline. Completing another step and using an item still apply their usual cooldowns. |
| Duplicate movement registrations | Startup no longer repeats warnings for the shipped step tiles, ring and necklace. Their existing handlers still run. |
| [#87, Marvik spawn](https://github.com/santi1584/jameraServer76/pull/87) | Marvik loads at his existing underground spawn after rebuild. His spell list and prices use the existing NPC definition. |
| [#42, test world](https://github.com/santi1584/jameraServer76/pull/42) | The integration runner now defaults to a 33×33 test world. Set `JAMERA_TEST_WORLD=full` to test the shipped map. The deployed world and saved houses use their existing configuration. |
| [Daily maintenance in tests](https://github.com/santi1584/jameraServer76/issues/144) | Disposable worlds schedule maintenance away from independent timer checks. Deployed worlds keep their configured hour. |
| [#93, tile memory](https://github.com/santi1584/jameraServer76/pull/93) | The game allocates a tile’s creature list on first use. Rebuild normally using the existing map and volume. |
| [#40, backup publication](https://github.com/santi1584/jameraServer76/pull/40) | New snapshot files are owner-readable only. Distinct successful snapshots from the same second are retained according to BACKUP_KEEP. Existing archives remain restorable. |
| [#90, optional password upgrades](https://github.com/santi1584/jameraServer76/pull/90) | Migration 0002 adds a format marker and preserves every existing credential. Keep the backup and retain the volume. The default `upgradePasswordsToArgon2id = false` keeps the configured legacy login behavior. Enabling it converts a password after a correct login. Converted accounts require a build that supports Argon2id even if further upgrades are turned off. |
| [#38, startup migrations](https://github.com/santi1584/jameraServer76/pull/38) | Log players out, stop the old game, retain the MariaDB volume and ensure `docker/backups/` is writable by `BACKUP_UID:BACKUP_GID` (default `1000:1000`). On `docker compose up --build`, the migration service takes a restorable dump under `backups/pre-migration/` before creating the version ledger. Existing player data is preserved. See [migration and restore instructions](../docker/README.md). |
| [Account and character settings storage](https://github.com/santi1584/jameraServer76/issues/127) | Migration 0003 adds two empty settings tables. Keep the existing database volume and writable pre-migration backup directory. Existing players need no conversion. |
| [#41, Docker networking](https://github.com/santi1584/jameraServer76/pull/41) | The Compose bridge allows outbound connections. MariaDB is unpublished, and the game port binds to host loopback. Apply host firewall rules if the deployment requires egress restrictions. |
| [#37, integration client](https://github.com/santi1584/jameraServer76/pull/37) | The test client reads the login map, inventory and player stats. No operator action is required. |
| [Protocol capabilities](protocol/capabilities.md) | Set `enableProtocolCapabilities = true` to advertise enabled extensions to clients that explicitly request them at game login. The option defaults to false. |
| [#79, self-targeted use](https://github.com/santi1584/jameraServer76/pull/79) | Enable `allowBattleWindowSelfUse` explicitly to allow a client to target its own character ID with the existing [battle-window operation](protocol/self-target.md). The default is off. |
| [Unreadable binary house storage](https://github.com/santi1584/jameraServer76/issues/105) | A database error while reading saved house items stops startup. Restore access and restart with the existing volume. An empty map_store table is valid. |
| [House ownership and invitations](https://github.com/santi1584/jameraServer76/issues/149) | If the game cannot read stored owners and access lists, restore database access and restart. A genuinely empty world can start normally. |
| [Dormant player conditions](https://github.com/santi1584/jameraServer76/issues/53) | Offline rent, depot and bank updates preserve stored player conditions until the next login. Existing saved conditions retain their format. |
| [#55, container shutdown](https://github.com/santi1584/jameraServer76/pull/55) | Use an ordinary Compose stop and allow the two-minute grace period for the final save. Verify a successful exit before rebuilding. Forced termination can still discard progress. |
| [#34, maintained sources](https://github.com/santi1584/jameraServer76/pull/34) | Edit the maintained C++ in `source 7.6/`. Where an overlay exists under `overrides/`, edit that copy because it is applied during image construction. |
| [#96, duplicate CI runs](https://github.com/santi1584/jameraServer76/pull/96) | CI checks an identical branch and PR tree once when the matching PR suite already exists. No operator action is required. |
| [Pinned CI builder](https://github.com/santi1584/jameraServer76/issues/60) | CI retries a transient BuildKit image pull up to three times. No operator action is required. |
| [#33, CI image reuse](https://github.com/santi1584/jameraServer76/pull/33) | No operator action required. CI now runs the integration suite against the image built in the same workflow. |
| [#49, sanitizer checks](https://github.com/santi1584/jameraServer76/pull/49) | The instrumented image is for testing. Ordinary builds keep the existing command set, saved field layout and network wire format. No operator action is required. |
| [#25, queued walking](https://github.com/santi1584/jameraServer76/pull/25) | An early step runs when the previous step ends. Stop-walk cancels a queued step. The existing 7.6 movement messages still work. |
| [#76, batch saves](https://github.com/santi1584/jameraServer76/pull/76) | Large saves now include the last row after a full SQL batch. No migration is needed. A previously omitted row can only be recovered from another copy, such as an earlier backup. |
| [#22, network replies](https://github.com/santi1584/jameraServer76/pull/22) | The server sends a task's output at the end of that task and enables TCP_NODELAY. Clients receive faster replies using the same protocol. |
| [Waypoint names](https://github.com/santi1584/jameraServer76/issues/104) | Staff can save, visit and delete waypoint names containing ordinary quotes with the existing commands. Existing locations remain available. |
| [#97, transaction rollback](https://github.com/santi1584/jameraServer76/pull/97) | The database guard rolls back rejected commits on the same connection. No migration or operator action is required. |
| [#84, startup script state](https://github.com/santi1584/jameraServer76/pull/84) | Startup exits if global script storage cannot be read. Restore database access before restarting. An empty table is valid. |
| [#54, global storage](https://github.com/santi1584/jameraServer76/issues/54) | Failed inserts during a global script-storage save retain the previously committed keys in the seed InnoDB database. No migration or configuration change is required. |
| [#21, periodic saves](https://github.com/santi1584/jameraServer76/pull/21) | The default, `mapSaveFrequence = 0`, keeps house items on the periodic player-save interval. A positive value saves house items on a separate interval in minutes. A crash between saves can lose or duplicate an item moved between a house and a player. |
| [#94, idle reconnect test](https://github.com/santi1584/jameraServer76/pull/94) | CI checks that an idle-kicked player can move after reconnecting even with an occupied neighbour. No operator action is required. |
| [#20, idle kick](https://github.com/santi1584/jameraServer76/pull/20) | An idle kick sends the player a message and closes the socket so the client can return to login. |
| [#63, carried-item lookup](https://github.com/santi1584/jameraServer76/issues/63) | A bound apple can use the existing carried-item source with its backpack closed. See the [stock payload](protocol/carried-item.md). No server option is required. |
| [#19, integration tests](https://github.com/santi1584/jameraServer76/pull/19) | The test runner creates a disposable Compose stack. Its optional `OTSERV_CONFIG_OVERRIDES` environment variable appends Lua assignments and defaults to empty. Continue to start the game with the ordinary dev Compose file. |
| [#73, login-screen status](https://github.com/santi1584/jameraServer76/issues/73) | A gateway can poll the existing [count-only status request](protocol/status.md). No server option is required. |
| [#18, database backups](https://github.com/santi1584/jameraServer76/pull/18) | Create `docker/backups/` with ownership matching `BACKUP_UID` and `BACKUP_GID` (both default to 1000). The new Compose service takes a daily dump and keeps `BACKUP_KEEP=7` by default. It replaces `DatabaseBackupAtSave`. See the [backup and restore instructions](../docker/README.md#backups). |

Add an entry with each subsequent change, including the default for new options, the migration
path for existing volumes, and any action needed by a stock or web client.

- MySQL statement and transaction errors in normal builds now identify the operation, error number and SQLSTATE. Operator-enabled debug SQL builds still trace query text.
- Periodic save logs report refused player or map writes and still schedule the next save. A successful neighboring player save is retained.

- Startup, periodic save and graceful shutdown outcomes in container output include a UTC timestamp and severity. Existing save duration text can still be matched.
Starting at the exact daily save-warning second now schedules the warning on the next server tick. The configured save hour and countdown are preserved. [#139](https://github.com/santi1584/jameraServer76/issues/139)
