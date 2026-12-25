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
import datetime
import fcntl
import json
import os
import runpy
import sys
import uuid
from typing import NamedTuple

os.environ.setdefault("LOSSY_GEMINI_BACKEND", "vertex")
os.environ.setdefault("LOSSY_ENCODE_MODEL", "gemini-3.1-flash-lite")

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, REPO)

import config  # noqa: E402

# $ per million tokens: (input, audio input, output with thinking). Vertex global, read 26 Dec 2026
# from the pricing page; Flex PayGo is half of standard. A model or tier not listed is refused, never
# booked as $0. gemini-helium is left out on purpose: Vertex lists no Flex rate for it and it is
# not on the Flex PayGo model list (research 0063).
# Flex queued each call for minutes on 17 Dec, so the default tier is standard.
PRICES = {
    "gemini-3.1-flash-lite": {"standard": (0.25, 0.50, 1.50), "flex": (0.125, 0.25, 0.75)},
    "gemini-3.5-flash-lite": {"standard": (0.30, 0.30, 2.50), "flex": (0.15, 0.15, 1.25)},
    "gemini-3.8-flash": {"standard": (0.75, 0.75, 3.75), "flex": (0.375, 0.375, 1.875)},
}
# Announced rises: model -> (first day of the new price, factor on every rate).
PRICE_RISES = {"gemini-3.8-flash": (datetime.date(2027, 1, 1), 2)}
TIERS = ("flex", "standard")
TIER = "standard"
FLEX_HEADERS = {"X-Vertex-AI-LLM-Request-Type": "shared", "X-Vertex-AI-LLM-Shared-Request-Type": "flex"}
# Gemini 3's default media resolution is 1,120 tokens an image.
TOKENS_PER_IMAGE, TOKENS_BASE = 1120, 500
# Sent as max_output_tokens (thinking included), so the output part of a hold is a true upper bound.
OUT_CEILING = 32768
# 16 kHz 16-bit mono WAV is 32 kB/s and Gemini counts 32 tokens/s: an audio part is about
# bytes / 1000 tokens.
AUDIO_BYTES_PER_TOKEN = 1000


class Price(NamedTuple):
    """$ per token."""
    input: float
    audio: float
    output: float


def price_of(model: str, tier: str, today: datetime.date | None = None) -> Price:
    """The rate `model` is billed at on `tier`; exits when none is listed."""
    if tier not in PRICES.get(model, {}):
        sys.exit(f"NO PRICE: {model!r} has no listed {tier} price; add it to PRICES before calling it")
    since, factor = PRICE_RISES.get(model, (datetime.date.max, 1))
    if (today or datetime.date.today()) < since:
        factor = 1
    return Price(*(rate * factor / 1e6 for rate in PRICES[model][tier]))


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


def estimate(contents, price: Price, out_limit: int = OUT_CEILING) -> float:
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
    return tokens * price.input + audio_tokens * price.audio + out_limit * price.output


def audio_tokens_of(usage) -> int:
    """Audio input tokens in a reply's usage (its per-modality breakdown), 0 if none is reported."""
    for d in getattr(usage, "prompt_tokens_details", None) or []:
        if "AUDIO" in str(getattr(d, "modality", "")).upper():
            return getattr(d, "token_count", 0) or 0
    return 0


def cost(price: Price, tin: int, tout: int, audio: int = 0) -> float:
    """Dollars for one reply: audio input at the audio price, the rest of the input at text price."""
    return (tin - audio) * price.input + audio * price.audio + tout * price.output


class _Models:
    def __init__(self, inner, ledger: Ledger, label: str):
        self.inner, self.ledger, self.label = inner, ledger, label

    def generate_content(self, *, model, contents, config=None, **kw):
        from google.genai import errors, types

        price = price_of(model, TIER)   # before anything is held or sent
        config = config or types.GenerateContentConfig()
        config.http_options = types.HttpOptions(
            headers=FLEX_HEADERS if TIER == "flex" else None, timeout=600_000)
        out_limit = config.max_output_tokens = config.max_output_tokens or OUT_CEILING
        est = estimate(contents, price, out_limit)
        row = {"label": self.label, "model": model}
        hold = self.ledger.reserve(est, **row)
        try:
            response = self.inner.models.generate_content(model=model, contents=contents, config=config, **kw)
        except Exception as e:
            # Vertex pricing: only a 200 is charged. Anything else that raises (a timeout) may be.
            unbilled = isinstance(e, errors.APIError) and 400 <= (e.code or 0) < 600
            self.ledger.settle(hold, 0.0 if unbilled else est, **row, error=type(e).__name__)
            raise
        usage = getattr(response, "usage_metadata", None)
        tin = (usage and usage.prompt_token_count) or 0
        thought = (usage and usage.thoughts_token_count) or 0
        tout = ((usage and usage.candidates_token_count) or 0) + thought
        traffic = getattr(usage, "traffic_type", None)
        traffic = str(getattr(traffic, "value", traffic)) if traffic else None
        if TIER == "flex" and traffic and "FLEX" not in traffic:
            price = price_of(model, "standard")   # served outside Flex: billed at the full rate
        text = None
        try:
            text = response.text
        except Exception:
            pass
        # A blocked prompt reports no usage and produces no output: book its input estimate
        # (an upper bound on what it could cost). Before 20:25 on 17 Dec these were booked at the
        # full estimate including the output tokens.
        input_only = est - out_limit * price.output
        audio = audio_tokens_of(usage) if usage else 0
        self.ledger.settle(hold, cost(price, tin, tout, audio) if tin else input_only, **row,
                           in_tokens=tin, audio_tokens=audio, out_tokens=tout, thought_tokens=thought,
                           traffic=traffic, blocked=not text)
        return response


class CappedClient:
    def __init__(self, inner, ledger: Ledger, label: str):
        self.models = _Models(inner, ledger, label)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ledger", required=True)
    ap.add_argument("--cap", type=float, default=10.0)
    ap.add_argument("--label", default="")
    ap.add_argument("--tier", choices=TIERS, default="standard")
    ap.add_argument("script", help="encode.py or voice_casting.py")
    ap.add_argument("args", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    args = [x for x in a.args if x != "--"] if a.args[:1] == ["--"] else a.args
    global TIER
    TIER = a.tier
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
