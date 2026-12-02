# Integration tests

End-to-end tests that boot the real server and MariaDB in Docker and talk to
the server over TCP with a small Python client for the 7.6 protocol.

```bash
python3 -m pip install -r tests/integration/requirements.txt
tests/run-integration-tests.sh            # extra args go to pytest, e.g. -v -k walk
```

The runner builds the image from `docker/Dockerfile`, starts
`docker/docker-compose.test.yml` under its own compose project, waits until
the server accepts logins, runs pytest, prints the server and database logs
if anything fails, and removes the stack (`JAMERA_TEST_KEEP=1` keeps it).
The first build takes several minutes, more under emulation on ARM.

The default test world has 1,089 walkable tiles and a town 3 temple at
(128, 128, 7). The fixture in `fixtures/small-world/` is mounted read-only
in the test stack. Run `python3 tests/integration/fixtures/small-world/generate.py`
from the repository root to regenerate its OTBM after editing the layout.
The normal server image still ships the full world. Both test worlds use
the same image, MariaDB seed, test accounts and scripts. After import, the
small test database clears the full world's house-item blobs because their
tile coordinates belong to the full map. CI runs the entire
suite on each world. To exercise the original world locally, run
`JAMERA_TEST_WORLD=full tests/run-integration-tests.sh`.

Each full-world server needs about 2.6 GiB of memory once the map is loaded. On Docker
Desktop with the default 4 GiB VM, a second server (the dev stack plus a test
stack, or two test stacks) gets OOM-killed during startup; the runner then
reports `oom_killed=true`. Give the VM more memory or stop the other stack.

## Running several stacks at once

The test stack has no fixed container names and no persistent volume (the
database is on a tmpfs and reloads from `ot_teste3.sql` on every run). Each
run needs only its own port; the subnet and project name are derived from it:

```bash
JAMERA_TEST_PORT=17172 tests/run-integration-tests.sh
```

| Variable | Default |
| -------- | ------- |
| `JAMERA_TEST_PORT` | `17171`, bound to `127.0.0.1` only |
| `JAMERA_TEST_SUBNET_PREFIX` | `172.29.<port % 256>` (a `/24`) |
| `JAMERA_TEST_PROJECT` | `jamera-it-<port>` |
| `JAMERA_TEST_WORLD` | `small`, or `full` for the shipped map |
| `OTSERV_CONFIG_OVERRIDES` | empty: Lua appended to `config.lua` for the whole run |

Nothing is reachable from the network: the game port is published on
`127.0.0.1` only and MariaDB is not published.

## Test data

`fixtures/test-characters.sql` is loaded after the dump, in the test stack
only. Account `7600` / password `test` owns four ordinary characters
(`Test One` to `Test Four`, access 0) that start at the temple of town 3.
Use them rather than GOD Bruno: GMs are exempt from some rules, such as the
idle kick. Account `1` / `1` (GOD Bruno) is also there.

## Writing tests

`tibia76.py` is the client; `conftest.py` provides the fixtures.

```python
from tibia76 import Direction

def test_example(connect, server_control):
    conn = connect("Test One")          # logged in; conn.position is known
    sent = conn.move(Direction.NORTH)   # 0x65-0x68; returns monotonic send time
    move = conn.wait_for_self_move(5)   # parses our own 0x6D move
    latency = move.received_at - sent
    conn.stop_walk()                    # 0x69

    with server_control.config({"MaxIdleTime": 0}):   # restarts otserv
        conn = connect("Test Two")
        closed_at = conn.wait_closed(timeout=150)     # server closed the socket
    print(server_control.logs())
```

- Call `state = conn.initial_state()` to decode the first map from its wire
  boundaries through inventory, stats and skills. Tile stacks contain
  `WireItem(sprite_id, subtype)` values and creature IDs. For example,
  `state.creatures[conn.player_id].position` gives the player's tile as
  reported in the map. Item widths come from the effective Docker overlay.
- Every server frame is kept in `conn.frames` with its arrival time
  (`time.monotonic()`). The server batches several messages into one frame,
  and existing movement and text helpers search subsequent frames for known
  values (`find_self_move`, `Frame.contains_string`).
- `conn.wait_for(predicate, timeout)` reads until a frame matches;
  `wait_closed` returns when the server closes the connection. Timeouts raise
  `TimeoutError`, a closed connection raises `ConnectionClosed`.
- The client answers the server's pings while it waits (`keepalive=True`).
  Pings do not reset the idle timer.
- `server_control.config(...)` recreates only the otserv container with
  extra `config.lua` values and restores the baseline afterwards. Each
  restart reloads the map, so use it sparingly.

To run pytest against a stack that is already up (for example one started
with `JAMERA_TEST_KEEP=1`), set `JAMERA_TEST_PORT` and run `python3 -m pytest`
from this directory. Tests that use `server_control` also need
`JAMERA_TEST_COMPOSE_PROJECT` and `JAMERA_TEST_COMPOSE_FILE`.

## Sanitizer run on amd64

Build the instrumented image with `docker build --build-arg SANITIZE=1 -f docker/Dockerfile -t jamera-sanitizer-otserv .`.
Create an empty report directory writable by container UID 1000, then run
`JAMERA_TEST_PROJECT=jamera-sanitizer JAMERA_TEST_NO_BUILD=1 JAMERA_TEST_SANITIZER_REPORTS=/absolute/path/to/reports tests/run-integration-tests.sh -v`.
Inspect that directory after teardown. ASan and UBSan write findings there
even when an individual test recreates the server. CI fails on any report.

### Comparing startup memory

Apply the `profile-world` label to a pull request before pushing the revision to
measure. CI runs its merge image and base image on the same amd64 runner. For
each map the job alternates three cold-process starts per revision, each with a
fresh database volume and a decoded game login. The log reports map loading
time, time to login, container memory, process RSS and the process high-water
mark. Later starts can use the runner's filesystem cache.

The disposable server schedules daily maintenance roughly twelve hours after each start. A test can set `serverSaveHour` explicitly. The deployed world keeps its configured maintenance hour.

For Lua registry profiling, set `JAMERA_PROFILE_SCRIPT_UIDS=1` in the game process environment. Each save logs the number of global item entries and the number with an empty pointer. The integration suite enables it on a disposable server for six ordinary player logins and delayed callbacks.
