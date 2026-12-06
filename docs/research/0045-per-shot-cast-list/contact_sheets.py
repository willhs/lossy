"""Research 0045: one contact sheet per group of shots, from the film's own keyframes.

For hand-labelling who is visibly on screen. Each row is one shot (index = the shot's
`index` in shots.json / characters.json), its keyframes left to right, scaled to 256 px wide.
Keyframe files come from manifest.json (file prefix = shot index + 1).

    uv run python docs/research/0045-per-shot-cast-list/contact_sheets.py \
        SRC_OUTPUT_DIR OUT_DIR --first 1284 --last 1321 [--per-sheet 4]
"""
import argparse
import json
import os

from PIL import Image, ImageDraw

W = 256


def keyframe_files(src: str, scenes: dict, i: int) -> list[str]:
    """The manifest's keyframes for shot i, else the files named i + 1 (1302 is not in
    the manifest: its shot was split and re-joined after stage 1, but its frames are on disk)."""
    if i in scenes:
        return scenes[i]["keyframes"]
    prefix = f"{i + 1:04d}-"
    return sorted(f for f in os.listdir(os.path.join(src, "keyframes")) if f.startswith(prefix))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--first", type=int, default=1284)
    ap.add_argument("--last", type=int, default=1321)
    ap.add_argument("--per-sheet", type=int, default=4)
    a = ap.parse_args()
    with open(os.path.join(a.src, "manifest.json")) as f:
        scenes = {s["index"]: s for s in json.load(f)["scenes"]}
    os.makedirs(a.out, exist_ok=True)
    idxs = list(range(a.first, a.last + 1))
    for g in range(0, len(idxs), a.per_sheet):
        group = idxs[g:g + a.per_sheet]
        rows = []
        for i in group:
            frames = [Image.open(os.path.join(a.src, "keyframes", k)).convert("RGB")
                      for k in keyframe_files(a.src, scenes, i)]
            frames = [fr.resize((W, int(fr.height * W / fr.width))) for fr in frames]
            h = max(fr.height for fr in frames)
            row = Image.new("RGB", (W * 8, h + 20), "black")
            for j, fr in enumerate(frames):
                row.paste(fr, (j * W, 20))
            ImageDraw.Draw(row).text((4, 4), f"shot {i}", fill="yellow")
            rows.append(row)
        sheet = Image.new("RGB", (W * 8, sum(r.height for r in rows)), "black")
        y = 0
        for r in rows:
            sheet.paste(r, (0, y))
            y += r.height
        sheet.save(os.path.join(a.out, f"shots_{group[0]}_{group[-1]}.jpg"), quality=85)


if __name__ == "__main__":
    main()
