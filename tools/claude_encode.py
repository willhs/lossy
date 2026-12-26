"""Run an encode step with every Gemini call answered by Claude on the subscription ($0, research 0065).

    uv run python tools/claude_encode.py encode.py cast ENCODE_DIR --batch 20 --workers 4
    uv run python tools/claude_encode.py voice_casting.py ENCODE_DIR
    uv run python tools/claude_encode.py --usage ENCODE_DIR      # quota per step, no call

The encode code is unchanged: this replaces `config.gemini_client`, as research 0050's
`run_encode.py` does for the spend cap. Each request goes to `claude -p` through
`tools/cast_check.py`, which drops API keys and stops if a call is not the plan's.

Every usable reply is one file in ENCODE_DIR/claude_replies, named by a hash of the whole request
(model, effort, system prompt, text, images). So a stopped run, run again, asks only what has no
file, whatever the step saves itself. When a call fails (usage limit, network) no more are sent and
the run exits 1: run the same command again to resume. Temperature and token limits are not passed on.
"""
import base64
import datetime
import hashlib
import json
import os
import runpy
import sys
import threading
import time
from collections import Counter
from types import SimpleNamespace

REPO = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, REPO)
from tools import cast_check  # noqa: E402

REPLIES = "claude_replies"


def claude_content(contents) -> list[dict]:
    """The Gemini request's parts, in order, as Claude content blocks. Audio cannot be sent."""
    out = []
    for part in contents[0].parts:
        blob = part.inline_data
        if blob is None:
            out.append({"type": "text", "text": part.text})
        elif blob.mime_type.startswith("image/"):
            out.append({"type": "image", "source": {"type": "base64", "media_type": blob.mime_type,
                                                    "data": base64.b64encode(blob.data).decode()}})
        else:
            raise SystemExit(f"Claude cannot read {blob.mime_type}: this step needs a paid model")
    return out


def json_part(text: str) -> str:
    """The reply's JSON object, "" when it holds none (which encode.py reads as a refusal)."""
    return text[text.find("{"):text.rfind("}") + 1]


def request_key(system: str, content: list[dict]) -> str:
    whole = json.dumps([cast_check.MODEL, cast_check.EFFORT, system, content])
    return hashlib.sha256(whole.encode()).hexdigest()[:32]


class ClaudeClient:
    """`client.models.generate_content` as the encode steps call it."""

    def __init__(self, replies_dir: str, step: str):
        self.models, self.dir, self.step = self, replies_dir, step
        self.stopped: str | None = None
        self.lock = threading.Lock()

    def generate_content(self, *, model, contents, config):
        import manifest
        if model != cast_check.MODEL:
            raise SystemExit(f"asked for {model}, but only {cast_check.MODEL} is free here")
        content = claude_content(contents)
        path = os.path.join(self.dir, request_key(config.system_instruction, content) + ".json")
        if os.path.exists(path):
            with open(path) as f:
                return self._response(json.load(f))
        if self.stopped:
            raise SystemExit(self.stopped)
        started = time.time()
        try:
            text, usage, limits = cast_check.call_claude_limits(
                {"type": "user", "message": {"role": "user", "content": content}}, config.system_instruction)
        except cast_check.CallFailed as err:   # not an answer: SystemExit gets past the step's own retries
            self.stopped = f"stopped: {err}\nReplies so far are in {self.dir}; run the same command to resume."
            raise SystemExit(self.stopped) from err
        record = {"step": self.step, "at": datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
                  "seconds": round(time.time() - started, 1), "images": sum(c["type"] == "image" for c in content),
                  "usage": usage[cast_check.MODEL], "limits": limits, "text": text}
        try:
            json.loads(json_part(text) or "{}")
        except ValueError:
            return self._response(record)   # not kept, so the step's retry asks again
        with self.lock:
            os.makedirs(self.dir, exist_ok=True)
            manifest.write_json_atomic(path, record)
        return self._response(record)

    @staticmethod
    def _response(record: dict):
        u = record["usage"]
        tokens = sum(u.get(k, 0) for k in ("inputTokens", "cacheReadInputTokens", "cacheCreationInputTokens"))
        return SimpleNamespace(text=json_part(record["text"]), usage_metadata=SimpleNamespace(
            prompt_token_count=tokens, candidates_token_count=u.get("outputTokens", 0)))


def usage_report(encode_dir: str) -> dict:
    """Per step: calls, images, tokens, list price (not paid) and the plan's windows at start and end."""
    folder, steps = os.path.join(encode_dir, REPLIES), {}
    records = []
    for name in os.listdir(folder):
        with open(os.path.join(folder, name)) as f:
            records.append(json.load(f))
    for r in sorted(records, key=lambda r: r["at"]):
        s = steps.setdefault(r["step"], {"totals": Counter(), "first": r, "last": r})
        s["last"] = r
        s["totals"].update({"calls": 1, "images": r["images"], "no_json": not json_part(r["text"]),
                            "output_tokens": r["usage"].get("outputTokens", 0),
                            "list_price_usd_not_paid": r["usage"].get("costUSD", 0)})
    return {k: {**{n: round(v, 2) for n, v in s["totals"].items()},
                **{f"{end}_call": {"at": s[end]["at"], **{w: v.get("utilization")
                                                         for w, v in s[end]["limits"].items()}}
                   for end in ("first", "last")}} for k, s in steps.items()}


def main(argv: list[str]) -> None:
    if len(argv) == 2 and argv[0] == "--usage":
        print(json.dumps(usage_report(argv[1]), indent=1))
        return
    if len(argv) < 2 or argv[0] not in ("encode.py", "voice_casting.py"):
        raise SystemExit(__doc__)
    script, args = argv[0], argv[1:]
    encode_dir = next((a for a in args if os.path.isfile(os.path.join(a, "shots.json"))), None)
    if encode_dir is None:
        raise SystemExit("no encode directory (one with a shots.json) in the command")
    import config   # loaded already, by cast_check: set its values, not the environment it was read from
    config.ENCODE_MODEL, config.GEMINI_BACKEND = cast_check.MODEL, "aistudio"
    # encode.py wants a key to be set. This one is not a key, so a call that got past the client
    # below would be turned away by Google, not billed.
    os.environ["GEMINI_API_KEY"] = "not-a-key"
    client = ClaudeClient(os.path.join(os.path.abspath(encode_dir), REPLIES),
                          " ".join([script] + args[:1]) if script == "encode.py" else script)
    # Both scripts look it up on `config` when a step runs.
    config.gemini_client = lambda timeout_ms=None: client
    sys.argv = argv
    runpy.run_path(os.path.join(REPO, script), run_name="__main__")


if __name__ == "__main__":
    main(sys.argv[1:])
