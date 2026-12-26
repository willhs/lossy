"""What the second full-length rehearsal broke (docs/research/0068-full-run-rehearsal-with-stops).

Each test is a stop that was tried there: a disk that fills up, a reboot, and a relaunch after the
encode changed. All RunPod answers are faked.
"""

import os
import signal
import sys
import threading
import time

import pytest

import config
import decode
import pod_journal
from runpod_account import AccountPod, Presence, Verdict

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))

import capped_run  # noqa: E402


class FullDisk:
    """A log on a disk with no room left: every write fails."""

    def write(self, _):
        raise OSError(28, "No space left on device")

    def flush(self):
        raise OSError(28, "No space left on device")


class Account:
    """The RunPod account: a balance that falls with every look, and the pods in ``live``."""

    def __init__(self, live=(), falls=0.0):
        self.live, self.money, self.falls = {p: f"lossy-comfyui-{p}" for p in live}, 50.0, falls
        self.reachable = True

    def balance(self):
        self.money -= self.falls
        return self.money

    def list_pods(self):
        if not self.reachable:
            raise RuntimeError("502")
        return [AccountPod(i, n) for i, n in self.live.items()]

    def lookup(self, pod_id):
        if not self.reachable:
            return Verdict(Presence.UNKNOWN, RuntimeError("502"))
        return Verdict(Presence.RUNNING if pod_id in self.live else Presence.GONE, absent=pod_id not in self.live)

    def terminate(self, pod_id, attempts=3, backoff_s=None, sleep=None):
        if not self.reachable:
            return Verdict(Presence.UNKNOWN, RuntimeError("502"))
        return Verdict(Presence.GONE, absent=self.live.pop(pod_id, None) is None)


@pytest.fixture(autouse=True)
def restore_signal_handlers():
    saved = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
    yield
    for s, h in saved.items():
        signal.signal(s, h)


def supervise(monkeypatch, tmp_path, account, child, *extra):
    monkeypatch.setattr(capped_run, "account", account)
    real_sleep = time.sleep
    monkeypatch.setattr(capped_run.time, "sleep", lambda s: real_sleep(min(s, 0.05)))
    monkeypatch.setattr(sys, "argv", ["capped_run", "--cap", "5", "--margin", "0.5", "--no-project", "--poll", "1",
                                      "--output-dir", str(tmp_path), *extra, "--", *child, str(tmp_path)])
    return capped_run.main()


class TestFullDisk:
    def test_the_cap_still_stops_the_run_when_the_log_cannot_be_written(self, monkeypatch, tmp_path):
        """The watcher died printing its report, and the render went on with no cap."""
        monkeypatch.setattr(sys, "stdout", FullDisk())
        t0 = time.time()
        rc = supervise(monkeypatch, tmp_path, Account(falls=1.0),
                       [sys.executable, "-c", "import time; time.sleep(20)"])
        assert rc == capped_run.RC_CAP
        assert time.time() - t0 < 15

    def test_the_pods_are_still_swept_when_the_log_cannot_be_written(self, monkeypatch, tmp_path):
        journal(tmp_path, "dead0001", ["podleft"])
        account = Account(live=["podleft"])
        monkeypatch.setattr(sys, "stdout", FullDisk())
        assert supervise(monkeypatch, tmp_path, account, [sys.executable, "-c", "pass"]) == 0
        assert not account.live

    def test_a_command_whose_supervisor_died_stops_even_if_it_cannot_say_so(self, monkeypatch):
        monkeypatch.setenv(config.SUPERVISED_ENV, "4194304")   # above the largest pid: nobody
        stopped = threading.Event()
        monkeypatch.setattr(decode.os, "kill",
                            lambda pid, sig: stopped.set() if sig == signal.SIGTERM else os_kill(pid, sig))
        monkeypatch.setattr(sys, "stdout", FullDisk())
        monkeypatch.setattr(threading, "excepthook", lambda _: None)
        decode.follow_supervisor()
        assert stopped.wait(5)


os_kill = os.kill


def journal(run_dir, run_id, pods):
    """The files a killed decode leaves behind: claims on disk, and a lock nobody holds."""
    d = run_dir / pod_journal.JOURNAL_DIRNAME
    j = pod_journal.PodJournal(str(d), run_id, f"lossy-comfyui-{run_id}")
    for p in pods:
        j.set_pod(p, f"lossy-comfyui-{p}")
    pod_journal._unlock(j._fd)
    return d


class TestAfterAReboot:
    """check_ready stops the relaunch while anything is in the journal dir, and a pod is still billing."""

    def test_end_stops_the_dead_runs_pod_and_clears_its_files(self, tmp_path):
        d, account = journal(tmp_path, "dead0001", ["podleft"]), Account(live=["podleft", "someone-elses"])
        (d / "dead0001.json.tmp").write_text("{")   # a write the full disk cut short
        assert pod_journal.cmd_end(str(d), account) == 0
        assert list(account.live) == ["someone-elses"]
        assert os.listdir(d) == []

    def test_end_keeps_the_claim_when_runpod_does_not_answer(self, tmp_path):
        d, account = journal(tmp_path, "dead0001", ["podleft"]), Account(live=["podleft"])
        account.reachable = False
        assert pod_journal.cmd_end(str(d), account) == 1
        assert "dead0001.json" in os.listdir(d)

    def test_end_leaves_a_running_session_alone(self, tmp_path):
        d, account = tmp_path / pod_journal.JOURNAL_DIRNAME, Account(live=["busy"])
        j = pod_journal.PodJournal(str(d), "live0001", "lossy-comfyui-live0001")
        j.set_pod("busy", "lossy-comfyui-busy")
        assert pod_journal.cmd_end(str(d), account) == 1
        assert list(account.live) == ["busy"] and "live0001.json" in os.listdir(d)
        pod_journal._unlock(j._fd)

    def test_end_spares_a_pod_a_running_session_also_claims(self, tmp_path):
        """A dead journal can still list a pod that a running session has taken over."""
        d, account = journal(tmp_path, "dead0001", ["taken"]), Account(live=["taken"])
        j = pod_journal.PodJournal(str(d), "live0001", "lossy-comfyui-live0001")
        j.set_pod("taken", "lossy-comfyui-taken")
        assert pod_journal.cmd_end(str(d), account) == 1
        assert list(account.live) == ["taken"] and "dead0001.json" not in os.listdir(d)
        pod_journal._unlock(j._fd)

    def test_end_finds_a_pod_that_was_being_rented_when_the_run_died(self, tmp_path):
        """Killed inside create_pod: the journal has the name it asked for, not the id."""
        d, account = tmp_path / pod_journal.JOURNAL_DIRNAME, Account(live=["late"])
        j = pod_journal.PodJournal(str(d), "dead0001", "lossy-comfyui-dead0001")
        j.open_window("lossy-comfyui-late", time.time() + 600)
        pod_journal._unlock(j._fd)
        assert pod_journal.cmd_end(str(d), account) == 1   # another may still appear: run it again later
        assert not account.live and "dead0001.json" in os.listdir(d)

    def test_end_with_nothing_left_is_fine(self, tmp_path):
        assert pod_journal.cmd_end(str(tmp_path / "none"), Account()) == 0


class TestChangedShots:
    def test_the_supervisor_does_not_relaunch_a_decode_that_waits_for_a_decision(self, monkeypatch, tmp_path):
        runs = tmp_path / "runs"
        child = [sys.executable, "-c", f"open({str(runs)!r}, 'a').write('x'); raise SystemExit("
                                       f"{config.EXIT_CHANGED_SHOTS})"]
        assert supervise(monkeypatch, tmp_path, Account(), child) == config.EXIT_CHANGED_SHOTS
        assert runs.read_text() == "x"

    def test_the_choice_can_come_from_the_environment(self, monkeypatch):
        """check_ready and part A take no flag, so the choice must reach both decodes another way."""
        monkeypatch.setenv(config.CHANGED_SHOTS_ENV, "render")
        assert decode.changed_shots_default() == "render"
        monkeypatch.setenv(config.CHANGED_SHOTS_ENV, "rendr")
        with pytest.raises(SystemExit):
            decode.changed_shots_default()
        monkeypatch.delenv(config.CHANGED_SHOTS_ENV)
        assert decode.changed_shots_default() is None
