"""Research 0041: how much the pooled number depends on labelling calls and on which faces exist.

    pooled_sensitivity.py BASE_SCORES_DIR COSTUME_SCORES_DIR SHEETS_DIR FACE_MODELS OUT_DIR

Not a registered measure. Rescores both arms with 0034's scorer under three variants:
as labelled; the blurred face 1308/last counted for the costume arm; and only the frames both
arms found a face in (base has none in several mixed shots where the costume arm does).
"""
import json
import os
import shutil
import subprocess
import sys

base, costume, sheets, models, out = sys.argv[1:6]
research = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
scorer = os.path.join(research, "0034-sw4-mixed-shot-keyframes", "score_window.py")
summarise = os.path.join(research, "0035-sw4-first-pass-face-consistency", "summarise.py")


def read(directory, name):
    with open(os.path.join(directory, name)) as f:
        return json.load(f)


labels = {"base": read(base, "labels.json"), "costume": read(costume, "labels.json")}
sources = {"base": base, "costume": costume}
both = {k for k, v in labels["base"].items() if v is not None and labels["costume"].get(k) is not None}
variants = {
    "as_labelled": labels,
    "1308_last_counted": {"base": labels["base"], "costume": {**labels["costume"], "1308/last": 0}},
    "same_frames": {arm: {k: (v if k in both else None) for k, v in {
        **{key: None for key in read(sources[arm], "candidates.json")["frames"]}, **lab}.items()}
        for arm, lab in labels.items()},
}
for variant, by_arm in variants.items():
    dirs = []
    for arm, src in sources.items():
        dst = os.path.join(out, variant, arm)
        os.makedirs(dst, exist_ok=True)
        shutil.copy(os.path.join(src, "candidates.json"), dst)
        with open(os.path.join(dst, "labels.json"), "w") as f:
            json.dump(by_arm[arm], f)
        subprocess.run([sys.executable, scorer, "score", dst, "--sheets", sheets, "--models", models],
                       check=True, stdout=subprocess.DEVNULL)
        dirs.append(dst)
    table = subprocess.run([sys.executable, summarise, *dirs], check=True, capture_output=True, text=True)
    print(f"== {variant}\n" + "\n".join(table.stdout.splitlines()[:3]))
