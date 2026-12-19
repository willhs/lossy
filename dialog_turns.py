"""Two-speaker subtitles become one dialog line per speaker (task 0024).

A subtitle such as "- Are you safe? - For the moment." holds two speakers, marked by the dialogue
dashes. One name per line cannot be right for both, nor can one speech voice. ``split_turns``
makes each turn its own dialog line before stage 4 (stage 2 applies it), so stage 4, the voice
embeddings and speech all see one speaker per line. Each turn's time is its share of the
subtitle's letters: subtitles carry no per-turn timing.

A split turn carries ``"part": [k, n]`` (k-th of n turns of one subtitle); ``manifest.subtitle_of``
maps a dialog line back to its subtitle.

``encode.py split-dialog OUT`` splits an existing encode and remaps the files keyed by dialog
index: stage 4's picks (each turn inherits its subtitle's pick, marked ``inherited``: stage 4 never
saw the turn, so the pick is used for picking but never to seed a voice) and the voice reads (a
turn gets none). Derived files (``voice_embeddings.npz``, a voices-made ``speakers.json``) are
removed: re-make them with ``voice-embed`` and ``voices``.
"""

from __future__ import annotations

import json
import os
import re
import sys

import manifest

# A turn marker: a dash at the start or after a space (not a hyphen inside a word, not "--").
_DASH = re.compile(r"(?:^|\s)-(?!-)\s*")


def turns_of(text: str) -> list[str]:
    """The turns of one subtitle: more than one only when it starts with a dash and has another."""
    s = text.strip()
    if not s.startswith("-") or s.startswith("--"):
        return [text]
    parts = [p.strip() for p in _DASH.split(s) if p.strip()]
    return parts if len(parts) >= 2 else [text]


def _letters(s: str) -> int:
    return max(sum(not c.isspace() for c in s), 1)


def split_turns(entries: list[dict]) -> list[dict]:
    """Dialog lines with each multi-speaker subtitle split into one line per turn (pure).

    Turns are contiguous and cover the subtitle's span, each lasting its share of the letters.
    A line already split (it has ``part``) is left as it is, so this is idempotent."""
    out: list[dict] = []
    for e in entries:
        turns = [] if "part" in e else turns_of(e["text"])
        if len(turns) < 2:
            out.append(e)
            continue
        a, b = float(e["start_s"]), float(e["end_s"])
        total = sum(_letters(t) for t in turns)
        t0, seen = a, 0
        for k, t in enumerate(turns):
            seen += _letters(t)
            t1 = b if k == len(turns) - 1 else round(a + (b - a) * seen / total, 3)
            out.append({**e, "text": t, "start_s": t0, "end_s": t1, "part": [k, len(turns)]})
            t0 = t1
    return out


def remap_assignments(assignments: dict, sub: list[int], dialog: list[dict]) -> dict:
    """Stage 4 picks keyed by subtitle -> keyed by the split dialog; turns inherit, marked."""
    out = {}
    for j, s in enumerate(sub):
        entry = assignments.get(str(s))
        if entry is None:
            continue
        out[str(j)] = {**entry, "inherited": True} if "part" in dialog[j] else entry
    return out


def remap_voice_reads(lines: dict, sub: list[int], dialog: list[dict]) -> dict:
    """Voice reads keyed by subtitle -> split dialog; a turn gets none (the read heard both)."""
    return {str(j): lines[str(s)] for j, s in enumerate(sub)
            if "part" not in dialog[j] and str(s) in lines}


def run_split_dialog(args) -> None:
    out_dir = args.output_dir
    path = manifest.shots_path(out_dir)
    with open(path) as f:
        raw = json.load(f)
    dialog = raw.get("dialog", [])
    if any("part" in d for d in dialog):
        sys.exit(f"{path}: dialog is already split")
    new = split_turns(dialog)
    n_split = sum(1 for d in new if d.get("part", [None])[0] == 0)
    if n_split == 0:
        print("No two-speaker subtitles: nothing to do")
        return
    sub = manifest.subtitle_of(new)

    text_path = os.path.join(out_dir, "speakers_text.json")
    speakers = manifest.speakers_path(out_dir)
    for p in (text_path, speakers):
        if not os.path.exists(p):
            continue
        with open(p) as f:
            data = json.load(f)
        if p == speakers and "voices" in data:      # made by `voices` from the old lines: stale
            os.remove(p)
            print(f"  removed {p} (re-run `encode.py voices`)")
            continue
        data["assignments"] = remap_assignments(data.get("assignments", {}), sub, new)
        manifest.write_json_atomic(p, data)
        print(f"  {p}: remapped, turns inherit their subtitle's pick")
    traits = os.path.join(out_dir, "voice_traits.json")
    if os.path.exists(traits):
        with open(traits) as f:
            log = json.load(f)
        log["lines"] = remap_voice_reads(log.get("lines", {}), sub, new)
        manifest.write_json_atomic(traits, log)
        print(f"  {traits}: remapped, turns have no voice read")
    emb = os.path.join(out_dir, "voice_embeddings.npz")
    if os.path.exists(emb):
        os.remove(emb)
        print(f"  removed {emb} (re-run `encode.py voice-embed`)")
    raw["dialog"] = new
    manifest.write_json_atomic(path, raw)
    print(f"{path}: {n_split} subtitles split, {len(dialog)} -> {len(new)} dialog lines")
