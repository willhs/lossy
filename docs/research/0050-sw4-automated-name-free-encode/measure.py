"""Research 0050: automated, name-free encode vs the old hand-fixed SW4 inputs. No model calls.

    uv run python docs/research/0050-sw4-automated-name-free-encode/measure.py \\
        --old OLD_RUN_DIR --encode ENCODE_DIR > measures.json

OLD_RUN_DIR: star_wars_iv_v2's decoder inputs (copied from budgie). ENCODE_DIR: the new
automated encode, whose outputs are copied as written into star_wars_iv_v3.
Hand-made data is read here only as evaluation labels (ADR 0011).
"""
import argparse
import io
import json
import lzma
import os
import re
import sys
import tarfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "docs/research/0045-per-shot-cast-list"))

import manifest  # noqa: E402
from score_cast import score  # noqa: E402

LABELS = os.path.join(REPO, "docs/research/0045-per-shot-cast-list/labels.json")
SPEAKER_FIXES = os.path.join(REPO, "docs/research/0030-sw4-full-run-preflight/data/sw4_speaker_fixes.json")
OLD_STYLE = ("Live-action 1977 science-fiction film footage of real actors and practical sets, "
             "photographed on 35mm film.")
# The task's grep list (15 Dec) and more, counted case-insensitively in the prompt-side text
# (shots.json without dialog, characters.json, costumes.json). Reported, not acted on (ADR 0011).
TERMS = ["Darth Vader", "Han Solo", "Millennium Falcon", "Death Star", "stormtrooper", "lightsaber",
         "Wookiee", "Star Wars", "Harrison Ford", "Luke", "Leia", "Obi-Wan", "Chewbacca", "C-3PO",
         "R2-D2", "Tatooine", "Jawa", "X-wing", "TIE fighter", "Tarkin", "Alderaan", "Empire", "Rebel"]
# 0030's banned caricature words and the invented marks its hand fixes removed.
BANNED = ["very", "extremely", "exaggerated", "wild", "sharp", "pointed", "angular", "lanky", "gangly",
          "hunched", "mop", "humanoid", "stands up"]
WINDOW = (1284, 1321)
WINDOW_PEOPLE = ["luke_skywalker", "princess_leia_organa", "han_solo", "obi_wan_ben_kenobi"]
SPEAKER_WINDOWS = [(797, 824), (959, 986)]


def load(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path) as f:
        return json.load(f)


def xz_size(blobs: dict[str, bytes]) -> int:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for name in sorted(blobs):
            info = tarfile.TarInfo(name)
            info.size, info.mtime = len(blobs[name]), 0
            tar.addfile(info, io.BytesIO(blobs[name]))
    return len(lzma.compress(buf.getvalue(), preset=9 | lzma.PRESET_EXTREME))


def bundle(run: str, files: list[str], extra: dict[str, bytes] | None = None) -> dict:
    blobs = {f: open(os.path.join(run, f), "rb").read() for f in files if os.path.exists(os.path.join(run, f))}
    blobs.update(extra or {})
    return {"files": {f: {"raw": len(b), "xz": len(lzma.compress(b, preset=9 | lzma.PRESET_EXTREME))}
                      for f, b in sorted(blobs.items())},
            "raw_total": sum(len(b) for b in blobs.values()), "xz_tar_total": xz_size(blobs)}


def term_counts(run: str) -> dict:
    """Raw case-insensitive counts in shots.json and characters.json as files (the task's 15 Dec
    grep), and in the prompt-side text (no dialog, no JSON keys or ids, costume lines included)."""
    raw = {f: open(os.path.join(run, f)).read() for f in ("shots.json", "characters.json")}
    shots = load(manifest.shots_path(run))
    prompt = [json.dumps(s.get("description", {})) + json.dumps(s.get("temporal_segments", []))
              for s in shots["shots"]] + [shots.get("style_prefix", "")]
    prompt += [c.get("description", "") for c in load(manifest.characters_path(run))["characters"]]
    prompt += [line for e in load(os.path.join(run, "costumes.json"), {"scenes": []})["scenes"]
               for line in e["costumes"].values()]
    text = "\n".join(prompt)
    n = lambda term, t: len(re.findall(re.escape(term), t, flags=re.IGNORECASE))  # noqa: E731
    return {term: {"shots.json": n(term, raw["shots.json"]), "characters.json": n(term, raw["characters.json"]),
                   "prompt_text": n(term, text)} for term in TERMS}


def speakers_eval(encode: str, old: str) -> dict:
    fixes = {int(k): v for k, v in load(SPEAKER_FIXES)["fixes"].items()}
    new = manifest.load_speakers(encode)
    old_final = manifest.load_speakers(old)
    old_stage4 = {int(k): v.get("character") for k, v in load(os.path.join(old, "speakers.pre-20261124.json"),
                                                               {"assignments": {}})["assignments"].items()}
    window = [i for a, b in SPEAKER_WINDOWS for i in range(a, b + 1)]
    return {
        "fixed_lines": len(fixes),
        "new_stage4_right_on_fixed_lines": sum(new.get(i) == v for i, v in fixes.items()),
        "old_stage4_right_on_fixed_lines": sum(old_stage4.get(i) == v for i, v in fixes.items()),
        "window_lines": len(window),
        "new_agrees_with_old_hand_fixed_file_in_windows": sum(new.get(i) == old_final.get(i) for i in window),
        "old_stage4_agrees_with_old_hand_fixed_file_in_windows": sum(
            old_stage4.get(i) == old_final.get(i) for i in window
        ),
        "lines": len(new),
        "new_by_speaker": count(new.values()),
        "old_by_speaker": count(old_final.values()),
        "wrong_on_fixed": {i: {"label": v, "new": new.get(i)} for i, v in fixes.items() if new.get(i) != v},
    }


def count(values) -> dict:
    out: dict = {}
    for v in values:
        out[v] = out.get(v, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


def cast_eval(chars_path: str) -> dict:
    rows = score(load(chars_path), load(LABELS))
    return {"exact": sum(r["exact"] for r in rows), "of": len(rows),
            "missing": sum(len(r["missing"]) for r in rows), "extra": sum(len(r["extra"]) for r in rows),
            "misses": {r["shot"]: {"missing": r["missing"], "extra": r["extra"]} for r in rows if not r["exact"]}}


def costume_eval(run: str, design_of) -> dict:
    chars = load(manifest.characters_path(run))["characters"]
    cos = load(os.path.join(run, "costumes.json"), {"scenes": []})["scenes"]
    line = {}
    for e in cos:
        for i in range(e["first_shot"], e["last_shot"] + 1):
            for n, s in e["costumes"].items():
                line[(i, n)] = s
    pairs = [(i, c["name"]) for c in chars if not design_of(c) for i in c.get("shots", [])]
    pairs = list(dict.fromkeys(pairs))
    window = {}
    for n in WINDOW_PEOPLE:
        window[n] = sorted({line[(i, n)] for i in range(WINDOW[0], WINDOW[1] + 1) if (i, n) in line})
    dressed = {p for p in pairs if p in line}
    return {"entries": len(cos), "shots_with_a_line": len({i for i, _ in dressed}),
            "person_shot_pairs": len(pairs), "pairs_with_a_line": sum(p in line for p in pairs),
            "characters_dressed": len({n for _, n in line}), "window_lines": window}


def identity_eval(chars: list[dict], design_of) -> dict:
    out = {}
    sentences: dict[str, list[str]] = {}
    for c in chars:
        d = c.get("description", "")
        for s in re.split(r"(?<=\.)\s+", d):
            if len(s) > 25:
                sentences.setdefault(s.strip().lower(), []).append(c["name"])
        out[c["name"]] = {
            "design": design_of(c),
            "banned": [w for w in BANNED if re.search(rf"\b{w}\b", d, flags=re.IGNORECASE)],
            "opens_real": bool(re.match(r"A real (man|woman)", d)),
            "words": len(d.split()),
        }
    shared = {s: n for s, n in sentences.items() if len(n) > 1}
    return {"characters": out, "shared_sentences": shared,
            "persons_not_opening_real": [n for n, v in out.items() if not v["design"] and not v["opens_real"]],
            "with_banned_words": {n: v["banned"] for n, v in out.items() if v["banned"]}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--old", required=True)
    ap.add_argument("--encode", required=True)
    a = ap.parse_args()
    files = ["shots.json", "characters.json", "speakers.json", "voice_map.json", "costumes.json"]
    old_chars = load(manifest.characters_path(a.old))["characters"]
    new_chars = load(manifest.characters_path(a.encode))["characters"]
    out = {
        "bundle_size": {
            "old": bundle(a.old, files + ["scenes.json", "speech_overrides.json"],
                          {"style_prefix.txt": OLD_STYLE.encode()}),
            "new": bundle(a.encode, files),
        },
        "term_counts": {"old": term_counts(a.old), "new": term_counts(a.encode)},
        "speakers": speakers_eval(a.encode, a.old),
        "cast_window": {"old_v2": cast_eval(manifest.characters_path(a.old)),
                        "stage3_only": cast_eval(os.path.join(a.encode, "characters.stage3.json")),
                        "new_after_cast": cast_eval(manifest.characters_path(a.encode))},
        "costumes": {"old": costume_eval(a.old, manifest.is_design),
                     "new": costume_eval(a.encode, manifest.is_design)},
        "identity": {"old": identity_eval(old_chars, manifest.is_design),
                     "new": identity_eval(new_chars, manifest.is_design),
                     "old_keep_name": sorted(c["name"] for c in old_chars if c.get("keep_name")),
                     "new_design": sorted(c["name"] for c in new_chars if c.get("design"))},
        "roster": {"old": sorted(c["name"] for c in old_chars), "new": sorted(c["name"] for c in new_chars)},
    }
    json.dump(out, sys.stdout, indent=1, default=str)


if __name__ == "__main__":
    main()
