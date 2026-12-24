"""Every question about a rented pod goes through runpod_account; unknown is never gone.

Audit items 4 (research/constraint-pyramid-2026-12: R5, R6, R7, R8). The fake
account answers with errors, time-outs and half answers. No network, no pods.
"""

import argparse
import json
import sys

import pytest

import pipeline
import pod_journal
import runpod_account
import runpod_pod
from runpod_account import Presence
from runpod_pod import PodSetupError, RunPodSession
from test_capped_run import capped_run
from test_runpod_pod import _FleetRunpod

sys.path.insert(0, "tools")
import runpod_door_check  # noqa: E402


@pytest.fixture
def fleet(monkeypatch):
    fleet = _FleetRunpod()
    monkeypatch.setenv("RUNPOD_API_KEY", "test-key")
    monkeypatch.delenv("LOSSY_RUNPOD_SWEEP", raising=False)
    monkeypatch.setitem(sys.modules, "runpod", fleet)
    monkeypatch.setattr(runpod_pod.time, "sleep", lambda _s: None)
    monkeypatch.setattr(RunPodSession, "_register_cleanup", lambda self: None)
    monkeypatch.setattr(RunPodSession, "arm_self_destruct", lambda self, minutes: True)
    return fleet


def answers(fleet, *replies):
    """Make get_pod give `replies` in turn (an exception is raised), then the truth again."""
    real, queue = fleet.get_pod, list(replies)

    def get_pod(pod_id):
        if not queue:
            return real(pod_id)
        reply = queue.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    fleet.get_pod = get_pod


def always(fleet, reply):
    def get_pod(pod_id):
        if isinstance(reply, Exception):
            raise reply
        return reply

    fleet.get_pod = get_pod


TIMEOUT = TimeoutError("read timed out")
NO_PORTS = {"id": "pod-1", "desiredStatus": "RUNNING", "runtime": None}


# -- the account module's half answers ----------------------------------------

@pytest.mark.parametrize("reply", [{}, "", []])
def test_an_empty_answer_for_a_pod_is_unknown_not_gone(fleet, reply):
    always(fleet, reply)
    assert runpod_account.lookup("pod-1").presence is Presence.UNKNOWN


def test_a_listing_with_no_list_in_it_is_not_an_empty_account(fleet):
    fleet.get_pods = lambda: None
    with pytest.raises(RuntimeError):
        runpod_account.list_pods()


# -- reconnecting to a kept pod (R6) ------------------------------------------

def kept_pod(tmp_path):
    first = RunPodSession(str(tmp_path), keep_pod=30)
    first.create_pod()
    first.mark_clean_exit()
    first._cleanup()
    return first


@pytest.mark.parametrize("replies", [
    [TIMEOUT],                      # one hiccup
    [TIMEOUT] * 3,                  # the API stays down
    [{}] * 3,                       # half answers
    [NO_PORTS] * 3,                 # there, but says nothing about its ports
])
def test_an_unclear_answer_keeps_the_kept_pod_and_rents_no_other(tmp_path, fleet, replies):
    kept_pod(tmp_path)
    answers(fleet, *replies)

    s = RunPodSession(str(tmp_path))
    s.ensure_pod()

    assert s.pod_id == "pod-1"
    assert fleet.events == [("create", "pod-1")]
    assert pod_journal.read_ownership(str(tmp_path / "runpod_journal")).ids == {"pod-1"}


def test_an_unclear_answer_is_reported(tmp_path, fleet, capsys):
    kept_pod(tmp_path)
    always(fleet, TIMEOUT)

    assert RunPodSession(str(tmp_path)).reconnect() is True
    assert "Could not confirm pod pod-1" in capsys.readouterr().out


def test_a_kept_pod_the_account_says_is_gone_is_replaced(tmp_path, fleet):
    kept_pod(tmp_path)
    del fleet.live["pod-1"]

    s = RunPodSession(str(tmp_path))
    s.ensure_pod()

    assert s.pod_id == "pod-2"
    assert pod_journal.read_ownership(str(tmp_path / "runpod_journal")).ids == {"pod-2"}


def test_reconnecting_without_a_key_leaves_the_state_file(tmp_path, fleet, monkeypatch):
    kept_pod(tmp_path)
    monkeypatch.delenv("RUNPOD_API_KEY")
    s = RunPodSession(str(tmp_path))

    with pytest.raises(SystemExit):
        s.reconnect()

    assert s.pod_id is None and (tmp_path / "runpod_pod.json").exists()


# -- waiting for a new pod ----------------------------------------------------

def test_errors_while_a_pod_boots_are_waited_out(tmp_path, fleet):
    answers(fleet, TIMEOUT, {}, RuntimeError("502"))
    s = RunPodSession(str(tmp_path))
    s.create_pod()
    assert s.pod_id == "pod-1" and s.ssh_host == "1.2.3.4"
    assert fleet.events == [("create", "pod-1")]


def test_an_error_on_the_ssh_read_keeps_what_the_ready_wait_saw(tmp_path, fleet):
    ready = {"id": "pod-1", "runtime": {"ports": [
        {"privatePort": 22, "isIpPublic": True, "ip": "1.2.3.4", "publicPort": 22}]}}
    answers(fleet, ready, TIMEOUT)
    s = RunPodSession(str(tmp_path))
    s.create_pod()
    assert s.ssh_host == "1.2.3.4"
    assert fleet.events == [("create", "pod-1")]


def test_a_pod_nobody_will_answer_for_stays_on_record(tmp_path, fleet, monkeypatch, capsys):
    ticks = iter(range(0, 100_000, 200))
    monkeypatch.setattr(runpod_pod.time, "time", lambda: float(next(ticks)))
    always(fleet, TIMEOUT)

    def down(pod_id):
        raise TIMEOUT

    fleet.terminate_pod = down

    with pytest.raises(PodSetupError):
        RunPodSession(str(tmp_path)).create_pod()

    assert pod_journal.read_ownership(str(tmp_path / "runpod_journal")).ids == {"pod-1"}
    assert "last answer was unknown" in capsys.readouterr().out


# -- capped_run's sweep -------------------------------------------------------

def test_the_supervisor_does_not_call_a_just_created_pod_gone(tmp_path, fleet, monkeypatch):
    """The API lags a new pod by minutes: "not found" is not yet evidence."""
    monkeypatch.setattr(capped_run.time, "sleep", lambda _s: None)
    journal = str(tmp_path / "runpod_journal")
    pod_journal.PodJournal(journal, "run1", "lossy-comfyui-run1").set_pod(
        "pod-9", "lossy-comfyui-run1", unseen_until=runpod_pod.time.time() + 600)

    assert capped_run.sweep(capped_run.JournalScope(journal)) == ["pod-9"]


# -- pipeline.py's safety net (R5) --------------------------------------------

def run_pipeline(out, monkeypatch, dry_run):
    monkeypatch.setattr(pipeline, "print_summary", lambda *a: None)
    pipeline.run_pipeline(argparse.Namespace(
        video="x.mp4", output=str(out), strategy="runpod-wan", audio_strategy=None,
        speech_voice=None, detector=None, threshold=None, start_index=None, limit=None,
        skip=pipeline.STAGES, dry_run=dry_run, unsupervised=False))


@pytest.fixture
def state(tmp_path, fleet):
    fleet.create_pod("lossy-comfyui-other")
    path = tmp_path / "runpod_pod.json"
    path.write_text(json.dumps({"pod_id": "pod-1"}))
    return path


def test_a_dry_run_leaves_a_live_pod_alone(tmp_path, fleet, state, monkeypatch):
    run_pipeline(tmp_path, monkeypatch, dry_run=True)
    assert list(fleet.live) == ["pod-1"] and state.exists()


def test_the_safety_net_terminates_and_then_forgets(tmp_path, fleet, state, monkeypatch):
    run_pipeline(tmp_path, monkeypatch, dry_run=False)
    assert fleet.live == {} and not state.exists()


@pytest.mark.parametrize("break_it", ["no key", "api down", "half a state file"])
def test_the_safety_net_keeps_what_it_cannot_confirm(tmp_path, fleet, state, monkeypatch,
                                                     capsys, break_it):
    monkeypatch.setattr(runpod_account.time, "sleep", lambda _s: None)
    if break_it == "no key":
        monkeypatch.delenv("RUNPOD_API_KEY")
    elif break_it == "api down":
        fleet.fail_terminate = {"pod-1"}
    else:
        state.write_text('{"pod_')

    run_pipeline(tmp_path, monkeypatch, dry_run=False)

    assert list(fleet.live) == ["pod-1"] and state.exists()
    assert "https://www.runpod.io/console/pods" in capsys.readouterr().out


# -- the source check (R7, R8) ------------------------------------------------

def test_the_repo_goes_through_the_one_door():
    assert runpod_door_check.problems() == []


@pytest.mark.parametrize("path, code", [
    ("tools/x.py", "def f():\n    import runpod\n    return runpod.get_pods()\n"),
    ("strategies_audio.py", "import runpod as rp\nrp.create_pod(name='x')\n"),
    ("pipeline.py", "from runpod import terminate_pod\n"),
    ("x.py", "from runpod.api.graphql import run_graphql_query\n"),
    ("x.py", "import importlib\nimportlib.import_module('runpod')\n"),
    ("x.py", "URL = 'https://api.runpod.io/graphql'\n"),
    ("x.py", "cmd = ['runpodctl', 'get', 'pod']\n"),
    ("runpod_pod.py", "import runpod\nrunpod.get_pod('p')\n"),
    ("runpod_pod.py", "from runpod import get_pod\n"),
    ("x.sh", "runpodctl remove pod abc\n"),
    ("x.sh", "python -c 'import runpod; print(runpod.get_pods())'\n"),
    ("x.sh", "curl https://rest.runpod.io/v1/pods\n"),
])
def test_going_around_the_door_is_caught(path, code):
    assert runpod_door_check.problems_in(path, code)


@pytest.mark.parametrize("path, code", [
    ("runpod_pod.py", "import runpod\nrunpod.api_key = 'k'\nrunpod.create_pod(name='x')\n"),
    ("x.py", "import runpod_account\nimport runpod_pod\nrunpod_account.list_pods()\n"),
    ("x.py", "session.create_pod()\n"),
    ("x.sh", "python -c 'import runpod_account as a; print(a.balance())'\n# runpodctl\n"),
])
def test_the_ordinary_ways_are_allowed(path, code):
    assert runpod_door_check.problems_in(path, code) == []
