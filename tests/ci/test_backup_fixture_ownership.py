"""Failed fixture creation must never clean up somebody else's Docker name."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[2] / "tests/test-db-backup.sh"
DOCKER = """#!/bin/sh
echo "$*" >> "$CALL_LOG"
case "$1 $2" in
  'run --rm') exit 0 ;;
  'network create') [ "$FAIL_AT" = network ] || { echo test-network-id; exit 0; } ;;
  'create --name') [ "$FAIL_AT" = create ] || { echo test-source-id; exit 0; } ;;
  'network rm'|'rm -f') exit 0 ;;
esac
exit 47
"""


class BackupFixtureOwnership(unittest.TestCase):
    def test_partial_creation_only_removes_owned_ids(self):
        for stage, expected in (("network", []), ("create", ["network rm test-network-id"]),
                                ("start", ["rm -f test-source-id", "network rm test-network-id"])):
            with self.subTest(stage=stage), tempfile.TemporaryDirectory() as temp:
                directory = Path(temp)
                command = directory / "docker"
                command.write_text(DOCKER)
                command.chmod(0o755)
                log = directory / "calls"
                env = dict(os.environ, PATH=f"{temp}:{os.environ['PATH']}", FAIL_AT=stage,
                           CALL_LOG=str(log))
                run = subprocess.run(["sh", str(SCRIPT)], env=env, capture_output=True)
                self.assertEqual(run.returncode, 47)
                removals = [line for line in log.read_text().splitlines()
                            if line.startswith(("rm ", "network rm "))]
                self.assertEqual(removals, expected)
