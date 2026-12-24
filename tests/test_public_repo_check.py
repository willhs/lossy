"""The public-repo guard: what Manager's declared check fails on."""

import shlex
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
# Built from parts, so this file holds no address for the guard to find.
LAN = ".".join(["192", "168", "0", "7"])
TAILNET = ".".join(["100", "101", "2", "3"])
TEN = ".".join(["10", "0", "0", "5"])
PRIVATE_172 = ".".join(["172", "20", "1", "1"])


@pytest.fixture
def repo(tmp_path):
    """A scratch git repo holding the guard, and a helper that stages files in it."""
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "tools").mkdir()
    shutil.copy(REPO / "tools" / "public_repo_check.py", tmp_path / "tools")

    def add(path, content, stage=True):
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content.encode())
        if stage:
            subprocess.run(["git", "-C", str(tmp_path), "add", "-f", path], check=True)

    add("tools/public_repo_check.py", (REPO / "tools" / "public_repo_check.py").read_text())
    return add


def _run_declared_check(root) -> tuple[int, str]:
    """Run the `check` command from .manager.toml, as Manager does, in `root`."""
    # Manager takes `check` once per command, which strict TOML does not: read line by line.
    declared = [tomllib.loads(line)["check"] for line in (REPO / ".manager.toml").read_text().splitlines()
                if line.startswith("check")]
    command = shlex.split(next(c for c in declared if "public_repo_check" in c))
    done = subprocess.run(command, cwd=root, capture_output=True, text=True, check=False)
    return done.returncode, done.stdout + done.stderr


def test_clean_files_pass_and_untracked_media_is_not_read(repo, tmp_path):
    repo("notes.md", "version 3.10.0.84, host example.com, public 8.8.8.8, not private 172.32.0.1\n")
    repo("scenes/clip.mp4", "left alone", stage=False)

    assert _run_declared_check(tmp_path) == (0, "")


@pytest.mark.parametrize("path", ["media/shot.MP4", "docs/frame.jpg", "subs/film.srt", "a b/line.wav"])
def test_a_staged_media_file_fails(repo, tmp_path, path):
    repo(path, "not really a film")

    code, out = _run_declared_check(tmp_path)

    assert code == 1
    assert f"{path}: media file in a public repo" in out


@pytest.mark.parametrize("address", [LAN, TAILNET, TEN, PRIVATE_172])
def test_a_private_address_fails_and_names_the_line(repo, tmp_path, address):
    repo("docs/ops.md", f"# Ops\nssh {address}\n")

    code, out = _run_declared_check(tmp_path)

    assert code == 1
    assert "docs/ops.md:2: private network address" in out


def test_an_already_public_image_passes_only_with_the_same_content(repo, tmp_path):
    path = "docs/research/0028-style-drift/sheet_photoreal.jpg"
    target = tmp_path / path
    target.parent.mkdir(parents=True)
    target.write_bytes((REPO / path).read_bytes())
    subprocess.run(["git", "-C", str(tmp_path), "add", path], check=True)
    assert _run_declared_check(tmp_path) == (0, "")

    repo(path, "a redrawn sheet with new frames")

    code, out = _run_declared_check(tmp_path)
    assert code == 1
    assert f"{path}: media file" in out


@pytest.mark.skipif(not (REPO / ".git").exists(), reason="needs a git checkout")
def test_this_repo_publishes_nothing_it_should_not():
    assert _run_declared_check(REPO) == (0, "")
