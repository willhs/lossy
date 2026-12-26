"""Durable record of which RunPod pods a session is answerable for.

`runpod_pod.json` is connection state for ONE pod and is deleted whenever a pod
is dropped, even when the terminate failed. This journal is the ownership
record: it survives SIGKILL and power loss, so the next run can find and end
whatever the dead one left billing. Policy: docs/design/adr/0010-pod-ownership-journal.md.

Shape (one file per session, `<dir>/<run_id>.json`):

    {"version": 1, "run_id": "ab12cd34", "name": "lossy-comfyui-ab12cd34",
     "pods": {"<pod id>": {"name": ..., "state": "owned"|"kept"|"abandoned",
                           "kept_until": epoch|null, "unseen_until": epoch|null}},
     "windows": [{"name": ..., "until": epoch}]}

* `owned`     a live pod this session answers for.
* `kept`      deliberately left running with a self-destruct armed; spared until
              `kept_until`, terminated after it if the reaper evidently failed.
* `abandoned` the handle was dropped / a terminate was requested but not yet
              confirmed. Written BEFORE the terminate call.
* unseen_until  set when a pod is created, cleared once the API has shown it to us.
              Until then "not found" is not proof the pod is gone (the API can
              lag a fresh pod by minutes while it bills), so the claim survives it.
* window      a pod may exist under `name` whose id we never received (a create
              request that timed out, or was in flight when the process died).
              Written BEFORE the create request; expires, since a late create
              cannot be late forever.

Liveness is a kernel `flock` on `<run_id>.lock`, held for the session's life.
The kernel releases it when the process dies by any means, so "is the owner
dead" has no pid-reuse or clock question. Each session writes only its own
file; peers are only ever read, or discarded after their claims were adopted.
"""

import fcntl
import json
import os
import time
from dataclasses import dataclass, field

VERSION = 1
JOURNAL_DIRNAME = "runpod_journal"   # under the run's output dir

OWNED = "owned"
KEPT = "kept"
ABANDONED = "abandoned"
STATES = (OWNED, KEPT, ABANDONED)


@dataclass
class Claim:
    pod_id: str
    name: str
    state: str = OWNED
    kept_until: float | None = None
    unseen_until: float | None = None

    def to_json(self) -> dict:
        return {"name": self.name, "state": self.state, "kept_until": self.kept_until,
                "unseen_until": self.unseen_until}


@dataclass
class Window:
    name: str
    until: float


@dataclass
class Snapshot:
    """What one journal file says. Pure data, however it was obtained."""

    run_id: str
    name: str
    claims: dict[str, Claim] = field(default_factory=dict)
    windows: list[Window] = field(default_factory=list)

    @property
    def names(self) -> set[str]:
        """Every pod name this journal can speak for."""
        return ({self.name} | {c.name for c in self.claims.values()}
                | {w.name for w in self.windows})

    def is_empty(self, now: float) -> bool:
        return not self.claims and not any(w.until > now for w in self.windows)

    def to_json(self) -> dict:
        return {
            "version": VERSION, "run_id": self.run_id, "name": self.name,
            "pods": {pid: c.to_json() for pid, c in self.claims.items()},
            "windows": [{"name": w.name, "until": w.until} for w in self.windows],
        }

    @classmethod
    def from_json(cls, data: dict) -> "Snapshot":
        snap = cls(run_id=str(data["run_id"]), name=str(data["name"]))
        for pid, c in (data.get("pods") or {}).items():
            state = c.get("state", OWNED)
            snap.claims[str(pid)] = Claim(
                str(pid), c.get("name") or snap.name,
                state if state in STATES else OWNED, c.get("kept_until"),
                c.get("unseen_until"))
        for w in data.get("windows") or []:
            snap.windows.append(Window(str(w["name"]), float(w["until"])))
        return snap


def _lock(path: str):
    """Take the exclusive lock at `path`; None if another process holds it."""
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return None
    return fd


def _unlock(fd: int | None) -> None:
    if fd is not None:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


def _fsync(fd: int) -> None:
    """Flush `fd` to the drive. macOS's os.fsync stops at the drive's cache; F_FULLFSYNC does not."""
    full = getattr(fcntl, "F_FULLFSYNC", None)
    if full is not None:
        try:
            fcntl.fcntl(fd, full)
            return
        except OSError:
            pass                      # filesystem without it: fall back to a plain fsync
    os.fsync(fd)


def _fsync_dir(directory: str) -> None:
    """Make a rename in `directory` durable. Best effort: not every platform can open a directory."""
    try:
        fd = os.open(directory, os.O_RDONLY)
    except OSError:
        return
    try:
        _fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def _write_atomic(path: str, payload: dict) -> None:
    """Tmp + fsync + rename + directory fsync: a power cut leaves the old or the new file, never half."""
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(payload, f, indent=2)
        f.flush()
        _fsync(f.fileno())
    os.replace(tmp, path)
    _fsync_dir(os.path.dirname(path) or ".")


class PodJournal:
    """This session's own journal. Every mutation is on disk before it returns."""

    def __init__(self, directory: str, run_id: str, name: str):
        self.directory = directory
        self.snapshot = Snapshot(run_id=run_id, name=name)
        self._fd: int | None = None

    @property
    def json_path(self) -> str:
        return os.path.join(self.directory, f"{self.snapshot.run_id}.json")

    @property
    def lock_path(self) -> str:
        return os.path.join(self.directory, f"{self.snapshot.run_id}.lock")

    @property
    def is_open(self) -> bool:
        return self._fd is not None

    def open(self) -> None:
        if self._fd is not None:
            return
        os.makedirs(self.directory, exist_ok=True)
        fd = _lock(self.lock_path)
        if fd is None:
            raise RuntimeError(f"pod journal {self.lock_path} is held by another process")
        self._fd = fd

    def _save(self) -> None:
        self.open()
        _write_atomic(self.json_path, self.snapshot.to_json())

    # -- mutations (each one persists) --

    def set_pod(self, pod_id: str, name: str, state: str = OWNED,
                kept_until: float | None = None, unseen_until: float | None = None) -> None:
        self.snapshot.claims[pod_id] = Claim(pod_id, name, state, kept_until, unseen_until)
        self._save()

    def drop_pod(self, pod_id: str) -> None:
        if self.snapshot.claims.pop(pod_id, None) is not None:
            self._save()

    def open_window(self, name: str, until: float) -> None:
        self.snapshot.windows = [w for w in self.snapshot.windows if w.name != name]
        self.snapshot.windows.append(Window(name, until))
        self._save()

    def close_window(self, name: str) -> None:
        before = len(self.snapshot.windows)
        self.snapshot.windows = [w for w in self.snapshot.windows if w.name != name]
        if len(self.snapshot.windows) != before:
            self._save()

    def adopt(self, claims: list[Claim], windows: list[Window]) -> None:
        """Take over a dead peer's unresolved claims, in one write."""
        for c in claims:
            state = KEPT if c.state == KEPT else ABANDONED
            self.snapshot.claims[c.pod_id] = Claim(
                c.pod_id, c.name, state, c.kept_until, c.unseen_until)
        for w in windows:
            self.snapshot.windows = [x for x in self.snapshot.windows if x.name != w.name]
            self.snapshot.windows.append(w)
        self._save()

    def close(self) -> None:
        """Release the lock; delete the files when nothing is owed to anyone."""
        if self._fd is None:
            return
        now = time.time()
        self.snapshot.windows = [w for w in self.snapshot.windows if w.until > now]
        if self.snapshot.claims or self.snapshot.windows:
            _write_atomic(self.json_path, self.snapshot.to_json())
        else:
            _remove(self.json_path)
            _remove(self.lock_path)
        _unlock(self._fd)
        self._fd = None


def _remove(path: str) -> None:
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


@dataclass
class Peer:
    """Another session's journal found on disk."""

    snapshot: Snapshot | None       # None: unreadable
    json_path: str
    lock_path: str
    live: bool                      # its owner still holds the lock
    _fd: int | None = None

    def discard(self) -> None:
        """Delete a dead peer's files. Only call once its claims are adopted or resolved."""
        _remove(self.json_path)
        _remove(self.lock_path)
        _unlock(self._fd)
        self._fd = None

    def release(self) -> None:
        _unlock(self._fd)
        self._fd = None


class JournalUnreadable(RuntimeError):
    """A journal exists but cannot be parsed: what it owns is unknown."""


@dataclass
class Ownership:
    """Every pod id and pod name the journals in one directory answer for."""

    ids: set[str] = field(default_factory=set)
    names: set[str] = field(default_factory=set)
    unseen: set[str] = field(default_factory=set)   # ids whose "not found" proves nothing yet


def read_ownership(directory: str) -> Ownership:
    """What every journal in `directory` owns, live or dead. Read-only.

    Takes no lock and writes nothing, so a supervisor can call it while the
    owning session is running (each file is replaced atomically, so a read sees
    the old or the new content, never half). A journal that cannot be parsed
    raises `JournalUnreadable`: "owns nothing" would be the unsafe answer.
    """
    owned = Ownership()
    if not os.path.isdir(directory):
        return owned
    for fname in sorted(os.listdir(directory)):
        if not fname.endswith(".json"):
            continue
        path = os.path.join(directory, fname)
        try:
            with open(path) as f:
                snap = Snapshot.from_json(json.load(f))
        except FileNotFoundError:
            continue                  # closed with nothing owed, between listdir and open
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            raise JournalUnreadable(f"{path}: {e}") from e
        owned.ids |= set(snap.claims)
        owned.names |= snap.names
        owned.unseen |= {pid for pid, c in snap.claims.items()
                         if c.unseen_until is not None and time.time() < c.unseen_until}
    return owned


def scan_peers(directory: str, exclude_run_id: str) -> list[Peer]:
    """Every other journal in `directory`. Dead peers come back with their lock held.

    A journal is dead if its lock can be taken. Holding it while we process it
    stops a second reconciling process from handling the same leftovers.
    """
    if not os.path.isdir(directory):
        return []
    peers: list[Peer] = []
    for fname in sorted(os.listdir(directory)):
        if not fname.endswith(".json") or fname == f"{exclude_run_id}.json":
            continue
        json_path = os.path.join(directory, fname)
        lock_path = json_path[:-len(".json")] + ".lock"
        fd = _lock(lock_path)
        try:
            with open(json_path) as f:
                snap = Snapshot.from_json(json.load(f))
        except FileNotFoundError:
            # Closed (or discarded by a concurrent reconciler) under us. Taking
            # the lock created an empty file if the owner had already removed
            # it; remove that too, or it is left behind for good.
            if fd is not None:
                _remove(lock_path)
            _unlock(fd)
            continue
        except (ValueError, KeyError, TypeError, AttributeError):
            snap = None
        peers.append(Peer(snap, json_path, lock_path, live=fd is None, _fd=fd))
    return peers


# -- operator escape hatch ------------------------------------------------------
# `python -m pod_journal list|forget|end <output_dir> [pod_id]`: for a run stalled on
# "not renting a replacement" (ADR 0010, operator runbook).

def stall_hint(journal_directory: str) -> str:
    """The one-line pointer printed wherever a run refuses to rent."""
    out = os.path.dirname(os.path.abspath(journal_directory))
    return (f"If the RunPod console shows no such pod, clear the claim: "
            f"`python -m pod_journal list {out}` then `python -m pod_journal forget {out} <pod_id>` "
            f"(ADR 0010)")


def _api_status(pod_id: str) -> str:
    """'running' / 'exited' / 'not found' / 'unknown (<why>)': the account's answer, for the operator."""
    import runpod_account   # lazy: keeps the journal importable without the RunPod SDK
    v = runpod_account.lookup(pod_id)
    if v.presence is runpod_account.Presence.UNKNOWN:
        return f"unknown ({v.error})"
    if v.absent:
        return "not found"
    return str((v.info or {}).get("desiredStatus", "unknown")).lower()


def _read_all(directory: str) -> list[tuple[str, Snapshot | None, bool]]:
    """(json_path, snapshot, owner_is_live) for every journal file. Read-only."""
    out = []
    if not os.path.isdir(directory):
        return out
    for fname in sorted(os.listdir(directory)):
        if not fname.endswith(".json"):
            continue
        path = os.path.join(directory, fname)
        lock = path[:-len(".json")] + ".lock"
        fd = _lock(lock)
        live = fd is None
        _unlock(fd)
        try:
            with open(path) as f:
                snap = Snapshot.from_json(json.load(f))
        except FileNotFoundError:
            continue
        except (ValueError, KeyError, TypeError, AttributeError):
            snap = None
        out.append((path, snap, live))
    return out


def cmd_list(directory: str, status=_api_status) -> int:
    entries = _read_all(directory)
    if not entries:
        print(f"no journal claims under {directory}")
        return 0
    for path, snap, live in entries:
        owner = "LIVE session" if live else "dead session"
        if snap is None:
            print(f"{path}: UNREADABLE ({owner}); inspect or delete it by hand")
            continue
        print(f"{snap.run_id} ({owner}, name {snap.name})")
        for c in snap.claims.values():
            print(f"  pod {c.pod_id}  state={c.state}  name={c.name}  api={status(c.pod_id)}")
        for w in snap.windows:
            left = w.until - time.time()
            print(f"  window {w.name}  " + (f"open {left:.0f}s more" if left > 0 else "expired"))
        if snap.is_empty(time.time()):
            print("  (nothing owed)")
    return 0


def cmd_forget(directory: str, pod_id: str | None) -> int:
    """Drop claims (one pod, or all if pod_id is None) from DEAD sessions' journals.

    Only run this after confirming in the RunPod console that the pod is gone:
    forgetting a live pod's claim leaves it billing with nobody answerable.
    Windows are dropped with the claims they belong to (whole-journal forget).
    """
    entries = _read_all(directory)
    if not entries:
        print(f"no journal claims under {directory}")
        return 0
    dropped = 0
    for path, snap, live in entries:
        if live:
            print(f"skip {path}: its session is still running (stop it first)")
            continue
        lock = path[:-len(".json")] + ".lock"
        fd = _lock(lock)
        if fd is None:
            print(f"skip {path}: its session started meanwhile")
            continue
        try:
            if snap is None or pod_id is None:
                _remove(path)
                _remove(lock)
                dropped += 1
                print(f"forgot journal {os.path.basename(path)}")
            elif pod_id in snap.claims:
                del snap.claims[pod_id]
                if snap.claims or any(w.until > time.time() for w in snap.windows):
                    _write_atomic(path, snap.to_json())
                else:
                    _remove(path)
                    _remove(lock)
                dropped += 1
                print(f"forgot pod {pod_id} in {snap.run_id}")
        finally:
            _unlock(fd)
    if not dropped:
        print("nothing forgotten" + (f" (no claim on pod {pod_id})" if pod_id else ""))
        return 1
    return 0


def cmd_end(directory: str, account=None) -> int:
    """After a crash or a reboot: end the pods DEAD sessions left up, then clear those sessions' files.

    For a caller that must have an empty journal directory before anything rents (the launch page's
    readiness check, research 0068). Unlike a new session's reconcile, it also ends a dead session's
    --keep-pod pod that has not expired. A pod a running session claims is left to that session. A
    claim on any other pod goes only when RunPod confirms it gone. Returns 1 while anything is left: a
    running session, a pod with no clear answer, or a rental that was in flight and may still show up.
    """
    if account is None:
        import runpod_account as account   # lazy, as in _api_status
    if not os.path.isdir(directory):
        return 0
    left = 0
    peers = scan_peers(directory, exclude_run_id="")
    in_use = {pod_id for p in peers if p.live and p.snapshot for pod_id in p.snapshot.claims}
    for peer in peers:
        who = os.path.basename(peer.json_path)
        if peer.live:
            print(f"{who}: its session is still running; left alone")
            left += 1
            continue
        try:
            problem = _end_peer(peer, account, in_use)
        except Exception as e:
            problem = f"RunPod did not answer ({e})"
        if problem:
            print(f"{who}: kept, {problem}")
            left += 1
            peer.release()
        else:
            peer.discard()
            print(f"{who}: nothing left for it to answer for; cleared")
    for fname in os.listdir(directory):   # a lock with no journal, or a write a full disk cut short
        stem = fname.split(".")[0]
        fd = None if os.path.exists(os.path.join(directory, f"{stem}.json")) else _lock(
            os.path.join(directory, f"{stem}.lock"))
        if fd is not None:
            _remove(os.path.join(directory, fname))
            _remove(os.path.join(directory, f"{stem}.lock"))
            _unlock(fd)
    return 1 if left else 0


def _end_peer(peer: Peer, account, in_use: set[str]) -> str | None:
    """Terminate what a dead session owns. Why its claims must stay, or None when nothing is left."""
    snap = peer.snapshot
    if snap is None:
        return "it cannot be read: look in the RunPod console, then `forget`"
    now = time.time()
    listed = {p.id for p in account.list_pods() if p.name and p.name in snap.names}
    for pod_id in sorted((listed | set(snap.claims)) - in_use):
        verdict = account.terminate(pod_id)
        claim = snap.claims.get(pod_id)
        if not verdict.gone or (verdict.absent and claim and (claim.unseen_until or 0) > now):
            return f"pod {pod_id} is not confirmed gone ({verdict.error or 'too new to be sure'}); try again"
        print(f"  pod {pod_id}: {'was already gone' if verdict.absent else 'terminated'}")
    wait = max((w.until - now for w in snap.windows), default=0)
    return f"a rental was in flight and may still appear; try again in {wait:.0f} s" if wait > 0 else None


def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(
        prog="python -m pod_journal",
        description="Inspect or clear a stalled run's pod ownership claims (ADR 0010).")
    ap.add_argument("action", choices=["list", "forget", "end"],
                    help="list the claims; forget them (the pods are untouched); or end the pods a crashed "
                         "run left up and clear its claims (needs RUNPOD_API_KEY)")
    ap.add_argument("output_dir", help="the decode output dir (journals live in <dir>/runpod_journal/)")
    ap.add_argument("pod_id", nargs="?", help="forget: only this pod's claim (default: every dead journal)")
    a = ap.parse_args(argv)
    directory = os.path.join(a.output_dir, JOURNAL_DIRNAME)
    if a.action == "list":
        return cmd_list(directory)
    if a.action == "end":
        return cmd_end(directory)
    return cmd_forget(directory, a.pod_id)


if __name__ == "__main__":
    raise SystemExit(main())
