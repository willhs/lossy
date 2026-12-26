"""Fake RunPod SDK over the made-up world's account."""
import json
import os
import urllib.request

from .error import QueryError

api_key = None


def _ask(call, **kw):
    req = urllib.request.Request(os.environ["REHEARSE_WORLD"] + "/runpod/" + call, json.dumps(kw).encode())
    with urllib.request.urlopen(req) as r:
        out = json.load(r)
    if "error" in out:
        raise QueryError(out["error"])
    return out["ok"]


def create_pod(**kw):
    return _ask("create_pod", **kw)


def get_pods():
    return _ask("get_pods")


def get_pod(pod_id):
    return _ask("get_pod", pod_id=pod_id)


def terminate_pod(pod_id):
    return _ask("terminate_pod", pod_id=pod_id)
