"""Research 0056: run the blind visual cast check on the labelled shots and score it.

    uv run python docs/research/0056-opus-visual-cast-check/calibrate.py ask ENCODE_DIR --arm named
    uv run python docs/research/0056-opus-visual-cast-check/calibrate.py score ENCODE_DIR

`ask` calls the model (Claude subscription, $0 of Lossy budget) and writes answers_<arm>.json here.
`score` makes no call: it reads those files and the eye labels of 0045 and 0052 and writes
calibration.json. The rule and the pass line are the README's pre-registration. ENCODE_DIR is
output/star_wars_iv_v2 of the primary checkout, only read.
"""
import argparse
import json
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
RESEARCH = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(RESEARCH, "..", ".."))
from decode import build_character_shot_map  # noqa: E402
from tools.cast_check import ask_shots, flag_shot, load_answers  # noqa: E402

PILOTS = {"red_leader", "red_three", "red_four", "red_six"}
TRIAL_WINDOW = range(269, 426)


def read(*parts):
    with open(os.path.join(*parts)) as f:
        return json.load(f)


def calibration_registry(encode_dir: str) -> list[dict]:
    """The encode's registry plus general_willard from its older roster (README, Calibration registry)."""
    chars = read(encode_dir, "characters.json")["characters"]
    old = read(encode_dir, "backup_encode_20260804", "characters.json")["characters"]
    return chars + [c for c in old if c["name"] == "general_willard"]


def labels() -> tuple[dict[tuple[int, str], bool], dict[tuple[int, str], bool], list[int], dict[int, set[str]]]:
    """(0052 v7 entries, all entries) as {(shot, name): is it wrong}, Owen's shots, 0045 truth per shot."""
    v7 = read(RESEARCH, "0052-sw4-v7-pre-render-defects", "cast_labels.json")
    extra = read(RESEARCH, "0052-sw4-v7-pre-render-defects", "trial_extra_labels.json")
    first = {(s, n): s in v7["wrong"].get(n, []) for n, shots in v7["checked"].items() for s in shots}
    every = dict(first)
    for kind in ("wrong", "possible"):
        for n, shots in extra[kind].items():
            for s in shots:
                assert every.get((s, n), kind == "wrong") == (kind == "wrong"), (s, n)
                every[s, n] = kind == "wrong"
    window = read(RESEARCH, "0045-per-shot-cast-list", "labels.json")["shots"]
    return first, every, v7["stand_ins"]["uncle_owen"], {int(s): set(v["cast"]) for s, v in window.items()}


def ratio(k: int, n: int) -> dict:
    return {"k": k, "n": n, "share": round(k / n, 3) if n else None}


def score_wrong(entries: dict, answers: dict) -> dict:
    """Wrong-name flags against (shot, name) labels. A refused or unsure entry is not flagged."""
    flags = {(s, n): flag_shot({n}, answers[s]) for s, n in entries}
    flagged = {e for e, f in flags.items() if f.wrong}
    wrong = {e for e, w in entries.items() if w}
    return {"precision": ratio(len(flagged & wrong), len(flagged)), "recall": ratio(len(flagged & wrong), len(wrong)),
            "false_flags_of_possible": ratio(len(flagged - wrong), len(entries) - len(wrong)),
            "precision_if_all_were_flagged": ratio(len(wrong), len(entries)),
            "unsure": ratio(sum(bool(f.unsure) for f in flags.values()), len(entries))}


def score_arm(answers: dict, characters: list[dict]) -> dict:
    v7, every, owen, truth = labels()
    before = build_character_shot_map({"characters": characters})
    trusted = {e: w for e, w in every.items() if w or e[1] not in PILOTS}
    trial = {e: w for e, w in v7.items() if e[0] in TRIAL_WINDOW}
    by_name = defaultdict(dict)
    for (s, n), w in every.items():
        by_name[n][s, n] = w

    missing_true, missing_flagged, seen_rows, exact = set(), set(), defaultdict(lambda: [0, 0, 0]), []
    for s, on_screen in truth.items():
        skip = {"han_solo"} if s == 1311 else set()
        seen, cast = set(answers[s].seen) - skip, set(before.get(s, []))
        exact.append((s, seen == on_screen, sorted(seen - on_screen), sorted(on_screen - seen)))
        missing_true |= {(s, n) for n in on_screen - cast}
        missing_flagged |= {(s, n) for n in flag_shot(cast, answers[s]).missing if n not in skip}
        for n in seen | on_screen:
            seen_rows[n][0] += n in seen and n in on_screen
            seen_rows[n][1] += n in seen
            seen_rows[n][2] += n in on_screen
    owen_seen = [s for s in owen if "uncle_owen" in answers[s].seen]
    shots = {s for s, _ in every} | set(owen) | set(truth)
    got = missing_true & missing_flagged
    out = {
        "shots": len(shots),
        "refused_or_unparsed": ratio(sum(answers[s].refused for s in shots), len(shots)),
        "wrong_names_all": score_wrong(every, answers),
        "wrong_names_without_possible_pilots": score_wrong(trusted, answers),
        "wrong_names_by_character": {n: score_wrong(e, answers) for n, e in sorted(by_name.items())},
        "wrong_names_269_425": score_wrong(trial, answers),
        "owen_seen": ratio(len(owen_seen), len(owen)),
        "owen_unsure": sum("uncle_owen" in answers[s].unsure for s in owen),
        "owen_not_seen_shots": sorted(set(owen) - set(owen_seen)),
        "window_0045": {
            "exact": ratio(sum(e[1] for e in exact), len(exact)),
            "not_exact": [{"shot": s, "extra": x, "missing": m} for s, ok, x, m in exact if not ok],
            "missing_name_flags": {"recall": ratio(len(got), len(missing_true)),
                                   "precision": ratio(len(got), len(missing_flagged))},
            "seen_by_character": {n: {"precision": ratio(a, b), "recall": ratio(a, c)}
                                  for n, (a, b, c) in sorted(seen_rows.items())}},
        "errors": [{"shot": s, "name": n, "label": "wrong" if w else "possible",
                    "model": "unsure" if n in answers[s].unsure else "seen" if n in answers[s].seen else "not seen"}
                   for (s, n), w in sorted(every.items()) if bool(flag_shot({n}, answers[s]).wrong) != w],
    }
    p1 = out["wrong_names_without_possible_pilots"]["precision"]["share"] or 0
    out["pass_line"] = {
        "P1 wrong-name recall >= 0.85": out["wrong_names_all"]["recall"]["share"] >= 0.85,
        "P1 precision >= 0.80 (possible pilots left out)": p1 >= 0.80,
        "P2 Owen seen >= 30 of 36": len(owen_seen) >= 30,
        "P2 0045 missing-name recall >= 0.80": len(got) >= 0.80 * len(missing_true),
        "P3 refused <= 5%": out["refused_or_unparsed"]["share"] <= 0.05}
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["ask", "score"])
    ap.add_argument("encode_dir")
    ap.add_argument("--arm", choices=["named", "anonymous"], default="named")
    a = ap.parse_args()
    characters = calibration_registry(a.encode_dir)
    if a.step == "ask":
        _, every, owen, truth = labels()
        ask_shots(a.encode_dir, characters, sorted({s for s, _ in every} | set(owen) | set(truth)),
                  os.path.join(HERE, f"answers_{a.arm}.json"), named=a.arm == "named")
        return
    result = {}
    for arm in ("named", "anonymous"):
        path = os.path.join(HERE, f"answers_{arm}.json")
        if os.path.exists(path):
            result[arm] = score_arm(load_answers(path), characters)
            result[arm]["observed_models"] = read(path)["observed_models"]
    with open(os.path.join(HERE, "calibration.json"), "w") as f:
        json.dump(result, f, indent=1)
        f.write("\n")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
