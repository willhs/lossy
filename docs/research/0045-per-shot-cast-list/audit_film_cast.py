"""Read-only budget and registry audit of the interrupted 13 Dec film-wide pass.

No model calls. Source is the Mac encode; evidence is this job's evidence dir.
The opening ledger amount is an inherited estimate, not an invoice.

    uv run python docs/research/0045-per-shot-cast-list/audit_film_cast.py \
        /Users/will/projects/lossy/output/star_wars_iv_v2 ../evidence
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from encode import shot_keyframes  # noqa: E402
from manifest import load_shots  # noqa: E402


def read(path):
    return json.loads(path.read_text())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("evidence", type=Path)
    args = parser.parse_args()
    shots, _ = load_shots(str(args.source))
    scenes = {s["index"]: s for s in read(args.source / "manifest.json")["scenes"]}
    frames = Counter(len(shot_keyframes(str(args.source), scenes, s["index"], 4)) for s in shots)
    partial = read(args.evidence / "partial_cast_pass.json")
    ledger = [json.loads(line) for line in (args.evidence / "partial_ledger.jsonl").read_text().splitlines()]
    opening = sum(row["usd"] for row in ledger if row["kind"] == "opening")
    spent = sum(row["usd"] for row in ledger)
    # 17 recorded four-image answers used 6405 input tokens; three three-image
    # answers used 5334. Extrapolate that measured slope/intercept, not a bound.
    four = [r["in_tokens"] for r in ledger if r["kind"] == "answered" and r["images"] == 4]
    three = [r["in_tokens"] for r in ledger if r["kind"] == "answered" and r["images"] == 3]
    four_mode = Counter(four).most_common(1)[0][0]
    three_mode = Counter(three).most_common(1)[0][0]
    image_tokens = four_mode - three_mode
    fixed_tokens = four_mode - 4 * image_tokens
    input_tokens = sum(count * (fixed_tokens + n * image_tokens) for n, count in frames.items() if n)
    old_bytes = (args.evidence / "budgie_characters_before.json").read_bytes()
    current_bytes = (args.evidence / "budgie_characters_after.json").read_bytes()
    old, current = json.loads(old_bytes), json.loads(current_bytes)
    labels = read(Path(__file__).with_name("labels.json"))["shots"]
    cast = {int(i): set(names) for i, names in partial["cast"].items()}
    registry_map = {}
    for character in current["characters"]:
        for shot in character["shots"]:
            registry_map.setdefault(shot, set()).add(character["name"])
    exact = sum(set(lab["cast"]) == registry_map.get(int(i), set()) for i, lab in labels.items())
    extra = sum(len(registry_map.get(int(i), set()) - set(lab["cast"])) for i, lab in labels.items())
    result = {
        "decision": "STOP: projected total exceeds $3; no paid calls or registry writes",
        "shots": len(shots), "selected_frame_counts": dict(frames),
        "partial_answers": len(cast), "partial_complete": partial["complete"],
        "partial_batch_sizes": dict(Counter(len(b["asked"]) for b in partial["batches"])),
        "partial_window_answers": len(set(cast) & {int(i) for i in labels}),
        "inherited_opening_estimate_usd": opening,
        "inherited_ledger_estimate_usd": spent,
        "ledger_caveat": "Estimated upper accounting, not verified billing; exceptions/timeouts may be unrecorded",
        "input_projection": {
            "four_image_samples": len(four), "three_image_samples": len(three),
            "tokens_per_image": image_tokens, "fixed_tokens_per_call": fixed_tokens,
            "film_tokens": input_tokens,
            "fresh_standard_usd": input_tokens * 0.25e-6,
            "fresh_flex_usd": input_tokens * 0.125e-6,
            "total_with_prior_estimate_standard_usd": spent + input_tokens * 0.25e-6,
            "total_with_prior_estimate_flex_usd": spent + input_tokens * 0.125e-6,
            "caveat": "Input-only projection; excludes outputs, refusals, retries and price changes",
        },
        "canonical_byte_identical": old_bytes == current_bytes,
        "canonical_json_identical": old == current,
        "canonical_sha256": hashlib.sha256(current_bytes).hexdigest(),
        "shots_changed_in_canonical": 0 if old == current else None,
        "names_added_in_canonical": 0 if old == current else None,
        "names_removed_in_canonical": 0 if old == current else None,
        "canonical_window_exact": f"{exact}/{len(labels)}",
        "canonical_window_extra_names": extra,
    }
    print(json.dumps(result, indent=2))
    assert old_bytes == current_bytes, "Canonical registry changed; investigate before resuming"
    assert spent + input_tokens * 0.125e-6 > 3, "Budget stop premise changed"


if __name__ == "__main__":
    main()
