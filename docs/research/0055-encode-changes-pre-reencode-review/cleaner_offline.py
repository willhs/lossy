"""Research 0055: the identity cleaner (`clean_person_block`, task 0027) on other films' blocks.

Every description in every cached characters.json under OUTPUT_ROOT (stage 3 or identity
blocks; designs included, since the cached files mostly predate the `design` flag), plus
hand-written probe sentences. Reports what the cleaner drops and whether sex/age survive.
No model call.

    uv run python docs/research/0055-encode-changes-pre-reencode-review/cleaner_offline.py OUTPUT_ROOT OUT.json
"""
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..")))
from encode_stages import clean_person_block  # noqa: E402

PROBES = [
    "A tall man in his forties in a black uniform with short dark hair.",
    "A woman in her thirties wearing a white dress, with long dark hair in two side buns.",
    "An elf with long blond hair and pointed ears, in his twenties.",
    "A young man with a lean build. He is often seen in a grey hooded cloak.",
    "A heavyset man in his sixties with a bald head and a stern expression.",
    "A man in his fifties with grey hair, a lined face and a collar-length cut.",
    "A woman of about forty, slim, with shoulder-length red hair and freckles.",
    "A middle-aged man with a capped tooth and a broad nose.",
]

SEX_AGE = re.compile(r"\b(man|woman|boy|girl|male|female|teen\w*|twenties|thirties|forties|fifties|"
                     r"sixties|seventies|eighties|elderly|young|middle-aged|old|\d0s)\b", re.IGNORECASE)


def first_sentence(t: str) -> str:
    return re.split(r"(?<=[.!?])\s+", t.strip())[0] if t.strip() else ""


rows = []
root = sys.argv[1]
for path in sorted(glob.glob(os.path.join(root, "*", "characters.json"))):
    film = os.path.basename(os.path.dirname(path))
    for c in json.load(open(path)).get("characters", []):
        d = (c.get("description") or "").strip()
        if d:
            rows.append({"film": film, "name": c.get("name"), "design": c.get("design"), "before": d})
for k, p in enumerate(PROBES):
    rows.append({"film": "probe", "name": f"probe{k}", "design": False, "before": p})

out = []
for r in rows:
    after = clean_person_block(r["before"])
    lost_lead = bool(SEX_AGE.search(first_sentence(r["before"]))) and not SEX_AGE.search(after)
    if after != r["before"]:
        out.append({**r, "after": after, "lost_sex_and_age": lost_lead,
                    "chars_before": len(r["before"]), "chars_after": len(after)})
summary = {"blocks": len(rows), "changed": len(out), "lost_sex_and_age": sum(o["lost_sex_and_age"] for o in out),
           "emptied": sum(not o["after"] for o in out)}
print(json.dumps(summary))
for o in out:
    flag = "LOST-SEX/AGE " if o["lost_sex_and_age"] else ""
    print(f"--- {flag}{o['film']}/{o['name']} design={o['design']}\n  B: {o['before'][:400]}\n  A: {o['after'][:400]}")
json.dump({"summary": summary, "changed": out}, open(sys.argv[2], "w"), indent=1, ensure_ascii=False)
