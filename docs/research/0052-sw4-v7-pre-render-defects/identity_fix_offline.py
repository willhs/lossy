"""Task 0027: what the identity step's fixes do to v7's identity blocks, offline, $0.

No model call. Two checks on run files that already exist:

1. Blocks: v7's person blocks through ``encode_stages.clean_person_block`` (what the step now
   writes from the same model answers), measured with this note's own ``identity_section``
   before and after. Prompt-wording changes cannot be measured without a call.
2. Frames: which shots ``encode_stages.identity_shots`` now shows each character, against the
   shots v3's identity pass showed (``identity_pass.json``), counting *contested* shots: ones
   stage 3's text read gives to another character and not this one.

    uv run python docs/research/0052-sw4-v7-pre-render-defects/identity_fix_offline.py \
        V7_DIR V3_ENCODE_DIR --out docs/research/0052-sw4-v7-pre-render-defects/identity_fix_offline.json

V7_DIR holds v7's shots/characters/speakers/costumes.json; V3_ENCODE_DIR holds v3 encode's
identity_pass.json, characters.pre_cast.json and characters.cast.json (all read only).
"""

import argparse
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "..")))

import defect_report  # noqa: E402
import encode_stages as es  # noqa: E402
import manifest  # noqa: E402

COUNTED = ("fixed_expression_in_a_person_block", "describes_the_frames_not_the_person",
           "clothing_or_headgear_in_a_person_block")


def summary(section: dict) -> dict:
    out = {k: {"characters": len(section[k]["characters"]), "shots": section[k]["shots"]} for k in COUNTED}
    out["shared_sentences"] = [{"characters": s["characters"], "shots": s["shots"]}
                               for s in section["shared_sentences"]]
    out["banned_words_in_person_blocks"] = section["banned_words_in_person_blocks"]
    return out


def blocks(v7: str) -> dict:
    with open(manifest.characters_path(v7)) as f:
        data = json.load(f)
    before = defect_report.identity_section(defect_report.build(v7)[0], data["characters"])
    changed = {}
    for c in data["characters"]:
        if not manifest.is_design(c):
            new = es.clean_person_block(c["description"])
            if new != c["description"]:
                changed[c["name"]] = {"before": c["description"], "after": new}
                c["description"] = new
    with tempfile.TemporaryDirectory() as tmp:
        for name in os.listdir(v7):
            if name.endswith(".json"):
                shutil.copy(os.path.join(v7, name), tmp)
        manifest.write_json_atomic(manifest.characters_path(tmp), data)
        after = defect_report.identity_section(defect_report.build(tmp)[0], data["characters"])
    return {"before": summary(before), "after": summary(after), "blocks_changed": changed}


def frames(v3: str, limit: int = es.IDENTITY_SHOTS) -> dict:
    def load(name):
        with open(os.path.join(v3, name)) as f:
            return json.load(f)

    cast = es.film_cast(load("characters.cast.json")["characters"])
    text = es.film_cast(load("characters.pre_cast.json")["characters"])
    with open(manifest.shots_path(v3)) as f:
        shots = {s["index"]: s for s in json.load(f)["shots"]}
    log = load("identity_pass.json")["characters"]

    def contested(name, picked):
        return sorted({i for i in picked if text.get(i) and name not in text[i]})

    out = {}
    for name, entry in log.items():
        if entry.get("kind") != "person" or not entry.get("shots"):
            continue
        was = sorted(set(entry["shots"]))
        now = es.identity_shots(name, cast, shots, limit, text)
        out[name] = {"v3_shots": was, "v3_contested": contested(name, was),
                     "now_shots": now, "now_contested": contested(name, now)}
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("v7_dir")
    ap.add_argument("v3_encode_dir")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    report = {"blocks": blocks(a.v7_dir), "frames": frames(a.v3_encode_dir)}
    with open(a.out, "w") as f:
        json.dump(report, f, indent=1)
        f.write("\n")
    print(json.dumps({"before": report["blocks"]["before"], "after": report["blocks"]["after"]}, indent=1))
    for n, r in report["frames"].items():
        print(f"{n}: contested {len(r['v3_contested'])}/{len(r['v3_shots'])} -> "
              f"{len(r['now_contested'])}/{len(r['now_shots'])}")


if __name__ == "__main__":
    main()
