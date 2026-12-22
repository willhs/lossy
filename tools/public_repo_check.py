"""Fail when a tracked file would publish footage or a private network address.

The repo is public: committing is publishing, and history keeps it. This reads the
git index (what a commit would publish), so untracked files are never looked at.

    python3 tools/public_repo_check.py     # exit 1 and one line per problem

Manager runs it before a job lands (`check` in .manager.toml); the tests run it too.
Not checked, so still on you: library titles (a list of them would publish them),
and hostnames. Standard library only, so it needs no `uv sync`, keys or network.
"""

import os
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

MEDIA = (".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff",
         ".mp4", ".mkv", ".mov", ".avi", ".webm",
         ".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac",
         ".srt", ".sup", ".ass", ".vtt")

# Images already public, by git blob id, so a new or redrawn one fails. Add a line only
# after looking at the picture: it must show no frame of a source film.
# Known debt (audit R22, research/constraint-pyramid-2026-12): 0025 contact_sheet_1 and _2
# and the 0033 contact_sheet hold source frames. Removing them is Will's call.
_R = "docs/research/"
ALLOWED = {
    _R + "0025-video-model-refresh-nov-2026/contact_sheet_1.jpg": "dfd6e2489f06441d90c5d1c34bb11f4654c0601e",
    _R + "0025-video-model-refresh-nov-2026/contact_sheet_2.jpg": "51f8d79c1aa5430646c1f04feca31660174b3fbe",
    _R + "0025-video-model-refresh-nov-2026/diffvae_vs_convvae_551.jpg": "ec42e6342c00db7649534f99c37d0c11a782d9b3",
    _R + "0025-video-model-refresh-nov-2026/onestage_vs_twostage_891.jpg": "8432aff8c8cb6e29206305090ef1b3e03ae9bd58",
    _R + "0026-seinfeld-s01e03-first-end-to-end-run/contact_sheet.jpg": "61952c1308dda23bb2847290aab39c690567525a",
    _R + "0026-seinfeld-s01e03-first-end-to-end-run/contact_sheet_final.jpg": "a197d742e51baf2cf888ca387b3bd185d3e10e3b",
    _R + "0028-style-drift/sheet_2d_animation.jpg": "e318aea7189dc9cf457aef59bee2e28535e09337",
    _R + "0028-style-drift/sheet_3d_animation.jpg": "ef51143dd02bddcc4a625ec6d40003df358bf55e",
    _R + "0028-style-drift/sheet_photoreal.jpg": "7ce346df4622adcd6dde0c79c5a1410f25458194",
    _R + "0029-character-reference-continuity/trial/identity_grids_T_vs_K.jpg": "19e900a7bdc64dfceab67c4c3d89fabc3c38b180",
    _R + "0029-character-reference-continuity/trial/k_keyframes.jpg": "d0309bf918fbd31e805ee4c4887d6cd92b5baff3",
    _R + "0029-character-reference-continuity/trial/kq_keyframes.jpg": "2e27b821c9d98680ac61c7be5c92bd2b53358f07",
    _R + "0029-character-reference-continuity/trial/pod_vs_fal_keyframes.jpg": "b58925a7c65755e15d01c5a4a6fdd2066e5fcfda",
    _R + "0029-character-reference-continuity/trial/w_contact.jpg": "2436cc18ce242f79482465f2af07f58e14eea35c",
    _R + "0033-fidelity-yardstick-seinfeld/contact_sheet.jpg": "dfdfae5a99f8f624044ef9fa7990b822e7fc725c",
}

# RFC 1918 and the tailnet (CGNAT) range, as a git-grep extended regex.
PRIVATE_ADDRESS = (
    r"(^|[^0-9.])"
    r"(10(\.[0-9]{1,3}){3}"
    r"|192\.168(\.[0-9]{1,3}){2}"
    r"|172\.(1[6-9]|2[0-9]|3[01])(\.[0-9]{1,3}){2}"
    r"|100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])(\.[0-9]{1,3}){2})"
    r"([^0-9]|$)"
)


def _git(repo: str, *args: str, ok: tuple[int, ...] = (0,)) -> str:
    done = subprocess.run(["git", "-C", repo, *args], capture_output=True, check=False)
    if done.returncode not in ok:   # an unreadable repo is not a clean one
        sys.exit(f"public_repo_check: git {args[0]} failed: {done.stderr.decode(errors='replace').strip()}")
    return done.stdout.decode(errors="replace")


def problems(repo: str = REPO) -> list[str]:
    found = []
    for entry in _git(repo, "ls-files", "--stage", "-z").split("\0"):
        if not entry:
            continue
        meta, path = entry.split("\t", 1)
        if path.lower().endswith(MEDIA) and ALLOWED.get(path) != meta.split()[1]:
            found.append(f"{path}: media file in a public repo (footage must stay out of git; "
                         f"see ALLOWED in tools/public_repo_check.py)")
    # git grep exits 1 for "no match". -I skips binaries; uv.lock is generated version numbers.
    hits = _git(repo, "grep", "--cached", "-I", "-n", "-E", PRIVATE_ADDRESS, "--", ".",
                ":(exclude)uv.lock", ok=(0, 1))
    for hit in hits.splitlines():
        path, line, _ = hit.split(":", 2)
        found.append(f"{path}:{line}: private network address in a public repo")
    return found


def main() -> int:
    found = problems()
    for line in found:
        print(line)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
