"""Research 0039's checks on a swapped window, from the swap's own report. Free, CPU only.

Run from the repo root. BASE is the unswapped window, SWAPPED the output of tools/face_swap.py
(with SWAPPED.json beside it).

    audit.py switches BASE SWAPPED
        per swapped face: frames that changed inside its own box, and how often that toggles
        (swap_flicker.py's test and threshold 5, on one face rather than the whole frame)

    audit.py crops BASE SWAPPED -o DIR [--every 6] [--shots 1319,1321]
        every swapped face on its first, every Nth and last frame, unswapped | swapped, one
        page per shot, for the wrong-face audit

    audit.py look BASE SWAPPED --sheets DIR -o OUT.jpg SHOT/CHARACTER/FRAME [...]
        sheet | unswapped | swapped, one row per pick (FRAME counts from the shot's start)

    audit.py suspects BASE SWAPPED -o DIR
        one tile per swapped face, unswapped | swapped, weakest sheet similarity first, 30 a page:
        the wrong-person check for a whole film
"""
import argparse
import json
import os

import cv2
import numpy as np

THRESH = 5.0


def read(video):
    cap = cv2.VideoCapture(video)
    while True:
        ok, frame = cap.read()
        if not ok:
            return
        yield frame


def tracks(swapped):
    """``[(shot, character, first frame, [box per frame])]`` from the swap's report."""
    report = json.load(open(swapped + ".json"))
    return [(int(shot), name, report["spans"][shot][0], boxes)
            for shot, people in report["faces"].items() for name, boxes in people.items()]


def crop(frame, box, size, pad=0.35):
    """A square crop around a face box (x0, y0, x1, y1)."""
    x0, y0, x1, y1 = box
    half = max(x1 - x0, y1 - y0) * (0.5 + pad)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    m = np.array([[size / (2 * half), 0, -(cx - half) * size / (2 * half)],
                  [0, size / (2 * half), -(cy - half) * size / (2 * half)]], np.float32)
    return cv2.warpAffine(frame, m, (size, size), flags=cv2.INTER_CUBIC)


def text(img, s):
    cv2.rectangle(img, (0, 0), (img.shape[1], 20), (0, 0, 0), -1)
    cv2.putText(img, s, (4, 15), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1, cv2.LINE_AA)
    return img


def each_face(base, swapped, shots=None):
    """``(shot, character, offset in shot, box, base frame, swapped frame)`` for every swapped face."""
    at: dict = {}
    for shot, name, first, boxes in tracks(swapped):
        if shots is not None and shot not in shots:
            continue
        for k, box in enumerate(boxes):
            at.setdefault(first + k, []).append((shot, name, k, box, len(boxes)))
    for n, (a, b) in enumerate(zip(read(base), read(swapped))):
        for shot, name, k, box, length in at.get(n, []):
            yield shot, name, k, length, box, a, b


def switches(a):
    flags: dict = {}
    for shot, name, _, _, box, f1, f2 in each_face(a.base, a.swapped):
        d = np.abs(f1.astype(np.int16) - f2.astype(np.int16)).astype(np.float32).mean(2)
        x0, y0, x1, y1 = (max(int(v), 0) for v in box)
        flags.setdefault((shot, name), []).append(float(cv2.blur(d, (31, 31))[y0:y1, x0:x1].max()))
    print(f"{'shot':<6}{'character':<22}{'frames':>7}{'changed':>8}{'toggles':>8}{'weakest':>9}")
    total = 0
    for (shot, name), values in sorted(flags.items()):
        on = [v > THRESH for v in values]
        toggles = sum(x != y for x, y in zip(on, on[1:]))
        total += toggles
        print(f"{shot:<6}{name:<22}{len(on):>7}{sum(on):>8}{toggles:>8}{min(values):>9.1f}")
    print(f"{len(flags)} swapped faces, {total} toggles (threshold {THRESH})")


def crops(a):
    os.makedirs(a.out, exist_ok=True)
    pages: dict = {}
    for shot, name, k, length, box, f1, f2 in each_face(a.base, a.swapped, a.shots):
        if k % a.every and k != length - 1:
            continue
        pair = np.hstack([crop(f1, box, 200), crop(f2, box, 200), np.zeros((200, 8, 3), np.uint8)])
        pages.setdefault((shot, name), []).append(text(pair, f"{shot} {name.split('_')[0]} f{k}"))
    for (shot, name), tiles in sorted(pages.items()):
        cols = 4
        tiles += [np.zeros_like(tiles[0])] * (-len(tiles) % cols)
        page = np.vstack([np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)])
        cv2.imwrite(os.path.join(a.out, f"{shot}_{name}.jpg"), page)
    print(f"{len(pages)} swapped faces -> {a.out}")


def suspects(a):
    """One tile per swapped face (its middle frame), weakest match to the sheet first: the
    order to look in for a face given to the wrong person (research 0043's shot 1321)."""
    with open(a.swapped + ".json") as f:
        report = json.load(f)["shots"]
    weak = {(int(shot), name): p["median_sim"] for shot, r in report.items()
            for name, p in r.get("people", {r.get("character"): r}).items()}
    tiles = {}
    for shot, name, k, length, box, f1, f2 in each_face(a.base, a.swapped):
        if k != length // 2:
            continue
        pair = np.hstack([crop(f1, box, 200, 0.8), crop(f2, box, 200, 0.8), np.zeros((200, 8, 3), np.uint8)])
        tiles[weak[(shot, name)], shot, name] = text(pair, f"{shot} {name.split('_')[0]} {weak[(shot, name)]}")
    os.makedirs(a.out, exist_ok=True)
    ordered = [tiles[key] for key in sorted(tiles)]
    cols, per_page = 3, 30
    for page, at in enumerate(range(0, len(ordered), per_page), 1):
        these = ordered[at:at + per_page]
        these += [np.zeros_like(these[0])] * (-len(these) % cols)
        cv2.imwrite(os.path.join(a.out, f"page_{page:03d}.jpg"),
                    np.vstack([np.hstack(these[i:i + cols]) for i in range(0, len(these), cols)]))
    print(f"{len(ordered)} swapped faces, weakest first -> {a.out}")


def look(a):
    wanted = {}
    for i, pick in enumerate(a.picks):
        shot, name, k = pick.split("/")
        wanted[(int(shot), name, int(k))] = i
    rows: dict = {}
    for shot, name, k, _, box, f1, f2 in each_face(a.base, a.swapped):
        if (shot, name, k) not in wanted:
            continue
        sheet = cv2.imread(os.path.join(a.sheets, f"{name}_sheet.png"))
        h = 320
        sheet = cv2.resize(sheet, (round(sheet.shape[1] * h / sheet.shape[0]), h), interpolation=cv2.INTER_AREA)
        sheet = cv2.copyMakeBorder(sheet[:, :640], 0, 0, 0, max(640 - sheet.shape[1], 0), cv2.BORDER_CONSTANT)
        row = np.hstack([sheet, crop(f1, box, h, 0.6), crop(f2, box, h, 0.6)])
        rows[wanted[(shot, name, k)]] = text(row, f"#{wanted[(shot, name, k)] + 1} {shot} {name} f{k}: "
                                                  "sheet | unswapped | swapped")
    missing = [p for i, p in enumerate(a.picks) if i not in rows]
    if missing:
        raise SystemExit(f"not swapped faces: {missing}")
    cv2.imwrite(a.out, np.vstack([rows[i] for i in range(len(a.picks))]))
    print(f"{len(rows)} picks -> {a.out}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("switches", "crops", "look", "suspects"):
        p = sub.add_parser(name)
        p.add_argument("base")
        p.add_argument("swapped")
        if name != "switches":
            p.add_argument("-o", "--out", required=True)
        if name == "crops":
            p.add_argument("--every", type=int, default=6)
            p.add_argument("--shots", type=lambda s: {int(i) for i in s.split(",")},
                           help="only these comma-separated shot indexes")
        if name == "look":
            p.add_argument("--sheets", required=True)
            p.add_argument("picks", nargs="+")
    a = ap.parse_args()
    {"switches": switches, "crops": crops, "look": look, "suspects": suspects}[a.cmd](a)


if __name__ == "__main__":
    main()
