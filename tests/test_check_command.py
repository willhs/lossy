"""The one command for every lint and test (tools/check.py)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import check  # noqa: E402


def step(code: str) -> list[str]:
    return [sys.executable, "-c", code]


def test_every_step_runs_after_a_failure_and_the_command_fails(tmp_path):
    ran = tmp_path / "ran"

    code = check.main([step("raise SystemExit(3)"), ["no-such-tool"], step(f"open({str(ran)!r}, 'w')")])

    assert code == 1 and ran.exists()


def test_all_passing_steps_pass():
    assert check.main([step("pass"), step("pass")]) == 0
