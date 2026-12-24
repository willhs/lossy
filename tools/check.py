"""Every lint and every test, one command. There is no CI, so run it before landing.

    python3 tools/check.py

Runs them all even after one fails, and exits 1 if any did. Needs uv; no keys and no paid call.
"""

import os
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUFF = "ruff@0.14.0"   # pinned, run by uvx, so it is not a project dependency

STEPS = (
    [sys.executable, "tools/public_repo_check.py"],
    [sys.executable, "tools/runpod_door_check.py"],
    [sys.executable, "tools/rules_check.py"],
    ["uvx", RUFF, "check", "."],
    ["uv", "run", "python", "tools/docs_lint.py"],
    ["uv", "run", "python", "-m", "pytest", "-q"],
)


def main(steps=STEPS) -> int:
    failed = []
    for step in steps:
        name = " ".join(os.path.basename(step[0]) if i == 0 else part for i, part in enumerate(step))
        print(f"== {name}", flush=True)
        try:
            code = subprocess.run(step, cwd=REPO, check=False).returncode
        except OSError as e:   # a tool that is not installed is a failed step, not a skipped one
            print(e)
            code = 127
        if code:
            failed.append(f"{name} (exit {code})")
    print("\nFAILED: " + "; ".join(failed) if failed else "\nAll checks passed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
