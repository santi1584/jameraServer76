"""Exercise the image's wrapper with actual compiler diagnostics."""
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class CompilerWarningTests(unittest.TestCase):
    def compile(self, source, baseline):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            (work / "test.cpp").write_text(source)
            (work / "count").write_text(str(baseline) + "\n")
            return subprocess.run(
                ["bash", str(ROOT / "docker/check-compiler-warnings.sh"), "count",
                 "c++", "-Wall", "-O2", "-c", "test.cpp"],
                cwd=work, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            )

    def test_exact_count(self):
        result = self.compile("#warning example\n", 1)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("1 (recorded 1)", result.stdout)

    def test_new_warning_fails(self):
        result = self.compile("#warning example\n", 0)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("warnings increased", result.stdout)

    def test_removed_warning_requires_lower_baseline(self):
        result = self.compile("int value;\n", 1)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Lower count to 0", result.stdout)

    def test_compile_error_survives_the_pipeline(self):
        result = self.compile("#error broken\n", 0)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("error:", result.stdout)
        self.assertNotIn("GCC warnings for", result.stdout)


class BaselineHistoryTests(unittest.TestCase):
    def test_compare_to_old_tip_across_multiple_commits(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)

            def git(*args):
                return subprocess.check_output(["git", *args], cwd=work, text=True).strip()

            git("init", "--quiet")
            git("config", "user.name", "Test")
            git("config", "user.email", "test@example.invalid")
            profile = work / "docker/compiler-warnings/release-amd64"
            profile.parent.mkdir(parents=True)
            profile.write_text("3\n")
            git("add", "docker")
            git("commit", "--quiet", "-m", "Record the original ceiling")
            base = git("rev-parse", "HEAD")
            profile.write_text("4\n")
            git("commit", "--quiet", "-am", "Attempt to raise the ceiling")
            git("commit", "--quiet", "--allow-empty", "-m", "Second commit in the push")
            command = ["python3", str(ROOT / "tests/ci/check_warning_baselines.py"), base]
            for count, succeeds in [(4, False), (3, True), (2, True), (None, False)]:
                with self.subTest(count=count):
                    if count is None:
                        profile.unlink()
                    else:
                        profile.write_text(f"{count}\n")
                    result = subprocess.run(command, cwd=work, capture_output=True, text=True)
                    self.assertEqual(result.returncode == 0, succeeds, result.stderr)
