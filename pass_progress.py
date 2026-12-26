"""One home for a decode pass's resume state and its failure stop.

Every generation pass (``run_decode`` for video, ``run_audio``, ``run_speech``)
keeps a progress file beside its outputs. ``tools/capped_run.py`` reads it to
tell a run that is making progress from one that is not, and a relaunch reads it
to resume. Each loop used to build that file by hand, and the copies drifted:
video saved after every shot (research 0047 G2) while audio still saved every
5th clip, and speech never cleared a line from ``failed`` once it succeeded.

``PassProgress`` owns the file: loading it (refusing one from a different
encode), adopting, succeeding and failing units, and saving it atomically.
``FailureStop`` owns the "too many failures in a row" stop. A loop supplies only
"generate one unit".
"""

from __future__ import annotations

import copy
import fcntl
import json
import os
import sys
from typing import Callable

import manifest

# A dead pod fails every shot; a blip fails one. Stop on this many exhausted units in a row.
MAX_CONSECUTIVE_FAILURES = 8


_locks: dict[str, int] = {}   # progress path -> open lock file, held until this process ends


def _claim(path: str, label: str) -> None:
    """Refuse to run a pass another process is running (exit 1).

    Two at once pay for the same units twice and overwrite each other's file. The
    kernel frees the lock when its holder dies by any means, so a crash leaves nothing
    to clear by hand; the empty ``<path>.lock`` stays and means nothing on its own.
    """
    key = os.path.realpath(path)
    if key in _locks:
        return
    fd = os.open(key + ".lock", os.O_RDWR | os.O_CREAT, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        print(f"  Error: another process is already running this pass ({label}; {path}). "
              f"Wait for it, or stop it first.")
        sys.exit(1)
    _locks[key] = fd


class PassProgress:
    """A pass's progress file: ``completed``, ``failed``, ``total_cost_estimate``,
    ``clips`` and any pass-specific keys (``made_from``, ``skipped``, ``rejected``, ``format``).

    ``data`` is the dict written to disk, in the shape ``stitch`` and
    ``capped_run`` already read; ``done`` is the set of completed unit indices.
    Every change is in memory until ``save()``. Callers save after every unit, so
    a run that raises later still leaves its finished units on disk.
    """

    def __init__(self, path: str, data: dict):
        self.path = path
        self.data = data
        self.done: set[int] = set(data["completed"])

    @classmethod
    def load(cls, path: str, output_dir: str, label: str, fresh: dict,
             accept: Callable[[dict], bool] = lambda _: True) -> "PassProgress":
        """Resume from ``path``, else start from a copy of ``fresh``.

        A file from a different encode is refused (exit 1): its indices name other
        footage. ``accept`` may reject a file in an older layout, which is then
        ignored and the pass starts fresh. Keys in ``fresh`` missing from an older
        file are filled in. Only one process at a time may hold a pass (``_claim``).
        """
        _claim(path, label)
        data = cls.read(path, output_dir, label, accept)
        if data is None:
            data = {}
            manifest.check_encode_fingerprint(data, output_dir, label)   # stamps it
        for key, value in fresh.items():
            data.setdefault(key, copy.deepcopy(value))
        return cls(path, data)

    @staticmethod
    def read(path: str, output_dir: str, label: str,
             accept: Callable[[dict], bool] = lambda _: True) -> dict | None:
        """The file's data, or None if there is none to resume. Refuses another encode's (exit 1).

        Takes no lock and writes nothing, so a dry run refuses exactly what the real run would.
        """
        if not os.path.exists(path):
            return None
        with open(path) as f:
            loaded = json.load(f)
        if not accept(loaded):
            return None
        loaded["_mtime"] = os.path.getmtime(path)
        if not manifest.check_encode_fingerprint(loaded, output_dir, label):
            sys.exit(1)
        loaded.pop("_mtime", None)
        return loaded

    def complete(self, idx: int, clips=None, cost: float = 0.0, made_from: dict | None = None) -> None:
        """Mark ``idx`` done (generated now or adopted from disk).

        A unit that failed on an earlier run and succeeds on this one stops being
        reported as failed; otherwise a resumed run accumulates units sitting in
        both lists at once, which makes ``failed`` useless as a QC signal.
        ``made_from`` is what the unit was made from (``clip_records``).
        """
        if idx not in self.done:
            self.done.add(idx)
            self.data["completed"].append(idx)
        self.data["failed"] = [f for f in self.data["failed"] if f != idx]
        self.data["total_cost_estimate"] += cost
        if clips is not None:
            self.data["clips"][str(idx)] = clips
        if made_from is not None:
            self.data.setdefault("made_from", {})[str(idx)] = made_from

    def succeed(self, idx: int, results: list, made_from: dict | None = None) -> None:
        """Record a generation that returned ``results`` (clip or audio results)."""
        self.complete(
            idx,
            clips=[{"path": os.path.basename(r.path), "duration_s": r.actual_duration_s}
                   for r in results],
            cost=sum(r.cost for r in results),
            made_from=made_from,
        )

    def forget(self, idx: int) -> None:
        """Undo ``complete``: the unit's file is gone, or was made from inputs that have changed."""
        self.done.discard(idx)
        self.data["completed"] = [i for i in self.data["completed"] if i != idx]
        self.data["clips"].pop(str(idx), None)
        self.data.get("made_from", {}).pop(str(idx), None)

    def fail(self, idx: int) -> None:
        """List ``idx`` as failed, once (a resume re-fails a unit already listed)."""
        if idx not in self.data["failed"]:
            self.data["failed"].append(idx)

    def save(self) -> None:
        """Write the file atomically: a kill mid-write leaves the old file or the new one."""
        manifest.write_json_atomic(self.path, self.data)


class FailureStop:
    """Stop a pass after ``limit`` units fail in a row.

    Only a unit that failed every try counts, and only in a row: a recovered blip
    is not an error, and a lifetime total would stop a 2,000-shot run after 21
    blips. A unit with a per-unit verdict that says nothing about the backend
    (speech refused by the content filter) is not noted at all.
    """

    def __init__(self, limit: int = MAX_CONSECUTIVE_FAILURES):
        self.limit = limit
        self.in_a_row = 0

    def note(self, ok: bool) -> bool:
        """Record one unit's outcome. Returns True when the pass should stop."""
        self.in_a_row = 0 if ok else self.in_a_row + 1
        return self.in_a_row >= self.limit
