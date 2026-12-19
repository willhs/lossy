"""Research 0047: measure the cast pass's and decode's shot selection on a real encode dir. $0.

Read-only, no network. Prints counts and shot indices only (no frames, no paths outside the dir).

    uv run python docs/research/0047-review-9-dec-fixes/measure_paths.py ENCODE_DIR [--batch 40]

What it measures, all through the code the full run calls:
  1. shots.json list order vs index order (run_cast and run_decode both slice the LIST).
  2. run_cast's batches for a film-wide pass: how many are not a run of consecutive indices.
  3. encode.shot_keyframes: shots with no frames (F2 keeps their cast), and via the manifest
     vs the on-disk fallback.
  4. --start-index/--limit windows: which indices a decode or cast window actually takes.
"""

import argparse
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, REPO)

import encode  # noqa: E402
import manifest  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("encode_dir")
    ap.add_argument("--batch", type=int, default=encode.CAST_BATCH)
    ap.add_argument("--frames", type=int, default=encode.CAST_FRAMES_PER_SHOT)
    a = ap.parse_args()

    shots, _ = manifest.load_shots(a.encode_dir)
    order = [s["index"] for s in shots]
    print(f"shots.json: {len(order)} shots, indices {min(order)}-{max(order)}, "
          f"unique {len(set(order))}")
    out_of_order = [(p, i) for p, i in enumerate(order) if p and i < order[p - 1]]
    print(f"  list positions where the index goes DOWN: {len(out_of_order)} -> {out_of_order[:10]}")

    # run_cast's film-wide selection: start_index 0, no limit -> the list order as is.
    batches = [order[b: b + a.batch] for b in range(0, len(order), a.batch)]
    broken = [(n, bt[0], bt[-1], [i for k, i in enumerate(bt) if k and i != bt[k - 1] + 1])
              for n, bt in enumerate(batches)
              if any(k and i != bt[k - 1] + 1 for k, i in enumerate(bt))]
    print(f"cast batches of {a.batch}: {len(batches)}; not a consecutive run: {len(broken)}")
    for n, first, last, jumps in broken[:8]:
        print(f"  batch {n}: first {first}, last {last}, indices after a jump: {jumps[:6]}")

    # Keyframes as run_cast reads them (F2's filter).
    mpath = os.path.join(a.encode_dir, "manifest.json")
    scenes = {}
    if os.path.exists(mpath):
        with open(mpath) as f:
            scenes = {s["index"]: s for s in json.load(f).get("scenes", [])}
    none, via_fallback, counts = [], [], {}
    for i in order:
        frames = encode.shot_keyframes(a.encode_dir, scenes, i, a.frames)
        counts[len(frames)] = counts.get(len(frames), 0) + 1
        if not frames:
            none.append(i)
        elif not (scenes.get(i) or {}).get("keyframes"):
            via_fallback.append(i)
    hist = dict(sorted(counts.items()))
    print(f"keyframes (limit {a.frames}): manifest entries {len(scenes)}; frames-per-shot histogram {hist}")
    print(f"  shots with no frames (F2 keeps their cast): {len(none)} {none[:10]}")
    print(f"  shots read via the on-disk fallback: {len(via_fallback)} {via_fallback[:10]}")

    # A window as decode/run_cast select it: index >= start, then the first N in LIST order.
    for start, limit in ((1284, 38), (97, 10), (330, 10), (440, 20)):
        picked = [i for i in order if i >= start][:limit]
        expected = list(range(start, start + limit))
        print(f"window --start-index {start} --limit {limit}: takes {picked == expected and 'exactly' or 'NOT'} "
              f"{start}-{start + limit - 1}"
              + ("" if picked == expected else
                 f"; extra {sorted(set(picked) - set(expected))}, missing {sorted(set(expected) - set(picked))}"))


if __name__ == "__main__":
    main()
