"""Research 0065: sw4_v11's cast against v10, 0061's ready bars and 0063's paid Gemini answers.

    A=docs/research/0065-sw4-v11-claude-cast/analyse.py
    uv run python $A slim ANSWERS                    # the full check's answers.json, kept here without raw replies
    uv run python $A sheets V11_DIR V10_DIR OUT_DIR  # contact sheets of every shot the rules say to look at
    uv run python $A score V11_DIR V10_DIR           # scores.json (0061's tables) and compare.json

No model call; the encodes are only read. Sheets hold film frames: OUT_DIR must be outside the repo.
Flags, groups and rates are 0061's own code. verdicts.json holds my frame verdicts, for evaluation only.
"""
import json
import os
import random
import re
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
RESEARCH = os.path.dirname(HERE)
R61 = os.path.join(RESEARCH, "0061-sw4-v10-full-cast-check")
sys.path.insert(0, R61)
import analyse as a61  # noqa: E402

GEMINI = os.path.join(RESEARCH, "0063-describe-first-cast-trial", "answers", "gemini-3.8-flash_one_call_run1.json")
SEED, LOOK = 65, 40


def main_of(names):
    return set(names) & a61.MAIN


def cast_of(enc):
    return a61.film_cast(enc, a61.read(os.path.join(enc, "characters.json"))["characters"])


def main_flags(cast, answers):
    return [f for f in a61.flag_list(cast, answers) if a61.group(f[2]) == "main"]


def draw(shots):
    shots = sorted(shots)
    return shots if len(shots) <= LOOK else sorted(random.Random(SEED).sample(shots, LOOK))


def sets(v11, v10):
    """The three groups of shots the README's rules say to look at, each with the names in question."""
    fresh, old = (a61.load_answers(os.path.join(d, "answers.json")) for d in (HERE, R61))
    gemini = {int(s): set(n) for s, n in a61.read(GEMINI)["cast"].items()}
    was_right = set(v10) - {s for s, _, _ in main_flags(v10, old)}
    flags = {}
    for s, k, n in main_flags(v11, fresh):
        flags.setdefault(s, set()).add(f"{k}:{n}")
    differ = {s: {f"+v11:{n}" for n in main_of(v11[s]) - g} | {f"+gemini:{n}" for n in main_of(g) - v11[s]}
              for s, g in gemini.items() if main_of(v11[s]) != main_of(g)}
    changed = {s: {f"+v11:{n}" for n in main_of(v11[s]) - v10[s]} | {f"+v10:{n}" for n in main_of(v10[s]) - v11[s]}
               for s in was_right if main_of(v11[s]) != main_of(v10[s])}
    return Sets(fresh, old, gemini, was_right, flags, differ, changed)


class Sets:
    def __init__(self, fresh, old, gemini, was_right, flags, differ, changed):
        self.fresh, self.old, self.gemini, self.was_right = fresh, old, gemini, was_right
        self.flags, self.differ, self.changed = flags, differ, changed

    def looks(self):
        return {"flag": self.flags, "gemini": {s: self.differ[s] for s in draw(self.differ)},
                "was_right": {s: self.changed[s] for s in draw(self.changed)}}


def sheets(v11_dir, v10_dir, out, per_sheet=8, width=400):
    from PIL import Image, ImageDraw, ImageFont
    out = os.path.realpath(out)
    if os.path.commonpath([out, a61.ROOT]) == a61.ROOT:
        raise SystemExit("OUT_DIR must be outside the repo: it holds film frames")
    os.makedirs(out, exist_ok=True)
    scenes = {s["index"]: s for s in a61.read(os.path.join(v11_dir, "manifest.json"))["scenes"]}
    v11, looks = cast_of(v11_dir), sets(cast_of(v11_dir), cast_of(v10_dir)).looks()
    order = sorted(set().union(*looks.values()))
    font = ImageFont.load_default(17)
    for i in range(0, len(order), per_sheet):
        rows = order[i:i + per_sheet]
        sheet = Image.new("RGB", (4 * width, 200 * len(rows)))
        pen = ImageDraw.Draw(sheet)
        for r, s in enumerate(rows):
            for k, p in enumerate(a61.shot_keyframes(v11_dir, scenes, s, 4)):
                im = Image.open(p)
                im.thumbnail((width, 176))
                sheet.paste(im, (k * width, r * 200 + 22))
            why = "  ".join(f"{g}[{' '.join(sorted(v[s]))}]" for g, v in looks.items() if s in v)
            pen.text((4, r * 200), f"{s} {why} | v11 {','.join(sorted(v11[s]))}", fill="yellow", font=font)
        sheet.save(os.path.join(out, f"sheet_{i // per_sheet:03d}.jpg"), quality=85)
    print({g: len(v) for g, v in looks.items()}, len(order), "shots on sheets")


def bars(cast, answers, verdicts=None):
    """0061's three bars, on raw main flags, and on those confirmed on the frames where verdicts exist."""
    flags = main_flags(cast, answers)
    out = {}
    for label, kept in [("flags", flags)] + ([("confirmed", [
            f for f in flags if verdicts["{} {} {}".format(*f)] == "real"])] if verdicts else []):
        shots, seen, listed = {f[0] for f in kept}, Counter(), Counter()
        for s, a in answers.items():
            seen.update(main_of(a.seen))
            listed.update(main_of(cast[s]))
        wrong, missing = (Counter(n for _, k, n in kept if k == kind) for kind in ("wrong", "missing"))
        out[label] = {"shots_with_a_main_error": [len(shots), len(answers), round(len(shots) / len(answers), 4)],
                      "wilson_95": a61.wilson(len(shots), len(answers)),
                      "wrong_of_cast": {n: [wrong[n], listed[n], round(wrong[n] / max(1, listed[n]), 3)]
                                        for n in sorted(a61.MAIN)},
                      "missing_of_seen": {n: [missing[n], seen[n], round(missing[n] / max(1, seen[n]), 3)]
                                          for n in sorted(a61.MAIN)}}
        o = out[label]
        o["clears"] = {"a_under_5pct_of_shots": len(shots) / len(answers) < 0.05,
                       "b_han_missing_under_10pct": o["missing_of_seen"]["han_solo"][2] < 0.10,
                       "c_no_main_name_over_10pct_wrong": all(w[2] <= 0.10 for w in o["wrong_of_cast"].values())}
    return out


def unnamed(enc):
    """Shots where the cast step saw these people and gave them no name, by its own words for them."""
    kinds = {"older officer with a white or grey beard (Dodonna, or Willard)":
             lambda looks, wears: re.search(r"(white|grey).*beard", looks)
             and re.search(r"cream|tan|beige|coat", wears),
             "rebel pilot": lambda looks, wears: re.search(r"pilot", looks + wears) and not re.search(
                 r"imperial|tie fighter|black (full-face |flight )?(helmet|suits)|fully (hidden|covered)",
                 looks + wears)
             or re.search(r"orange.*flight suit", wears)}
    out = {k: set() for k in kinds}
    for b in a61.read(os.path.join(enc, "cast_pass.json"))["batches"]:
        for reply in a61.replies(b["raw"]):
            for p in reply["people"]:
                looks, wears = p.get("looks", "").lower(), (p.get("costume") or "").lower()
                for k, fits in kinds.items():
                    if p["id"].startswith("N") and fits(looks, wears):
                        out[k] |= {e["shot"] for e in reply["shots"] if p["id"] in e["ids"]}
    return {k: {"count": len(v), "shots": sorted(v)} for k, v in out.items()}


def compare(v11_dir, v10_dir):
    v11, v10 = cast_of(v11_dir), cast_of(v10_dir)
    s = sets(v11, v10)
    vpath = os.path.join(HERE, "verdicts.json")
    verdicts = a61.read(vpath) if os.path.exists(vpath) else {}
    out = {"bars": {"v11, fresh check": bars(v11, s.fresh, verdicts.get("flags")),
                    "v10, fresh check": bars(v10, s.fresh),
                    "v11, 0061's answers": bars(v11, s.old), "v10, 0061's answers": bars(v10, s.old)}}
    shots = sorted(s.gemini)
    out["against_gemini_on_260"] = {
        "shots": len(shots),
        **{f"{k}_same_main_names": sum(main_of(c[x]) == main_of(s.gemini[x]) for x in shots)
           for k, c in (("v11", v11), ("v10", v10))},
        "v11_adds": Counter(n for x in shots for n in main_of(v11[x]) - s.gemini[x]),
        "gemini_adds": Counter(n for x in shots for n in main_of(s.gemini[x]) - v11[x]),
        "differing_shots": sorted(s.differ)}
    fresh_bad, old_bad = ({f[0] for f in main_flags(v11, a)} for a in (s.fresh, s.old))
    out["shots_v10_had_right"] = {"shots": len(s.was_right), "main_names_changed": len(s.changed),
                                  "changed_with_a_v11_flag_in_the_fresh_check": sorted(set(s.changed) & fresh_bad),
                                  "now_flagged_by_0061s_answers": sorted(s.was_right & old_bad)}
    v10_bad = {f[0] for f in main_flags(v10, s.old)}
    out["v10_flagged_shots"] = {"shots": len(v10_bad), "still_flagged_by_0061s_answers": len(v10_bad & old_bad),
                                "flagged_in_the_fresh_check": len(v10_bad & fresh_bad)}
    out["the_two_checks_agree_on_main_names"] = [
        sum(main_of(s.fresh[x].seen) == main_of(s.old[x].seen) for x in s.fresh), len(s.fresh)]
    groups = {"all_but_pilots": lambda n: a61.group(n) != "pilots", "main": lambda n: n in a61.MAIN,
              "others": lambda n: a61.group(n) == "others", "pilots": lambda n: a61.group(n) == "pilots"}
    out["rates_fresh_check"] = {v: {g: a61.rates(c, s.fresh, sorted(s.fresh), keep) for g, keep in groups.items()}
                                for v, c in (("v11", v11), ("v10", v10))}
    out["others_v11"] = {n: {"cast": sum(n in v11[x] for x in v11), "seen": sum(n in a.seen for a in s.fresh.values()),
                             **{k: sum(f[1:] == (k, n) for f in a61.flag_list(v11, s.fresh))
                                for k in ("wrong", "missing")}}
                         for n in sorted(set().union(*v11.values()) - a61.MAIN)}
    out["unnamed_in_v11"] = unnamed(v11_dir)
    out["shots_with_a_named_pilot_in_v11"] = sum(any(map(groups["pilots"], n)) for n in v11.values())
    out["shots_with_a_pilot_named_by_the_fresh_check"] = sum(
        any(map(groups["pilots"], a.seen)) for a in s.fresh.values())
    for g in ("gemini", "was_right"):
        if g in verdicts:
            out[f"looked_at_{g}"] = {"shots": len(verdicts[g]), **Counter(verdicts[g].values())}
    a61.HERE = HERE
    a61.write("compare.json", out)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    step, args = sys.argv[1], sys.argv[2:]
    if step == "sheets":
        sheets(*args)
    elif step == "slim":
        a61.HERE = HERE
        a61.slim(args[0])
    else:
        compare(*args)
