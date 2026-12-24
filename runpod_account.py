"""The one place that asks the RunPod account about pods (ADR 0010).

Everything that decides "is this pod still billing?" goes through here:
`RunPodSession` (runpod_pod.py), the journal CLI (pod_journal.py) and the
supervisor (tools/capped_run.py). Each used to talk to RunPod its own way, and
only the session encoded ADR 0010's evidence rules; the supervisor's
`terminate` swallowed every error and its listing check was the only proof of
"gone" it had.

The data shape is three states, `Presence`:

    GONE     the account gave evidence the pod does not run: a terminate that
             succeeded, an API "not found" (or a null answer for the id),
             or desiredStatus EXITED
    RUNNING  the account shows the pod and it is not EXITED
    UNKNOWN  no evidence either way: a timeout, a 5xx, a half answer, a failed
             listing, no API key. Never read as GONE; callers keep their record

tools/runpod_door_check.py fails any other file that talks to RunPod itself.

Absence from the pod LISTING is not evidence (it lags): `list_pods` returns
what the account shows and callers ask `lookup` for the pod by id before
concluding anything. A "not found" for a pod created moments ago is evidence
the API has not caught up, not that the pod is gone; only the caller knows
that (the journal's `unseen_until`), so a `Verdict` says when its GONE rests
on "not found" (`absent`) and the caller may downgrade it.

Pure stdlib plus a lazy `import runpod`; nothing here knows about journals,
sessions or caps. Tests fake the `runpod` module (`sys.modules["runpod"]`).
"""

import os
import time
from dataclasses import dataclass
from enum import Enum

TERMINATE_ATTEMPTS = 3
TERMINATE_BACKOFF_S = 3

# RunPod reports "balance too low" through the same generic exception path as
# "no instances available", so a run that simply ran out of money reported
# "no capacity on any of 5 GPU types across 2 cloud(s)" and then dutifully
# retried four times against something no retry can fix. That happened 16
# hours into a 690-shot render: the pod was killed when the balance hit zero,
# and the message pointed at the wrong problem entirely.
_OUT_OF_FUNDS_MARKERS = ("balance is too low", "add funds", "insufficient funds")


class Presence(str, Enum):
    GONE = "gone"
    RUNNING = "running"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Verdict:
    """What the account said about one pod, and on what evidence."""

    presence: Presence
    error: Exception | None = None   # the API's complaint, whenever it was not a plain yes
    absent: bool = False             # GONE because the API said "not found"/nothing (not a terminate or EXITED)
    info: dict | None = None         # the pod as the API returned it (lookup only)

    @property
    def gone(self) -> bool:
        return self.presence is Presence.GONE


@dataclass(frozen=True)
class AccountPod:
    id: str
    name: str
    status: str = "RUNNING"   # desiredStatus; "RUNNING" when the API omits it

    @property
    def running(self) -> bool:
        return self.status != "EXITED"


class NoApiKey(RuntimeError):
    pass


def is_not_found(exc: Exception) -> bool:
    """Whether an API error means the pod does not exist."""
    return "not found" in str(exc).lower()


def is_out_of_funds(exc: Exception) -> bool:
    """Whether a provisioning failure is about money rather than capacity."""
    text = str(exc).lower()
    return any(marker in text for marker in _OUT_OF_FUNDS_MARKERS)


def is_definite_rejection(exc: Exception) -> bool:
    """Whether RunPod itself answered 'no' to a create: nothing was made.

    The SDK raises QueryError only for an error the server returned. Anything
    else (timeout, dropped connection, bad gateway) leaves the outcome unknown.
    """
    return type(exc).__name__ == "QueryError" or is_out_of_funds(exc)


def _sdk():
    """The runpod module with the API key from the environment set on it."""
    import runpod
    key = os.environ.get("RUNPOD_API_KEY")
    if not key:
        raise NoApiKey("RUNPOD_API_KEY is not set")
    runpod.api_key = key
    return runpod


def list_pods() -> list[AccountPod]:
    """Every pod the account shows. Raises if it cannot say (that is UNKNOWN, not empty)."""
    pods = _sdk().get_pods()
    if pods is None:   # an answer with the list missing is not an empty account
        raise RuntimeError("RunPod answered without a pod list")
    return [AccountPod(str(p["id"]), p.get("name") or "", p.get("desiredStatus") or "RUNNING")
            for p in pods if p.get("id")]


def lookup(pod_id: str) -> Verdict:
    """Ask for one pod by id: GONE, RUNNING or UNKNOWN."""
    try:
        info = _sdk().get_pod(pod_id)
    except Exception as e:
        if is_not_found(e):
            return Verdict(Presence.GONE, e, absent=True)
        return Verdict(Presence.UNKNOWN, e)
    if info is None:
        return Verdict(Presence.GONE, absent=True)
    if not isinstance(info, dict) or not info:   # a half answer says nothing either way
        return Verdict(Presence.UNKNOWN, RuntimeError(f"RunPod answered {info!r} for pod {pod_id}"))
    if info.get("desiredStatus") == "EXITED":
        return Verdict(Presence.GONE, info=info)
    return Verdict(Presence.RUNNING, info=info)


def terminate(pod_id: str, attempts: int = TERMINATE_ATTEMPTS,
              backoff_s: float | None = None, sleep=None) -> Verdict:
    """Terminate one pod, retrying transient errors: GONE once it is confirmed.

    A single API hiccup used to be final: the pod kept billing next to its
    replacement until the run ended. Success and "not found" are both GONE
    (`absent` tells them apart); "not found" is not retried. Anything else
    after the last attempt is UNKNOWN with the last error: the terminate may
    or may not have landed, and the caller keeps its claim.
    """
    backoff_s = TERMINATE_BACKOFF_S if backoff_s is None else backoff_s
    sleep = sleep or time.sleep   # a caller on a virtual clock passes its own
    err: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            _sdk().terminate_pod(pod_id)
            return Verdict(Presence.GONE)
        except Exception as e:
            err = e
            if is_not_found(e):
                return Verdict(Presence.GONE, e, absent=True)
            if attempt < attempts:
                sleep(backoff_s * attempt)
    return Verdict(Presence.UNKNOWN, err)


def balance() -> float:
    """The account balance in USD. Raises if it cannot be read."""
    _sdk()
    from runpod.api.graphql import run_graphql_query
    return float(run_graphql_query("query{myself{clientBalance}}")["data"]["myself"]["clientBalance"])
