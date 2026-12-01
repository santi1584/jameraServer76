import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]


class BuildKitBootstrapTest(unittest.TestCase):
    def pull(self, failed_attempts):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            docker = directory / "docker"
            docker.write_text(
                '#!/bin/sh\n'
                'echo "$@" >> "$ATTEMPTS"\n'
                'test "$(wc -l < "$ATTEMPTS")" -gt "$FAIL_BEFORE"\n'
            )
            docker.chmod(0o755)
            sleep = directory / "sleep"
            sleep.write_text("#!/bin/sh\nexit 0\n")
            sleep.chmod(0o755)
            attempts = directory / "attempts"
            output = directory / "output"
            output.touch()
            env = dict(os.environ, PATH=tmp + os.pathsep + os.environ["PATH"],
                       ATTEMPTS=str(attempts), FAIL_BEFORE=str(failed_attempts),
                       GITHUB_OUTPUT=str(output))
            result = subprocess.run(["bash", ".github/actions/setup-builder/pull.sh"],
                                    env=env, cwd=ROOT, capture_output=True, text=True)
            return result, attempts.read_text().splitlines(), output.read_text().strip()

    def test_recovers_from_a_transient_reset(self):
        result, calls, output = self.pull(1)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(set(calls)), 1)
        image = calls[0].removeprefix("pull ")
        self.assertRegex(image, r"^moby/buildkit@sha256:[0-9a-f]{64}$")
        self.assertEqual(output, "image=" + image)

    def test_final_attempt_can_recover(self):
        result, calls, output = self.pull(2)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(calls), 3)
        self.assertTrue(output.startswith("image=moby/buildkit@sha256:"))

    def test_persistent_failure_aborts_bootstrap(self):
        result, calls, output = self.pull(9)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(len(calls), 3)
        self.assertEqual(output, "")

    def test_first_success_does_not_retry(self):
        result, calls, _ = self.pull(0)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(calls), 1)
