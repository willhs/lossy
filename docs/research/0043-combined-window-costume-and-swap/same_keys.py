"""Research 0043: the three arms scored on the same (shot, position) frames. Free, CPU only.

    same_keys.py SHEETS_DIR FACE_MODELS OUT_DIR SCORES_DIR [SCORES_DIR ...]   (first = base)

Each SCORES_DIR holds candidates.json and labels.json (0034's score_window.py). A frame is kept
only if every arm has a labelled face in it, so no arm is helped by faces another arm lacks (0041
found the costume arm had faces in mixed shots where base had only helmets). Scores each arm with
0034's score_window.py and prints 0035's summarise.py, both unchanged.
"""
import json
import os
import subprocess
import sys

sheets, models, out, *arms = sys.argv[1:]
research = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
scorer = os.path.join(research, "0034-sw4-mixed-shot-keyframes", "score_window.py")
summarise = os.path.join(research, "0035-sw4-first-pass-face-consistency", "summarise.py")

labels = [json.load(open(os.path.join(a, "labels.json"))) for a in arms]
keep = set.intersection(*[{k for k, v in lab.items() if v is not None} for lab in labels])
print(f"{len(keep)} frames labelled in all {len(arms)} arms")

dirs = []
for src in arms:
    dst = os.path.join(out, os.path.basename(src.rstrip("/")))
    os.makedirs(dst, exist_ok=True)
    cand = json.load(open(os.path.join(src, "candidates.json")))
    lab = json.load(open(os.path.join(src, "labels.json")))
    cand["frames"] = {k: v for k, v in cand["frames"].items() if k in keep}
    json.dump(cand, open(os.path.join(dst, "candidates.json"), "w"))
    json.dump({k: v for k, v in lab.items() if k in keep}, open(os.path.join(dst, "labels.json"), "w"))
    subprocess.run([sys.executable, scorer, "score", dst, "--sheets", sheets, "--models", models],
                   check=True, stdout=subprocess.DEVNULL)
    dirs.append(dst)
subprocess.run([sys.executable, summarise, *dirs], check=True)
