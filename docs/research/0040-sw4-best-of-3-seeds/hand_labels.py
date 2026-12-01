"""The by-eye labels carry_labels.py could not carry from base to a new video. Research 0040. Free.

    hand_labels.py BASE_SCORES_DIR SCORES_DIR      (SCORES_DIR is named picked, take2 or take3)

Rewrites SCORES_DIR/labels.json: base's labels carried by box position (run carry_labels.py
first), then these, read off full frames of that video under research 0034's rule (the
character's own face; never the other person; null only if under 60 px or turned fully away).
Every other frame of the keyframe shots was checked and the carried label kept.

A "first" sample can land on the previous shot's tail (stitched cuts sit a few frames off):
1308/first and 1321/first are labelled the way base labelled the same moment.
"""
import json
import os
import sys

HAND = {
    "picked": {
        "1286/last": 0,     # Leia, the only face
        "1287/last": 1,     # Han turned to profile; k0 is the other man, and taller
        "1296/last": 0,     # Obi-Wan, the only face
        "1297/last": 0,     # Leia walked to camera; k1 is the man behind
        "1321/first": 1,    # the woman on shot 1320's tail
        "1321/middle": 0,   # Leia; k1 is the man beside her
    },
    "take2": {
        "1286/last": 0, "1296/last": 0, "1297/last": 0, "1307/last": 0, "1308/first": 0,
        "1287/last": 1,     # foreground Han in profile
        "1321/first": 1, "1321/middle": 0,
    },
    "take3": {
        "1292/middle": 0, "1292/last": 0,   # Obi-Wan in profile, the only face
        "1296/last": 0, "1297/last": 0,
        "1287/last": 1,     # foreground Han in profile
        "1321/first": 1, "1321/middle": 1, "1321/last": 1,   # the woman each time
    },
}


def main():
    src, dst = sys.argv[1:]
    path = os.path.join(dst, "labels.json")
    with open(path) as f:
        labels = json.load(f)
    labels.update(HAND[os.path.basename(dst.rstrip("/"))])
    with open(path, "w") as f:
        json.dump(labels, f)
    with open(os.path.join(src, "labels.json")) as f:
        base = json.load(f)
    dropped = {k for k, v in labels.items() if v is None}
    base_dropped = {k for k, v in base.items() if v is None}
    print(f"{len(labels) - len(dropped)} faces labelled of {len(labels)} frames (base {len(base) - len(base_dropped)})")
    print(f"frames dropped here but not in base: {sorted(dropped - base_dropped) or 'none'}; "
          f"the reverse: {sorted(base_dropped - dropped) or 'none'}")


if __name__ == "__main__":
    main()
