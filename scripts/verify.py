"""Run repository checks on Windows, macOS or Linux without requiring make."""

import os
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    node = shutil.which("node")
    if not node:
        sys.exit("Node.js is required to run the web tests.")
    python = (sys.executable, "-B", "-m")
    commands = (
        (*python, "unittest", "discover", "-s", "tests", "-t", "."),
        (node, "--test", "tests/web.test.mjs"),
        (*python, "scripts.build_dashboard_data", "--check"),
        (*python, "scripts.check_v8_v11"),
        (*python, "scripts.check_snapshot"),
    )
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(filter(None, (str(ROOT / "backend"), env.get("PYTHONPATH"))))
    for command in commands:
        result = subprocess.run(command, cwd=ROOT, env=env)
        if result.returncode:
            return result.returncode
    return 0


if __name__ == "__main__":
    sys.exit(main())
