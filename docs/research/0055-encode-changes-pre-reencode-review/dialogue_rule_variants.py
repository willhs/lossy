"""Research 0055 addendum: score the dialogue rule's options on cached encodes ($0, no model).

Variants: `any` (the old rule: the name anywhere, any case), `capitalised`, `addressed`
(any case) and `both` (shipped). A name is listed when it is not already in the encode's
roster and its hits span 2+ shots, i.e. when stage 3 would add it. The probe runs one-word
common-noun credits over every encode's subtitles, whatever the film's own cast is.

    uv run python docs/research/0055-encode-changes-pre-reencode-review/dialogue_rule_variants.py \\
        TMDB_CASTS.json OUTPUT_ROOT OUT.json
"""
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..")))
from encode import (  # noqa: E402
    _AFTER_ADDRESS, _BEFORE_ADDRESS, _INTRODUCES, _add_dialogue_named, _character_dedupe_key,
    _collapse_duplicate_characters, _dialogue_named_cast, _spoken_lines,
)

VARIANTS = ("any", "capitalised", "addressed", "both")
PROBE = ["Stormtrooper", "Tank", "Mouse", "Switch", "Bartender", "Doctor", "Nurse", "Driver", "Guard",
         "Captain", "Officer", "Man", "Woman", "Boy", "Girl", "Kid", "Sir", "Mother", "Father", "Mom", "Dad"]
# SW4 roster entries only the dialogue rule supplies (research 0052 addendum)
SW4_ADDS = ("Uncle Owen", "Gold Leader", "Gold Five")


def hits(name, spoken_by_shot, variant):
    """(shots naming `name`, lines) under `variant`, or ([], []) if it does not qualify."""
    pat = re.compile(r"\b" + re.escape(name) + r"\b", re.IGNORECASE)
    shots, lines, addressed = [], [], False
    for index, texts in spoken_by_shot.items():
        for t in texts:
            for m in pat.finditer(t):
                if variant in ("capitalised", "both") and m.group().split()[-1][0].islower():
                    continue
                shots.append(index)
                if t not in lines:
                    lines.append(t)
                before, after = t[:m.start()], t[m.end():]
                addressed |= bool(_AFTER_ADDRESS.match(after)
                                  and (_BEFORE_ADDRESS.search(before) or _INTRODUCES.search(before)))
    if variant in ("addressed", "both") and not addressed:
        return [], []
    return sorted(set(shots)), lines


def present_in(roster):
    kept = [c for c in _collapse_duplicate_characters(roster) if len(c["shots"]) >= 2]
    return ({_character_dedupe_key(c.get("display_name") or c["name"]) for c in kept}
            | {_character_dedupe_key(c["name"]) for c in kept})


def adds(names, spoken_by_shot, roster, variant):
    out, present = {}, present_in(roster)
    for name in names:
        if _character_dedupe_key(name) in present:
            continue
        shots, lines = hits(name, spoken_by_shot, variant)
        if len(shots) >= 2:
            out[name] = {"shots": shots, "lines": lines}
    return out


def load(path):
    with open(path) as f:
        return json.load(f)


def main():
    casts, root = load(sys.argv[1]), sys.argv[2]
    report = {"films": {}, "probe": {}}

    spoken = {}
    for path in sorted(glob.glob(os.path.join(root, "*", "shots.json"))):
        raw = load(path)
        if not isinstance(raw, dict):
            continue
        by_shot = _spoken_lines(raw["shots"], raw.get("dialog"))
        if any(by_shot.values()):
            spoken[os.path.basename(os.path.dirname(path))] = (raw, by_shot)

    for film, cast in casts.items():
        raw, by_shot = spoken.get(film, (None, None))
        if raw is None:
            continue
        cpath = os.path.join(root, film, "characters.json")
        roster = load(cpath)["characters"] if os.path.exists(cpath) else []
        names = list(dict.fromkeys(c["display_name"] for c in cast))
        report["films"][film] = {v: adds(names, by_shot, roster, v) for v in VARIANTS}
        print(f"{film:26} " + " | ".join(f"{v}: {sorted(report['films'][film][v])}" for v in VARIANTS))
        # The cost side, roster ignored: every credit the old rule would take and the new one will not.
        old, new = adds(names, by_shot, [], "any"), adds(names, by_shot, [], "both")
        # The script's own `both` must be what encode.py ships, or the table above proves nothing.
        shipped = {h["entry"]["display_name"]
                   for h in _dialogue_named_cast(cast, raw["shots"], raw.get("dialog")).values()
                   if len(set(h["shots"])) >= 2}
        assert shipped == set(new), (film, shipped ^ set(new))
        report.setdefault("rejected", {})[film] = {n: old[n]["lines"][:8] for n in old if n not in new}

    print("\nRejected credits with rosters ignored (would the dialogue rule lose a real person?)")
    for film, rejected in report["rejected"].items():
        for name, lines in rejected.items():
            print(f"  {film}/{name}: {lines[:4]}")

    print(f"\nProbe: {len(PROBE)} common-noun credits over {len(spoken)} encodes")
    for v in VARIANTS:
        found = {f"{film}/{name}": hit["lines"][:4] for film, (_, by_shot) in spoken.items()
                 for name, hit in adds(PROBE, by_shot, [], v).items()}
        report["probe"][v] = found
        print(f"  {v:12} {len(found):3} stubs added")

    # SW4's three adds: from a roster without them, through the shipped function, old vs new input.
    raw, by_shot = spoken["star_wars_iv_v2"]
    roster = [c for c in load(os.path.join(root, "star_wars_iv_v2", "characters.json"))["characters"]
              if c.get("display_name") not in SW4_ADDS]
    cast = casts["star_wars_iv_v2"]
    chars = [dict(c, shots=list(c["shots"])) for c in roster]
    _add_dialogue_named(chars, cast, raw["shots"], raw.get("dialog"))
    shipped = {c["display_name"]: c["shots"] for c in chars[len(roster):]}
    old = {n: h["shots"] for n, h in adds(SW4_ADDS, by_shot, roster, "any").items()}
    report["sw4_adds"] = {"shipped": shipped, "old": old}
    print(f"\nSW4 without {SW4_ADDS}: shipped rule adds {sorted(shipped)}; "
          f"same shots as the old rule: {all(shipped.get(n) == old[n] for n in SW4_ADDS)}")

    with open(sys.argv[3], "w") as f:
        json.dump(report, f, indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
