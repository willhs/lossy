"""Research 0045, film-wide: `encode.py cast` on Vertex Flex PayGo with a hard spend cap.

Unmodified `encode.py` is wrapped via `encode._gemini_client` to:
1. Send each call on Flex PayGo (half standard price).
2. Keep an upper-bound spend ledger beside the output and stop BEFORE a call
   could take spend past `--cap`.
3. Convert deterministic input refusals (`not response.text`) into an empty
   JSON answer `{"people": [], "shots": []}` so `encode.py` records the shot
   as unanswered (keeping its existing cast) instead of retrying 3x and
   crashing.

    LOSSY_GEMINI_BACKEND=vertex LOSSY_ENCODE_MODEL=gemini-3.1-flash-lite \
      uv run python docs/research/0045-per-shot-cast-list/run_film_cast.py \
      /Users/will/projects/lossy/output/star_wars_iv_v2 \
      --out output/sw4-cast/pass-1shot --cap 6.00 --already-spent 2.0405

Rerun the same command after any stop; both `cast_pass.json` and `ledger.jsonl` resume.
"""

import argparse
import fcntl
import json
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))

import encode  # noqa: E402
from config import load_env  # noqa: E402

# gemini-3.1-flash-lite on Flex PayGo, $ per token (half of $0.25 / $1.50 per M)
IN_PRICE, OUT_PRICE = 0.125e-6, 0.75e-6
FLEX_HEADERS = {"X-Vertex-AI-LLM-Request-Type": "shared", "X-Vertex-AI-LLM-Shared-Request-Type": "flex"}
FLEX_TIMEOUT_MS = 600_000
# Measured on SW4: ~1,071 input tokens per 512px frame + ~2,121 fixed per call.
TOKENS_PER_IMAGE, TOKENS_BASE, OUTPUT_TOKENS = 1100, 2500, 300


class Ledger:
    """One JSON line per billable call. total() is the spend upper bound (flock-safe)."""

    def __init__(self, path: str, cap: float, already_spent: float):
        self.path, self.cap = path, cap
        self.lock_path = path + ".lock"
        with open(self.lock_path, "a+") as lf:
            fcntl.flock(lf, fcntl.LOCK_EX)
            if not os.path.exists(path):
                self._append({"usd": already_spent, "kind": "opening"})

    def _total_unlocked(self) -> float:
        with open(self.path) as f:
            return sum(json.loads(line)["usd"] for line in f)

    def _append(self, row: dict) -> None:
        with open(self.path, "a") as f:
            f.write(json.dumps(row) + "\n")

    def total(self) -> float:
        with open(self.lock_path, "a+") as lf:
            fcntl.flock(lf, fcntl.LOCK_EX)
            return self._total_unlocked()

    def check_cap(self, estimate: float) -> float | None:
        """Return None if within cap, else current total."""
        with open(self.lock_path, "a+") as lf:
            fcntl.flock(lf, fcntl.LOCK_EX)
            cur = self._total_unlocked()
            return None if cur + estimate <= self.cap else cur

    def add(self, usd: float, **fields) -> None:
        with open(self.lock_path, "a+") as lf:
            fcntl.flock(lf, fcntl.LOCK_EX)
            self._append({"usd": usd, **fields})


class MeteredModels:
    """Wraps client.models.generate_content with Flex headers, cap guard, and refusal handling."""

    def __init__(self, models, ledger: Ledger):
        self.models, self.ledger = models, ledger

    def generate_content(self, *, model, contents, config):
        from google.genai import types

        images = sum(1 for p in contents[0].parts if p.inline_data)
        in_est = images * TOKENS_PER_IMAGE + TOKENS_BASE
        estimate = in_est * IN_PRICE + OUTPUT_TOKENS * OUT_PRICE
        over = self.ledger.check_cap(estimate)
        if over is not None:
            sys.exit(
                f"CAP: spent up to ${over:.3f}; the next call (~${estimate:.4f}) "
                f"could pass ${self.ledger.cap:.2f}. Stopped."
            )
        config.http_options = types.HttpOptions(headers=FLEX_HEADERS, timeout=FLEX_TIMEOUT_MS)
        response = self.models.generate_content(model=model, contents=contents, config=config)
        usage = response.usage_metadata
        in_tok = (usage and usage.prompt_token_count) or 0
        out_tok = (usage and usage.candidates_token_count) or 0
        refused = not response.text
        self.ledger.add(
            (in_est if refused else in_tok) * IN_PRICE + out_tok * OUT_PRICE,
            kind="refused" if refused else "answered",
            images=images,
            in_tokens=in_tok,
            out_tokens=out_tok,
            traffic=str(usage and usage.traffic_type),
        )
        if refused:
            reason = getattr(getattr(response, "prompt_feedback", None), "block_reason", None)
            print(f"    [refused: {reason}; keeping existing cast for this call]")
            return SimpleNamespace(text='{"people": [], "shots": []}', usage_metadata=usage)
        return response


class MeteredClient:
    """Thin client wrapper holding the underlying genai.Client open."""

    def __init__(self, client, ledger: Ledger):
        self._client = client
        self.models = MeteredModels(client.models, ledger)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output_dir")
    ap.add_argument("--out", required=True)
    ap.add_argument("--cap", type=float, default=6.00)
    ap.add_argument("--already-spent", type=float, default=0.0)
    ap.add_argument("--batch", type=int, default=1)
    ap.add_argument("--ledger", default=None, help="Shared ledger.jsonl path (defaults to <out>/ledger.jsonl)")
    ap.add_argument("--start-index", type=int, default=None)
    ap.add_argument("--limit", type=int, default=None)
    a = ap.parse_args()
    load_env()
    os.makedirs(a.out, exist_ok=True)
    ledger = Ledger(a.ledger or os.path.join(a.out, "ledger.jsonl"), a.cap, a.already_spent)
    plain_client = encode._gemini_client
    encode.GEMINI_TIMEOUT_MS = FLEX_TIMEOUT_MS
    encode._gemini_client = lambda key: MeteredClient(plain_client(key), ledger)
    try:
        encode.run_cast(
            argparse.Namespace(
                output_dir=a.output_dir,
                out=a.out,
                start_index=a.start_index,
                limit=a.limit,
                frames_per_shot=encode.CAST_FRAMES_PER_SHOT,
                batch=a.batch,
            )
        )
    finally:
        print(f"Spend upper bound: ${ledger.total():.3f} of ${a.cap:.2f}")


if __name__ == "__main__":
    main()
