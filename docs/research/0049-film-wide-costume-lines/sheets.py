"""Research 0049: contact sheets from the film's keyframes, for reading scenes and checking lines.

Thumbnails are labelled with the shot's `index` in shots.json (keyframe files are index + 1).
`overview` is one mid frame per shot; `scenes` is up to --frames frames per shot of one range.
Sheets hold footage: write them outside git.

    uv run python docs/research/0049-film-wide-costume-lines/sheets.py SRC OUT overview
    uv run python docs/research/0049-film-wide-costume-lines/sheets.py SRC OUT range 1284 1321
"""
import argparse
import os

from PIL import Image, ImageDraw


def keyframe_files(src: str, index: int) -> list[str]:
    prefix = f"{index + 1:04d}-"
    kdir = os.path.join(src, "keyframes")
    return [os.path.join(kdir, f) for f in sorted(os.listdir(kdir)) if f.startswith(prefix)]


def spread(items: list, limit: int) -> list:
    """Up to `limit` of `items`, evenly spread."""
    if len(items) <= limit:
        return items
    step = len(items) / limit
    return [items[int(step * k + step / 2)] for k in range(limit)]


def sheet(cells: list[tuple[str, str]], path: str, cols: int, width: int) -> None:
    """A grid of (label, frame path) thumbnails."""
    height = width * 218 // 512
    rows = (len(cells) + cols - 1) // cols
    out = Image.new("RGB", (cols * width, rows * height), "black")
    draw = ImageDraw.Draw(out)
    for n, (label, frame) in enumerate(cells):
        x, y = n % cols * width, n // cols * height
        with Image.open(frame) as im:
            out.paste(im.convert("RGB").resize((width, height)), (x, y))
        draw.rectangle((x, y, x + 7 * len(label) + 4, y + 12), fill="black")
        draw.text((x + 2, y + 1), label, fill="yellow")
    out.save(path, quality=85)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("mode", choices=["overview", "range", "shots"])
    ap.add_argument("bounds", nargs="*", type=int)
    ap.add_argument("--frames", type=int, default=2)
    ap.add_argument("--cols", type=int, default=8)
    ap.add_argument("--width", type=int, default=240)
    ap.add_argument("--per-sheet", type=int, default=160)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    last = max(int(f[:4]) for f in os.listdir(os.path.join(a.src, "keyframes"))) - 1
    if a.mode == "overview":
        first, last = (a.bounds or [0, last])[:2]
        cells = [(str(i), fs[len(fs) // 2]) for i in range(first, last + 1)
                 if (fs := keyframe_files(a.src, i))]
    else:
        picks = a.bounds if a.mode == "shots" else range(a.bounds[0], a.bounds[1] + 1)
        cells = [(str(i), f) for i in picks for f in spread(keyframe_files(a.src, i), a.frames)]
    for s in range(0, len(cells), a.per_sheet):
        part = cells[s: s + a.per_sheet]
        path = os.path.join(a.out, f"{a.mode}_{part[0][0]}_{part[-1][0]}.jpg")
        sheet(part, path, a.cols, a.width)
        print(path)


if __name__ == "__main__":
    main()
