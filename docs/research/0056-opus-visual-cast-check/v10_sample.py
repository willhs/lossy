"""Compare the 200-shot v10 sample with 0061's separate run over the whole film. No model call.

    uv run python docs/research/0056-opus-visual-cast-check/v10_sample.py ENCODE_DIR SAMPLE_ANSWERS.json

SAMPLE_ANSWERS is `answers.json` from `tools/cast_check.py ENCODE_DIR --sample 200`. Writes v10_sample.json.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "../../../tools"))
import cast_check as cc  # noqa: E402

FULL = os.path.join(HERE, "../0061-sw4-v10-full-cast-check/answers.json")


def rates(cast, answers, shots):
    flags = [cc.flag_shot(cast[s], answers[s]) for s in shots]
    return {"shots": len(shots), "cast_entries": sum(len(cast[s]) for s in shots),
            "wrong_entries": sum(len(f.wrong) for f in flags), "wrong_shots": sum(bool(f.wrong) for f in flags),
            "missing_names": sum(len(f.missing) for f in flags), "missing_shots": sum(bool(f.missing) for f in flags),
            "flagged_shots": sum(bool(f.wrong or f.missing) for f in flags),
            "han_seen": sum("han_solo" in answers[s].seen for s in shots),
            "han_missing": sum("han_solo" in f.missing for f in flags)}


def main():
    enc, sample_path = sys.argv[1], sys.argv[2]
    full_path = sys.argv[3] if len(sys.argv) > 3 else FULL
    with open(os.path.join(enc, "characters.json")) as f:
        cast = cc.film_cast(enc, json.load(f)["characters"])
    sample, full = cc.load_answers(sample_path), cc.load_answers(full_path)
    with open(sample_path) as f:
        log = json.load(f)
    even, topup = cc.pick_sample(cast, 200, 0)
    assert set(sample) == set(even) | set(topup) and set(full) == set(cast)

    def pairs(answers, kind):
        return {(s, n) for s in sample for n in getattr(cc.flag_shot(cast[s], answers[s]), kind)}

    repeat = {"shots_same_seen_set": sum(set(sample[s].seen) == set(full[s].seen) for s in sample)}
    for kind in ("wrong", "missing"):
        a, b = pairs(sample, kind), pairs(full, kind)
        repeat[kind] = {"both": len(a & b), "sample_only": sorted(a - b), "full_only": sorted(b - a)}
    out = {"key": log["key"], "observed_models": log["observed_models"], "calls": len(log["calls"]),
           "refused": sum(a.refused for a in sample.values()),
           "even": rates(cast, sample, even), "topup": rates(cast, sample, topup),
           "full_run_same_even_shots": rates(cast, full, even), "full_film": rates(cast, full, sorted(cast)),
           "repeat_run": repeat}
    with open(os.path.join(HERE, "v10_sample.json"), "w") as f:
        json.dump(out, f, indent=1)
        f.write("\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
