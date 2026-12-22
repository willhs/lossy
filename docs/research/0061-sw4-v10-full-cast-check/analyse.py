"""Research 0061: list, view and score the flags of a full-film cast check.

    A=docs/research/0061-sw4-v10-full-cast-check/analyse.py
    uv run python $A slim ENCODE_DIR ANSWERS          # answers.json here, without the raw replies
    uv run python $A sheets ENCODE_DIR SHEET_DIR      # contact sheets of the flags to look at
    uv run python $A score ENCODE_DIR                 # answers.json + verdicts.json -> scores.json
    uv run python $A causes ENCODE_DIR                # the same plus cast_pass.json -> causes.json

No model call. ENCODE_DIR is only read. Sheets hold film frames: SHEET_DIR must be outside the repo.
"""
import json
import math
import os
import random
import re
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
RESEARCH = os.path.dirname(HERE)
ROOT = os.path.realpath(os.path.join(RESEARCH, "..", ".."))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tools")]
from cast_check import film_cast, flag_shot, load_answers  # noqa: E402
from encode import CAST_BATCH, shot_keyframes  # noqa: E402

MAIN = {"luke_skywalker", "princess_leia_organa", "han_solo", "obi_wan_ben_kenobi",
        "c_3po", "r2_d2", "chewbacca", "darth_vader"}
DESIGNS = {"c_3po", "r2_d2", "chewbacca", "darth_vader", "stormtrooper", "chief_jawa"}
ARMOR_SHOTS = range(1000, 1275)  # Luke and Han wear trooper armour; "armor" in the checker's line narrows it
STRETCH = 200
VERDICTS = ("real", "false", "unclear")


def group(name: str) -> str:
    return "main" if name in MAIN else "pilots" if name.startswith(("red_", "gold_")) else "others"


def read(path):
    with open(path) as f:
        return json.load(f)


def write(name, data):
    with open(os.path.join(HERE, name), "w") as f:
        json.dump(data, f, indent=1)
        f.write("\n")


def load(enc):
    cast = film_cast(enc, read(os.path.join(enc, "characters.json"))["characters"])
    answers = load_answers(os.path.join(HERE, "answers.json"))
    return cast, answers


def flag_list(cast, answers):
    """Every flag as (shot, kind, name), in film order. The key verdicts.json uses is 'shot kind name'."""
    return [(s, kind, n) for s, a in sorted(answers.items()) for kind in ("wrong", "missing")
            for n in getattr(flag_shot(cast[s], a), kind)]


def to_look_at(flags):
    """(random 40 of all flags, every main flag): the README's frame check."""
    return random.Random(61).sample(flags, min(40, len(flags))), [f for f in flags if group(f[2]) == "main"]


def wilson(k, n, z=1.96):
    if not n:
        return None
    p, d = k / n, 1 + z * z / n
    mid, half = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0, mid - half), 3), round(min(1, mid + half), 3)]


def slim(answers_path):
    """Copy the run's answers here, one shot per line, keeping of each reply only its "people" line."""
    log = read(answers_path)
    calls = [{"shots": c["shots"], "models": sorted(c["models"]), "error": c["error"]} for c in log["calls"]]
    people = {}
    for c in log["calls"]:
        text = c["reply"]
        people |= {str(e["shot"]): e["people"] for e in json.loads(text[text.find("{"):text.rfind("}") + 1])["shots"]}
    kept = {k: v for k, v in log.items() if k not in ("calls", "answers")}
    head = json.dumps(kept | {"calls": calls, "people": people})
    rows = (f'"{s}": {json.dumps(a)}' for s, a in sorted(log["answers"].items(), key=lambda kv: int(kv[0])))
    with open(os.path.join(HERE, "answers.json"), "w") as f:
        f.write(head[:-1] + ',\n"answers": {\n' + ",\n".join(rows) + "\n}}\n")


def sheets(enc, out, per_sheet=8, width=400):
    from PIL import Image, ImageDraw, ImageFont
    out = os.path.realpath(out)
    if os.path.commonpath([out, ROOT]) == ROOT:
        raise SystemExit("SHEET_DIR must be outside the repo: it holds film frames")
    os.makedirs(out, exist_ok=True)
    cast, answers = load(enc)
    scenes = {s["index"]: s for s in read(os.path.join(enc, "manifest.json"))["scenes"]}
    drawn, main = to_look_at(flag_list(cast, answers))
    wanted = {}
    for s, kind, n in drawn + main:
        wanted.setdefault(s, set()).add(f"{kind}:{n}")
    font = ImageFont.load_default(18)
    order = sorted(wanted)
    for i in range(0, len(order), per_sheet):
        rows = order[i:i + per_sheet]
        sheet = Image.new("RGB", (4 * width, 200 * len(rows)))
        draw = ImageDraw.Draw(sheet)
        for r, s in enumerate(rows):
            for k, p in enumerate(shot_keyframes(enc, scenes, s, 4)):
                im = Image.open(p)
                im.thumbnail((width, 176))
                sheet.paste(im, (k * width, r * 200 + 22))
            draw.text((4, r * 200), f"{s}  FLAG {'  '.join(sorted(wanted[s]))}   | cast {','.join(sorted(cast[s]))}",
                      fill="yellow", font=font)
        sheet.save(os.path.join(out, f"sheet_{i // per_sheet:03d}.jpg"), quality=85)
    print(len(order), "shots on sheets;", len(drawn), "random flags;", len(main), "main flags")


def bootstrap(per_shot, shots, reps=4000):
    """95% interval of sum(k)/sum(n) over resampled 40-shot stretches; per_shot[s] = (k, n)."""
    blocks = {}
    for s in shots:
        k, n = blocks.get(s // CAST_BATCH, (0, 0))
        blocks[s // CAST_BATCH] = (k + per_shot[s][0], n + per_shot[s][1])
    blocks, rng, got = list(blocks.values()), random.Random(61), []
    for _ in range(reps):
        pick = rng.choices(blocks, k=len(blocks))
        got.append(sum(k for k, _ in pick) / max(1, sum(n for _, n in pick)))
    got.sort()
    return [round(got[int(reps * 0.025)], 3), round(got[int(reps * 0.975)], 3)]


def rate(per_shot, shots):
    k, n = (sum(per_shot[s][i] for s in shots) for i in (0, 1))
    return {"k": k, "n": n, "share": round(k / n, 3) if n else None, "spread_95": bootstrap(per_shot, shots)}


def rates(cast, answers, shots, keep):
    """Wrong share of cast entries, and missing share of the people the checker saw, for names in `keep`."""
    flags = {s: flag_shot(cast[s], answers[s]) for s in shots}
    wrong = {s: (sum(map(keep, flags[s].wrong)), sum(map(keep, cast[s]))) for s in shots}
    missing = {s: (sum(map(keep, flags[s].missing)), sum(map(keep, answers[s].seen))) for s in shots}
    any_flag = {s: (int(wrong[s][0] + missing[s][0] > 0), 1) for s in shots}
    return {"wrong_entries": rate(wrong, shots), "missing_names": rate(missing, shots),
            "shots_with_a_flag": rate(any_flag, shots)}


def replies(raw):
    """The JSON objects in one batch's raw text (a refused batch was asked in halves)."""
    dec, pos = json.JSONDecoder(), 0
    while raw[pos:].strip():
        pos += len(raw[pos:]) - len(raw[pos:].lstrip())
        obj, pos = dec.raw_decode(raw, pos)
        yield obj


def words(text):
    return set(re.findall(r"[a-z0-9]{3,}", text.lower()))


def cause(flag, cast, answers, log, people):
    """Where in the cast step one flag came from. First match wins; every flag gets exactly one."""
    s, kind, name = flag
    f, bare_in_armor = flag_shot(cast[s], answers[s]), "armor" in people[str(s)] and s in ARMOR_SHOTS
    if str(s) not in log["cast"]:
        return "refused shot, kept stage 3's text cast"
    if bare_in_armor and name in ("han_solo", "luke_skywalker", "stormtrooper"):
        return "bare-faced lead in trooper armour"
    if name not in DESIGNS and set(f.wrong) - DESIGNS and set(f.missing) - DESIGNS:
        return "one registered person named as another"
    if kind == "wrong":
        return ("someone in no registry entry given a name" if answers[s].strangers
                else "name given, nobody fits it")
    if any(str(s) in b["strangers"] for b in log["batches"]):
        return "missing; the step listed an unnamed person there"
    return "missing; not listed at all"


def causes(enc):
    """causes.json: every flag by cause, and what the step wrote when it gave Han the id of Owen."""
    cast, answers = load(enc)
    log, people = read(os.path.join(enc, "cast_pass.json")), read(os.path.join(HERE, "answers.json"))["people"]
    pre = {c["name"]: set(c["shots"]) for c in read(os.path.join(enc, "characters.pre_cast.json"))["characters"]}
    verdicts = read(os.path.join(HERE, "verdicts.json"))["verdicts"]
    table, shots = {}, {}
    for f in flag_list(cast, answers):
        if group(f[2]) == "pilots":
            continue
        c, v = cause(f, cast, answers, log, people), verdicts.get("{} {} {}".format(*f), "not looked at")
        table.setdefault(c, Counter())[v] += 1
        table[c]["flags"] += 1
        table[c]["same error in stage 3"] += (f[0] in pre[f[2]]) == (f[1] == "wrong")
        shots.setdefault(c, set()).add(f[0])
        if v == "real":
            shots.setdefault(c + " (real)", set()).add(f[0])
    out = {"causes": {c: {**t, "shots": len(shots[c]), "real_shots": len(shots.get(c + " (real)", ()))}
                      for c, t in sorted(table.items(), key=lambda kv: -len(shots[kv[0]]))}}
    registry = read(os.path.join(enc, "characters.pre_cast.json"))["characters"]
    owen_id = next(f"P{i}" for i, c in enumerate(registry, 1) if c["name"] == "uncle_owen")
    owen_text = words(next(c["description"] for c in registry if c["name"] == "uncle_owen"))
    out["owen_id_given_to_han"] = [
        {"batch": b["shots"], "shots": hit, "looks": p["looks"][:200],
         "words_also_in_owens_registry_text": round(len(words(p["looks"]) & owen_text) / len(words(p["looks"])), 2)}
        for b in log["batches"] for r in replies(b["raw"]) for p in r.get("people", []) if p["id"] == owen_id
        for hit in [[e["shot"] for e in r.get("shots", []) if owen_id in (e.get("ids") or [])
                     and "han_solo" in flag_shot(cast[e["shot"]], answers[e["shot"]]).missing]] if hit]
    gone = [s for s, k, n in flag_list(cast, answers) if (k, n) == ("missing", "han_solo")]
    out["han_missing"] = {"shots": len(gone), "stage_3_had_him": sum(s in pre["han_solo"] for s in gone),
                          "cast_as": Counter(n for s in gone for n in flag_shot(cast[s], answers[s]).wrong)}
    owen = [s for s in cast if "uncle_owen" in cast[s] and "uncle_owen" not in answers[s].seen]
    out["owen_wrong"] = {"shots": len(owen), "han_is_there": sum("han_solo" in answers[s].seen for s in owen),
                         "batches": sorted({b["shots"][0] for b in log["batches"] for s in owen if s in b["asked"]})}
    out["shots_flagged"] = len(set().union(*(v for k, v in shots.items() if "(real)" not in k)))
    write("causes.json", out)
    print(json.dumps(out, indent=1))


def score(enc):
    cast, answers = load(enc)
    shots = [s for s in sorted(cast) if s in answers and not answers[s].refused]
    flags = flag_list(cast, answers)
    named = {"without_pilots": lambda n: group(n) != "pilots"} | {
        g: (lambda n, g=g: group(n) == g) for g in ("main", "others", "pilots")}
    out = {"shots": len(cast), "answered": len(shots), "refused": sorted(s for s, a in answers.items() if a.refused),
           "observed_models": read(os.path.join(HERE, "answers.json"))["observed_models"],
           "film": {g: rates(cast, answers, shots, keep) for g, keep in named.items()}}
    count = {k: Counter(n for _, kind, n in flags if kind == k) for k in ("wrong", "missing")}
    listed = Counter(n for s in shots for n in cast[s])
    seen = Counter(n for s in shots for n in answers[s].seen)
    unsure = Counter(n for s in shots for n in flag_shot(cast[s], answers[s]).unsure)
    out["characters"] = {n: {"cast": listed[n], "wrong": count["wrong"][n], "unsure": unsure[n],
                             "seen": seen[n], "missing": count["missing"][n]} for n in sorted(set(listed) | set(seen))}
    for name, row in out["characters"].items():
        r = rates(cast, answers, shots, lambda n, name=name: n == name)
        row |= {"wrong_rate": r["wrong_entries"], "missing_rate": r["missing_names"]}
    out["stretches"] = {f"{a}-{min(a + STRETCH, len(cast)) - 1}": rates(
        cast, answers, [s for s in shots if a <= s < a + STRETCH], named["without_pilots"])
        for a in range(0, len(cast), STRETCH)}
    labels = read(os.path.join(RESEARCH, "0052-sw4-v7-pre-render-defects", "cast_labels.json"))
    kept = [(s, n) for n, ss in labels["wrong"].items() for s in ss if n in cast[s]]
    out["v7_labels"] = {"wrong_in_v7": sum(map(len, labels["wrong"].values())), "still_cast": sorted(kept),
                        "owen_shots": len(labels["stand_ins"]["uncle_owen"]),
                        "owen_cast": sum("uncle_owen" in cast[s] for s in labels["stand_ins"]["uncle_owen"]),
                        "owen_seen": sum("uncle_owen" in answers[s].seen for s in labels["stand_ins"]["uncle_owen"])}
    vpath = os.path.join(HERE, "verdicts.json")
    if os.path.exists(vpath):
        verdicts = read(vpath)["verdicts"]
        assert set(verdicts.values()) <= set(VERDICTS)
        drawn, main = to_look_at(flags)
        groups = {"random_40": drawn, "main_wrong": [f for f in main if f[1] == "wrong"],
                  "main_missing": [f for f in main if f[1] == "missing"],
                  "random_40_without_pilots": [f for f in drawn if group(f[2]) != "pilots"],
                  "random_40_others_wrong": [f for f in drawn if group(f[2]) == "others" and f[1] == "wrong"]}
        out["shots_with_a_confirmed_main_error"] = len({s for s, k, n in main if verdicts[f"{s} {k} {n}"] == "real"})
        out["main_real_by_character"] = {n: Counter(f"{k} {verdicts[f'{s} {k} {m}']}" for s, k, m in main if m == n)
                                         for n in sorted(MAIN)}
        out["frame_check"] = {}
        for g, fs in groups.items():
            c = Counter(verdicts[f"{s} {k} {n}"] for s, k, n in fs)
            out["frame_check"][g] = {"flags": len(fs), **{v: c[v] for v in VERDICTS},
                                     "real_95": wilson(c["real"], len(fs))}
    w = {s: any(group(n) != "pilots" for n in flag_shot(cast[s], answers[s]).wrong) for s in shots}
    old = {s for ss in labels["wrong"].values() for s in ss}
    out["v7_labels"] |= {"shots_wrong_in_v7": len(old), "of_those_v10_has_a_wrong_name_flag": sum(w[s] for s in old),
                         "v10_shots_with_a_wrong_name_flag": sum(w.values())}
    write("scores.json", out)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    step, args = sys.argv[1], sys.argv[2:]
    if step == "slim":
        slim(args[1])
    else:
        {"sheets": sheets, "score": score, "causes": causes}[step](*args)
