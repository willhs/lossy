"""Tests for runpod_pod.py shared pod lifecycle module."""

import json
import os
import pytest
from runpod_pod import RunPodSession, UnsafeToAllocateError

_REAL_REGISTER_CLEANUP = RunPodSession._register_cleanup


class TestRunPodSessionState:
    """Test pod state file read/write."""

    def test_write_and_read_state(self, tmp_path):
        session = RunPodSession(str(tmp_path))
        session.pod_id = "pod-abc123"
        session.base_url = "https://pod-abc123-8188.proxy.runpod.net"
        session.ssh_host = "1.2.3.4"
        session.ssh_port = 12345
        session.gpu_hourly_rate = 0.34
        session.pod_start_time = 1000000.0
        session.write_state()

        # Verify file exists and is valid JSON
        state_path = os.path.join(str(tmp_path), "runpod_pod.json")
        assert os.path.exists(state_path)
        with open(state_path) as f:
            state = json.load(f)
        assert state["pod_id"] == "pod-abc123"
        assert state["base_url"] == "https://pod-abc123-8188.proxy.runpod.net"
        assert state["ssh_host"] == "1.2.3.4"
        assert state["ssh_port"] == 12345

        # Read back into a new session
        session2 = RunPodSession(str(tmp_path))
        assert session2.read_state() is True
        assert session2.pod_id == "pod-abc123"
        assert session2.base_url == "https://pod-abc123-8188.proxy.runpod.net"
        assert session2.ssh_host == "1.2.3.4"
        assert session2.ssh_port == 12345

    def test_read_state_missing(self, tmp_path):
        session = RunPodSession(str(tmp_path))
        assert session.read_state() is False
        assert session.pod_id is None

    def test_remove_state(self, tmp_path):
        session = RunPodSession(str(tmp_path))
        session.pod_id = "pod-xyz"
        session.base_url = "https://pod-xyz-8188.proxy.runpod.net"
        session.write_state()
        assert os.path.exists(session.state_path)

        session.remove_state()
        assert not os.path.exists(session.state_path)

    def test_remove_state_missing(self, tmp_path):
        """remove_state is a no-op when no state file exists."""
        session = RunPodSession(str(tmp_path))
        session.remove_state()  # should not raise

    def test_state_path(self, tmp_path):
        session = RunPodSession(str(tmp_path))
        assert session.state_path == os.path.join(str(tmp_path), "runpod_pod.json")


class TestRunPodSessionCleanup:
    """Test cleanup logic (keep-pod vs terminate)."""

    def test_keep_pod_clean_exit_writes_state(self, tmp_path, monkeypatch):
        # The reaper must arm for a pod to be kept (an unarmed one is terminated).
        monkeypatch.setattr(RunPodSession, "arm_self_destruct", lambda self, m: True)
        session = RunPodSession(str(tmp_path), keep_pod=True)
        session.pod_id = "pod-keep"
        session.base_url = "https://pod-keep-8188.proxy.runpod.net"
        session.pod_start_time = 1000000.0
        session._clean_exit = True

        # _cleanup should write state, not terminate
        session._cleanup()
        assert os.path.exists(session.state_path)
        assert session.pod_id == "pod-keep"  # not cleared

    def test_no_keep_pod_calls_terminate(self, tmp_path, monkeypatch):
        session = RunPodSession(str(tmp_path), keep_pod=False)
        session.pod_id = "pod-term"
        session.base_url = "https://pod-term-8188.proxy.runpod.net"
        session.pod_start_time = 1000000.0

        terminated = []
        def mock_terminate(self_inner):
            terminated.append(self_inner.pod_id)
            self_inner.pod_id = None
        monkeypatch.setattr(RunPodSession, "terminate", mock_terminate)

        session._cleanup()
        assert terminated == ["pod-term"]

    def test_keep_pod_dirty_exit_terminates(self, tmp_path, monkeypatch):
        session = RunPodSession(str(tmp_path), keep_pod=True)
        session.pod_id = "pod-crash"
        session.base_url = "https://pod-crash-8188.proxy.runpod.net"
        session.pod_start_time = 1000000.0
        # _clean_exit is False by default (crash/error case)

        terminated = []
        def mock_terminate(self_inner):
            terminated.append(self_inner.pod_id)
            self_inner.pod_id = None
        monkeypatch.setattr(RunPodSession, "terminate", mock_terminate)

        session._cleanup()
        assert terminated == ["pod-crash"]


class TestKeepPodTTL:
    """A kept-alive pod must always carry a deadline.

    A dress-rehearsal render finished in 2.5hrs and then billed for another
    10.5hrs ($3.40, more than the render itself) because --keep-pod meant
    "keep forever" and nothing local was still running to notice.
    """

    def test_keep_pod_false_has_no_ttl(self, tmp_path):
        s = RunPodSession(str(tmp_path), keep_pod=False)
        assert s.keep_pod is False
        assert s.keep_pod_minutes == 0

    def test_keep_pod_true_gets_the_default_ttl(self, tmp_path):
        from runpod_pod import KEEP_POD_DEFAULT_MINUTES
        s = RunPodSession(str(tmp_path), keep_pod=True)
        assert s.keep_pod is True
        assert s.keep_pod_minutes == KEEP_POD_DEFAULT_MINUTES
        assert s.keep_pod_minutes > 0, "keeping a pod with no deadline is the bug"

    def test_keep_pod_accepts_an_explicit_duration(self, tmp_path):
        s = RunPodSession(str(tmp_path), keep_pod=90)
        assert s.keep_pod is True
        assert s.keep_pod_minutes == 90

    def test_arm_self_destruct_uses_pod_local_id_not_an_api_key(self, tmp_path, monkeypatch):
        # The pod must remove *itself* via the injected RUNPOD_POD_ID -- copying
        # the account API key onto a community-cloud host is not acceptable.
        s = RunPodSession(str(tmp_path), keep_pod=30)
        s.ssh_host, s.ssh_port = "1.2.3.4", 22
        sent = []

        class R:
            returncode = 0
        monkeypatch.setattr(s, "ssh_cmd", lambda cmd, timeout=60: (sent.append(cmd), R())[1])

        assert s.arm_self_destruct(30) is True
        armed = sent[-1]
        assert "RUNPOD_POD_ID" in armed
        assert "runpodctl remove pod" in armed
        assert "sleep 1800" in armed
        assert not any("RUNPOD_API_KEY" in c for c in sent)

    def test_arm_self_destruct_disarms_first_so_reapers_do_not_stack(self, tmp_path, monkeypatch):
        s = RunPodSession(str(tmp_path), keep_pod=30)
        s.ssh_host, s.ssh_port = "1.2.3.4", 22
        sent = []

        class R:
            returncode = 0
        monkeypatch.setattr(s, "ssh_cmd", lambda cmd, timeout=60: (sent.append(cmd), R())[1])

        s.arm_self_destruct(30)
        assert "kill" in sent[0], "existing reaper must be cleared before arming a new one"

    def test_arm_self_destruct_without_ssh_reports_failure(self, tmp_path):
        s = RunPodSession(str(tmp_path), keep_pod=30)
        s.ssh_host = None
        assert s.arm_self_destruct(30) is False

    def test_zero_minutes_never_arms(self, tmp_path):
        s = RunPodSession(str(tmp_path), keep_pod=30)
        s.ssh_host, s.ssh_port = "1.2.3.4", 22
        assert s.arm_self_destruct(0) is False


class TestPodSetupRetry:
    """Pod provisioning must re-provision on failure, not stall the run.

    Across ten attempts in one rehearsal session, three pods died on CUDA init
    before ComfyUI started and one attempt found no capacity on any GPU type.
    Each stalled the run until a human reissued the command.
    """

    def test_succeeds_first_time_without_retrying(self, tmp_path):
        s = RunPodSession(str(tmp_path))
        calls = []
        s.with_setup_retry(lambda: calls.append(1))
        assert calls == [1]

    def test_retries_on_pod_setup_error_then_succeeds(self, tmp_path, monkeypatch):
        import runpod_pod
        monkeypatch.setattr(runpod_pod.time, "sleep", lambda *_: None)
        s = RunPodSession(str(tmp_path))
        calls = []

        def flaky():
            calls.append(1)
            if len(calls) < 3:
                raise runpod_pod.PodSetupError("CUDA unknown error")
        s.with_setup_retry(flaky)
        assert len(calls) == 3, "should retry until a healthy pod comes up"

    def test_clears_stale_pod_state_between_attempts(self, tmp_path, monkeypatch):
        import runpod_pod
        monkeypatch.setattr(runpod_pod.time, "sleep", lambda *_: None)
        s = RunPodSession(str(tmp_path))
        seen_ids = []

        def flaky():
            seen_ids.append(s.pod_id)
            if len(seen_ids) < 2:
                s.pod_id = "dead-pod"
                raise runpod_pod.PodSetupError("ComfyUI did not come up")
        s.with_setup_retry(flaky)
        # the retry must not inherit the dead pod's id, or it would try to
        # reconnect to a terminated pod instead of provisioning a new one
        assert seen_ids[1] is None

    def test_gives_up_after_the_attempt_limit(self, tmp_path, monkeypatch):
        import runpod_pod
        import pytest
        monkeypatch.setattr(runpod_pod.time, "sleep", lambda *_: None)
        s = RunPodSession(str(tmp_path))
        calls = []

        def always_fails():
            calls.append(1)
            raise runpod_pod.PodSetupError("no capacity")
        with pytest.raises(runpod_pod.PodSetupError):
            s.with_setup_retry(always_fails, attempts=3)
        assert len(calls) == 3

    def test_non_setup_errors_are_not_retried(self, tmp_path):
        import pytest
        s = RunPodSession(str(tmp_path))
        calls = []

        def bug():
            calls.append(1)
            raise ValueError("a real bug, not a flaky host")
        with pytest.raises(ValueError):
            s.with_setup_retry(bug)
        assert len(calls) == 1, "retrying a genuine bug just wastes pods"


class TestCloudFallback:
    """Community stock genuinely runs out; escalate rather than fail the run.

    A rehearsal slice found no capacity across all five 48GB community types
    for ~15 minutes and gave up. Secure cloud is RunPod's own datacentres --
    pricier, far more reliably available.
    """

    def test_defaults_to_community_first_then_secure(self):
        import runpod_pod
        assert runpod_pod.CLOUD_TYPES[0] == "COMMUNITY"
        assert "SECURE" in runpod_pod.CLOUD_TYPES

    def test_cheapest_cloud_is_exhausted_before_escalating(self):
        import runpod_pod
        gpus = [("A", 0.33), ("B", 0.35)]
        attempts = [(c, g, r) for c in runpod_pod.CLOUD_TYPES for g, r in gpus]
        clouds_in_order = [c for c, _, _ in attempts]
        first = runpod_pod.CLOUD_TYPES[0]
        # every attempt on the cheap cloud must come before any on the pricier
        assert clouds_in_order[:len(gpus)] == [first] * len(gpus)

    def test_secure_fallback_is_billed_at_secure_rate(self):
        import runpod_pod
        assert runpod_pod.rate_for("COMMUNITY", "NVIDIA RTX A6000", 0.33) == 0.33
        assert runpod_pod.rate_for("SECURE", "NVIDIA RTX A6000", 0.33) == 0.59
        # unknown GPU: marked up, never the community price
        assert runpod_pod.rate_for("SECURE", "X", 0.50) > 0.50
        # a price reported by the API wins
        assert runpod_pod.rate_for("SECURE", "NVIDIA RTX A6000", 0.33, {"costPerHr": 0.64}) == 0.64

    def test_create_pod_records_secure_rate(self, tmp_path, monkeypatch):
        import sys
        import types
        import runpod_pod
        fake = types.SimpleNamespace(api_key=None)
        def create_pod(**kw):
            if kw["cloud_type"] == "COMMUNITY":
                raise RuntimeError("no capacity")
            return {"id": "p1"}
        fake.create_pod = create_pod
        fake.get_pod = lambda _: {"runtime": {"ports": [{"privatePort": 8188}]}}
        monkeypatch.setitem(sys.modules, "runpod", fake)
        monkeypatch.setenv("RUNPOD_API_KEY", "k")
        monkeypatch.setattr(runpod_pod, "CLOUD_TYPES", ["COMMUNITY", "SECURE"])
        s = RunPodSession(str(tmp_path), gpu_types=[("NVIDIA RTX A6000", 0.33)])
        # Exercise creation through readiness; registration timing is not part
        # of the billing-rate contract.
        monkeypatch.setattr(s, "_register_cleanup", lambda: None)
        s.create_pod()
        assert s.gpu_hourly_rate == 0.59

    def test_runtime_gone_on_the_ssh_read_is_a_retryable_setup_failure(self, tmp_path, monkeypatch):
        """Research 0034: the ready loop saw ports, the next read said "runtime": null,
        and create_pod crashed with AttributeError instead of retrying on a fresh pod."""
        import sys
        import types
        import runpod_pod
        reads = iter([{"runtime": {"ports": [{"privatePort": 8188}]}}, {"runtime": None}])
        fake = types.SimpleNamespace(api_key=None, create_pod=lambda **kw: {"id": "p1"},
                                     get_pod=lambda _: next(reads))
        monkeypatch.setitem(sys.modules, "runpod", fake)
        monkeypatch.setenv("RUNPOD_API_KEY", "k")
        s = RunPodSession(str(tmp_path), gpu_types=[("NVIDIA RTX A6000", 0.33)])
        monkeypatch.setattr(s, "_register_cleanup", lambda: None)
        ended = []
        monkeypatch.setattr(s, "terminate", lambda: ended.append(s.pod_id))
        with pytest.raises(runpod_pod.PodSetupError):
            s.create_pod()
        assert ended == ["p1"]

    def test_old_constant_still_resolves(self):
        import runpod_pod
        assert runpod_pod.CLOUD_TYPE == runpod_pod.CLOUD_TYPES[0]


class TestUniquePodNaming:
    """Each session names its pod uniquely so a sweep can tell whose is whose.

    Without a unique suffix every lossy pod is called the same thing, and
    "terminate the leftover named lossy-comfyui" would take down a concurrent
    run's active render.
    """

    def test_each_session_gets_its_own_name(self, tmp_path):
        import runpod_pod
        a = RunPodSession(str(tmp_path))
        b = RunPodSession(str(tmp_path))
        assert a.pod_name != b.pod_name
        assert a.pod_name.startswith(runpod_pod.POD_NAME_PREFIX)
        assert b.pod_name.startswith(runpod_pod.POD_NAME_PREFIX)

    def test_name_survives_a_state_round_trip(self, tmp_path):
        session = RunPodSession(str(tmp_path))
        session.pod_id = "pod-1"
        session.base_url = "https://pod-1-8188.proxy.runpod.net"
        original = session.pod_name
        session.write_state()

        resumed = RunPodSession(str(tmp_path))
        assert resumed.read_state() is True
        assert resumed.pod_name == original

    def test_state_without_a_name_falls_back_to_the_bare_prefix(self, tmp_path):
        """Pods created before unique naming were all called just the prefix."""
        import runpod_pod
        legacy = {"pod_id": "pod-old", "base_url": "https://x", "ssh_host": None,
                  "ssh_port": None, "gpu_hourly_rate": 0.34, "start_time": 1.0}
        state_path = tmp_path / "runpod_pod.json"
        state_path.write_text(json.dumps(legacy))

        session = RunPodSession(str(tmp_path))
        assert session.read_state() is True
        assert session.pod_name == runpod_pod.POD_NAME_PREFIX


class _FakeRunpod:
    """Stand-in for the runpod module, recording what got terminated."""

    def __init__(self, pods):
        self._pods = pods
        self.api_key = None
        self.terminated = []

    def get_pods(self):
        return self._pods

    def terminate_pod(self, pod_id):
        self.terminated.append(pod_id)
        # A terminated pod leaves the account's listing; the exit sweep re-lists
        # to confirm, so a fake that kept it would (rightly) never settle.
        self._pods[:] = [p for p in self._pods if p.get("id") != pod_id]


@pytest.fixture
def fake_runpod(monkeypatch):
    """Install a fake runpod module and an API key, and hand back a factory."""
    import sys
    monkeypatch.setenv("RUNPOD_API_KEY", "test-key")
    monkeypatch.delenv("LOSSY_RUNPOD_SWEEP", raising=False)

    def install(pods):
        fake = _FakeRunpod(pods)
        monkeypatch.setitem(sys.modules, "runpod", fake)
        return fake
    return install


class TestStrayPodSweep:
    """A pod bills until something terminates it, so verify what's left running.

    terminate() removes the id it recorded and only warns when that fails. A
    run was observed reporting "pod not found to terminate" while a pod under
    a different id was still up and billing -- nothing noticed, because once
    the process exits there is nobody left to look.
    """

    def _session(self, tmp_path, owned="pod-ours"):
        session = RunPodSession(str(tmp_path))
        session._owned_pod_ids.add(owned)
        return session

    def test_terminates_our_pod_when_the_recorded_id_went_stale(self, tmp_path, fake_runpod):
        """The whole point: identify by name, because the id is what drifted."""
        session = self._session(tmp_path)
        fake = fake_runpod([{"id": "pod-drifted", "name": session.pod_name,
                             "desiredStatus": "RUNNING"}])

        session.sweep_stray_pods()
        assert fake.terminated == ["pod-drifted"]

    def test_terminates_a_pod_we_own_by_id(self, tmp_path, fake_runpod):
        import runpod_pod
        session = self._session(tmp_path)
        fake = fake_runpod([{"id": "pod-ours", "name": runpod_pod.POD_NAME_PREFIX,
                             "desiredStatus": "RUNNING"}])

        session.sweep_stray_pods()
        assert fake.terminated == ["pod-ours"]

    def test_leaves_a_concurrent_runs_pod_alone(self, tmp_path, fake_runpod):
        import runpod_pod
        session = self._session(tmp_path)
        other = f"{runpod_pod.POD_NAME_PREFIX}-deadbeef"
        fake = fake_runpod([{"id": "pod-theirs", "name": other, "desiredStatus": "RUNNING"}])

        found = session.sweep_stray_pods()
        assert fake.terminated == []
        assert found == ["pod-theirs"]  # reported, not killed

    def test_opt_in_terminates_everyone_elses_too(self, tmp_path, fake_runpod, monkeypatch):
        import runpod_pod
        session = self._session(tmp_path)
        other = f"{runpod_pod.POD_NAME_PREFIX}-deadbeef"
        fake = fake_runpod([{"id": "pod-theirs", "name": other, "desiredStatus": "RUNNING"}])
        monkeypatch.setenv("LOSSY_RUNPOD_SWEEP", "1")

        session.sweep_stray_pods()
        assert fake.terminated == ["pod-theirs"]

    def test_ignores_pods_that_are_not_ours_by_name_at_all(self, tmp_path, fake_runpod):
        session = self._session(tmp_path)
        fake = fake_runpod([{"id": "pod-unrelated", "name": "someone-elses-thing",
                             "desiredStatus": "RUNNING"}])

        assert session.sweep_stray_pods() == []
        assert fake.terminated == []

    def test_ignores_already_exited_pods(self, tmp_path, fake_runpod):
        session = self._session(tmp_path)
        fake = fake_runpod([{"id": "pod-gone", "name": session.pod_name,
                             "desiredStatus": "EXITED"}])

        assert session.sweep_stray_pods() == []
        assert fake.terminated == []

    def test_a_session_that_never_provisioned_does_not_call_the_api(self, tmp_path, fake_runpod):
        """Nothing was created, so nothing can have escaped -- and no network."""
        session = RunPodSession(str(tmp_path))
        fake = fake_runpod([{"id": "pod-x", "name": session.pod_name,
                             "desiredStatus": "RUNNING"}])

        assert session.sweep_stray_pods() == []
        assert fake.terminated == []

    def test_an_api_failure_is_reported_not_raised(self, tmp_path, monkeypatch):
        import sys

        class _Broken:
            api_key = None
            def get_pods(self):
                raise RuntimeError("network down")

        monkeypatch.setenv("RUNPOD_API_KEY", "test-key")
        monkeypatch.setitem(sys.modules, "runpod", _Broken())
        session = self._session(tmp_path)

        assert session.sweep_stray_pods() == []  # cleanup must not crash the run

    def test_cleanup_sweeps_after_terminating(self, tmp_path, fake_runpod, monkeypatch):
        session = RunPodSession(str(tmp_path), keep_pod=False)
        session.pod_id = "pod-recorded"
        session._owned_pod_ids.add("pod-recorded")
        session.pod_start_time = 1000000.0
        fake = fake_runpod([{"id": "pod-drifted", "name": session.pod_name,
                             "desiredStatus": "RUNNING"}])

        def mock_terminate(self_inner):
            self_inner.pod_id = None
        monkeypatch.setattr(RunPodSession, "terminate", mock_terminate)

        session._cleanup()
        assert fake.terminated == ["pod-drifted"]

    def test_a_deliberately_kept_pod_is_not_swept_away(self, tmp_path, fake_runpod, monkeypatch):
        session = RunPodSession(str(tmp_path), keep_pod=True)
        session.pod_id = "pod-keep"
        session._owned_pod_ids.add("pod-keep")
        session.pod_start_time = 1000000.0
        session._clean_exit = True
        monkeypatch.setattr(RunPodSession, "arm_self_destruct", lambda self, m: True)
        fake = fake_runpod([{"id": "pod-keep", "name": session.pod_name,
                             "desiredStatus": "RUNNING"}])

        session._cleanup()
        assert fake.terminated == []

    def test_cleanup_only_sweeps_once(self, tmp_path, fake_runpod, monkeypatch):
        """atexit and the signal handler both call _cleanup."""
        session = RunPodSession(str(tmp_path), keep_pod=False)
        session.pod_id = "pod-recorded"
        session._owned_pod_ids.add("pod-recorded")
        session.pod_start_time = 1000000.0
        fake = fake_runpod([{"id": "pod-drifted", "name": session.pod_name,
                             "desiredStatus": "RUNNING"}])
        monkeypatch.setattr(RunPodSession, "terminate",
                            lambda self_inner: setattr(self_inner, "pod_id", None))

        session._cleanup()
        session._cleanup()
        assert fake.terminated == ["pod-drifted"]


class TestPooledHttpClient:
    """Every ComfyUI call shares one pooled client.

    Each call used to be a bare `httpx.get`/`httpx.post`, opening and dropping
    a fresh TCP+TLS connection. Generation polls /history every ~2s, so the
    full run's first 50 shots opened 1,249 connections -- ~48,000 extrapolated
    across 2069 -- and that churn exhausted the local ephemeral port range,
    losing shot 56 to `[Errno 49] Can't assign requested address`.
    """

    def test_the_same_client_is_handed_out_every_time(self, tmp_path):
        session = RunPodSession(str(tmp_path))
        assert session.http is session.http

    def test_the_client_pools_and_keeps_connections_alive(self, tmp_path):
        session = RunPodSession(str(tmp_path))
        pool = session.http._transport._pool
        # Keepalive is the whole point: without it every request still costs a
        # fresh connection even though the client is shared.
        assert pool._max_keepalive_connections > 0
        assert pool._max_connections > 0

    def test_closing_releases_the_client(self, tmp_path):
        session = RunPodSession(str(tmp_path))
        first = session.http
        session.close_http()
        assert first.is_closed
        assert session.http is not first  # a later call rebuilds rather than reusing a closed one

    def test_closing_twice_is_harmless(self, tmp_path):
        session = RunPodSession(str(tmp_path))
        _ = session.http
        session.close_http()
        session.close_http()

    def test_closing_without_ever_making_one_is_harmless(self, tmp_path):
        RunPodSession(str(tmp_path)).close_http()

    def test_cleanup_releases_the_pool(self, tmp_path):
        session = RunPodSession(str(tmp_path))
        client = session.http
        session._cleanup()  # no pod_id, so this is the pure teardown path
        assert client.is_closed


class TestOutOfFundsIsNotACapacityProblem:
    """Running out of money must not look like a GPU shortage.

    RunPod reports "balance too low" through the same exception path as "no
    instances available", so a render that simply ran out of credit reported
    "no capacity on any of 5 GPU types across 2 cloud(s)" and retried four
    times against something no retry can fix. It happened 16 hours into a
    690-shot run when the balance hit zero and the pod was reclaimed.
    """

    def test_a_balance_error_is_recognised(self):
        from runpod_pod import _is_out_of_funds

        assert _is_out_of_funds(
            Exception("Your account balance is too low to rent a pod. Please add funds"))

    def test_a_capacity_error_is_not(self):
        from runpod_pod import _is_out_of_funds

        assert not _is_out_of_funds(
            Exception("There are no longer any instances available with the requested specifications"))

    def test_it_is_not_swallowed_by_the_setup_retry(self):
        """PodSetupError is retried four times; this must not be."""
        from runpod_pod import OutOfFundsError, PodSetupError

        assert not issubclass(OutOfFundsError, PodSetupError)

    def test_the_message_says_what_to_do(self):
        from runpod_pod import OutOfFundsError

        assert "OutOfFunds" in OutOfFundsError.__name__


class TestPodLiveness:
    """A pod that has gone away must be detectable, so the run can replace it."""

    def test_no_pod_id_means_not_alive(self, tmp_path):
        assert RunPodSession(str(tmp_path)).pod_alive() is False

    def test_forget_pod_clears_every_trace(self, tmp_path):
        s = RunPodSession(str(tmp_path))
        s.pod_id = "dead"
        s._owned_pod_ids.add("dead")
        s.base_url = "http://x"
        s.ssh_host = "1.2.3.4"
        s.ssh_port = 22
        s.write_state()

        s.forget_pod()

        assert s.pod_id is None and s.base_url is None and s.ssh_host is None
        assert "dead" in s._owned_pod_ids  # stays recorded so the exit sweep covers it
        assert not os.path.exists(s.state_path)  # next run provisions, not reconnects

    def test_a_flaky_status_call_reports_alive(self, tmp_path, monkeypatch):
        """Doubt must never trigger a needless re-provision."""

        s = RunPodSession(str(tmp_path))
        s.pod_id = "p1"
        monkeypatch.setenv("RUNPOD_API_KEY", "k")

        class Boom:
            api_key = None
            @staticmethod
            def get_pod(_):
                raise RuntimeError("network blip")

        monkeypatch.setitem(__import__("sys").modules, "runpod", Boom)
        assert s.pod_alive() is True

    def test_an_exited_pod_is_not_alive(self, tmp_path, monkeypatch):
        s = RunPodSession(str(tmp_path))
        s.pod_id = "p1"
        monkeypatch.setenv("RUNPOD_API_KEY", "k")

        class Gone:
            api_key = None
            @staticmethod
            def get_pod(_):
                return {"desiredStatus": "EXITED"}

        monkeypatch.setitem(__import__("sys").modules, "runpod", Gone)
        assert s.pod_alive() is False

    def test_a_pod_with_no_runtime_ports_is_not_alive(self, tmp_path, monkeypatch):
        s = RunPodSession(str(tmp_path))
        s.pod_id = "p1"
        monkeypatch.setenv("RUNPOD_API_KEY", "k")

        class Dead:
            api_key = None
            @staticmethod
            def get_pod(_):
                return {"desiredStatus": "RUNNING", "runtime": None}

        monkeypatch.setitem(__import__("sys").modules, "runpod", Dead)
        assert s.pod_alive() is False


class _Killed(BaseException):
    """Stands in for SIGKILL: not an Exception, so no handler in the code under test sees it."""


class _FleetRunpod:
    """Fake RunPod account that tracks which pods are live.

    Unlike _FakeRunpod it models the whole lifecycle -- create, status, list,
    terminate -- so a test can end by asserting the one thing that costs money:
    no pod left running.
    """

    def __init__(self):
        self.api_key = None
        self.live: dict[str, dict] = {}
        self.created = 0
        self.fail_terminate: set[str] = set()   # ids whose terminate call raises
        self.flaky_terminate: dict[str, int] = {}  # id -> how many calls fail before one works
        self.ghost_creates = False              # pod IS created, but the call times out
        self.ports_ready = True                 # whether new pods expose ports
        self.name_of_created: list[str] = []
        self.events: list[tuple[str, str]] = []  # ("create"|"terminate", pod_id), in order
        self.late_creates = False               # call times out; the pod only appears on land_pending()
        self.pending: list[dict] = []
        self.process_dies_in_create = False     # SIGKILL mid-request: pod made, caller never hears
        self.process_dies_in_terminate = False  # SIGKILL mid-terminate: pod not removed
        self.fail_list = False                  # get_pods raises (API outage)
        self.hidden_from_list: set[str] = set() # live, but get_pods lags and omits them
        self.list_failures = 0                  # next N get_pods calls raise (then recover)
        self.linger_calls = 0                   # a terminated pod stays listed for N get_pods calls
        self.lingering: dict[str, int] = {}     # terminated pod id -> listings it still appears in
        self.lingering_names: dict[str, str] = {}
        self.terminate_calls = 0

    def create_pod(self, name, **kwargs):
        self.created += 1
        pod_id = f"pod-{self.created}"
        self.events.append(("create", pod_id))
        pod = {"id": pod_id, "name": name, "desiredStatus": "RUNNING",
               "ports_ready": self.ports_ready}
        self.name_of_created.append(name)
        if self.late_creates:
            self.pending.append(pod)
            raise TimeoutError("create_pod timed out (the server has not acted yet)")
        self.live[pod_id] = pod
        if self.process_dies_in_create:
            raise _Killed()
        if self.ghost_creates:
            raise TimeoutError("create_pod timed out (server-side the pod exists)")
        return {"id": pod_id, "costPerHr": 0.5}

    def land_pending(self):
        """The server finally acts on a create the client had given up on."""
        for pod in self.pending:
            self.live[pod["id"]] = pod
        self.pending = []

    def get_pod(self, pod_id):
        pod = self.live.get(pod_id)
        if pod is None:
            return None
        runtime = None
        if pod["ports_ready"]:
            runtime = {"ports": [{"privatePort": 22, "isIpPublic": True,
                                  "ip": "1.2.3.4", "publicPort": 22}]}
        return {**pod, "runtime": runtime}

    def get_pods(self):
        if self.fail_list:
            raise RuntimeError("API unavailable")
        if self.list_failures > 0:
            self.list_failures -= 1
            raise RuntimeError("API hiccup")
        listed = [p for i, p in self.live.items() if i not in self.hidden_from_list]
        for pod_id in list(self.lingering):
            listed.append({"id": pod_id, "name": self.lingering_names[pod_id], "desiredStatus": "RUNNING"})
            self.lingering[pod_id] -= 1
            if self.lingering[pod_id] <= 0:
                del self.lingering[pod_id]
        return listed

    def terminate_pod(self, pod_id):
        self.terminate_calls += 1
        if self.process_dies_in_terminate:
            raise _Killed()
        if pod_id in self.fail_terminate:
            raise RuntimeError("API unavailable")
        if self.flaky_terminate.get(pod_id, 0) > 0:
            self.flaky_terminate[pod_id] -= 1
            raise RuntimeError("API hiccup")
        if pod_id not in self.live:
            raise RuntimeError("pod not found to terminate")
        pod = self.live.pop(pod_id)
        if self.linger_calls:
            self.lingering[pod_id] = self.linger_calls
            self.lingering_names[pod_id] = pod["name"]
        self.events.append(("terminate", pod_id))


class TestNoAbandonedPodStaysLive:
    """Every path that abandons a pod ends with zero live pods.

    Research 0026/0027: re-provisioning dropped its handle on a pod without
    terminating it, and the pod billed until a human noticed. The invariant
    here is account-level (nothing left running), not call-level.
    """

    @pytest.fixture
    def fleet(self, monkeypatch):
        import sys
        import runpod_pod

        fleet = _FleetRunpod()
        monkeypatch.setenv("RUNPOD_API_KEY", "test-key")
        monkeypatch.delenv("LOSSY_RUNPOD_SWEEP", raising=False)
        monkeypatch.setitem(sys.modules, "runpod", fleet)
        monkeypatch.setattr(runpod_pod.time, "sleep", lambda _s: None)
        # Real registration would hook atexit/signals of the test process.
        monkeypatch.setattr(RunPodSession, "_register_cleanup", lambda self: None)
        return fleet

    def _session(self, tmp_path, **kw):
        return RunPodSession(str(tmp_path), **kw)

    def test_reprovision_terminates_the_pod_it_replaces(self, tmp_path, fleet):
        """pod_alive() can be wrong: a pod without ports yet is still billing."""
        s = self._session(tmp_path)
        s.create_pod()
        first = s.pod_id
        fleet.live[first]["ports_ready"] = False   # looks "gone" to pod_alive()
        assert s.pod_alive() is False

        s.forget_pod()
        assert first not in fleet.live             # terminated, not just dropped
        s.create_pod()
        assert s.pod_id != first and len(fleet.live) == 1

        s._cleanup()
        assert fleet.live == {}

    def test_forgetting_a_pod_that_is_really_gone_is_quiet(self, tmp_path, fleet, capsys):
        s = self._session(tmp_path)
        s.create_pod()
        del fleet.live[s.pod_id]                   # genuinely dead

        s.forget_pod()                             # must not raise
        assert s.pod_id is None
        assert fleet.live == {}

    def test_failed_terminate_on_reprovision_is_caught_by_the_exit_sweep(self, tmp_path, fleet):
        s = self._session(tmp_path)
        s.create_pod()
        first = s.pod_id
        fleet.fail_terminate.add(first)            # API hiccup during forget

        s.forget_pod()
        assert first in fleet.live                 # still billing right now
        fleet.fail_terminate.clear()               # API recovers

        s._cleanup()                               # run ends
        assert fleet.live == {}

    def test_run_ending_right_after_forget_still_sweeps(self, tmp_path, fleet):
        """forget_pod used to drop the id, which disarmed the sweep entirely."""
        s = self._session(tmp_path)
        s.create_pod()
        fleet.fail_terminate.add(s.pod_id)
        s.forget_pod()                             # no replacement is ever created
        fleet.fail_terminate.clear()

        s._cleanup()
        assert fleet.live == {}

    def test_provision_timeout_terminates_the_pod(self, tmp_path, fleet, monkeypatch):
        import runpod_pod
        from runpod_pod import PodSetupError

        fleet.ports_ready = False                  # never comes up
        monkeypatch.setattr(runpod_pod, "POD_READY_TIMEOUT", 0)
        s = self._session(tmp_path)

        with pytest.raises(PodSetupError):
            s.create_pod()
        assert fleet.live == {}

    def test_setup_retry_after_timeout_ends_with_one_live_pod_then_none(self, tmp_path, fleet, monkeypatch):
        import runpod_pod

        s = self._session(tmp_path)
        calls = []

        def setup():
            s.create_pod()
            calls.append(s.pod_id)
            if len(calls) == 1:
                raise runpod_pod.PodSetupError("ComfyUI did not come up")  # pod NOT terminated

        s.with_setup_retry(setup, attempts=2)
        assert len(calls) == 2
        assert list(fleet.live) == [calls[1]]      # first one was terminated, not leaked

        s._cleanup()
        assert fleet.live == {}

    def test_every_setup_attempt_failing_leaves_nothing_live(self, tmp_path, fleet):
        from runpod_pod import PodSetupError

        s = self._session(tmp_path)

        def setup():
            s.create_pod()
            raise PodSetupError("sha256 mismatch")

        with pytest.raises(PodSetupError):
            s.with_setup_retry(setup, attempts=3)
        assert fleet.live == {}
        assert fleet.created == 3

    def test_create_pod_over_a_held_pod_terminates_the_old_one(self, tmp_path, fleet):
        s = self._session(tmp_path)
        s.create_pod()
        first = s.pod_id

        s.create_pod()                             # a second provision, first never released
        assert first not in fleet.live
        assert list(fleet.live) == [s.pod_id]

    def test_crash_mid_job_leaves_nothing_live(self, tmp_path, fleet):
        s = self._session(tmp_path)
        with pytest.raises(RuntimeError, match="boom"):
            try:
                s.create_pod()
                raise RuntimeError("boom")         # e.g. unhandled error while generating
            finally:
                s._cleanup()                       # what atexit/signal handlers run
        assert fleet.live == {}

    def test_crash_with_a_drifted_pod_id_leaves_nothing_live(self, tmp_path, fleet):
        """The recorded id is stale; only the name identifies the live pod."""
        s = self._session(tmp_path)
        s.create_pod()
        fleet.live["pod-ghost"] = {"id": "pod-ghost", "name": s.pod_name,
                                   "desiredStatus": "RUNNING", "ports_ready": True}
        s._cleanup()
        assert fleet.live == {}

    def test_normal_exit_leaves_nothing_live(self, tmp_path, fleet):
        s = self._session(tmp_path)
        s.create_pod()
        s.mark_clean_exit()
        s._cleanup()
        assert fleet.live == {}

    def test_a_concurrent_runs_pod_is_never_touched(self, tmp_path, fleet):
        import runpod_pod

        other = f"{runpod_pod.POD_NAME_PREFIX}-deadbeef"
        fleet.live["pod-theirs"] = {"id": "pod-theirs", "name": other,
                                    "desiredStatus": "RUNNING", "ports_ready": True}
        s = self._session(tmp_path)
        s.create_pod()
        s.forget_pod()
        s.create_pod()
        s._cleanup()
        assert list(fleet.live) == ["pod-theirs"]


class TestPodLeakReview:
    """Sceptical review of 08a72e8 (research 0026 note, 2026-11-15): every way a
    pod can still be left billing, each as an account-level assertion."""

    @pytest.fixture
    def fleet(self, monkeypatch):
        import sys

        import runpod_pod

        fleet = _FleetRunpod()
        monkeypatch.setenv("RUNPOD_API_KEY", "test-key")
        monkeypatch.delenv("LOSSY_RUNPOD_SWEEP", raising=False)
        monkeypatch.setitem(sys.modules, "runpod", fleet)
        monkeypatch.setattr(runpod_pod.time, "sleep", lambda _s: None)
        return fleet

    @pytest.fixture
    def stubbed_cleanup(self, monkeypatch):
        monkeypatch.setattr(RunPodSession, "_register_cleanup", lambda self: None)

    # -- terminate itself failing -------------------------------------------

    def test_a_transient_api_error_while_replacing_a_pod_is_retried(
            self, tmp_path, fleet, stubbed_cleanup):
        """The replacement path used to try once and shrug: a single API hiccup
        left the wedged pod billing alongside its replacement until the run
        ended (days, on the full film)."""
        s = RunPodSession(str(tmp_path))
        s.create_pod()
        fleet.flaky_terminate["pod-1"] = 1         # first call fails, the next works

        s.forget_pod()
        assert "pod-1" not in fleet.live           # gone NOW, not at exit

    def test_a_transient_api_error_in_terminate_is_retried(
            self, tmp_path, fleet, stubbed_cleanup):
        s = RunPodSession(str(tmp_path))
        s.create_pod()
        fleet.flaky_terminate["pod-1"] = 2

        s.terminate()
        assert fleet.live == {}

    def test_terminate_that_never_works_still_ends_in_the_exit_sweep(
            self, tmp_path, fleet, stubbed_cleanup):
        s = RunPodSession(str(tmp_path))
        s.create_pod()
        fleet.fail_terminate.add("pod-1")
        s.forget_pod()                             # retries exhaust, no raise
        assert "pod-1" in fleet.live
        fleet.fail_terminate.clear()
        s._cleanup()
        assert fleet.live == {}

    # -- create that succeeds server-side but looks failed client-side ------

    def test_a_create_that_timed_out_client_side_is_still_swept(
            self, tmp_path, fleet, stubbed_cleanup):
        """runpod.create_pod can time out after the pod exists. No id was ever
        recorded, and the sweep was gated on a recorded id -- so the ghost pod
        survived the exit sweep that exists to catch exactly this."""
        from runpod_pod import PodSetupError

        fleet.ghost_creates = True
        s = RunPodSession(str(tmp_path))
        with pytest.raises(PodSetupError):
            s.create_pod()
        assert fleet.live                          # the ghost is billing
        s._cleanup()
        assert fleet.live == {}

    def test_unknown_id_create_failure_registers_exit_cleanup(
            self, tmp_path, fleet, monkeypatch):
        import atexit

        from runpod_pod import PodSetupError

        callbacks = []
        monkeypatch.setattr(atexit, "register", lambda fn: callbacks.append(fn))
        monkeypatch.setattr("runpod_pod.signal.signal", lambda *a: None)
        fleet.ghost_creates = True
        s = RunPodSession(str(tmp_path))
        with pytest.raises(PodSetupError):
            s.create_pod()
        assert fleet.live
        assert callbacks
        for callback in callbacks:
            callback()
        assert fleet.live == {}

    # -- keep-pod ------------------------------------------------------------

    def test_a_kept_pod_whose_reaper_could_not_be_armed_is_terminated(
            self, tmp_path, fleet, stubbed_cleanup, monkeypatch):
        """--keep-pod promises a self-destruct deadline. If it cannot be armed
        the pod would bill with no deadline at all (the 10.5 h / $3.40 failure
        the deadline exists to prevent), so fail closed."""
        s = RunPodSession(str(tmp_path), keep_pod=True)
        s.create_pod()
        s.mark_clean_exit()
        monkeypatch.setattr(RunPodSession, "arm_self_destruct", lambda self, m: False)
        s._cleanup()
        assert fleet.live == {}

    def test_a_kept_pod_with_an_armed_reaper_survives_the_exit(
            self, tmp_path, fleet, stubbed_cleanup, monkeypatch):
        s = RunPodSession(str(tmp_path), keep_pod=True)
        s.create_pod()
        s.mark_clean_exit()
        monkeypatch.setattr(RunPodSession, "arm_self_destruct", lambda self, m: True)
        s._cleanup()
        assert list(fleet.live) == ["pod-1"]

    # -- the real signal handlers (every other test stubs them out) ----------

    def _install_real_handlers(self, monkeypatch):
        import atexit
        import signal

        handlers = {}
        monkeypatch.setattr(atexit, "register", lambda fn, *a, **k: fn)
        monkeypatch.setattr(signal, "signal", lambda sig, h: handlers.__setitem__(sig, h))
        return handlers

    def test_sigterm_terminates_the_pod_then_exits(self, tmp_path, fleet, monkeypatch):
        import signal

        handlers = self._install_real_handlers(monkeypatch)
        s = RunPodSession(str(tmp_path))
        s.create_pod()                             # registers the real handlers
        assert fleet.live

        with pytest.raises(SystemExit):
            handlers[signal.SIGTERM](signal.SIGTERM, None)
        assert fleet.live == {}

    def test_sigint_terminates_the_pod_then_raises_keyboardinterrupt(
            self, tmp_path, fleet, monkeypatch):
        import signal

        handlers = self._install_real_handlers(monkeypatch)
        s = RunPodSession(str(tmp_path))
        s.create_pod()

        with pytest.raises(KeyboardInterrupt):
            handlers[signal.SIGINT](signal.SIGINT, None)
        assert fleet.live == {}

    def test_a_signal_landing_after_a_clean_finish_is_harmless(
            self, tmp_path, fleet, monkeypatch):
        """atexit and the handler both run _cleanup; the second must be a no-op."""
        import signal

        handlers = self._install_real_handlers(monkeypatch)
        s = RunPodSession(str(tmp_path))
        s.create_pod()
        s._cleanup()
        with pytest.raises(SystemExit):
            handlers[signal.SIGTERM](signal.SIGTERM, None)
        assert fleet.live == {}


class TestBoundedOverlapAndConfirmedExit:
    """Research 0026 follow-up 2 (ADR 0010 addendum).

    Policy under test: a session never rents a second pod while a pod it
    abandoned is not confirmed gone (fail closed), and its exit sweep retries
    until the account confirms nothing of its own is left, reporting honestly
    when it cannot. Every case ends on pods still live in the fake account.
    """

    @pytest.fixture
    def fleet(self, monkeypatch):
        import sys

        import runpod_pod

        fleet = _FleetRunpod()
        monkeypatch.setenv("RUNPOD_API_KEY", "test-key")
        monkeypatch.delenv("LOSSY_RUNPOD_SWEEP", raising=False)
        monkeypatch.setitem(sys.modules, "runpod", fleet)
        monkeypatch.setattr(runpod_pod.time, "sleep", lambda _s: None)
        monkeypatch.setattr(RunPodSession, "_register_cleanup", lambda self: None)
        return fleet

    @staticmethod
    def _journal_files(tmp_path):
        d = tmp_path / "runpod_journal"
        return sorted(os.listdir(d)) if d.exists() else []

    # -- do not allocate over an unconfirmed pod -------------------------------

    def test_no_replacement_is_rented_while_the_old_pod_cannot_be_terminated(
            self, tmp_path, fleet):
        """Persistent API outage: terminate exhausts its retries, then the
        replacement used to be created anyway -- two pods billing."""
        s = RunPodSession(str(tmp_path))
        s.create_pod()
        fleet.fail_terminate.add("pod-1")
        s.forget_pod()                              # retries exhaust quietly

        with pytest.raises(UnsafeToAllocateError):
            s.create_pod()
        assert fleet.created == 1                   # nothing was rented
        assert list(fleet.live) == ["pod-1"]        # exactly the pod we already owed

    def test_the_replacement_is_rented_once_the_old_pod_is_confirmed_gone(
            self, tmp_path, fleet):
        s = RunPodSession(str(tmp_path))
        s.create_pod()
        fleet.fail_terminate.add("pod-1")
        s.forget_pod()
        fleet.fail_terminate.clear()                # outage over

        s.create_pod()

        assert list(fleet.live) == ["pod-2"]
        assert fleet.events.index(("terminate", "pod-1")) < fleet.events.index(("create", "pod-2"))

    def test_a_terminate_that_errored_but_landed_does_not_block_the_replacement(
            self, tmp_path, fleet):
        """The call timed out client-side after the server acted: the account
        says the pod is gone, which is all the gate needs."""
        s = RunPodSession(str(tmp_path))
        s.create_pod()
        fleet.fail_terminate.add("pod-1")
        s.forget_pod()
        del fleet.live["pod-1"]                     # it was terminated after all

        s.create_pod()
        assert list(fleet.live) == ["pod-2"]

    def test_setup_retry_during_an_outage_never_stacks_pods(self, tmp_path, fleet):
        s = RunPodSession(str(tmp_path))
        fleet.fail_terminate.add("pod-1")
        calls = []

        def setup():
            calls.append(1)
            s.create_pod()
            raise __import__("runpod_pod").PodSetupError("ComfyUI never came up")

        with pytest.raises(UnsafeToAllocateError):
            s.with_setup_retry(setup, attempts=3)

        assert fleet.created == 1 and len(calls) == 3   # attempts 2 and 3 were refused at the gate
        assert list(fleet.live) == ["pod-1"]
        fleet.fail_terminate.clear()
        s._cleanup()
        assert fleet.live == {}

    def test_an_unlistable_account_with_an_earlier_runs_journal_refuses_to_allocate(
            self, tmp_path, fleet):
        """We cannot tell whether the dead run's pod is still up; renting
        beside it would be the same overlap, so retry rather than guess."""
        dead = RunPodSession(str(tmp_path))
        dead.create_pod()
        import pod_journal
        pod_journal._unlock(dead._journal._fd)
        dead._journal._fd = None

        fresh = RunPodSession(str(tmp_path))
        fleet.fail_list = True
        with pytest.raises(UnsafeToAllocateError):
            fresh.create_pod()
        assert fleet.created == 1

        fleet.fail_list = False                     # retry converges
        fresh.create_pod()
        assert list(fleet.live) == [fresh.pod_id]

    # -- the exit sweep retries and confirms -----------------------------------

    def test_exit_sweep_rides_out_a_terminate_outage_and_confirms(self, tmp_path, fleet):
        s = RunPodSession(str(tmp_path))
        s.create_pod()
        fleet.flaky_terminate["pod-1"] = 4          # all of pass 1, then one more
        s._cleanup()

        assert fleet.live == {}
        assert s.cleanup_confirmed is True
        assert self._journal_files(tmp_path) == []

    def test_exit_sweep_rides_out_a_listing_outage(self, tmp_path, fleet):
        s = RunPodSession(str(tmp_path))
        s.create_pod()
        fleet.fail_terminate.add("pod-1")
        s.terminate()                               # abandoned, still up
        fleet.fail_terminate.clear()
        fleet.list_failures = 2
        s._cleanup()

        assert fleet.live == {}
        assert s.cleanup_confirmed is True

    def test_exit_sweep_under_a_persistent_outage_is_bounded_and_says_so(
            self, tmp_path, fleet, capsys):
        import runpod_pod

        s = RunPodSession(str(tmp_path))
        s.create_pod()
        fleet.fail_terminate.add("pod-1")
        fleet.terminate_calls = 0
        s._cleanup()                                # must not raise

        assert s.cleanup_confirmed is False
        assert "NOT confirmed" in capsys.readouterr().out
        max_calls = runpod_pod.EXIT_SWEEP_ATTEMPTS * runpod_pod.TERMINATE_ATTEMPTS + runpod_pod.TERMINATE_ATTEMPTS
        assert fleet.terminate_calls <= max_calls
        # The durable claim is what lets the next run finish the job.
        assert len(self._journal_files(tmp_path)) == 2   # .json + .lock kept
        fleet.fail_terminate.clear()
        nxt = RunPodSession(str(tmp_path))
        nxt.create_pod()
        assert list(fleet.live) == [nxt.pod_id]

    def test_a_terminated_pod_that_lingers_in_the_listing_is_confirmed_once_it_leaves(
            self, tmp_path, fleet):
        s = RunPodSession(str(tmp_path))
        s.create_pod()
        fleet.linger_calls = 2                      # listing keeps showing it for two calls
        s._cleanup()

        assert fleet.live == {}
        assert s.cleanup_confirmed is True

    def test_a_pod_that_never_leaves_the_listing_is_not_reported_clean(self, tmp_path, fleet):
        s = RunPodSession(str(tmp_path))
        s.create_pod()
        fleet.linger_calls = 50
        s._cleanup()

        assert fleet.live == {}                     # it IS gone...
        assert s.cleanup_confirmed is False         # ...but the account never said so

    def test_a_pod_the_listing_omits_is_still_found_and_ended(self, tmp_path, fleet):
        s = RunPodSession(str(tmp_path))
        s.create_pod()
        fleet.fail_terminate.add("pod-1")
        s.terminate()
        fleet.fail_terminate.clear()
        fleet.hidden_from_list.add("pod-1")         # listing lags behind reality
        s._cleanup()

        assert fleet.live == {}
        assert s.cleanup_confirmed is True

    def test_a_clean_exit_with_nothing_owed_is_confirmed_and_leaves_no_files(
            self, tmp_path, fleet):
        s = RunPodSession(str(tmp_path))
        s.create_pod()
        s._cleanup()
        assert s.cleanup_confirmed is True
        assert self._journal_files(tmp_path) == []

    # -- interrupted cleanup ---------------------------------------------------

    def test_a_kill_mid_exit_terminate_leaves_a_claim_the_next_run_settles(
            self, tmp_path, fleet):
        import pod_journal

        s = RunPodSession(str(tmp_path))
        s.create_pod()
        fleet.process_dies_in_terminate = True
        with pytest.raises(_Killed):
            s._cleanup()
        pod_journal._unlock(s._journal._fd)         # the kernel drops the lock
        s._journal._fd = None
        fleet.process_dies_in_terminate = False
        assert list(fleet.live) == ["pod-1"]

        nxt = RunPodSession(str(tmp_path))
        nxt.create_pod()
        assert list(fleet.live) == [nxt.pod_id]

    def test_a_second_signal_during_cleanup_does_not_restart_or_abort_it(
            self, tmp_path, fleet, monkeypatch):
        import atexit
        import signal

        handlers = {}
        monkeypatch.setattr(atexit, "register", lambda fn, *a, **k: fn)
        monkeypatch.setattr(signal, "signal", lambda sig, h: handlers.__setitem__(sig, h))
        monkeypatch.setattr(RunPodSession, "_register_cleanup", _REAL_REGISTER_CLEANUP)
        s = RunPodSession(str(tmp_path))
        s.create_pod()
        calls = []
        real = s._terminate_pod_id

        def interrupted(pod_id):
            calls.append(pod_id)
            handlers[signal.SIGINT](signal.SIGINT, None)   # Ctrl-C lands mid-terminate
            return real(pod_id)

        monkeypatch.setattr(s, "_terminate_pod_id", interrupted)
        s._cleanup()                                # no KeyboardInterrupt escapes

        assert fleet.live == {}
        assert calls == ["pod-1"]
        assert s.cleanup_confirmed is True

    def test_the_supervisors_grace_covers_the_sessions_cleanup_budget(self):
        import runpod_pod
        from tools import capped_run

        assert capped_run.CHILD_GRACE_S > runpod_pod.CLEANUP_BUDGET_S

    # -- state-write failure ---------------------------------------------------

    @staticmethod
    def _disk_full(monkeypatch):
        import pod_journal

        def boom(path, payload):
            raise OSError(28, "No space left on device")

        monkeypatch.setattr(pod_journal, "_write_atomic", boom)

    def test_a_journal_that_cannot_be_written_never_stops_a_terminate(
            self, tmp_path, fleet, monkeypatch):
        s = RunPodSession(str(tmp_path))
        s.create_pod()
        self._disk_full(monkeypatch)

        s.forget_pod()                              # 'abandoned' cannot be written first
        assert fleet.live == {}

    def test_a_journal_that_cannot_be_written_never_stops_the_exit_sweep(
            self, tmp_path, fleet, monkeypatch):
        s = RunPodSession(str(tmp_path))
        s.create_pod()
        fleet.fail_terminate.add("pod-1")
        s.forget_pod()
        self._disk_full(monkeypatch)
        fleet.fail_terminate.clear()

        s._cleanup()                                # in-memory ownership still holds
        assert fleet.live == {}

    def test_no_pod_is_rented_when_the_write_ahead_record_cannot_be_written(
            self, tmp_path, fleet, monkeypatch):
        """Claims are written before the create they protect; if that promise
        cannot be kept, do not rent."""
        self._disk_full(monkeypatch)
        s = RunPodSession(str(tmp_path))
        with pytest.raises(UnsafeToAllocateError):
            s.create_pod()
        assert fleet.created == 0

    def test_a_pod_whose_claim_cannot_be_journaled_is_still_owned_and_cleaned_up(
            self, tmp_path, fleet, monkeypatch):
        import pod_journal

        s = RunPodSession(str(tmp_path))
        real = pod_journal._write_atomic
        state = {"n": 0}

        def fail_second(path, payload):
            state["n"] += 1
            if state["n"] >= 2:                     # window written, claim is not
                raise OSError(28, "No space left on device")
            return real(path, payload)

        monkeypatch.setattr(pod_journal, "_write_atomic", fail_second)
        s.create_pod()                              # does not raise
        assert s.pod_id == "pod-1"

        s._cleanup()
        assert fleet.live == {}

    def test_a_keep_pod_exit_that_cannot_write_its_state_terminates_the_pod(
            self, tmp_path, fleet, monkeypatch):
        s = RunPodSession(str(tmp_path), keep_pod=True)
        s.create_pod()
        s.mark_clean_exit()
        monkeypatch.setattr(RunPodSession, "arm_self_destruct", lambda self, m: True)

        def boom(self):
            raise OSError(13, "Permission denied")

        monkeypatch.setattr(RunPodSession, "write_state", boom)
        s._cleanup()
        assert fleet.live == {}

    def test_a_state_file_that_cannot_be_removed_does_not_skip_the_sweep(
            self, tmp_path, fleet, monkeypatch):
        s = RunPodSession(str(tmp_path))
        s.create_pod()
        s.write_state()
        real_remove = os.remove

        def boom(path, *a, **k):
            if str(path).endswith("runpod_pod.json"):
                raise PermissionError(13, "Permission denied")
            return real_remove(path, *a, **k)

        monkeypatch.setattr(os, "remove", boom)
        s._cleanup()
        assert fleet.live == {}
        assert s.cleanup_confirmed is True


class TestPodOwnershipJournal:
    """Research 0026 follow-up 1 / ADR 0010: pods a dead run left behind are found.

    Every "dies" below is a session abandoned without running any cleanup (its
    lock is released the way the kernel does on SIGKILL); every assertion is
    about pods still live in the fake account.
    """

    @pytest.fixture
    def fleet(self, monkeypatch):
        import sys

        import runpod_pod

        fleet = _FleetRunpod()
        monkeypatch.setenv("RUNPOD_API_KEY", "test-key")
        monkeypatch.delenv("LOSSY_RUNPOD_SWEEP", raising=False)
        monkeypatch.setitem(sys.modules, "runpod", fleet)
        monkeypatch.setattr(runpod_pod.time, "sleep", lambda _s: None)
        monkeypatch.setattr(RunPodSession, "_register_cleanup", lambda self: None)
        return fleet

    @staticmethod
    def _dies(session):
        """The process is gone: no cleanup ran, the kernel dropped its lock."""
        import pod_journal

        pod_journal._unlock(session._journal._fd)
        session._journal._fd = None

    @staticmethod
    def _journal_files(tmp_path):
        d = tmp_path / "runpod_journal"
        return sorted(os.listdir(d)) if d.exists() else []

    # -- SIGKILL / power loss ------------------------------------------------

    def test_a_pod_orphaned_by_sigkill_is_terminated_before_the_next_create(self, tmp_path, fleet):
        dead = RunPodSession(str(tmp_path))
        dead.create_pod()
        orphan = dead.pod_id
        self._dies(dead)
        assert orphan in fleet.live                # nothing ran: still billing

        fresh = RunPodSession(str(tmp_path))
        fresh.create_pod()

        assert orphan not in fleet.live
        assert list(fleet.live) == [fresh.pod_id]
        # ...and it happened BEFORE the new allocation, not at some later sweep.
        assert fleet.events.index(("terminate", orphan)) < fleet.events.index(("create", fresh.pod_id))

        fresh._cleanup()
        assert fleet.live == {}
        assert self._journal_files(tmp_path) == []  # nothing owed to anyone

    def test_sigkill_during_the_create_request_leaves_a_findable_pod(self, tmp_path, fleet):
        """The id was never returned. Only the write-ahead name can find it."""
        dead = RunPodSession(str(tmp_path))
        fleet.process_dies_in_create = True
        with pytest.raises(_Killed):
            dead.create_pod()
        self._dies(dead)
        fleet.process_dies_in_create = False
        assert len(fleet.live) == 1 and dead._owned_pod_ids == set()

        fresh = RunPodSession(str(tmp_path))
        fresh.create_pod()

        assert [p["name"] for p in fleet.live.values()] == [fresh.pod_name]
        fresh._cleanup()
        assert fleet.live == {}

    def test_sigkill_mid_terminate_is_still_a_claim(self, tmp_path, fleet):
        dead = RunPodSession(str(tmp_path))
        dead.create_pod()
        victim = dead.pod_id
        fleet.process_dies_in_terminate = True
        with pytest.raises(_Killed):
            dead.forget_pod()
        self._dies(dead)
        fleet.process_dies_in_terminate = False
        assert victim in fleet.live

        fresh = RunPodSession(str(tmp_path))
        fresh.create_pod()
        assert victim not in fleet.live
        fresh._cleanup()
        assert fleet.live == {}

    # -- late API success ----------------------------------------------------

    def test_a_create_that_lands_after_the_run_ended_is_caught_by_the_next_run(self, tmp_path, fleet):
        from runpod_pod import PodSetupError

        s = RunPodSession(str(tmp_path))
        fleet.late_creates = True
        with pytest.raises(PodSetupError):
            s.create_pod()
        s._cleanup()                               # exit sweep: nothing exists yet
        assert fleet.live == {}
        fleet.late_creates = False
        fleet.land_pending()                       # ...and then the server acts, once per fallback
        assert len(fleet.live) == 8

        fresh = RunPodSession(str(tmp_path))
        fresh.create_pod()
        assert list(fleet.live) == [fresh.pod_id]
        fresh._cleanup()
        assert fleet.live == {}

    def test_a_late_window_that_has_expired_is_forgotten(self, tmp_path, fleet):
        import json

        from runpod_pod import PodSetupError

        s = RunPodSession(str(tmp_path))
        fleet.late_creates = True
        with pytest.raises(PodSetupError):
            s.create_pod()
        self._dies(s)
        path = tmp_path / "runpod_journal" / f"{s.run_id}.json"
        data = json.loads(path.read_text())
        data["windows"][0]["until"] = 1.0          # long expired
        path.write_text(json.dumps(data))

        fresh = RunPodSession(str(tmp_path))
        fleet.late_creates = False
        fresh.create_pod()
        fresh._cleanup()
        assert fleet.live == {}
        assert self._journal_files(tmp_path) == []

    def test_a_definite_rejection_leaves_no_window_behind(self, tmp_path, fleet, monkeypatch):
        """RunPod answered 'no' (QueryError): provably nothing was created."""
        from runpod_pod import PodSetupError

        class QueryError(Exception):
            pass

        def refuse(name, **kw):
            raise QueryError("There are no longer any instances available")

        monkeypatch.setattr(fleet, "create_pod", refuse)
        s = RunPodSession(str(tmp_path))
        with pytest.raises(PodSetupError):
            s.create_pod()
        s._cleanup()
        assert self._journal_files(tmp_path) == []

    # -- unresolved terminates survive the process ---------------------------

    def test_a_terminate_that_never_worked_is_retried_by_the_next_run(self, tmp_path, fleet):
        dead = RunPodSession(str(tmp_path))
        dead.create_pod()
        stuck = dead.pod_id
        fleet.fail_terminate.add(stuck)
        dead.forget_pod()                          # terminate fails; connection state is deleted
        assert not os.path.exists(dead.state_path)
        assert stuck in fleet.live
        self._dies(dead)
        fleet.fail_terminate.clear()

        fresh = RunPodSession(str(tmp_path))
        fresh.create_pod()
        assert stuck not in fleet.live
        fresh._cleanup()
        assert fleet.live == {}

    def test_a_pod_the_next_run_cannot_terminate_yet_is_adopted_and_retried_at_exit(
            self, tmp_path, fleet):
        dead = RunPodSession(str(tmp_path))
        dead.create_pod()
        stuck = dead.pod_id
        self._dies(dead)
        fleet.fail_terminate.add(stuck)            # the API is still down

        fresh = RunPodSession(str(tmp_path))
        with pytest.raises(UnsafeToAllocateError):  # follow-up 2: no second pod beside it
            fresh.create_pod()
        assert stuck in fleet.live                 # could not be removed...
        assert fleet.created == 1
        fresh2 = RunPodSession(str(tmp_path))      # ...so the claim must still be on disk
        self._dies(fresh)
        fleet.fail_terminate.clear()               # API recovers
        fresh2.create_pod()
        assert stuck not in fleet.live
        fresh2._cleanup()
        assert fleet.live == {}

    def test_adopted_leftovers_are_swept_by_the_adopting_sessions_exit(self, tmp_path, fleet):
        dead = RunPodSession(str(tmp_path))
        dead.create_pod()
        stuck = dead.pod_id
        self._dies(dead)
        fleet.fail_terminate.add(stuck)

        fresh = RunPodSession(str(tmp_path))
        with pytest.raises(UnsafeToAllocateError):
            fresh.create_pod()                     # refuses, but adopts the claim
        fleet.fail_terminate.clear()
        fresh._cleanup()
        assert fleet.live == {}
        assert fresh.cleanup_confirmed is True
        assert self._journal_files(tmp_path) == []

    def test_failed_listing_keeps_the_journal_and_a_later_run_settles_it(self, tmp_path, fleet):
        dead = RunPodSession(str(tmp_path))
        dead.create_pod()
        orphan = dead.pod_id
        self._dies(dead)

        fleet.fail_list = True
        blind = RunPodSession(str(tmp_path))
        with pytest.raises(UnsafeToAllocateError):  # cannot verify: do not rent beside it
            blind.create_pod()
        assert orphan in fleet.live and fleet.created == 1
        self._dies(blind)
        fleet.fail_list = False

        fresh = RunPodSession(str(tmp_path))
        fresh.create_pod()
        assert list(fleet.live) == [fresh.pod_id]

    def test_a_pod_the_listing_omits_is_still_terminated(self, tmp_path, fleet):
        dead = RunPodSession(str(tmp_path))
        dead.create_pod()
        orphan = dead.pod_id
        self._dies(dead)
        fleet.hidden_from_list.add(orphan)         # listing lags behind reality

        fresh = RunPodSession(str(tmp_path))
        fresh.create_pod()
        assert orphan not in fleet.live

    def test_a_claim_for_a_pod_that_is_really_gone_is_dropped(self, tmp_path, fleet):
        dead = RunPodSession(str(tmp_path))
        dead.create_pod()
        del fleet.live[dead.pod_id]                # reaped by someone else
        self._dies(dead)

        fresh = RunPodSession(str(tmp_path))
        fresh.create_pod()
        fresh._cleanup()
        assert fleet.live == {}
        assert self._journal_files(tmp_path) == []

    # -- kept pods -----------------------------------------------------------

    @pytest.fixture
    def kept_pod_session(self, tmp_path, fleet, monkeypatch):
        monkeypatch.setattr(RunPodSession, "arm_self_destruct", lambda self, m: True)
        monkeypatch.setattr(RunPodSession, "disarm_self_destruct", lambda self: None)

        def make():
            s = RunPodSession(str(tmp_path), keep_pod=30)
            s.create_pod()
            return s
        return make

    def test_an_abandoned_sibling_of_a_kept_pod_does_not_survive_the_exit(
            self, tmp_path, fleet, kept_pod_session):
        """Keep-pod used to skip the exit sweep wholesale, so a pod whose terminate
        failed earlier in the session billed on next to the kept one."""
        s = kept_pod_session()
        kept = s.pod_id
        # A pod this session answers for that is not its active handle: its
        # terminate cannot have failed before the create (that now refuses to
        # rent), so it is simply owned and still up.
        sibling = fleet.create_pod(s.pod_name)["id"]
        s._own(sibling)
        assert set(fleet.live) == {sibling, kept}

        s.mark_clean_exit()
        s._cleanup()
        assert list(fleet.live) == [kept]          # the sibling is gone, the kept pod is not

    def test_a_kept_pod_inside_its_deadline_survives_a_later_runs_reconcile(
            self, tmp_path, fleet, kept_pod_session):
        s = kept_pod_session()
        kept = s.pod_id
        s.mark_clean_exit()
        s._cleanup()
        assert kept in fleet.live

        other = RunPodSession(str(tmp_path))
        other.create_pod()                         # a fresh pod, not adopting the kept one
        assert kept in fleet.live

    def test_a_kept_pod_whose_reaper_never_fired_is_terminated_after_its_deadline(
            self, tmp_path, fleet, kept_pod_session):
        import json

        s = kept_pod_session()
        kept = s.pod_id
        s.mark_clean_exit()
        s._cleanup()
        path = tmp_path / "runpod_journal" / f"{s.run_id}.json"
        data = json.loads(path.read_text())
        assert data["pods"][kept]["state"] == "kept"
        data["pods"][kept]["kept_until"] = 1.0     # deadline long past; pod still there
        path.write_text(json.dumps(data))
        os.remove(s.state_path)                    # nobody is reconnecting to it

        fresh = RunPodSession(str(tmp_path))
        fresh.create_pod()
        assert kept not in fleet.live

    def test_reconnecting_to_a_kept_pod_adopts_it_and_cleans_it_up(
            self, tmp_path, fleet, kept_pod_session):
        s = kept_pod_session()
        kept = s.pod_id
        s.mark_clean_exit()
        s._cleanup()

        resumed = RunPodSession(str(tmp_path))
        resumed.ensure_pod()
        assert resumed.pod_id == kept and list(fleet.live) == [kept]

        resumed._cleanup()                         # not kept this time
        assert fleet.live == {}

    def test_a_dead_runs_stale_kept_claim_cannot_kill_the_pod_a_resumed_run_is_using(
            self, tmp_path, fleet, kept_pod_session):
        import json

        s = kept_pod_session()
        kept = s.pod_id
        s.mark_clean_exit()
        s._cleanup()
        path = tmp_path / "runpod_journal" / f"{s.run_id}.json"
        data = json.loads(path.read_text())
        data["pods"][kept]["kept_until"] = 1.0
        path.write_text(json.dumps(data))

        resumed = RunPodSession(str(tmp_path))
        resumed.ensure_pod()                       # adopts the pod whose old deadline lapsed
        assert list(fleet.live) == [kept]
        resumed.create_pod()                       # reconcile ran already; must not have shot it
        resumed._cleanup()
        assert fleet.live == {}

    # -- who is NOT ours -------------------------------------------------------

    def test_a_live_sibling_sessions_pod_is_never_touched(self, tmp_path, fleet):
        """Video and audio sessions share an output dir and run at once."""
        sibling = RunPodSession(str(tmp_path))
        sibling.create_pod()                       # still running: holds its lock
        mine = RunPodSession(str(tmp_path))
        mine.create_pod()
        assert set(fleet.live) == {sibling.pod_id, mine.pod_id}

        mine._cleanup()
        assert list(fleet.live) == [sibling.pod_id]
        sibling._cleanup()
        assert fleet.live == {}

    def test_a_prefixed_pod_in_no_journal_is_left_alone(self, tmp_path, fleet):
        import runpod_pod

        dead = RunPodSession(str(tmp_path))
        dead.create_pod()
        self._dies(dead)
        fleet.live["pod-theirs"] = {"id": "pod-theirs", "name": f"{runpod_pod.POD_NAME_PREFIX}-feedface",
                                    "desiredStatus": "RUNNING", "ports_ready": True}

        fresh = RunPodSession(str(tmp_path))
        fresh.create_pod()
        fresh._cleanup()
        assert list(fleet.live) == ["pod-theirs"]

    def test_journals_of_a_different_output_dir_are_not_this_runs_business(self, tmp_path, fleet):
        a, b = tmp_path / "a", tmp_path / "b"
        dead = RunPodSession(str(a))
        dead.create_pod()
        self._dies(dead)

        other = RunPodSession(str(b))
        other.create_pod()
        assert dead.pod_id in fleet.live           # documented limit: ADR 0010
        other._cleanup()

    def test_an_unreadable_dead_journal_refuses_to_rent_until_forgotten(self, tmp_path, fleet):
        """What it owns is unknown: same fail-closed rule as a listing outage (F9)."""
        (tmp_path / "runpod_journal").mkdir()
        (tmp_path / "runpod_journal" / "deadbeef.json").write_text("{not json")

        s = RunPodSession(str(tmp_path))
        with pytest.raises(UnsafeToAllocateError, match="cannot be read"):
            s.create_pod()
        assert fleet.live == {} and fleet.created == 0

        import pod_journal
        assert pod_journal.cmd_forget(str(tmp_path / "runpod_journal"), None) == 0
        s.create_pod()
        assert list(fleet.live) == [s.pod_id]
        s._cleanup()
        assert fleet.live == {}

    def test_an_unreadable_journal_does_not_stop_a_readable_one_being_reaped(self, tmp_path, fleet):
        dead = RunPodSession(str(tmp_path))
        dead.create_pod()
        self._dies(dead)
        (tmp_path / "runpod_journal" / "deadbeef.json").write_text("{not json")

        s = RunPodSession(str(tmp_path))
        with pytest.raises(UnsafeToAllocateError):
            s.create_pod()
        assert dead.pod_id not in fleet.live

    def test_an_oserror_scanning_the_journals_refuses_to_rent_as_a_pod_setup_error(
            self, tmp_path, fleet, monkeypatch):
        import pod_journal

        def boom(*_a, **_k):
            raise PermissionError("denied")
        monkeypatch.setattr(pod_journal, "scan_peers", boom)
        s = RunPodSession(str(tmp_path))
        with pytest.raises(UnsafeToAllocateError, match="denied"):
            s.create_pod()
        assert fleet.created == 0

    def test_no_api_key_means_no_reconcile_and_the_journal_is_kept(self, tmp_path, fleet, monkeypatch):
        dead = RunPodSession(str(tmp_path))
        dead.create_pod()
        self._dies(dead)
        monkeypatch.delenv("RUNPOD_API_KEY")

        fresh = RunPodSession(str(tmp_path))
        assert fresh.reconcile_journals() == []
        assert self._journal_files(tmp_path) == [f"{dead.run_id}.json", f"{dead.run_id}.lock"]

    # -- clean runs leave nothing on disk ------------------------------------

    def test_a_clean_session_leaves_no_journal_behind(self, tmp_path, fleet):
        s = RunPodSession(str(tmp_path))
        s.create_pod()
        s.forget_pod()
        s.create_pod()
        s._cleanup()
        assert fleet.live == {}
        assert self._journal_files(tmp_path) == []

    def test_a_session_that_never_asks_for_a_pod_writes_nothing(self, tmp_path, fleet):
        s = RunPodSession(str(tmp_path))
        s._cleanup()
        assert self._journal_files(tmp_path) == []

    def test_reconciling_twice_converges(self, tmp_path, fleet):
        dead = RunPodSession(str(tmp_path))
        dead.create_pod()
        self._dies(dead)

        fresh = RunPodSession(str(tmp_path))
        assert fresh.reconcile_journals() == [dead.pod_id]
        assert fresh.reconcile_journals() == []
        assert fleet.live == {}


# ---------------------------------------------------------------------------
# A ComfyUI job that never finishes (research 0026, "Open bug")
# ---------------------------------------------------------------------------

class _Clock:
    """Virtual time: sleep() advances it, so a 20-minute stall runs instantly."""

    def __init__(self):
        self.now = 1_000_000.0

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds

    def minutes_since(self, start):
        return (self.now - start) / 60


class _Resp:
    def __init__(self, payload=None, status=200, content=b""):
        self._payload, self.status_code, self.content = payload, status, content
        self.text = "" if payload is None else str(payload)

    def json(self):
        return self._payload

    def raise_for_status(self):
        pass


class _FakeComfy:
    """The ComfyUI HTTP API on one pod: a single-worker FIFO queue.

    A job that "hangs" occupies the worker until it is interrupted, so anything
    queued behind it never runs -- which is the real reason retrying on the same
    pod after a timeout is useless unless the stuck job is cancelled first.
    `ignores_interrupt` models a wedged GPU that /interrupt cannot free.
    """

    def __init__(self, hang=lambda n: True, ignores_interrupt=False):
        self.hang, self.ignores_interrupt = hang, ignores_interrupt
        self.queue: list[dict] = []
        self.history: dict[str, dict] = {}
        self.submitted = 0
        self.calls: list[str] = []

    def _run(self):
        while self.queue and not self.queue[0]["hangs"]:
            job = self.queue.pop(0)
            self.history[job["id"]] = {
                "status": {"status_str": "success"},
                "outputs": {"9": {"images": [{"filename": "out.mp4"}]}}}

    def post(self, url, json=None, timeout=None, **kw):
        path = url.split("/", 3)[-1]
        self.calls.append(f"POST /{path}")
        if path == "prompt":
            self.submitted += 1
            self.queue.append({"id": f"job-{self.submitted}",
                               "hangs": self.hang(self.submitted)})
            self._run()
            return _Resp({"prompt_id": f"job-{self.submitted}"})
        if path == "interrupt" and self.queue and not self.ignores_interrupt:
            job = self.queue.pop(0)
            self.history[job["id"]] = {"status": {"status_str": "error"}}
            self._run()
        elif path == "queue":
            doomed = set((json or {}).get("delete", []))
            running = self.queue[:1]
            self.queue = running + [j for j in self.queue[1:] if j["id"] not in doomed]
            if (json or {}).get("clear"):
                self.queue = running
        return _Resp({})

    def get(self, url, params=None, timeout=None, **kw):
        path = url.split("/", 3)[-1]
        self.calls.append(f"GET /{path}")
        if path.startswith("history/"):
            return _Resp({k: v for k, v in self.history.items()
                          if k == path.split("/")[1]})
        if path == "queue":
            items = [[i, j["id"], {}, {}, []] for i, j in enumerate(self.queue)]
            return _Resp({"queue_running": items[:1], "queue_pending": items[1:]})
        if path == "view":
            return _Resp(content=b"fake-video")
        return _Resp({})

    def close(self):
        pass


class TestHungComfyUIJob:
    """A job that never finishes must be abandoned in bounded time, with the
    stuck job cancelled and no pod left billing (research 0026).

    Everything is mocked: RunPod account (_FleetRunpod), ComfyUI (_FakeComfy),
    the clock (_Clock). Nothing starts a pod or touches a network.
    """

    HUNG_ATTEMPT_MIN = 5          # submit_workflow(timeout=300) from strategies_video
    # CLIP_ATTEMPTS x 300 s + 20 s + 40 s of backoff, plus cancel overhead.
    WORST_CASE_ABANDON_MIN = 17
    WEDGED_REPLACE_MIN = 6        # one timeout, then the pod is replaced
    ALL_WEDGED_ABANDON_MIN = 11   # two wedged pods = two timeouts, then give up

    @pytest.fixture
    def rig(self, tmp_path, monkeypatch):
        import sys
        import types
        import runpod_pod
        import strategies_video

        fleet = _FleetRunpod()
        clock = _Clock()
        monkeypatch.setenv("RUNPOD_API_KEY", "test-key")
        monkeypatch.delenv("LOSSY_RUNPOD_SWEEP", raising=False)
        monkeypatch.setitem(sys.modules, "runpod", fleet)
        fake_time = types.SimpleNamespace(time=clock.time, sleep=clock.sleep)
        monkeypatch.setattr(runpod_pod, "time", fake_time)
        monkeypatch.setattr(strategies_video, "time", fake_time)
        monkeypatch.setattr(RunPodSession, "_register_cleanup", lambda self: None)
        # The pod's ssh/scp side is out of scope: no command ever reaches a host.
        monkeypatch.setattr(RunPodSession, "ssh_cmd", lambda self, *a, **k: None)
        monkeypatch.setattr(RunPodSession, "ssh_bg", lambda self, *a, **k: None)

        strat = strategies_video.RunPodWanStrategy(output_dir=str(tmp_path))

        def setup_pod():                       # the real ensure_pod, minus model downloads
            strat._session.ensure_pod()
            strat._session._http = comfy_for(strat._session.pod_id)
            strat._setup_done = True
        comfies: dict[str, _FakeComfy] = {}

        def comfy_for(pod_id):
            return comfies.setdefault(pod_id, make_comfy())
        make_comfy = lambda: _FakeComfy()      # noqa: E731 -- replaced per test
        monkeypatch.setattr(strat, "_setup_pod_once", setup_pod)
        monkeypatch.setattr(strategies_video.RunPodWanStrategy, "_build_clip_workflow",
                            lambda self, *a, **k: {"1": {}})
        monkeypatch.setattr(strategies_video.subprocess, "run",
                            lambda *a, **k: types.SimpleNamespace(returncode=1))
        monkeypatch.setattr(strategies_video.manifest, "probe_duration", lambda p: 2.0)

        rig = types.SimpleNamespace(
            fleet=fleet, clock=clock, strat=strat, comfies=comfies,
            start=clock.now, clips_dir=str(tmp_path))
        # Let tests choose the ComfyUI behaviour before the first pod appears.
        def use(factory):
            nonlocal make_comfy
            make_comfy = factory
        rig.use = use
        return rig

    def _run_one_clip(self, rig):
        rig.strat._ensure_pod()
        return rig.strat._generate_one_clip(
            "a prompt", rig.clips_dir, "shot_0001.mp4", 49, 1)

    def test_a_job_that_never_finishes_is_abandoned_within_the_bound(self, rig):
        """Today's behaviour, measured: how long, and what is left billing."""
        rig.use(lambda: _FakeComfy(hang=lambda n: True))
        result = self._run_one_clip(rig)
        elapsed = rig.clock.minutes_since(rig.start)
        print(f"hung job abandoned after {elapsed:.1f} min "
              f"({rig.fleet.created} pod(s) created)")

        assert result is None
        assert elapsed <= self.WORST_CASE_ABANDON_MIN
        assert elapsed >= self.HUNG_ATTEMPT_MIN        # it really did wait out a timeout

        rig.strat._session._cleanup()
        assert rig.fleet.live == {}                    # zero live pods afterwards

    def test_the_stuck_job_is_interrupted_not_left_running(self, rig):
        """Without /interrupt every retry queues behind the dead job and can
        never run, so each retry just burns another timeout on a live pod."""
        rig.use(lambda: _FakeComfy(hang=lambda n: n == 1))   # only the first hangs
        result = self._run_one_clip(rig)

        assert result is not None                       # the retry actually ran
        comfy = next(iter(rig.comfies.values()))
        assert "POST /interrupt" in comfy.calls
        elapsed = rig.clock.minutes_since(rig.start)
        assert elapsed < 2 * self.HUNG_ATTEMPT_MIN      # one timeout, not two

    def test_a_pod_that_ignores_interrupt_is_replaced_after_one_timeout(self, rig):
        # Only the first pod is wedged; the replacement is healthy.
        pods = {}

        def factory():
            pods["n"] = pods.get("n", 0) + 1
            return (_FakeComfy(hang=lambda n: True, ignores_interrupt=True)
                    if pods["n"] == 1 else _FakeComfy(hang=lambda n: False))
        rig.use(factory)

        result = self._run_one_clip(rig)
        elapsed = rig.clock.minutes_since(rig.start)

        assert result is not None
        assert rig.fleet.created == 2
        assert elapsed <= self.WEDGED_REPLACE_MIN + 1   # not 3 timeouts on the dead pod
        assert list(rig.fleet.live) == ["pod-2"]        # only the replacement is live

    def test_the_wedged_pod_is_terminated_before_its_replacement_is_created(self, rig):
        pods = {}

        def factory():
            pods["n"] = pods.get("n", 0) + 1
            return (_FakeComfy(hang=lambda n: True, ignores_interrupt=True)
                    if pods["n"] == 1 else _FakeComfy(hang=lambda n: False))
        rig.use(factory)
        self._run_one_clip(rig)

        assert rig.fleet.events == [
            ("create", "pod-1"), ("terminate", "pod-1"), ("create", "pod-2")]

    def test_everything_hanging_on_every_pod_still_ends_with_zero_live_pods(self, rig):
        """Worst case: every pod wedges. Bounded replacements, nothing leaked."""
        rig.use(lambda: _FakeComfy(hang=lambda n: True, ignores_interrupt=True))
        result = self._run_one_clip(rig)
        elapsed = rig.clock.minutes_since(rig.start)

        assert result is None
        assert elapsed <= self.ALL_WEDGED_ABANDON_MIN
        assert rig.fleet.created == 2                   # one replacement, not a chain of them
        assert rig.fleet.live == {}                     # the clip failing already dropped the pod
        assert rig.strat._setup_done is False           # next shot provisions a clean pod
        rig.strat._session._cleanup()
        assert rig.fleet.live == {}

    def test_a_poll_that_errors_out_still_cancels_the_job(self, rig):
        """Abandoning a poll by exception must not leave the job in the queue."""
        import httpx
        comfy = _FakeComfy(hang=lambda n: True)
        real_get = comfy.get

        def flaky_get(url, *a, **k):
            if "/history/" in url:
                raise httpx.ReadTimeout("proxy stalled")
            return real_get(url, *a, **k)
        comfy.get = flaky_get
        rig.use(lambda: comfy)
        rig.strat._ensure_pod()
        with pytest.raises(httpx.ReadTimeout):
            rig.strat._session.submit_workflow({"1": {}}, timeout=300)
        assert comfy.queue == []
        assert rig.strat._session.wedged is False


class _FakeAudioComfy(_FakeComfy):
    """_FakeComfy whose finished jobs carry an audio output, as MMAudio/MusicGen do."""

    def _run(self):
        while self.queue and not self.queue[0]["hangs"]:
            job = self.queue.pop(0)
            self.history[job["id"]] = {
                "status": {"status_str": "success"},
                "outputs": {"9": {"audio": [{"filename": "out.flac"}]}}}


class TestWedgedPodInAudioStrategies:
    """The audio strategies replace a wedged pod the way the video loop does
    (research 0026): the old pod is ended, one fresh pod is started, the clip
    is retried on it, and a clip that wedges two pods is given up on.

    Everything is mocked: RunPod account (_FleetRunpod), ComfyUI
    (_FakeAudioComfy), the clock (_Clock). Nothing starts a pod or touches a network.
    """

    @pytest.fixture(params=["mmaudio", "musicgen"])
    def rig(self, request, tmp_path, monkeypatch):
        import sys
        import types
        import runpod_pod
        import strategies_audio

        fleet = _FleetRunpod()
        clock = _Clock()
        monkeypatch.setenv("RUNPOD_API_KEY", "test-key")
        monkeypatch.delenv("LOSSY_RUNPOD_SWEEP", raising=False)
        monkeypatch.setitem(sys.modules, "runpod", fleet)
        fake_time = types.SimpleNamespace(time=clock.time, sleep=clock.sleep)
        monkeypatch.setattr(runpod_pod, "time", fake_time)
        monkeypatch.setattr(strategies_audio, "time", fake_time)
        monkeypatch.setattr(RunPodSession, "_register_cleanup", lambda self: None)
        monkeypatch.setattr(RunPodSession, "ssh_cmd", lambda self, *a, **k: None)
        monkeypatch.setattr(RunPodSession, "ssh_bg", lambda self, *a, **k: None)

        cls = {"mmaudio": strategies_audio.RunPodMMAudioStrategy,
               "musicgen": strategies_audio.RunPodMusicGenStrategy}[request.param]
        strat = cls(output_dir=str(tmp_path))
        comfies: dict[str, _FakeAudioComfy] = {}
        make_comfy = lambda: _FakeAudioComfy()      # noqa: E731 -- replaced per test

        def setup_pod():                       # the real ensure_pod, minus model installs
            strat._session.ensure_pod()
            pod_id = strat._session.pod_id
            strat._session._http = comfies.setdefault(pod_id, make_comfy())
            strat._setup_done = True
        monkeypatch.setattr(strat, "_setup_pod_once", setup_pod)
        monkeypatch.setattr(cls, "_build_workflow", lambda self, *a, **k: {"1": {}})

        audio_dir = tmp_path / "audio"
        audio_dir.mkdir()
        rig = types.SimpleNamespace(fleet=fleet, clock=clock, strat=strat,
                                    comfies=comfies, audio_dir=str(audio_dir))

        def use(factory):
            nonlocal make_comfy
            make_comfy = factory
        rig.use = use
        rig.generate = lambda shot: strat.generate(
            "wind and distant machinery", rig.audio_dir, shot, 5.0)
        return rig

    @staticmethod
    def _first_pod_wedged(wedged_pods=1):
        """ComfyUI factory: the first `wedged_pods` pods hang and ignore /interrupt."""
        made = {"n": 0}

        def factory():
            made["n"] += 1
            if made["n"] <= wedged_pods:
                return _FakeAudioComfy(hang=lambda n: True, ignores_interrupt=True)
            return _FakeAudioComfy(hang=lambda n: False)
        return factory

    def test_a_wedge_triggers_exactly_one_replacement_and_the_clip_succeeds_on_it(self, rig):
        rig.use(self._first_pod_wedged())

        results = rig.generate(1)

        assert len(results) == 1 and os.path.exists(results[0].path)
        assert rig.fleet.created == 2                      # one replacement, not a chain
        assert list(rig.fleet.live) == ["pod-2"]
        assert rig.strat._session.wedged is False

    def test_the_wedged_pod_is_ended_before_its_replacement_is_created(self, rig):
        rig.use(self._first_pod_wedged())
        rig.generate(1)

        assert rig.fleet.events == [
            ("create", "pod-1"), ("terminate", "pod-1"), ("create", "pod-2")]

    def test_the_next_shot_runs_on_the_new_pod_without_another_replacement(self, rig):
        rig.use(self._first_pod_wedged())
        rig.generate(1)
        started = rig.clock.now

        results = rig.generate(2)

        assert len(results) == 1
        assert rig.fleet.created == 2
        assert rig.clock.now == started                    # no timeout waited out
        assert list(rig.fleet.live) == ["pod-2"]

    def test_a_clip_that_wedges_two_pods_is_given_up_on_with_nothing_left_billing(self, rig):
        rig.use(self._first_pod_wedged(wedged_pods=99))

        results = rig.generate(1)

        assert results == []
        assert rig.fleet.created == 2                      # CLIP_WEDGE_STRIKES pods, no more
        assert rig.fleet.live == {}
        assert rig.strat._setup_done is False              # next shot provisions a clean pod

    def test_the_shot_after_a_given_up_clip_provisions_a_fresh_pod_and_succeeds(self, rig):
        rig.use(self._first_pod_wedged(wedged_pods=2))
        assert rig.generate(1) == []

        results = rig.generate(2)

        assert len(results) == 1
        assert rig.fleet.created == 3
        assert list(rig.fleet.live) == ["pod-3"]

    def test_a_poll_error_that_leaves_the_pod_wedged_is_replaced_too(self, rig):
        import httpx
        made = {"n": 0}

        def factory():
            made["n"] += 1
            if made["n"] > 1:
                return _FakeAudioComfy(hang=lambda n: False)
            comfy = _FakeAudioComfy(hang=lambda n: True, ignores_interrupt=True)
            real_get = comfy.get

            def flaky_get(url, *a, **k):
                if "/history/" in url:
                    raise httpx.ReadTimeout("proxy stalled")
                return real_get(url, *a, **k)
            comfy.get = flaky_get
            return comfy
        rig.use(factory)

        results = rig.generate(1)

        assert len(results) == 1
        assert rig.fleet.created == 2
        assert list(rig.fleet.live) == ["pod-2"]

    def test_an_error_on_a_healthy_pod_does_not_replace_it(self, rig):
        """Only a wedge replaces the pod; an ordinary failed job keeps returning []."""
        rig.use(lambda: _FakeAudioComfy(hang=lambda n: True))   # /interrupt works

        results = rig.generate(1)

        assert results == []
        assert rig.fleet.created == 1
        assert list(rig.fleet.live) == ["pod-1"]
