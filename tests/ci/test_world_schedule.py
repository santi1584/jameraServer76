"""Exercise the same test-server entrypoint used on both maps and by ASan."""
import os
from pathlib import Path
import subprocess
import unittest


WRAPPER = Path(__file__).resolve().parents[1] / "integration/fixtures/start-server.sh"


class TestWorldSchedule(unittest.TestCase):
    def test_schedule_and_explicit_overrides(self):
        for hour in range(24):
            for world in ("small", "full"):
                with self.subTest(hour=hour, world=world):
                    env = dict(os.environ, TEST_CLOCK_HOUR=f"{hour:02d}", JAMERA_TEST_WORLD=world,
                               OTSERV_CONFIG_OVERRIDES="serverSaveHour = 7")
                    # Intercept the local clock and final process invocation only.
                    shell = """
                        date() { test "$*" = "+%H" && echo "$TEST_CLOCK_HOUR"; }
                        exec() { test "$1" = "/app/entrypoint.sh" && echo "$OTSERV_CONFIG_OVERRIDES"; }
                        source "$1"
                    """
                    result = subprocess.run(["bash", "-ec", shell, "fixture", str(WRAPPER)],
                                            env=env, check=True, capture_output=True, text=True)
                    assignments = result.stdout.splitlines()
                    self.assertEqual(assignments[:2], [f"serverSaveHour = {(hour + 12) % 24}",
                                                        "serverSaveHour = 7"])
                    self.assertEqual('Map = "/test-world/world.otbm"' in assignments, world == "small")
