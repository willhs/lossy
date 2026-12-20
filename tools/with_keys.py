#!/usr/bin/env python3
"""Run a command with the project's API keys, or report which keys it would get.

    uv run python tools/with_keys.py --check
    uv run python tools/with_keys.py uv run python decode.py OUT --strategy ...

Keys named in .env.tpl that are not already set come from `op run`. In a Manager
job `op` is a wrapper that swaps HOME for a private directory, and `op run` hands
that HOME on to the command, which then finds no ~/.ssh key and no Google
default credentials; this puts the caller's HOME back. Only set/MISSING is ever
printed, never a value.
"""

import os
import sys
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parent.parent / ".env.tpl"
USAGE = "usage: with_keys.py --check | with_keys.py COMMAND [ARG...]"


def key_names() -> list[str]:
    lines = (line.strip() for line in TEMPLATE.read_text().splitlines())
    return [line.split("=", 1)[0] for line in lines if "=" in line and not line.startswith("#")]


def command_with_keys(command: list[str]) -> list[str]:
    """`command` itself if every key is already set, else `command` under `op run`."""
    if all(os.environ.get(name) for name in key_names()):
        return command
    if os.environ.get("MANAGER_JOB_ID") and not os.environ.get("OP_SERVICE_ACCOUNT_TOKEN"):
        raise SystemExit("No keys: this Manager job was dispatched without secrets=true "
                         "(op-scope is refused inside jobs).")
    return ["op", "run", "--env-file", str(TEMPLATE), "--",
            "env", f"HOME={os.environ['HOME']}", *command]


def google_credentials_load() -> bool:
    """What LOSSY_GEMINI_BACKEND=vertex needs: local lookup, no Gemini call."""
    try:
        import google.auth

        google.auth.default()
    except Exception:
        return False
    return True


def report() -> int:
    names = key_names()
    for name in names:
        print(f"{name}: {'set' if os.environ.get(name) else 'MISSING'}")
    print(f"Google default credentials (vertex backend): {'ok' if google_credentials_load() else 'none'}")
    return 0 if all(os.environ.get(name) for name in names) else 1


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print(USAGE)
        return 0 if argv else 2
    if argv == ["--report"]:  # the far side of --check, run with the keys
        return report()
    if argv == ["--check"]:
        argv = [sys.executable, str(Path(__file__).resolve()), "--report"]
    command = command_with_keys(argv)
    os.execvp(command[0], command)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
