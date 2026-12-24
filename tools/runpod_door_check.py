"""Fail when code asks RunPod about a pod without going through `runpod_account`.

That module is the only one that reads an error or a half answer as "unknown"
rather than "gone" (ADR 0010). Code that talks to the SDK or the API itself does
not get that rule, so none may:

* only `runpod_account.py` and `runpod_pod.py` import the `runpod` SDK;
* `runpod_pod.py` uses it for one thing, `create_pod` (and setting the key);
* no other file holds a RunPod API address or runs `runpodctl` (`runpod_pod.py`
  arms it on the pod itself, so a kept pod ends without us).

    python3 tools/runpod_door_check.py     # exit 1 and one line per problem

Manager runs it before a job lands (`check` in .manager.toml); the tests run it
too. It reads tracked .py and .sh files outside tests/, whose fakes stand in for
the SDK. Standard library only, so it needs no `uv sync`, keys or network.
"""

import ast
import os
import re
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DOOR = "runpod_account.py"
CREATOR = "runpod_pod.py"
CREATOR_MAY_USE = {"create_pod", "api_key"}
THIS_FILE = "tools/runpod_door_check.py"

API_ADDRESS = re.compile(r"(api|rest)\.runpod\.(io|ai)")
CLI = re.compile(r"\brunpodctl\b")
# Shell scripts, including the Python they pass to an interpreter.
SHELL_SDK = re.compile(r"\bimport\s+runpod\b|\bfrom\s+runpod\b")


def _is_sdk(module: str) -> bool:
    return module == "runpod" or module.startswith("runpod.")


def _python_problems(path: str, text: str) -> list[tuple[int, str]]:
    try:
        tree = ast.parse(text)
    except SyntaxError as e:
        return [(e.lineno or 1, "does not parse, so it cannot be checked")]
    creator = path == CREATOR
    found = []
    names = set()   # what the SDK is called in this file
    for node in ast.walk(tree):
        imported = []
        if isinstance(node, ast.Import):
            imported = [a.name for a in node.names if _is_sdk(a.name)]
            names |= {a.asname or "runpod" for a in node.names if _is_sdk(a.name)}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and _is_sdk(node.module or ""):
            imported = [node.module]
            if creator:
                found.append((node.lineno, "import the SDK as a module here, so its uses can be checked"))
        elif isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant) \
                and isinstance(node.args[0].value, str) and _is_sdk(node.args[0].value) \
                and getattr(node.func, "attr", getattr(node.func, "id", "")) in ("__import__", "import_module"):
            imported = [node.args[0].value]
        if imported and not creator:
            found.append((getattr(node, "lineno", 1), f"imports the RunPod SDK; ask through {DOOR}"))
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if API_ADDRESS.search(node.value):
                found.append((node.lineno, f"RunPod API address; ask through {DOOR}"))
            if CLI.search(node.value) and not creator:
                found.append((node.lineno, f"runs runpodctl; ask through {DOOR}"))
    if creator:
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) \
                    and node.value.id in names and node.attr not in CREATOR_MAY_USE:
                found.append((node.lineno, f"SDK call runpod.{node.attr}; only create_pod belongs here, "
                                           f"the rest goes through {DOOR}"))
    return found


def _shell_problems(text: str) -> list[tuple[int, str]]:
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("#"):
            continue
        if SHELL_SDK.search(line) or API_ADDRESS.search(line) or CLI.search(line):
            found.append((number, f"talks to RunPod itself; ask through {DOOR}"))
    return found


def problems_in(path: str, text: str) -> list[str]:
    """What is wrong with one file, named by its path from the repo root."""
    if path in (DOOR, THIS_FILE) or path.startswith("tests/"):
        return []
    found = _python_problems(path, text) if path.endswith(".py") else _shell_problems(text)
    return [f"{path}:{line}: {what}" for line, what in sorted(found)]


def problems(repo: str = REPO) -> list[str]:
    done = subprocess.run(["git", "-C", repo, "ls-files", "-z", "--", "*.py", "*.sh"],
                          capture_output=True, check=False)
    if done.returncode != 0:   # an unreadable repo is not a clean one
        sys.exit(f"runpod_door_check: git ls-files failed: {done.stderr.decode(errors='replace').strip()}")
    found = []
    for path in filter(None, done.stdout.decode().split("\0")):
        try:
            with open(os.path.join(repo, path), encoding="utf-8", errors="replace") as f:
                text = f.read()
        except FileNotFoundError:
            continue   # deleted, not yet staged
        found += problems_in(path, text)
    return found


def main() -> int:
    found = problems()
    for line in found:
        print(line)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
