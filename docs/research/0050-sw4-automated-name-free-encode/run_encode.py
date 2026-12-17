"""Research 0050: run an encode command with every Gemini call capped and booked in one ledger.

Wraps the encoder's Gemini client (Vertex, Flex PayGo) so each call is estimated before it is
sent, refused if it could take the ledger past --cap, and booked afterwards at its real token
count (or the estimate when the reply has no usage, e.g. a blocked request). The encode code
itself is unchanged; this only decides where the calls go and what they may spend.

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


class Ledger:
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

    def reserve(self, usd: float) -> None:
        total = self.total()
        if total + usd > self.cap:
            sys.exit(f"CAP: ledger at ${total:.4f}, next call up to ${usd:.4f}, cap ${self.cap:.2f}")

    def add(self, usd: float, **fields) -> None:
        def write():
            with open(self.path, "a") as f:
                f.write(json.dumps({"usd": round(usd, 6), **fields}) + "\n")
        self._locked(write)


def estimate(contents) -> float:
    """Upper-bound dollars for one call, before it is sent."""
    images, chars = 0, 0
    items = contents if isinstance(contents, list) else [contents]
    for c in items:
        if isinstance(c, str):
            chars += len(c)
            continue
        for p in getattr(c, "parts", None) or []:
            if getattr(p, "inline_data", None) is not None:
                images += 1
            elif getattr(p, "text", None):
                chars += len(p.text)
    tokens = images * TOKENS_PER_IMAGE + chars // 3 + TOKENS_BASE
    return tokens * IN_PRICE + OUT_ESTIMATE * OUT_PRICE


class _Models:
    def __init__(self, inner, ledger: Ledger, label: str):
        self.inner, self.ledger, self.label = inner, ledger, label

    def generate_content(self, *, model, contents, config=None, **kw):
        from google.genai import types

        est = estimate(contents)
        self.ledger.reserve(est)
        config = config or types.GenerateContentConfig()
        config.http_options = types.HttpOptions(
            headers=FLEX_HEADERS if TIER == "flex" else None, timeout=600_000)
        try:
            response = self.inner.models.generate_content(model=model, contents=contents, config=config, **kw)
        except Exception as e:
            self.ledger.add(est, label=self.label, error=type(e).__name__)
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
        self.ledger.add(tin * IN_PRICE + tout * OUT_PRICE if tin else input_only, label=self.label,
                        in_tokens=tin, out_tokens=tout, blocked=not text)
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
    global IN_PRICE, OUT_PRICE, TIER
    TIER = a.tier
    IN_PRICE, OUT_PRICE = PRICES[a.tier]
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
