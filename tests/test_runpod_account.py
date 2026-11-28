"""runpod_account: the one place that turns RunPod's answers into gone / running / unknown.

ADR 0010's evidence rules, asserted once at the source: a claim may be dropped
only on a confirmed terminate, a "not found", or EXITED; a timeout or a 5xx is
UNKNOWN, never GONE. Fakes only: a stand-in `runpod` module, no network, no pods.
"""

import sys
import types

import pytest

import runpod_account as acct
from runpod_account import Presence


class QueryError(Exception):
    """Same class name as the SDK's: the server answered, with an error."""


@pytest.fixture
def sdk(monkeypatch):
    fake = types.SimpleNamespace(api_key=None, pods={}, listing=None, terminate_errors=[], terminated=[])

    def get_pod(pod_id):
        got = fake.pods[pod_id]
        if isinstance(got, Exception):
            raise got
        return got

    def get_pods():
        if isinstance(fake.listing, Exception):
            raise fake.listing
        return fake.listing

    def terminate_pod(pod_id):
        fake.terminated.append(pod_id)
        if fake.terminate_errors:
            raise fake.terminate_errors.pop(0)

    fake.get_pod, fake.get_pods, fake.terminate_pod = get_pod, get_pods, terminate_pod
    monkeypatch.setitem(sys.modules, "runpod", fake)
    monkeypatch.setenv("RUNPOD_API_KEY", "test-key")
    monkeypatch.setattr(acct.time, "sleep", lambda s: None)
    return fake


class TestLookup:
    def test_a_pod_the_api_shows_is_running(self, sdk):
        sdk.pods["p"] = {"id": "p", "desiredStatus": "RUNNING"}
        v = acct.lookup("p")
        assert v.presence is Presence.RUNNING and v.info["id"] == "p"

    def test_exited_is_gone_evidence(self, sdk):
        sdk.pods["p"] = {"id": "p", "desiredStatus": "EXITED"}
        v = acct.lookup("p")
        assert v.gone and not v.absent

    @pytest.mark.parametrize("answer", [None, QueryError("Pod not found")])
    def test_not_found_is_gone_but_says_it_rests_on_absence(self, sdk, answer):
        sdk.pods["p"] = answer
        v = acct.lookup("p")
        assert v.gone and v.absent

    @pytest.mark.parametrize("err", [TimeoutError("read timed out"), RuntimeError("502 bad gateway")])
    def test_an_error_is_unknown_never_gone(self, sdk, err):
        sdk.pods["p"] = err
        v = acct.lookup("p")
        assert v.presence is Presence.UNKNOWN and v.error is err

    def test_no_api_key_is_unknown(self, sdk, monkeypatch):
        monkeypatch.delenv("RUNPOD_API_KEY")
        sdk.pods["p"] = {"id": "p"}
        assert acct.lookup("p").presence is Presence.UNKNOWN


class TestTerminate:
    def test_success_is_gone(self, sdk):
        v = acct.terminate("p")
        assert v.gone and v.error is None and not v.absent and sdk.terminated == ["p"]

    def test_not_found_is_gone_and_not_retried(self, sdk):
        sdk.terminate_errors = [QueryError("Pod not found to terminate"), RuntimeError("never reached")]
        v = acct.terminate("p")
        assert v.gone and v.absent and sdk.terminated == ["p"]

    def test_a_transient_error_is_retried_then_confirmed(self, sdk):
        sdk.terminate_errors = [TimeoutError("t/o"), RuntimeError("502")]
        v = acct.terminate("p")
        assert v.gone and sdk.terminated == ["p", "p", "p"]

    def test_errors_to_the_last_attempt_are_unknown_not_gone(self, sdk):
        sdk.terminate_errors = [RuntimeError("502")] * 3
        v = acct.terminate("p")
        assert v.presence is Presence.UNKNOWN and "502" in str(v.error) and len(sdk.terminated) == 3

    def test_one_attempt_when_the_caller_is_the_retry_loop(self, sdk):
        sdk.terminate_errors = [RuntimeError("502")] * 3
        assert acct.terminate("p", attempts=1).presence is Presence.UNKNOWN
        assert len(sdk.terminated) == 1

    def test_no_api_key_is_unknown_and_nothing_is_sent(self, sdk, monkeypatch):
        monkeypatch.delenv("RUNPOD_API_KEY")
        assert acct.terminate("p").presence is Presence.UNKNOWN
        assert sdk.terminated == []


class TestListPods:
    def test_normalises_the_listing(self, sdk):
        sdk.listing = [{"id": "a", "name": "lossy-comfyui-1", "desiredStatus": "EXITED"},
                       {"id": "b", "name": None}, {"name": "no-id"}]
        pods = acct.list_pods()
        assert [(p.id, p.name, p.running) for p in pods] == [("a", "lossy-comfyui-1", False), ("b", "", True)]

    def test_a_failed_listing_raises_rather_than_reading_as_empty(self, sdk):
        sdk.listing = RuntimeError("502")
        with pytest.raises(RuntimeError):
            acct.list_pods()


class TestBalance:
    def test_reads_the_client_balance(self, sdk, monkeypatch):
        graphql = types.ModuleType("runpod.api.graphql")
        graphql.run_graphql_query = lambda q: {"data": {"myself": {"clientBalance": 12.5}}}
        monkeypatch.setitem(sys.modules, "runpod.api", types.ModuleType("runpod.api"))
        monkeypatch.setitem(sys.modules, "runpod.api.graphql", graphql)
        assert acct.balance() == 12.5


class TestErrorClassification:
    def test_query_errors_and_no_funds_are_definite_rejections(self):
        assert acct.is_definite_rejection(QueryError("no instances"))
        assert acct.is_definite_rejection(RuntimeError("Your balance is too low"))
        assert not acct.is_definite_rejection(TimeoutError("timed out"))
