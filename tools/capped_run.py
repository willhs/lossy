"""Run a lossy command under a hard RunPod spend cap, with retries and a pod sweep.

decode.py has no spend limit and exits (rather than re-provisioning) when a pod
dies, so an unattended run needs a supervisor (decode.py refuses a long RunPod
render without one; the command run from here is marked as supervised). This one:

  * reads the RunPod balance before starting and treats `baseline - balance` as
    spend (ground truth, includes setup and idle time);
  * keeps that baseline in `<output-dir>/capped_run_budget.json` until a run
    exits 0, so relaunching an unfinished one carries on the same cap (a top-up
    in between is added to the baseline) and rents nothing if it is used up.
    Delete the file for a new budget; `--baseline` overrides it. Not kept with
    --sweep-account, which has no output dir;
  * polls every --poll seconds and, once the cap is hit (or, after 10% of the
    shots are done, the projected total would cross it), stops the command at
    its next resume point and terminates the pods;
  * FAILS CLOSED when it cannot see the balance: spend since the last good
    reading is assumed to run at --burn-per-hr, and the run stops once that
    estimate reaches the stop line or the reading is older than --max-stale
    seconds (exit 6). A dead balance API, a watcher bug or a dead watcher thread
    all end in a stopped child, never an unsupervised one;
  * holds back a reserve under the cap for the money still spent while it is
    stopping (poll interval + the child's cleanup grace + the sweep) -- see
    `reserve_usd`; --margin is the floor;
  * re-runs the command after a non-zero exit (decode resumes from its progress
    file) for as long as attempts keep completing shots: --retries is how many
    attempts IN A ROW may end without a new shot in --progress or a new
    keyframe in the keyframes/ dir beside it (without --progress, every
    attempt counts). Decode's exit 7 -- every shot tried, only
    shots that failed every attempt left -- is never re-run;
  * always ends by terminating the pods THIS RUN OWNS and printing the final
    balance and pod list. Ownership is the pod ownership journal the child writes
    in --output-dir (`<output-dir>/runpod_journal/`, ADR 0010): pods it claims by
    id, and pods carrying a name it spoke for. Pods in no journal -- another
    run's -- are never touched. (`--sweep-account` restores the old rule,
    "every pod that was not there at start", and is only safe if nothing else
    uses the account.) The sweep retries transient API errors, runs even when
    capped_run itself is interrupted (Ctrl-C, SIGTERM, SIGHUP: the child is
    stopped first, since it runs in its own session and would otherwise carry on
    with nobody enforcing the cap), and is not reported clean unless no owned pod
    shows in the account.

    uv run python tools/capped_run.py --cap 8 --output-dir output/ep \\
        --progress output/ep/decode_progress_runpod-ltx25.json \\
        --total-shots 315 -- uv run python decode.py output/ep --strategy runpod-ltx25

Not covered: fal and other non-RunPod spend; balance LAG (RunPod crediting spend
late) beyond what the reserve and --burn-per-hr bound.

Exit codes: 0 command succeeded, 3 stopped by the cap/projection, 4 retries exhausted
(--retries + 1 attempts in a row without progress), 5 the command succeeded or exited 7
but a pod could not be confirmed terminated (check the RunPod console), 6 stopped because spend
could not be measured (balance unreadable for --max-stale seconds, or the watcher
failed), 7 the command tried every shot and only ones that failed every attempt are
left (decode's own exit 7; re-run to try them again, or accept the gaps), 8 finished
shots were made from something else than this run would use, and decode needs to be told
what to do with them (its own exit 8; --changed-shots or LOSSY_CHANGED_SHOTS),
130 interrupted.
"""

import argparse
import json
import os
import signal
import subprocess
import sys
import threading
import time
from dataclasses import asdict, dataclass
from typing import Callable

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import config  # noqa: E402
import manifest  # noqa: E402
import pod_journal  # noqa: E402
import runpod_account as account  # noqa: E402  (every RunPod question goes through it; tests fake it)
from runpod_account import AccountPod as Pod, Presence  # noqa: E402

config.load_env()

RC_CAP = 3
RC_BLIND = 6
RC_CHANGED = config.EXIT_CHANGED_SHOTS             # the same: it waits for a person's choice
RC_EXHAUSTED = config.EXIT_ONLY_EXHAUSTED_SHOTS   # passed through from decode, not retried


def say(line: str) -> None:
    """Print, or carry on without: the log is on the run's own disk, and a full disk must not stop
    the watcher that enforces the cap or the sweep that ends the pods (research 0068)."""
    try:
        print(line, flush=True)
    except (OSError, ValueError):   # no room, a closed pipe, a closed stream
        pass


# -- spend knowledge ----------------------------------------------------------

DEFAULT_BURN_PER_HR = 3.0   # two overlapping SECURE L40S-class pods (0.79 x 1.8 x 2); see reserve_usd
DEFAULT_MAX_STALE_S = 600


@dataclass
class SpendGuard:
    """What we know about spend, and when we knew it. Pure: callers pass the clock.

    Spend is `baseline - balance`, but a balance reading is only a fact about the
    moment it was taken. Without a fresh one the spend is *estimated* as the last
    reading plus `burn_per_hr` for the time since, and past `max_stale_s` there
    is no estimate worth trusting at all: the run stops. Both rules fail closed:
    not knowing the balance is a reason to stop, never a reason to carry on.

    `limit` is the stop line (cap minus reserve); `clock` values are only
    compared with each other, so monotonic seconds are right.
    """

    baseline: float
    limit: float
    burn_per_hr: float
    max_stale_s: float
    last_ok: float          # clock time of the last good balance read
    last_spent: float       # spend that reading showed

    @classmethod
    def start(cls, baseline: float, balance: float, limit: float, burn_per_hr: float,
              max_stale_s: float, now: float) -> "SpendGuard":
        return cls(baseline, limit, burn_per_hr, max_stale_s, now, baseline - balance)

    def observe(self, balance: float, now: float) -> None:
        # A balance that rose was topped up: move the baseline with it, or spend goes back down.
        self.baseline += max(0.0, balance - (self.baseline - self.last_spent))
        self.last_ok, self.last_spent = now, self.baseline - balance

    def stale_s(self, now: float) -> float:
        return max(0.0, now - self.last_ok)

    def spent(self, now: float) -> float:
        """Best conservative estimate of spend right now."""
        return self.last_spent + self.burn_per_hr * self.stale_s(now) / 3600

    def verdict(self, now: float) -> tuple[str, int] | None:
        """(reason, exit code) if the run must stop now, else None."""
        stale = self.stale_s(now)
        if stale > self.max_stale_s:
            return (f"balance not read for {stale:.0f}s (limit {self.max_stale_s:.0f}s); "
                    f"spend is unknown", RC_BLIND)
        spent = self.spent(now)
        if spent >= self.limit:
            how = "reached" if stale == 0 else f"estimated ({stale:.0f}s since the last balance read) to have reached"
            return f"spend ${spent:.2f} {how} the ${self.limit:.2f} stop line", RC_CAP
        return None


BUDGET_FILE = "capped_run_budget.json"   # in --output-dir, beside the pod journal


@dataclass
class Budget:
    """What the cap is counted from, kept on disk until a run succeeds.

    A relaunch (reboot, cap, Ctrl-C) used to take the balance of the moment as
    its baseline, so the cap started again from zero (research 0048, G3).
    `balance` is the last one read: a rise since then is a top-up, and the
    baseline rises with it so a top-up does not loosen the cap.
    """

    baseline: float
    balance: float

    def relaunched(self, balance_now: float) -> "Budget":
        return Budget(self.baseline + max(0.0, balance_now - self.balance), balance_now)

    @classmethod
    def load(cls, path: str) -> "Budget | None":
        """None when there is no unfinished run; raises when there is one we cannot read."""
        try:
            with open(path) as f:
                data = json.load(f)
        except FileNotFoundError:
            return None
        return cls(float(data["baseline"]), float(data["balance"]))

    def save(self, path: str) -> None:
        manifest.write_json_atomic(path, asdict(self))


def reserve_usd(margin: float, burn_per_hr: float, poll_s: float,
                grace_s: float | None = None, sweep_s: float | None = None) -> float:
    """Money still spent AFTER the stop decision, at the assumed worst-case burn.

    From the moment spend crosses the line, billing continues for up to one poll
    interval (we only notice at a poll), the child's cleanup grace and the
    sweep. `margin` stays the floor for balance lag, which nothing here bounds.
    """
    grace_s = CHILD_GRACE_S if grace_s is None else grace_s
    sweep_s = SWEEP_ATTEMPTS * SWEEP_DELAY_S if sweep_s is None else sweep_s
    return max(margin, burn_per_hr * (poll_s + grace_s + sweep_s) / 3600)


# -- pod ownership ------------------------------------------------------------

class AccountScope:
    """Old rule: every pod that was not there at start is ours. Needs an exclusive account."""

    def __init__(self, pods0: list[str]):
        self.pods0 = pods0

    def describe(self) -> str:
        return f"every account pod not present at start (--sweep-account); at start: {self.pods0}"

    def owned(self, pods: list[Pod]) -> list[str]:
        return [p.id for p in pods if p.id not in self.pods0]

    def claimed(self) -> list[str]:
        return []   # ownership here is "whatever the listing shows"; no id outlives it

    def unseen(self) -> set[str]:
        return set()


class JournalScope:
    """A pod is ours iff a journal in the run's output dir claims its id or its name."""

    def __init__(self, journal_dir: str):
        self.journal_dir = journal_dir

    def describe(self) -> str:
        return f"pods claimed in the ownership journals under {self.journal_dir}"

    def owned(self, pods: list[Pod]) -> list[str]:
        own = pod_journal.read_ownership(self.journal_dir)   # raises: unknown ownership is not "none"
        return [p.id for p in pods if p.id in own.ids or (p.name and p.name in own.names)]

    def claimed(self) -> list[str]:
        """Pod ids a journal claims, whether or not the listing shows them (it lags)."""
        return sorted(pod_journal.read_ownership(self.journal_dir).ids)

    def unseen(self) -> set[str]:
        """Claimed pods too new for the API's "not found" to mean gone (ADR 0010)."""
        return pod_journal.read_ownership(self.journal_dir).unseen


SWEEP_ATTEMPTS = 5
SWEEP_DELAY_S = 5
# After SIGTERM the child's handler terminates its pod (three attempts plus
# backoff) and THEN runs a confirmed exit sweep (CLEANUP_BUDGET_S = 90 s, checked
# only between passes). Against a dead API every request costs the SDK's 30 s
# timeout, which measured ~200 s end to end (research 0026 review, 21 Nov): the
# old 120 s grace SIGKILLed the child mid-cleanup. 240 s covers that with margin;
# a longer wait only costs time on a path that is already failing. The account
# sweep below is still the backstop.
CHILD_GRACE_S = 240


def _unconfirmed(scope, pods: list[Pod]) -> list[str]:
    """Ids this run owns that the account has not shown to be gone (ADR 0010).

    The listing says who is up; it does not say who is down, because it lags:
    a claimed pod the listing omits is asked for by id, and only a GONE answer
    clears it. UNKNOWN keeps it, so an unreachable API never reads as clean, and
    so does "not found" for a pod the API has never shown anyone.
    """
    listed = {p.id for p in pods}
    pending = scope.owned(pods)
    unseen = scope.unseen()
    for pid in scope.claimed():
        if pid in listed:
            continue
        verdict = account.lookup(pid)
        if verdict.presence is not Presence.GONE or (verdict.absent and pid in unseen):
            pending.append(pid)
    return pending


def terminate(pod_ids: list[str]) -> list[str]:
    """Terminate each pod once; returns those the account did not confirm gone.

    One attempt per pod: `sweep` is the retry loop, with a fresh listing between rounds.
    """
    left = []
    for pid in pod_ids:
        verdict = account.terminate(pid, attempts=1)
        if verdict.gone:
            say(f"[capped_run] terminated pod {pid}")
        else:
            say(f"[capped_run] terminate {pid} failed: {verdict.error}")
            left.append(pid)
    return left


def sweep(scope, attempts: int = SWEEP_ATTEMPTS, delay: float = SWEEP_DELAY_S) -> list[str]:
    """Terminate every pod `scope` says this run owns. Returns the ones not confirmed gone.

    One unguarded API call used to end the run: a transient 5xx from RunPod
    while listing pods raised out of main() with the pod still billing. List,
    terminate, and list again until nothing owned is left or attempts run out.
    If ownership itself cannot be determined (an unreadable journal) nothing is
    terminated on a guess and the sweep reports itself unconfirmed.
    """
    extra: list[str] = []
    for i in range(attempts):
        try:
            extra = _unconfirmed(scope, account.list_pods())
            if not extra:
                return []
            terminate(extra)
        except Exception as e:
            say(f"[capped_run] pod sweep attempt {i + 1}/{attempts} failed: {e}")
            extra = extra or ["<pods unknown: listing or ownership unavailable>"]
        time.sleep(delay)
    say(f"[capped_run] WARNING: could not confirm these pods are gone: {extra} -- "
          f"check https://www.runpod.io/console/pods")
    return extra


def stop_child(p, grace: float = CHILD_GRACE_S) -> None:
    """SIGTERM the child's process group (its handlers terminate its pod), then SIGKILL."""
    if p is None or p.poll() is not None:
        return
    try:
        os.killpg(p.pid, signal.SIGTERM)
        deadline = time.time() + grace
        while p.poll() is None and time.time() < deadline:
            time.sleep(1)
        if p.poll() is None:
            os.killpg(p.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


class Run:
    """The child process and the single decision to stop it.

    Launching and stopping share one lock. Without it the watcher could decide to
    stop while the retry loop was between "no stop requested yet" and `Popen`:
    the watcher would stop the old (dead) child, the loop would then start a new
    one, and nothing would ever stop it. Now a launch either happens before the
    stop (and is the child the stop kills) or sees the stop and does not happen.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self.child = None
        self.reason: str | None = None
        self.rc = RC_CAP

    def launch(self, start: Callable[[], object]):
        """Start a child unless a stop was requested. Returns it, or None if stopped."""
        with self._lock:
            if self.reason is not None:
                return None
            self.child = start()
            return self.child

    def stop(self, reason: str, rc: int = RC_CAP) -> None:
        """Record why, then stop the child. The first reason wins; later calls only re-stop."""
        with self._lock:
            if self.reason is None:
                self.reason, self.rc = reason, rc
            try:
                stop_child(self.child)
            except Exception as e:  # e.g. EPERM from killpg: still try the hard kill
                say(f"[capped_run] stop failed ({e}); killing")
                try:
                    os.killpg(self.child.pid, signal.SIGKILL)
                except Exception as e2:
                    say(f"[capped_run] kill failed too: {e2}")


def _raise_interrupt(signum, frame):
    raise KeyboardInterrupt


class _Attached:
    """Popen-alike for a process we did not start. Exit status is unknowable, so wait() returns 1."""

    def __init__(self, pid: int):
        self.pid = pid

    def poll(self):
        try:
            os.kill(self.pid, 0)
            return None
        except OSError:
            return 1

    def wait(self) -> int:
        while self.poll() is None:
            time.sleep(5)
        return 1


def done_shots(progress_path: str | None) -> int:
    try:
        with open(progress_path) as f:  # type: ignore[arg-type]
            return len(json.load(f).get("completed", []))
    except Exception:
        return 0


def work_done(progress_path: str | None) -> int:
    """Units of decode work on disk: completed shots plus cached keyframes.

    The keyframe strategy's prepare() draws ~800 frames (~2 GPU-h) into the run
    dir's keyframes/ before the first shot, so an attempt that loses its pod there
    still made progress (research 0047 G4). The keyframes sit beside --progress.
    """
    if not progress_path:
        return 0
    kdir = manifest.keyframes_dir(os.path.dirname(os.path.abspath(progress_path)))
    try:
        frames = sum(1 for n in os.listdir(kdir) if n.startswith("kf_") and n.endswith(".png"))
    except OSError:
        frames = 0
    return done_shots(progress_path) + frames


def done_seconds(progress_path: str | None, shots_path: str | None) -> float:
    """Seconds of source video whose shots are complete (cost follows duration, not shot count)."""
    try:
        with open(shots_path) as f:  # type: ignore[arg-type]
            dur = {s["index"]: s["duration_s"] for s in json.load(f)["shots"]}
        with open(progress_path) as f:  # type: ignore[arg-type]
            return sum(dur.get(i, 0.0) for i in json.load(f).get("completed", []))
    except Exception:
        return 0.0


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--cap", type=float, required=True, help="hard spend cap, USD")
    ap.add_argument("--margin", type=float, default=0.5,
                    help="minimum reserve under the cap, for balance lag (the reserve grows "
                         "with --burn-per-hr x poll + stop time when that is larger)")
    ap.add_argument("--burn-per-hr", type=float, default=DEFAULT_BURN_PER_HR,
                    help="assumed worst-case billing rate, USD/h, for the reserve and for "
                         "estimating spend while the balance is unreadable (default covers "
                         "two overlapping SECURE pods)")
    ap.add_argument("--max-stale", type=float, default=DEFAULT_MAX_STALE_S,
                    help="stop (exit 6) when the balance has not been read for this many seconds")
    ap.add_argument("--poll", type=int, default=90)
    ap.add_argument("--retries", type=int, default=6,
                    help="relaunches allowed IN A ROW without a new completed shot in --progress "
                         "or a new kf_*.png in the keyframes/ dir beside it "
                         "(an attempt that adds either resets the count; without --progress "
                         "every attempt counts)")
    ap.add_argument("--output-dir",
                    help="the child's output dir: pods are swept only if its ownership journals "
                         "(<dir>/runpod_journal/) claim them. Required unless --sweep-account")
    ap.add_argument("--sweep-account", action="store_true",
                    help="instead of journal ownership, terminate every account pod that was not "
                         "there at start. ONLY safe if nothing else uses the RunPod account")
    ap.add_argument("--progress", help="decode progress json, for the spend projection")
    ap.add_argument("--total-shots", type=int, help="shot count, for the spend projection")
    ap.add_argument("--shots", help="shots.json, to project spend per second of video instead of per shot")
    ap.add_argument("--no-project", action="store_true",
                    help="only stop on the spend line, never on a projection (the per-second "
                         "projection ignores fixed per-shot cost and over-estimates early on)")
    ap.add_argument("--baseline", type=float,
                    help="balance the cap is measured from. Default: the one saved in --output-dir by "
                         "an unfinished earlier launch (plus any top-up since), else the balance now")
    ap.add_argument("--attach-pid", type=int,
                    help="supervise an already-running first attempt (a process-group leader) "
                         "instead of starting one; `cmd` is then only used for retries")
    ap.add_argument("cmd", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    cmd = a.cmd[1:] if a.cmd and a.cmd[0] == "--" else a.cmd
    if bool(a.output_dir) == a.sweep_account:
        ap.error("give exactly one of --output-dir (sweep only pods this run's journals own) "
                 "or --sweep-account (sweep every new pod; assumes the account is not shared)")
    if a.output_dir and not any(os.path.abspath(x) == os.path.abspath(a.output_dir) for x in cmd):
        say(f"[capped_run] WARNING: --output-dir {a.output_dir} is not an argument of the command; "
              f"if the child writes its journal elsewhere its pods will NOT be swept")

    baseline = balance0 = account.balance()
    budget_path = os.path.join(a.output_dir, BUDGET_FILE) if a.output_dir else None
    carried = False
    if a.baseline is not None:
        baseline = a.baseline
    elif budget_path:
        try:
            saved = Budget.load(budget_path)
        except (OSError, ValueError, KeyError, TypeError) as e:
            ap.error(f"cannot read {budget_path} ({e!r}), so earlier spend is unknown: "
                     f"pass --baseline <balance the cap is counted from>")
        if saved:
            baseline, carried = saved.relaunched(balance0).baseline, True
    if a.sweep_account:
        # An attached run owns any pod that exists now, so the final sweep ends it.
        scope = AccountScope([] if a.attach_pid else [p.id for p in account.list_pods()])
    else:
        scope = JournalScope(os.path.join(a.output_dir, pod_journal.JOURNAL_DIRNAME))
    reserve = reserve_usd(a.margin, a.burn_per_hr, a.poll)
    limit = a.cap - reserve
    if limit <= 0:
        ap.error(f"cap ${a.cap:.2f} does not exceed the ${reserve:.2f} reserve "
                 f"(--poll {a.poll}s and --burn-per-hr ${a.burn_per_hr:.2f} dominate it): "
                 f"nothing could be spent safely; lower --poll or raise the cap")
    guard = SpendGuard.start(baseline, balance0, limit, a.burn_per_hr, a.max_stale, time.monotonic())
    say(f"[capped_run] baseline ${baseline:.4f}, stop at ${limit:.2f} spent "
          f"(cap ${a.cap:.2f} - reserve ${reserve:.2f}); balance unreadable for "
          f"{a.max_stale:.0f}s stops the run, spend meanwhile assumed ${a.burn_per_hr:.2f}/h")
    say(f"[capped_run] sweep scope: {scope.describe()}")

    def save_budget(balance: float) -> None:
        if budget_path:
            Budget(guard.baseline, balance).save(budget_path)

    if carried:
        say(f"[capped_run] an earlier launch did not finish: the cap still counts from it "
              f"(${baseline - balance0:.2f} already spent; delete {budget_path} for a new budget)")
    if a.output_dir:
        os.makedirs(a.output_dir, exist_ok=True)
    save_budget(balance0)   # before anything can be rented; unwritable stops here

    total_s = 0.0
    if a.shots:
        with open(a.shots) as f:
            total_s = sum(x["duration_s"] for x in json.load(f)["shots"])
    ref: dict = {}
    run = Run()

    def watch():
        try:
            while run.reason is None:
                time.sleep(a.poll)
                now = time.monotonic()
                try:
                    balance = account.balance()
                    guard.observe(balance, now)
                    if run.reason is None:   # once stopping, the main thread owns the record
                        save_budget(balance)
                except Exception as e:
                    say(f"[capped_run] balance poll failed ({guard.stale_s(now):.0f}s since the "
                          f"last good read): {e}")
                verdict = guard.verdict(now)
                projected = 0.0
                try:
                    spent = guard.last_spent
                    done = done_shots(a.progress)
                    line = f"[capped_run] {time.strftime('%H:%M:%S')} spent ${guard.spent(now):.2f}"
                    if a.total_shots:
                        line += f", {done}/{a.total_shots} shots"
                    if total_s:
                        secs = done_seconds(a.progress, a.shots)
                        ref.setdefault("r", (spent, secs))  # first reading: excludes boot cost already paid
                        r_spent, r_secs = ref["r"]
                        line += f", {secs:.0f}/{total_s:.0f}s video"
                        if secs - r_secs >= 0.1 * (total_s - r_secs) and secs > r_secs:
                            projected = spent + (spent - r_spent) / (secs - r_secs) * (total_s - secs)
                            line += f", projected ${projected:.2f}"
                    elif a.total_shots and done >= 0.1 * a.total_shots:
                        projected = spent * a.total_shots / done
                    say(line)
                except Exception as e:  # reporting must never take the supervisor down
                    say(f"[capped_run] progress report failed: {e!r}")
                if verdict is None and projected > a.cap and not a.no_project:
                    verdict = (f"projected ${projected:.2f} would cross the ${a.cap:.2f} cap", RC_CAP)
                if verdict:
                    say(f"[capped_run] STOP: {verdict[0]}")
                    run.stop(*verdict)   # the main thread's finally block sweeps once the child is down
        except BaseException as e:  # a dead watcher must not leave the child running unenforced
            say(f"[capped_run] watcher failed ({e!r}): stopping the command")
            run.stop(f"watcher failed: {e!r}", RC_BLIND)

    # The child runs in its own session, so a signal to us never reaches it.
    # Turn SIGTERM/SIGHUP into the same path as Ctrl-C: stop the child, sweep.
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, _raise_interrupt)

    # Earlier launches may already have used the cap: the first poll is --poll away, so ask now
    # or a pod is rented first. (An --attach-pid child is already running; the watcher stops it.)
    if guard.last_spent >= limit and not a.attach_pid:
        reason = f"spend ${guard.last_spent:.2f} reached the ${limit:.2f} stop line"
        say(f"[capped_run] STOP before launch: {reason}")
        run.stop(reason, RC_CAP)

    threading.Thread(target=watch, daemon=True).start()

    rc = 4
    # The budget is for attempts that get nowhere, not for restarts: a 35-60 h run
    # that completes shots on every attempt may lose its process any number of
    # times (review 2026-12-09 F5a). Without --progress nothing counts as progress
    # and this is the old "at most --retries restarts".
    def progress_now() -> int:
        try:
            return work_done(a.progress)   # shots done + keyframes cached (G4)
        except Exception as e:  # an unreadable progress file counts as no progress, never a crash
            say(f"[capped_run] progress read failed: {e!r}")
            return -1

    stalled, done_before = 0, progress_now()
    try:
        attempt = 0
        while True:
            attempt += 1
            if run.reason:
                rc = run.rc
                break
            if attempt == 1 and a.attach_pid:
                say(f"[capped_run] attaching to running pid {a.attach_pid}")
                child = run.launch(lambda: _Attached(a.attach_pid))
                code = child.wait() if child else 1
                if code != 0 and a.total_shots and done_shots(a.progress) >= a.total_shots:
                    code = 0
            else:
                say(f"[capped_run] attempt {attempt}: {' '.join(cmd)}")
                child = run.launch(lambda: subprocess.Popen(
                    cmd, start_new_session=True, env={**os.environ, config.SUPERVISED_ENV: str(os.getpid())}))
                code = child.wait() if child else 1
            if run.reason:
                rc = run.rc
                break
            if code == 0:
                rc = 0
                break
            if code == config.EXIT_ONLY_EXHAUSTED_SHOTS:
                rc = RC_EXHAUSTED
                say(f"[capped_run] command exited {code}: every shot was tried and only shots that "
                      f"failed every attempt are left; not relaunching (re-run to try them again)")
                break
            if code == RC_CHANGED:
                rc = RC_CHANGED
                say(f"[capped_run] command exited {code}: finished shots have changed and it was not told what "
                    f"to do with them (its message is above); not relaunching")
                break
            done_now = progress_now()
            stalled = 0 if done_now > done_before >= 0 else stalled + 1
            # Against the attempt before, not the best ever: decode.py --changed-shots render
            # takes finished shots off the count and then earns them back.
            if done_now >= 0:
                done_before = done_now
            if stalled > a.retries:
                say(f"[capped_run] command exited {code}; {stalled} attempts in a row without a new "
                      f"shot or keyframe, giving up")
                break
            say(f"[capped_run] command exited {code} ({done_now} shots + keyframes done, "
                  f"{stalled}/{a.retries} attempts without progress); resuming")
            sweep(scope)  # a failed run may leave its pod up
            time.sleep(30)
    except KeyboardInterrupt:
        rc = 130
        run.reason = run.reason or "interrupted"
        say("[capped_run] interrupted: stopping the command and sweeping pods")
    finally:
        # Cleanup must not itself be interruptible: a second Ctrl-C mid-sweep
        # would abort the one step that stops the billing.
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(sig, signal.SIG_IGN)
        run.stop("finished")   # no-op on the reason if one is set; takes the launch lock
        time.sleep(2)
        leftover = sweep(scope)
        # A pod still billing outranks "finished" and "only exhausted shots left":
        # both read as nothing more to do, so either would hide it (research 0047 G3).
        if leftover and rc in (0, RC_EXHAUSTED, RC_CHANGED):
            rc = 5
    if rc == 4 and a.output_dir:
        try:
            own = pod_journal.read_ownership(os.path.join(a.output_dir, pod_journal.JOURNAL_DIRNAME))
        except pod_journal.JournalUnreadable:
            own = None
        if own is None or own.ids:
            say(f"[capped_run] !!! RUN STALLED (exit 4) with a pod journal claim outstanding: "
                  f"verify in the RunPod console, then `python -m pod_journal list {a.output_dir}` "
                  f"and `python -m pod_journal forget {a.output_dir} <pod_id>`, then resume (ADR 0010)")
    if rc == 0 and budget_path and os.path.exists(budget_path):
        os.remove(budget_path)   # finished: the next run in this dir starts its own cap
    try:
        bal, pods = account.balance(), account.list_pods()
        guard.observe(bal, time.monotonic())
        if rc != 0:
            save_budget(bal)
        say(f"[capped_run] FINAL rc={rc} spent ${guard.last_spent:.4f}, balance ${bal:.4f}, "
              f"pods {[p.id for p in pods]}")
    except Exception as e:
        say(f"[capped_run] FINAL rc={rc}; final balance unavailable ({e}); "
              f"check https://www.runpod.io/console/pods")
    return rc


if __name__ == "__main__":
    sys.exit(main())
