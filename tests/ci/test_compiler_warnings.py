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
