"""Reject an increase or deletion of any compiler profile recorded on the PR base."""
import subprocess
import sys
from pathlib import Path


def check(base):
    directory = "docker/compiler-warnings"
    paths = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", base, "--", directory], text=True)
    for name in paths.splitlines():
        previous = int(subprocess.check_output(["git", "show", f"{base}:{name}"], text=True))
        path = Path(name)
        if not path.is_file() or int(path.read_text()) > previous:
            raise SystemExit(f"{name} must preserve or lower its previous baseline of {previous}")


if __name__ == "__main__":
    check(sys.argv[1])
