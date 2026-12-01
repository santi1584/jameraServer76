"""Fixtures for the end-to-end tests.

The stack is started by tests/run-integration-tests.sh, which exports:

  JAMERA_TEST_HOST / JAMERA_TEST_PORT    where the game server listens
  JAMERA_TEST_COMPOSE_PROJECT / _FILE    so `server_control` can restart the
                                         server with other config values
  OTSERV_CONFIG_OVERRIDES                the run's baseline config overrides

Running pytest by hand against an already running stack works too; only
`server_control` needs the compose variables (its tests skip otherwise).
"""

from __future__ import annotations

import contextlib
import os
import subprocess
import time
from pathlib import Path
from typing import Dict, List, Optional, Union

import pytest

from tibia76 import ConnectionClosed, GameConnection, LoginError, fetch_character_list

TEST_ACCOUNT = 7600
TEST_PASSWORD = "test"
# Ordinary (group 1, access 0) characters seeded by fixtures/test-characters.sql.
TEST_CHARACTERS = ["Test One", "Test Two", "Test Three", "Test Four"]

DEV_ACCOUNT = 1
DEV_PASSWORD = "1"
DEV_CHARACTER = "GOD Bruno"

HOST = os.environ.get("JAMERA_TEST_HOST", "127.0.0.1")
PORT = int(os.environ.get("JAMERA_TEST_PORT", "17171"))
STARTUP_TIMEOUT = float(os.environ.get("JAMERA_TEST_STARTUP_TIMEOUT", "300"))


def wait_until_ready(host: str, port: int, timeout: float, check_running=None) -> None:
    """Block until the login server returns a character list. A merely open
    port is not enough: docker's port proxy accepts connections before the
    server listens, and the server refuses logins while the world loads."""
    deadline = time.monotonic() + timeout
    last_error: Optional[BaseException] = None
    while time.monotonic() < deadline:
        try:
            fetch_character_list(host, port, TEST_ACCOUNT, TEST_PASSWORD, timeout=5)
            return
        except (OSError, LoginError, ConnectionClosed, TimeoutError) as exc:
            last_error = exc
            if check_running:
                check_running()
            time.sleep(1)
    raise RuntimeError(f"server at {host}:{port} not ready after {timeout:.0f}s: {last_error!r}")


def lua_overrides(values: Union[str, Dict[str, object], None]) -> str:
    """Turn {"MaxIdleTime": 0, "MOTD": "hi"} into Lua assignments."""
    if not values:
        return ""
    if isinstance(values, str):
        return values

    def lua(v: object) -> str:
        if isinstance(v, bool):
            return "true" if v else "false"
        if isinstance(v, (int, float)):
            return repr(v)
        s = str(v).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
        return f'"{s}"'

    return "\n".join(f"{k} = {lua(v)}" for k, v in values.items())


class ServerControl:
    """Restart the game server container with other config.lua values, and
    read its logs. Only the otserv container is recreated; the database
    keeps its state."""

    def __init__(self, project: str, compose_file: str):
        self.project = project
        self.compose_file = compose_file
        self.command = ["docker", "compose", "-p", self.project, "-f", self.compose_file]
        if overlay := os.environ.get("JAMERA_TEST_COMPOSE_OVERLAY"):
            self.command.extend(["-f", overlay])
        self.baseline = os.environ.get("OTSERV_CONFIG_OVERRIDES", "")
        self.failed_config_logs = None

    def _compose(self, *args: str, env_overrides: str, capture: bool = False) -> str:
        env = dict(os.environ, OTSERV_CONFIG_OVERRIDES=env_overrides)
        result = subprocess.run(
            [*self.command, *args],
            env=env,
            check=True,
            text=True,
            stdout=subprocess.PIPE if capture else None,
            stderr=subprocess.STDOUT if capture else None,
        )
        return result.stdout or ""

    def restart(self, overrides: Union[str, Dict[str, object], None] = None) -> None:
        """Recreate the server with the baseline overrides plus `overrides`
        (later assignments win) and wait until it accepts logins."""
        extra = lua_overrides(overrides)
        combined = "\n".join(s for s in (self.baseline, extra) if s)
        self._compose(
            "up", "-d", "--no-build", "--no-deps", "--force-recreate", "--timeout", "3", "otserv",
            env_overrides=combined,
        )
        def check_running():
            if not self._compose("ps", "--status", "running", "-q", "otserv",
                                 env_overrides=combined, capture=True).strip():
                logs = self._compose("logs", "--no-color", "--tail=100", "otserv",
                                     env_overrides=combined, capture=True)
                raise RuntimeError(f"otserv exited during restart:\n{logs}")

        wait_until_ready(HOST, PORT, STARTUP_TIMEOUT, check_running)

    @contextlib.contextmanager
    def config(self, overrides: Union[str, Dict[str, object]]):
        """`with server_control.config({"MaxIdleTime": 0}): ...` runs the body
        against a server with those values, then restores the baseline."""
        self.restart(overrides)
        try:
            yield self
        except BaseException:
            self.failed_config_logs = self.recent_logs()
            raise
        finally:
            self.restart()

    def sql(self, query: str) -> str:
        """Run one statement against the test database (`docker compose exec`
        in the same compose project) and return its tab-separated rows
        without a header."""
        result = subprocess.run(
            [*self.command, "exec", "-T", "mariadb",
             "mariadb", "-uotserv", "-pdev-otserv-pass-not-for-prod", "ot_teste3", "-N", "-B", "-e", query],
            env=dict(os.environ, OTSERV_CONFIG_OVERRIDES=self.baseline),
            check=True,
            text=True,
            stdout=subprocess.PIPE,
        )
        return result.stdout.strip()

    def logs(self) -> str:
        """Output of the current otserv container."""
        output = self._compose("logs", "--no-color", "otserv", env_overrides=self.baseline, capture=True)
        return output + self._sanitizer_stderr()

    def _sanitizer_stderr(self) -> str:
        root = os.environ.get("JAMERA_TEST_SANITIZER_REPORTS")
        if not root:
            return ""
        cid = subprocess.check_output(
            [*self.command, "ps", "-aq", "otserv"], text=True, timeout=10).strip()
        if not cid:
            return ""
        # Docker keeps stdout for each start of a container. The instrumented
        # entrypoint writes the other stream directly to a persistent file.
        paths = Path(root).glob(f"run.{cid[:12]}.*/stderr")
        return "".join(path.read_text(errors="replace") for path in
                       sorted(paths, key=lambda path: path.stat().st_mtime_ns))

    def recent_logs(self) -> str:
        try:
            output = subprocess.check_output(
                [*self.command, "logs", "--no-color", "--tail=100", "otserv"],
                stderr=subprocess.STDOUT, text=True, errors="replace", timeout=10)
            return output + self._sanitizer_stderr()
        except (OSError, subprocess.SubprocessError) as error:
            return f"Could not read otserv logs: {error}"


@pytest.fixture(scope="session")
def server():
    """(host, port) of a server that accepts logins."""
    wait_until_ready(HOST, PORT, STARTUP_TIMEOUT)
    return HOST, PORT


@pytest.fixture(scope="session")
def server_control(server):
    project = os.environ.get("JAMERA_TEST_COMPOSE_PROJECT")
    compose_file = os.environ.get("JAMERA_TEST_COMPOSE_FILE")
    if not (project and compose_file):
        pytest.skip("needs JAMERA_TEST_COMPOSE_PROJECT/FILE (run via tests/run-integration-tests.sh)")
    return ServerControl(project, compose_file)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    project = os.environ.get("JAMERA_TEST_COMPOSE_PROJECT")
    compose_file = os.environ.get("JAMERA_TEST_COMPOSE_FILE")
    if report.when == "call" and report.failed and project and compose_file:
        control = item.funcargs.get("server_control") or ServerControl(project, compose_file)
        logs = control.failed_config_logs if control.failed_config_logs is not None else control.recent_logs()
        control.failed_config_logs = None
        report.sections.append(("Game server at failure", logs))


@pytest.fixture
def connect(server):
    """Factory: `connect("Test One")` logs a character in and returns a
    GameConnection. Every connection is logged out and closed after the
    test."""
    opened: List[GameConnection] = []

    def _connect(
        character: str = TEST_CHARACTERS[0],
        account: int = TEST_ACCOUNT,
        password: str = TEST_PASSWORD,
        **kwargs,
    ) -> GameConnection:
        conn = GameConnection.login(server[0], server[1], account, password, character, **kwargs)
        opened.append(conn)
        return conn

    yield _connect
    for conn in opened:
        conn.close()


# Numbers a test wants in the CI log even when it passes. pytest hides a
# passing test's output, so tests add lines through `measurements` and they
# are printed in their own section at the end of the run.
_MEASUREMENTS: List[str] = []


@pytest.fixture
def measurements(request):
    """`measurements("median 3.1 ms")` prints the line, prefixed with the
    test name, in the "measurements" section of the run summary."""

    def _add(line: str) -> None:
        _MEASUREMENTS.append(f"{request.node.name}: {line}")

    return _add


def pytest_terminal_summary(terminalreporter):
    if _MEASUREMENTS:
        terminalreporter.section("measurements")
        for line in _MEASUREMENTS:
            terminalreporter.write_line(line)
