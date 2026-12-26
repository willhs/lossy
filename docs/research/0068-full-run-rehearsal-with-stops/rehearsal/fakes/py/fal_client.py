"""Fake fal: asks the made-up world for the speech, which bills for it."""
import json
import os
import urllib.request


def subscribe(model, arguments, with_logs=False):
    req = urllib.request.Request(os.environ["REHEARSE_WORLD"] + "/fal", json.dumps(
        {"model": model, **arguments}).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        out = json.load(r)
    if "error" in out:
        raise RuntimeError(out["error"])
    return out
