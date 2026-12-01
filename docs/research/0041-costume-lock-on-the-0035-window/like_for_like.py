"""Research 0041: face numbers with shot 1321 left out of both arms, and what 1321 would need to be.

    like_for_like.py BASE_SCORES_DIR COSTUME_SCORES_DIR SHEETS_DIR FACE_MODELS OUT_DIR

The costume arm stopped before 1321, a single-person shot all three measures include. This copies
each arm's candidates and labels without 1321 into OUT_DIR and scores them with 0034's
score_window.py and 0035's summarise.py, unchanged. Then it gives the costume K-mid over its
8 shots with the middle-frame cosine 1321 would need for K-mid to stay within 0.03 of base.
"""
import json
import os
import subprocess
import sys

base, costume, sheets, models, out = sys.argv[1:6]
research = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
scorer = os.path.join(research, "0034-sw4-mixed-shot-keyframes", "score_window.py")
summarise = os.path.join(research, "0035-sw4-first-pass-face-consistency", "summarise.py")

dirs = []
for arm, src in (("base", base), ("costume", costume)):
    dst = os.path.join(out, arm)
    os.makedirs(dst, exist_ok=True)
    for name in ("candidates.json", "labels.json"):
        with open(os.path.join(src, name)) as f:
            data = json.load(f)
        frames = data["frames"] if name == "candidates.json" else data
        for key in [k for k in frames if k.startswith("1321/")]:
            del frames[key]
        with open(os.path.join(dst, name), "w") as f:
            json.dump(data, f)
    subprocess.run([sys.executable, scorer, "score", dst, "--sheets", sheets, "--models", models],
                   check=True, stdout=subprocess.DEVNULL)
    dirs.append(dst)
subprocess.run([sys.executable, summarise, *dirs], check=True)

with open(os.path.join(dirs[1], "score.json")) as f:
    lab = json.load(f)["labelled"]
mids = [v for name in ("han_solo", "obi_wan_ben_kenobi", "princess_leia_organa")
        for v in lab[name]["middle"]["per_shot_to_sheet"].items() if int(v[0]) in
        (1285, 1286, 1287, 1290, 1292, 1296, 1297, 1307)]
floor = 0.445 - 0.03   # base's 9-shot K-mid, less the allowed fall
print(f"\ncostume middle-frame cosine to sheet, {len(mids)} keyframe shots: "
      f"sum {sum(v for _, v in mids):.3f}, mean {sum(v for _, v in mids) / len(mids):.3f}")
print(f"1321 would need >= {floor * (len(mids) + 1) - sum(v for _, v in mids):.3f} "
      f"for the 9-shot K-mid to stay >= {floor:.3f} (base's own 1321 is in the full table)")
