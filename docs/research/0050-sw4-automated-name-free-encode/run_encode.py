"""Research 0050: run an encode command with every Gemini call capped and booked in one ledger.

Wraps the encoder's Gemini client (Vertex, Flex PayGo) so each call's estimate is held in the
ledger before it is sent, refused if the hold could take the ledger past --cap, and settled
afterwards at its real token count (or the estimate when the reply has no usage, e.g. a blocked
request). Every client is built by ``config.gemini_client``, which this replaces, so the cap
reaches both backends. The encode code itself is unchanged; this only decides where the calls go
and what they may spend.

    uv run python docs/research/0050-sw4-automated-name-free-encode/run_encode.py \\
        --ledger ENCODE_DIR/ledger.jsonl --cap 10 -- encode.py stage4 ENCODE_DIR
    ... -- voice_casting.py BUNDLE_DIR

Several runs may share one ledger (flock).
"""
import argparse
import fcntl
import json
import os
import runpy
import sys
import uuid

os.environ.setdefault("LOSSY_GEMINI_BACKEND", "vertex")
os.environ.setdefault("LOSSY_ENCODE_MODEL", "gemini-3.1-flash-lite")

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, REPO)

import config  # noqa: E402

# gemini-3.1-flash-lite, $ per token: standard $0.25 / $1.50 per M; Flex PayGo half that (research 0045).
# Flex queued each call for minutes on 17 Dec, so the default is standard.
PRICES = {"standard": (0.25e-6, 1.50e-6), "flex": (0.125e-6, 0.75e-6)}
IN_PRICE, OUT_PRICE = PRICES["standard"]
TIER = "standard"
FLEX_HEADERS = {"X-Vertex-AI-LLM-Request-Type": "shared", "X-Vertex-AI-LLM-Shared-Request-Type": "flex"}
TOKENS_PER_IMAGE, TOKENS_BASE, OUT_ESTIMATE = 1100, 500, 4000
# Audio input is priced above text: $0.50 per M on Vertex global for flash-lite (pricing page via
# search, 19 Dec; task 0021), flex assumed half. 16 kHz 16-bit mono WAV is 32 kB/s and Gemini counts
# 32 tokens/s, so an audio part is about bytes / 1000 tokens.
AUDIO_PRICES = {"standard": 0.50e-6, "flex": 0.25e-6}
AUDIO_PRICE = AUDIO_PRICES["standard"]
AUDIO_BYTES_PER_TOKEN = 1000


class Ledger:
    """One JSON line per call, ``usd`` summing to what has been spent or may still be.

    A line is either *held* (``held``: an id; ``usd`` is the estimate of a call not yet answered)
    or *booked* (the same line rewritten in place at the call's cost). The cap is checked and the
    hold written under one lock, so calls in flight cannot share the same dollars. A killed
    process leaves its holds, which keep counting: those calls may still be billed.
    """

    def __init__(self, path: str, cap: float):
        self.path, self.cap = path, cap

    def _locked(self, fn):
        with open(self.path + ".lock", "a+") as lf:
            fcntl.flock(lf, fcntl.LOCK_EX)
            return fn()

    def _total(self) -> float:
        if not os.path.exists(self.path):
            return 0.0
        with open(self.path) as f:
            return sum(json.loads(line)["usd"] for line in f if line.strip())

    def total(self) -> float:
        return self._locked(self._total)

    def reserve(self, usd: float, **fields) -> str:
        """Hold ``usd`` for one call, or exit if the cap has no room. Returns the hold's id."""
        hold = uuid.uuid4().hex

        def write():
            total = self._total()
            if total + usd > self.cap:
                sys.exit(f"CAP: ledger at ${total:.4f}, next call up to ${usd:.4f}, cap ${self.cap:.2f}")
            with open(self.path, "a") as f:
                f.write(json.dumps({"usd": round(usd, 6), **fields, "held": hold}) + "\n")
        self._locked(write)
        return hold

    def settle(self, hold: str, usd: float, **fields) -> None:
        """Turn the held line into the call's booked line."""
        def write():
            with open(self.path) as f:
                rows = f.read().splitlines(keepends=True)
            at = next(i for i, row in enumerate(rows) if f'"held": "{hold}"' in row)
            rows[at] = json.dumps({"usd": round(usd, 6), **fields}) + "\n"
            with open(self.path + ".tmp", "w") as f:
                f.writelines(rows)
            os.replace(self.path + ".tmp", self.path)
        self._locked(write)


def estimate(contents) -> float:
    """Upper-bound dollars for one call, before it is sent."""
    images, chars, audio_tokens = 0, 0, 0
    items = contents if isinstance(contents, list) else [contents]
    for c in items:
        if isinstance(c, str):
            chars += len(c)
            continue
        for p in getattr(c, "parts", None) or []:
            blob = getattr(p, "inline_data", None)
            if blob is not None and str(getattr(blob, "mime_type", "")).startswith("audio/"):
                audio_tokens += len(blob.data or b"") // AUDIO_BYTES_PER_TOKEN + 1
            elif blob is not None:
                images += 1
            elif getattr(p, "text", None):
                chars += len(p.text)
    tokens = images * TOKENS_PER_IMAGE + chars // 3 + TOKENS_BASE
    return tokens * IN_PRICE + audio_tokens * AUDIO_PRICE + OUT_ESTIMATE * OUT_PRICE


def audio_tokens_of(usage) -> int:
    """Audio input tokens in a reply's usage (its per-modality breakdown), 0 if none is reported."""
    for d in getattr(usage, "prompt_tokens_details", None) or []:
        if "AUDIO" in str(getattr(d, "modality", "")).upper():
            return getattr(d, "token_count", 0) or 0
    return 0


def cost(tin: int, tout: int, audio: int = 0) -> float:
    """Dollars for one reply: audio input at the audio price, the rest of the input at text price."""
    return (tin - audio) * IN_PRICE + audio * AUDIO_PRICE + tout * OUT_PRICE


class _Models:
    def __init__(self, inner, ledger: Ledger, label: str):
        self.inner, self.ledger, self.label = inner, ledger, label

    def generate_content(self, *, model, contents, config=None, **kw):
        from google.genai import types

        config = config or types.GenerateContentConfig()
        config.http_options = types.HttpOptions(
            headers=FLEX_HEADERS if TIER == "flex" else None, timeout=600_000)
        est = estimate(contents)
        hold = self.ledger.reserve(est, label=self.label)
        try:
            response = self.inner.models.generate_content(model=model, contents=contents, config=config, **kw)
        except Exception as e:
            self.ledger.settle(hold, est, label=self.label, error=type(e).__name__)
            raise
        usage = getattr(response, "usage_metadata", None)
        tin = (usage and usage.prompt_token_count) or 0
        tout = ((usage and usage.candidates_token_count) or 0) + ((usage and usage.thoughts_token_count) or 0)
        text = None
        try:
            text = response.text
        except Exception:
            pass
        # A blocked prompt reports no usage and produces no output: book its input estimate
        # (an upper bound on what it could cost). Before 20:25 on 17 Dec these were booked at the
        # full estimate including OUT_ESTIMATE output tokens.
        input_only = est - OUT_ESTIMATE * OUT_PRICE
        audio = audio_tokens_of(usage) if usage else 0
        self.ledger.settle(hold, cost(tin, tout, audio) if tin else input_only, label=self.label,
                           in_tokens=tin, audio_tokens=audio, out_tokens=tout, blocked=not text)
        return response


class CappedClient:
    def __init__(self, inner, ledger: Ledger, label: str):
        self.models = _Models(inner, ledger, label)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ledger", required=True)
    ap.add_argument("--cap", type=float, default=10.0)
    ap.add_argument("--label", default="")
    ap.add_argument("--tier", choices=sorted(PRICES), default="standard")
    ap.add_argument("script", help="encode.py or voice_casting.py")
    ap.add_argument("args", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    args = [x for x in a.args if x != "--"] if a.args[:1] == ["--"] else a.args
    global IN_PRICE, OUT_PRICE, TIER, AUDIO_PRICE
    TIER = a.tier
    IN_PRICE, OUT_PRICE = PRICES[a.tier]
    AUDIO_PRICE = AUDIO_PRICES[a.tier]
    ledger = Ledger(os.path.abspath(a.ledger), a.cap)
    label = a.label or " ".join([os.path.basename(a.script)] + args[:1])
    real = config.gemini_client

    def capped(timeout_ms=None):
        return CappedClient(real(600_000), ledger, label)

    # encode.py / voice_casting.py run as __main__ and bind `from config import gemini_client`
    # at import, so patching config first routes every call through the ledger.
    config.gemini_client = capped
    sys.argv = [a.script] + args
    os.chdir(REPO)
    runpy.run_path(os.path.join(REPO, a.script), run_name="__main__")
    print(f"[ledger] ${ledger.total():.4f} of ${a.cap:.2f}", file=sys.stderr)


if __name__ == "__main__":
    main()
