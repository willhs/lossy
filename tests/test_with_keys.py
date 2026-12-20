"""tools/with_keys.py, run as a script against a fake `op` on PATH."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "tools" / "with_keys.py"
NAMES = [line.split("=", 1)[0] for line in (ROOT / ".env.tpl").read_text().splitlines() if "=" in line]
SECRET = "not-a-real-key-value"
SHOW = [sys.executable, "-c", "import os; print(os.environ['HOME'], os.environ.get('RUNPOD_API_KEY'))"]


def fake_op(tmp_path):
    """Like the job wrapper: swaps HOME, injects the keys, runs what follows `--`."""
    exports = "".join(f"export {name}={SECRET}\n" for name in NAMES)
    op = tmp_path / "op"
    op.write_text(
        "#!/bin/sh\n"
        "export HOME=/nonexistent/op-home\n"
        f"{exports}"
        'while [ "$1" != "--" ]; do shift; done\nshift\nexec "$@"\n'
    )
    op.chmod(0o755)


def run(tmp_path, *args, **env):
    fake_op(tmp_path)
    base = {"PATH": f"{tmp_path}:/usr/bin:/bin", "HOME": str(tmp_path), "NO_GCE_CHECK": "true"}
    return subprocess.run([sys.executable, str(SCRIPT), *args], env={**base, **env},
                          capture_output=True, text=True, timeout=60)


def test_command_gets_keys_and_keeps_the_callers_home(tmp_path):
    result = run(tmp_path, *SHOW)

    assert result.stdout.split() == [str(tmp_path), SECRET]


def test_keys_already_set_skip_op(tmp_path):
    result = run(tmp_path, *SHOW, **{name: "from-caller" for name in NAMES})

    assert result.stdout.split() == [str(tmp_path), "from-caller"]


def test_check_names_each_key_and_prints_no_value(tmp_path):
    result = run(tmp_path, "--check")

    assert result.returncode == 0
    assert all(f"{name}: set" in result.stdout for name in NAMES)
    assert SECRET not in result.stdout + result.stderr


def test_job_without_secrets_says_so_instead_of_calling_op(tmp_path):
    result = run(tmp_path, "--check", MANAGER_JOB_ID="job")

    assert result.returncode != 0
    assert "secrets=true" in result.stderr
    assert "set" not in result.stdout


def test_job_with_secrets_uses_op(tmp_path):
    result = run(tmp_path, *SHOW, MANAGER_JOB_ID="job", OP_SERVICE_ACCOUNT_TOKEN="token")

    assert result.stdout.split() == [str(tmp_path), SECRET]
