"""Research 0050 addendum: sort stage 4's speaker errors by cause. Saved outputs only, no model calls.

    uv run python docs/research/0050-sw4-automated-name-free-encode/speaker_errors.py \\
        --old OLD_RUN_DIR --encode ENCODE_DIR [--json OUT.json]

Labels: the old run's speakers.json on the two windows research 0030 checked (56 lines), split by
how far a label can be trusted (the split is part of the finding, see the addendum):

  fixed       the 23 lines 0030's hand fixes name: someone watched the film and changed them
  window2     lines 959-986 outside the fixes: 0030 counted them right (a full 28-line window)
  window1     lines 797-824 outside the fixes: left as the old stage 4 wrote them. The window
              was rejected for the render and only 7 of its 28 lines were fixed; ten of them
              give "stormtrooper" lines like "She's rich." that two leads trade. Doubtful.

"reliable" = fixed + window2 (35 lines, 34 with a non-narrator speaker). Hand-made data is read
here only as an evaluation label (ADR 0011). Each wrong line gets the first cause that fits,
in this order (the order is the order stage 4 could have caught it):

  roster      the true speaker is not in the new registry at all (no Uncle Owen in TMDB's cast)
  not_cand    the true speaker is in the registry but is not a candidate for the line: the
              per-shot cast lists do not put them on screen during the line
  mute        the pick is a character that never speaks (R2-D2, Chewbacca, a Jawa): stage 4's
              own rule says never to pick one, and it did
  narrator    the pick is "narrator" although the true speaker was a candidate
  swap        the true speaker and the pick are both candidates: a turn-taking error
  other       anything left
"""
import argparse
import json
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, REPO)

import manifest  # noqa: E402
from encode import _build_shot_character_map, _candidate_characters_for_line  # noqa: E402

SPEAKER_WINDOWS = [(797, 824), (959, 986)]
# the old registry's names for people the new (TMDB-seeded) registry spells or merges differently
FIXES = os.path.join(REPO, "docs/research/0030-sw4-full-run-preflight/data/sw4_speaker_fixes.json")


def classify(true, pick, cand: list[str], registry: set[str], mute: set[str]) -> str:
    """The first cause that fits a wrong line (see the module docstring); "right" if it is right."""
    if true == pick:
        return "right"
    if true == "narrator":
        return "label_narrator"
    if true not in registry:
        return "roster"
    if true not in cand:
        return "not_cand"
    if pick in mute:
        return "mute"
    if pick == "narrator":
        return "narrator"
    return "swap" if pick in cand else "other"


def _weight(text: str) -> tuple[int, int]:
    return len(text.split()), sum(ch.isalpha() for ch in text)


def scored_line(dialog: list[dict]) -> dict[int, int]:
    """Labelled subtitle index -> the dialog line its label is scored on. Unsplit: itself. Split
    (task 0024): the turn with the most words, ties by letters, the labels' own convention (a
    two-speaker subtitle "gets the speaker of most of its words", sw4_speaker_fixes.json)."""
    best: dict[int, int] = {}
    for j, s in enumerate(manifest.subtitle_of(dialog)):
        if s not in best or _weight(dialog[j]["text"]) > _weight(dialog[best[s]]["text"]):
            best[s] = j
    return best


def trust(i: int, fixed: set[int]) -> str:
    return "fixed" if i in fixed else "window2" if 959 <= i <= 986 else "window1"


def causes(old: str, encode: str, pad: int = 0) -> dict:
    shots, dialog = manifest.load_shots(encode)
    chars = json.load(open(manifest.characters_path(encode)))["characters"]
    registry = {c["name"] for c in chars}
    new = manifest.load_speakers(encode)
    import voice_casting   # the casting step's own rule for who never speaks, on the saved run
    mute = set(voice_casting.silent_designs(chars, new))
    cast = _build_shot_character_map(chars)
    label = manifest.load_speakers(old)
    fixed = {int(k) for k in json.load(open(FIXES))["fixes"]}
    rep = scored_line(dialog)
    rows = []
    for a, b in SPEAKER_WINDOWS:
        for i in range(a, b + 1):
            j = rep[i]      # a split encode (task 0024): the subtitle's longest turn
            cand = _candidate_characters_for_line(dialog[j], shots, cast, pad)
            true, pick = label.get(i), new.get(j)
            rows.append({
                "line": i, "dialog_line": j, "text": dialog[j]["text"].strip()[:70],
                "label": true, "pick": pick, "candidates": cand, "trust": trust(i, fixed),
                "cause": classify(true, pick, cand, registry, mute),
            })
    by_trust = {t: dict(Counter(r["cause"] for r in rows if r["trust"] == t))
                for t in ("fixed", "window2", "window1")}
    reliable = [r for r in rows if r["trust"] != "window1"]
    spoken = [r for r in reliable if r["label"] != "narrator"]
    return {"pad": pad, "by_trust": by_trust,
            "reliable": {"lines": len(reliable), "right": sum(r["cause"] == "right" for r in reliable),
                         "causes": dict(Counter(r["cause"] for r in reliable if r["cause"] != "right")),
                         "speaker_is_candidate": f"{sum(r['label'] in r['candidates'] for r in spoken)}/{len(spoken)}",
                         "mean_candidates": round(sum(len(r["candidates"]) for r in spoken) / len(spoken), 1)},
            "lines": rows}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--old", required=True)
    p.add_argument("--encode", required=True)
    p.add_argument("--pad", type=int, default=0, help="candidate pad, as in `encode.py stage4 --candidate-pad`")
    p.add_argument("--json")
    args = p.parse_args()
    out = causes(args.old, args.encode, args.pad)
    print(json.dumps({k: v for k, v in out.items() if k != "lines"}, indent=1))
    for r in out["lines"]:
        if r["cause"] != "right":
            print(f"{r['line']:>4} {r['trust']:<7} {r['cause']:<14} label={r['label']!s:<20} pick={r['pick']!s:<20} "
                  f"cand={','.join(r['candidates']) or '-'} | {r['text']}")
    if args.json:
        manifest.write_json_atomic(args.json, out)


if __name__ == "__main__":
    main()
