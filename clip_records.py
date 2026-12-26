"""What each clip on disk was made from, and what a resume may do with it (research 0064, bugs 12 and 13).

Two records, holding the same thing:

* **Stamp**: ``NNNN.made_from.json`` beside the clip, ``{"encode_fingerprint", "made_from"}``, written
  BEFORE the shot is rendered. Clips land whole, and files left at a shot's names by anything else are
  moved out first. So any clip of an unfinished shot is newer than its stamp and the stamp is true of it,
  wherever a crash falls.
* The progress file's ``made_from: {idx: ...}``, once the shot is finished.

``made_from`` is three hashes (``FIELDS``), so a resume can say which of them changed.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field

import manifest

FIELDS = ("prompt", "settings", "cast")
SET_ASIDE = "set_aside"


def made_from(prompt, settings, cast) -> dict[str, str]:
    """A shot's record: a short hash of each of its three kinds of input (any JSON values)."""
    return {name: hashlib.sha1(json.dumps(value, sort_keys=True).encode()).hexdigest()[:12]
            for name, value in zip(FIELDS, (prompt, settings, cast))}


def _stamp_path(folder: str, idx: int) -> str:
    return os.path.join(folder, f"{idx:04d}.made_from.json")


def write_stamp(folder: str, idx: int, stamp: dict) -> None:
    """Say what the clips about to be made for ``idx`` are made from. Call before making them."""
    manifest.write_json_atomic(_stamp_path(folder, idx), stamp)


def read_stamp(folder: str, idx: int) -> dict | None:
    try:
        with open(_stamp_path(folder, idx)) as f:
            return json.load(f)
    except FileNotFoundError:
        return None


def _files_by_shot(folder: str, ext: str) -> dict[int, list[str]]:
    """Every clip in ``folder``, whole shots and lone parts alike."""
    found = defaultdict(list)
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if m := re.fullmatch(rf"(\d+)(?:-\d+)?{re.escape(ext)}", name):
            found[int(m[1])].append(name)
    return found


def set_aside(folder: str, shots, ext: str = ".mp4") -> None:
    """Move the shots' clips and stamps to ``set_aside/``. Not deleted: they may have been paid for."""
    files = _files_by_shot(folder, ext)
    for idx in shots:
        os.makedirs(os.path.join(folder, SET_ASIDE), exist_ok=True)
        for name in [*files.get(idx, []), os.path.basename(_stamp_path(folder, idx))]:
            if os.path.exists(os.path.join(folder, name)):
                stem, suffix = name.split(".", 1)
                taken = set(os.listdir(os.path.join(folder, SET_ASIDE)))   # earlier takes, paid for too
                kept, take = name, 1
                while kept in taken:
                    kept, take = f"{stem}.{take}.{suffix}", take + 1
                os.replace(os.path.join(folder, name), os.path.join(folder, SET_ASIDE, kept))


@dataclass
class ResumePlan:
    """What a resume found. A shot in none of these is simply finished, or simply still to render."""

    finished: set[int] = field(default_factory=set)      # clips there; recorded, or in ``adopt``
    adopt: dict[int, tuple[list[str], dict]] = field(default_factory=dict)
    # ^ not recorded, but whole and stamped by this encode (a crash came first): clips, made_from
    changed: dict[int, list[str]] = field(default_factory=dict)   # finished, but which FIELDS differ now
    unknown: list[int] = field(default_factory=list)     # finished before records were kept
    lost: list[int] = field(default_factory=list)        # recorded as finished, clip gone
    leftover: list[int] = field(default_factory=list)    # clips there that nothing says are this shot's

    def skipped(self, choice: str | None) -> set[int]:
        """The shots a decode with ``--changed-shots choice`` does not render."""
        return self.finished - set(self.changed) if choice == "render" else self.finished


def plan_resume(folder: str, progress: Mapping, stamps: Mapping[int, dict],
                parts: Mapping[int, int]) -> ResumePlan:
    """Sort the shots of ``stamps`` (what each would be stamped now) by what is on disk. Reads only.

    ``parts`` is how many clips each shot renders as.
    """
    plan = ResumePlan()
    recorded, clips, made = set(progress["completed"]), progress.get("clips", {}), progress.get("made_from", {})
    files = _files_by_shot(folder, ".mp4")
    for idx, now in stamps.items():
        if idx in recorded and all(os.path.exists(os.path.join(folder, c["path"]))
                                   for c in clips.get(str(idx), [])):
            was = made.get(str(idx))
            if was is None:
                plan.unknown.append(idx)
        else:
            stamp = read_stamp(folder, idx) if idx in files else None
            whole = manifest.existing_clip_parts(folder, idx, parts[idx])
            if not (whole and stamp and stamp["encode_fingerprint"] == now["encode_fingerprint"]):
                if idx in recorded:
                    plan.lost.append(idx)
                if idx in files and stamp != now:
                    plan.leftover.append(idx)
                continue
            was = stamp["made_from"]
            plan.adopt[idx] = (whole, was)
        plan.finished.add(idx)
        if was is not None and was != now["made_from"]:
            plan.changed[idx] = [name for name in FIELDS if was.get(name) != now["made_from"][name]]
    return plan


def some(shots) -> str:
    """The first 20 of a list of shots, for a message."""
    shots = sorted(shots)
    return f"{shots[:20]}{' ...' if len(shots) > 20 else ''}"


def describe_changed(changed: Mapping[int, list[str]]) -> str:
    """The changed shots, grouped by what changed: one line per group."""
    groups = defaultdict(list)
    for idx, names in changed.items():
        groups[" and ".join(names)].append(idx)
    lines = [f"{len(changed)} finished shot(s) were made from something else than this run would use:"]
    return "\n".join(lines + [f"    {what}: {len(shots)} shot(s) {some(shots)}"
                              for what, shots in sorted(groups.items())])
