"""Merge 1-call-per-shot cast shards, apply to canonical registry, and report diff + window score.

Does not call Gemini or write to budgie directly; writes the merged cast_pass.json,
the updated characters.json, a JSON report, and 10 random changed-shot contact sheets
for visual verification.

    uv run python docs/research/0045-per-shot-cast-list/apply_film_cast.py \
      /Users/will/projects/lossy/output/star_wars_iv_v2 \
      ../evidence/budgie_characters_before.json \
      --shards "output/sw4-cast/shards/s*/cast_pass.json" \
      --out output/sw4-cast/pass-1shot \
      --eye-dir ../evidence/eye_check \
      --seed 20261213
"""

import argparse
from collections import Counter
import glob
import hashlib
import json
from pathlib import Path
import random
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import encode  # noqa: E402
from manifest import load_shots  # noqa: E402


def shot_map(characters_data: dict) -> dict[int, set[str]]:
    """Build {shot_index: {character_name, ...}} from a registry."""
    out: dict[int, set[str]] = {}
    for ch in characters_data.get("characters", []):
        for s in ch.get("shots", []):
            out.setdefault(int(s), set()).add(ch["name"])
    return out


def verify_invariants(old: dict, new: dict, cast: dict[int, list[str]]) -> None:
    """Assert only `shots` lists differ and answered/unanswered shots obey apply_cast."""
    old_chars = old.get("characters", [])
    new_chars = new.get("characters", [])
    assert len(old_chars) == len(new_chars), "Character count changed"
    for oc, nc in zip(old_chars, new_chars, strict=True):
        for k in set(oc) | set(nc):
            if k != "shots":
                assert oc.get(k) == nc.get(k), f"Non-shots field {k!r} changed for {oc.get('name')}"
    old_map = shot_map(old)
    new_map = shot_map(new)
    for idx in set(old_map) | set(new_map) | set(cast):
        if idx in cast:
            assert new_map.get(idx, set()) == set(cast[idx]), f"Answered shot {idx} mismatch"
        else:
            assert new_map.get(idx, set()) == old_map.get(idx, set()), f"Unanswered shot {idx} changed"


def score_window(reg_map: dict[int, set[str]], labels: dict[str, dict]) -> dict:
    """Score a shot map against 0045's labels.json."""
    exact = missing = extra = 0
    focus = {}
    for k, lab in labels.items():
        idx = int(k)
        truth = set(lab["cast"])
        pred = reg_map.get(idx, set())
        if pred == truth:
            exact += 1
        missing += len(truth - pred)
        extra += len(pred - truth)
        if idx in (1313, 1315, 1320):
            focus[str(idx)] = {"pred": sorted(pred), "truth": sorted(truth), "exact": pred == truth}
    return {"exact": exact, "total": len(labels), "missing": missing, "extra": extra, "focus": focus}


def make_contact_sheet(paths: list[str], header: str, out_path: Path) -> None:
    """Save a 1-row contact sheet of a shot's keyframes with a text header."""
    imgs = [Image.open(p).convert("RGB") for p in paths]
    if not imgs:
        return
    w = 320
    h = int(imgs[0].height * w / imgs[0].width)
    thumbs = [im.resize((w, h), Image.Resampling.LANCZOS) for im in imgs]
    pad_top = 44
    canvas = Image.new("RGB", (w * len(thumbs), h + pad_top), (20, 20, 20))
    draw = ImageDraw.Draw(canvas)
    draw.text((8, 6), header, fill=(240, 240, 240))
    for i, im in enumerate(thumbs):
        canvas.paste(im, (i * w, pad_top))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, quality=90)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", type=Path)
    ap.add_argument("registry", type=Path)
    ap.add_argument("--shards", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--eye-dir", type=Path, required=True)
    ap.add_argument("--seed", type=int, default=20261213)
    args = ap.parse_args()

    shard_paths = sorted(glob.glob(args.shards))
    assert shard_paths, f"No shards matched {args.shards}"
    merged_cast: dict[int, list[str]] = {}
    batches: list[dict] = []
    in_tok = out_tok = 0
    model = None
    fps = None
    for p in shard_paths:
        d = json.loads(Path(p).read_text())
        model = model or d.get("model")
        fps = fps or d.get("frames_per_shot")
        in_tok += d.get("input_tokens", 0)
        out_tok += d.get("output_tokens", 0)
        batches.extend(d.get("batches", []))
        for k, v in d.get("cast", {}).items():
            idx = int(k)
            assert idx not in merged_cast, f"Duplicate shot {idx} across shards"
            merged_cast[idx] = v

    shots, _ = load_shots(str(args.source))
    all_indices = [s["index"] for s in shots]
    unanswered = [i for i in all_indices if i not in merged_cast]

    args.out.mkdir(parents=True, exist_ok=True)
    merged_log = {
        "model": model,
        "frames_per_shot": fps,
        "batches": batches,
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "cast": {str(k): v for k, v in sorted(merged_cast.items())},
        "unanswered": unanswered,
        "complete": True,
    }
    (args.out / "cast_pass.json").write_text(json.dumps(merged_log, indent=2))

    old = json.loads(args.registry.read_text())
    new = encode.apply_cast(old, merged_cast)
    verify_invariants(old, new, merged_cast)
    new_path = args.out / "characters.json"
    new_bytes = (json.dumps(new, indent=2) + "\n").encode()
    new_path.write_bytes(new_bytes)

    old_map = shot_map(old)
    new_map = shot_map(new)
    changed = [i for i in all_indices if old_map.get(i, set()) != new_map.get(i, set())]
    added_by_char: Counter[str] = Counter()
    removed_by_char: Counter[str] = Counter()
    for i in changed:
        o, n = old_map.get(i, set()), new_map.get(i, set())
        for c in n - o:
            added_by_char[c] += 1
        for c in o - n:
            removed_by_char[c] += 1

    labels = json.loads(Path(__file__).with_name("labels.json").read_text())["shots"]
    scenes = {s["index"]: s for s in json.loads((args.source / "manifest.json").read_text())["scenes"]}
    rng = random.Random(args.seed)
    sample = sorted(rng.sample(changed, min(10, len(changed))))
    sample_rows = []
    for idx in sample:
        frames = encode.shot_keyframes(str(args.source), scenes, idx, 4)
        old_l = sorted(old_map.get(idx, set()))
        new_l = sorted(new_map.get(idx, set()))
        sheet_path = args.eye_dir / f"shot_{idx:04d}.jpg"
        make_contact_sheet(frames, f"Shot {idx}: {old_l} -> {new_l}", sheet_path)
        sample_rows.append({"shot": idx, "old": old_l, "new": new_l, "sheet": str(sheet_path)})

    report = {
        "total_shots": len(all_indices),
        "answered_shots": len(merged_cast),
        "unanswered_refused_shots": len(unanswered),
        "shots_changed": len(changed),
        "names_added": sum(added_by_char.values()),
        "names_removed": sum(removed_by_char.values()),
        "added_by_char": dict(added_by_char.most_common()),
        "removed_by_char": dict(removed_by_char.most_common()),
        "window_before": score_window(old_map, labels),
        "window_after": score_window(new_map, labels),
        "new_characters_sha256": hashlib.sha256(new_bytes).hexdigest(),
        "eye_sample_seed": args.seed,
        "eye_sample": sample_rows,
    }
    (args.out / "apply_report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
