"""Does every one-person shot come out of the new swap byte-identical to the shipped one? Free.

Runs both versions' ``swap_shot`` on the real engine, on the decoded frames of each one-person
shot, and compares every output frame and the report entry. Run from the repo root with
screenquote's venv (see tools/face_swap.py). SHIPPED_TOOL is the earlier tools/face_swap.py:

    git show 92dd9e3:tools/face_swap.py > /tmp/shipped/tools/face_swap.py
    PYTHONPATH=. ... one_person_identity.py /tmp/shipped/tools/face_swap.py VIDEO RUN MODELS
"""
import importlib.util
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.getcwd(), "tools"))
import face_swap  # noqa: E402
import faces as fid  # noqa: E402


def load_shipped(path):
    spec = importlib.util.spec_from_file_location("face_swap_shipped", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def main():
    tool, video, run, models = sys.argv[1:5]
    shipped = load_shipped(tool)
    engine = fid.load_swap_engine(models)
    spans = face_swap.shot_spans(video, run, 1284, 38)
    one = shipped.one_person_shots(run, 1284, 38)
    assert one == {i: n[0] for i, n in face_swap.person_shots(run, 1284, 38).items() if len(n) == 1}
    identities = {n: face_swap._sheet_identity(engine, run, n) for n in set(one.values())}
    held: dict = {}
    different, compared, swapped = [], 0, 0
    for n, frame in enumerate(face_swap._read(video)):
        shot = next((s for s in one if spans[s][0] <= n < spans[s][1]), None)
        if shot is None:
            continue
        held.setdefault(shot, []).append(frame)
        if n + 1 < spans[shot][1]:
            continue
        frames, name = held.pop(shot), one[shot]
        old, old_entry = shipped.swap_shot(frames, engine, identities[name])
        new, new_entry, _ = face_swap.swap_shot(frames, engine, {name: identities[name]})
        same = old_entry == new_entry and all(np.array_equal(a, b) for a, b in zip(old, new))
        compared += len(frames)
        swapped += old_entry["swapped"] > 0
        print(f"{shot} {name:<22} {len(frames):>4} frames  swapped {old_entry['swapped']:>4}  "
              f"{'identical' if same else 'DIFFERENT'}", flush=True)
        if not same:
            different.append(shot)
    print(f"{len(one)} one-person shots ({swapped} swapped), {compared} frames; different: {different or 'none'}")
    if different or held:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
