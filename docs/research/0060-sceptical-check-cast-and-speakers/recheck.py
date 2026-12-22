"""Research 0060: cuts of the saved 0058 and 0059 results that those notes do not make. No model call.

    uv run python docs/research/0060-sceptical-check-cast-and-speakers/recheck.py \
        GEMINI_AFTER.json GEMINI_BEFORE.json TRANSCRIPTS_DIR V4_DIR V7_DIR V8_DIR V9_DIR > recheck.txt

The Gemini files are 0058's; the transcripts and run dirs are 0059's (v7 = the presplit copy).
Prints counts, shot numbers, line ids and character ids, never script or subtitle text.
"""
# ruff: noqa: E501
import json
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
RESEARCH = os.path.dirname(HERE)
ROOT = os.path.join(RESEARCH, "..", "..")
sys.path[:0] = [ROOT, os.path.join(ROOT, "tools"), os.path.join(RESEARCH, "0058-opus-cast-backend-trial")]
import speaker_score as s  # noqa: E402
import trial as t  # noqa: E402
import manifest  # noqa: E402
from encode import _candidate_characters_for_line  # noqa: E402

after, before = ({k: set(v) for k, v in t.build_character_shot_map(t.read(p)).items()} for p in sys.argv[1:3])
arms = {a: {int(k): set(v) for k, v in t.read(t.HERE, "answers", f"{a}.json")["cast"].items()} for a in t.ARMS}
entries, owen, old, fresh = t.eval_sets()
full = old | fresh


def pct(pair) -> str:
    return f"{100 * pair[0]:.1f} to {100 * pair[1]:.1f}%"


def paired_ci(diff: dict, block_of: dict) -> str:
    return pct(s.block_interval(diff, block_of))


print("== 1. Exact casts, Opus against Gemini's 13 Dec pass ==")
gem = t.exact(after, full)
for name, truth in (("all 98", full), ("fresh 60", fresh), ("0045 window 38", old)):
    g = sum(gem[k] for k in truth)
    print(f"{name}: Gemini {g}/{len(truth)} ({pct(s.wilson(g, len(truth)))})")
    for arm in ("v1_b1", "v2_b40", "v2_b6"):
        hit = t.exact(arms[arm], truth)
        diff = {k: float(hit[k]) - float(gem[k]) for k in truth}
        n = sum(hit.values())
        test = t.mcnemar(hit, {k: gem[k] for k in truth})
        print(f"  {arm:7} {n}/{len(truth)} ({pct(s.wilson(n, len(truth)))}) gap {100 * sum(diff.values()) / len(diff):+.1f}"
              f" points; by shot {paired_ci(diff, {k: k for k in diff})}; by 40-shot stretch"
              f" {paired_ci(diff, {k: k // 40 for k in diff})}; {test}")
print("fresh shots that differ, v1_b1:",
      [(k, "opus" if h else "gemini") for k, h in t.exact(arms["v1_b1"], fresh).items() if h != gem[k]])
print("a stretch of 40 with no fresh shot was never asked:",
      [b for b in range(0, t.FILM, 40) if b not in {x[0] for x in t.plan("v2_b40")}])
# Looked at for this note: 68 and 79 are silhouettes in smoke, 632 has Jawas round a fire, 1241 has a far trooper.
for name, drop in (("68, 79, 632 (arguable Gemini misses)", {68, 79, 632}), ("those and 1241 (arguable Opus miss)", {68, 79, 632, 1241})):
    for what, truth in (("fresh", fresh), ("all", full)):
        keep = {k: v for k, v in truth.items() if k not in drop}
        print(f"without {name}, {what}:", t.mcnemar(t.exact(arms["v1_b1"], keep), {k: gem[k] for k in keep}))

print("\n== 1b. The labels tilted against Gemini (0052 and its trial extras) ==")
unused = t.ALL_PILOTS | {"general_dodonna"}
wrong = [e for e, w in entries.items() if w]
print(len(wrong), "wrong names:", Counter(n for _, n in wrong).most_common())
print("  Dodonna or a pilot, names Opus v2 never says anywhere:", sum(n in unused for _, n in wrong))
print("  in 269-425, the stretch prompt v2 was tried on:", sum(269 <= k <= 425 for k, _ in wrong),
      "; Owen's 36 shots there:", sum(269 <= k <= 425 for k in owen))
rest = [e for e in wrong if e[1] not in unused]
print("  repeated, of the other", len(rest), {a: sum(n in arms[a][k] for k, n in rest) for a in ("v1_b1", "v2_b40", "v2_b6")},
      "Gemini", sum(n in after.get(k, ()) for k, n in rest))
print("  Dodonna and pilot entries said:", {a: (sum("general_dodonna" in c for c in m.values()), sum(len(c & t.ALL_PILOTS) for c in m.values()))
                                         for a, m in arms.items()})

print("\n== 2. Plot-impossible names on the unlabelled shots, by character ==")
labelled = {k for k, _ in entries} | set(owen) | set(old)
asked = sorted(arms["v2_b40"])
bad = [x for x in t.impossible(after, asked) if x[0] not in labelled]
dropped = t.ALL_PILOTS | {"general_dodonna"}
print("Gemini:", len(bad), Counter(n for _, n in bad).most_common())
print("  names Opus v2 never uses at all (Dodonna, pilots):", sum(n in dropped for _, n in bad))
print("  added by Gemini's own pass:", sum(n not in before.get(k, ()) for k, n in bad),
      "; left when both are taken out:", sum(n not in dropped and n not in before.get(k, ()) for k, n in bad))
for where, shots in (("1,520 asked shots", asked), ("whole film", range(t.FILM))):
    b = t.impossible(after, shots)
    print(f"{where}: {len(b)};", {n: f"{sum(m == n for _, m in b)}, {sum(m == n and n not in before.get(k, ()) for k, m in b)} added by its pass"
                                for n in ("uncle_owen", "obi_wan_ben_kenobi")})

print("\n== 3. Cast lists against the script's speakers (no labels made by a model) ==")
with open(os.path.join(RESEARCH, "0059-sw4-filmwide-speaker-accuracy", "sw4_sources.json")) as f:
    specs = json.load(f)
transcripts = [s.load_source(x, sys.argv[3], False) for x in specs]
people = s.People.load(os.path.join(RESEARCH, "0059-sw4-filmwide-speaker-accuracy", "sw4_people.json"))
runs = {n: s.Run.load(n, d) for n, d in zip(("v4", "v7", "v8", "v9"), sys.argv[4:8])}
v8 = runs["v8"]
labels = s.label_dialog(v8.dialog, transcripts, people)
who = {i: x.who.id for i, x in enumerate(labels) if x.status == "labelled"}
person = {n: p.id for n, p in people.cast.items()} | {"red_two_wedge_antilles": "wedge"}
registry = {person.get(c["name"]) for c in t.registry()["characters"]}
block = {i: int(d["start_s"] // s.BLOCK_S) for i, d in enumerate(v8.dialog)}


def spoken(cast: dict, i: int, pad: int):
    """People a cast list offers for a line, or None if a shot around it was not asked."""
    everyone = {x["index"]: [str(x["index"])] for x in v8.shots}
    near = {int(x) for x in _candidate_characters_for_line(v8.dialog[i], v8.shots, everyone, pad)}
    return near, {person.get(n) for k in near for n in cast.get(k, ())}


assert len(v8.shots) == t.FILM
for arm in ("v2_b40", "v1_b1"):
    for pad in (0, 2):
        rows = {}
        for i, true in who.items():
            near, _ = spoken({}, i, pad)
            if true in registry and near and near <= set(arms[arm]):
                rows[i] = (true, spoken(arms[arm], i, pad)[1], spoken(after, i, pad)[1])
        o, g = ({i: r[0] in r[k] for i, r in rows.items()} for k in (1, 2))
        diff = {i: float(o[i]) - float(g[i]) for i in rows}
        n = len(rows)
        size = [sum(len(r[k]) for r in rows.values()) / n for k in (1, 2)]
        print(f"{arm} pad {pad}: speaker offered on {sum(o.values())}/{n} Opus, {sum(g.values())}/{n} Gemini;"
              f" gap {100 * sum(diff.values()) / n:+.1f} ({paired_ci(diff, block)});"
              f" names offered per line {size[0]:.2f} / {size[1]:.2f}")
        table = {}
        for i, r in rows.items():
            c = table.setdefault(r[0], [0, 0, 0])
            c[0] += o[i]
            c[1] += g[i]
            c[2] += 1
        print("   opus/gemini/lines:", {k: v for k, v in sorted(table.items(), key=lambda x: -x[1][2])})
        main = [i for i in rows if rows[i][0] not in {person[x] for x in dropped if x in person} | {"wedge"}]
        d2 = {i: diff[i] for i in main}
        print(f"   without Dodonna and pilots: {sum(o[i] for i in main)} / {sum(g[i] for i in main)} of {len(main)},"
              f" gap {100 * sum(d2.values()) / len(d2):+.1f} ({paired_ci(d2, block)})")

print("\n== 4. Speakers: what the interval means, and block length ==")
right = {n: {i: float(v == "right") for i, v in
             s.verdicts(v8, r, labels, people, s.candidates(v8, r, labels, people, 2)).items()} for n, r in runs.items()}
status = Counter(x.status for x in labels)
unknown = status["unmatched"] + status["disagree"] + status["mixed"]
k = int(sum(right["v8"].values()))
named = len(who) + unknown
print(f"v8 on this film: {k} right, {len(who) - k} wrong, {unknown} not labelled: "
      f"between {100 * k / named:.1f}% and {100 * (k + unknown) / named:.1f}% of {named} lines")
print("lines by unnamed voices, and who v8 gives them to:", status["extra"],
      Counter(v8.speakers.get(i) for i, x in enumerate(labels) if x.status == "extra").most_common(8))
for seconds in (60, 180, 300, 600):
    b = {i: int(d["start_s"] // seconds) for i, d in enumerate(v8.dialog)}
    row = [f"v8 {pct(s.block_interval(right['v8'], b))}"]
    for x, y in (("v7", "v8"), ("v8", "v9"), ("v4", "v8")):
        row.append(f"{x}->{y} {pct(s.block_interval({i: right[y][i] - right[x][i] for i in who}, b))}")
    print(f"blocks of {seconds} s ({len({b[i] for i in who})}):", "; ".join(row))

print("\n== 5. Where v7 -> v8 comes from ==")
split = {i for i, d in enumerate(v8.dialog) if d.get("part")}
for name, ids in (("turns of split subtitles", split), ("other lines", set(who) - split)):
    d = [right["v8"][i] - right["v7"][i] for i in ids if i in who]
    print(f"{name}: {len(d)} labelled, gained {d.count(1.0)}, lost {d.count(-1.0)}")
subs = manifest.subtitle_of(v8.dialog)
tuned = set(range(797, 825)) | set(range(959, 987))
out = [i for i in who if subs[i] not in tuned]
for x, y in (("v7", "v8"), ("v8", "v9"), ("v4", "v8")):
    d = {i: right[y][i] - right[x][i] for i in out}
    print(f"{x}->{y} outside the two tuning windows ({len(d)} lines): {100 * sum(d.values()) / len(d):+.1f} ({paired_ci(d, block)})")

print("\n== 6. v8 by speaker, 10 lines or more: right / lines; why the rest are wrong ==")
verdict = s.verdicts(v8, v8, labels, people, s.candidates(v8, v8, labels, people, 2))
for p, n in Counter(who.values()).most_common():
    if n >= 10:
        r = int(sum(right["v8"][i] for i in who if who[i] == p))
        why = Counter(verdict[i] for i in who if who[i] == p and verdict[i] != "right")
        print(f"  {p:14} {r:3}/{n:<3} {100 * r / n:3.0f}%  {dict(why)}")
print("  shots each has in v8's registry, Dodonna and pilots:",
      {c["name"]: len(c["shots"]) for c in v8.characters if person.get(c["name"]) in
       {person[x] for x in dropped if x in person}})
