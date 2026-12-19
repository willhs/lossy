"""Research 0049: film_scenes.json + wardrobe.json -> the run's --costume-file.

`wardrobe.json` holds one sentence per outfit, and for each scene (keyed by its first shot)
every person the cast puts in it: an outfit, or null when they are not on screen there (a
cast mistake, so no line). Nothing here calls a model; rerun it after any edit.

    uv run python docs/research/0049-film-wide-costume-lines/build_costumes.py RUN_DIR OUT.json

RUN_DIR holds the run's characters.json. Exits nonzero rather than write a file that leaves a
cast person undecided, dresses a design character, or has a sentence the decoder would alter.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, HERE)

from costume_scenes import all_names, film_cast, load_film_scenes, people_of  # noqa: E402
from keyframes import load_costumes  # noqa: E402
from prompt_format import strip_character_names  # noqa: E402


def build(scenes: list[dict], wardrobe: dict, characters: list[dict]) -> tuple[list[dict], dict]:
    """(the file's scenes, counts). Raises ValueError on any undecided or unusable entry."""
    by_name = {c["name"]: c for c in characters}
    cast, names = film_cast(characters), all_names(characters)
    outfits, decided = wardrobe["outfits"], wardrobe["scenes"]
    for name, per_outfit in outfits.items():
        for key, sentence in per_outfit.items():
            if strip_character_names(sentence, names) != sentence or not sentence.startswith(("He wears", "She wears")):
                raise ValueError(f"{name}/{key}: the decoder would alter this sentence, or it is not a costume line")
    unknown = set(decided) - {str(s["first_shot"]) for s in scenes}
    if unknown:
        raise ValueError(f"wardrobe scenes that are no film scene: {sorted(unknown, key=int)}")
    out, counts = [], {"person_shots": 0, "dressed": 0, "not_on_screen": 0, "not_on_screen_entries": 0}
    for scene in scenes:
        first, last = scene["first_shot"], scene["last_shot"]
        indices = list(range(first, last + 1))
        people = people_of(indices, cast, by_name)
        picks = decided.get(str(first), {})
        if set(picks) != set(people):
            raise ValueError(f"scene {first}-{last}: undecided {sorted(set(people) - set(picks))}, "
                             f"not in its cast {sorted(set(picks) - set(people))}")
        for name in people:
            shots = sum(name in cast.get(i, []) for i in indices)
            counts["person_shots"] += shots
            if picks[name] is None:
                counts["not_on_screen"] += shots
                counts["not_on_screen_entries"] += 1
            else:
                counts["dressed"] += shots
        costumes = {n: outfits[n][picks[n]] for n in people if picks[n] is not None}
        if costumes:
            out.append({"first_shot": first, "last_shot": last, "label": scene["label"], "costumes": costumes})
    return out, counts


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run_dir")
    ap.add_argument("out")
    a = ap.parse_args()
    with open(os.path.join(a.run_dir, "characters.json")) as f:
        characters = json.load(f)["characters"]
    with open(os.path.join(HERE, "wardrobe.json")) as f:
        wardrobe = json.load(f)
    try:
        scenes, counts = build(load_film_scenes(os.path.join(HERE, "film_scenes.json")), wardrobe, characters)
    except (KeyError, ValueError) as e:
        sys.exit(f"Error: {e!r}")
    with open(a.out, "w") as f:
        f.write('{"scenes": [\n' + ",\n".join(" " + json.dumps(s) for s in scenes) + "\n]}\n")
    load_costumes(a.out, {c["name"]: c for c in characters})   # the decoder's own checks

    worn: dict[str, set] = {}
    for scene in scenes:
        for name, sentence in scene["costumes"].items():
            worn.setdefault(name, set()).add(sentence)
    changes = {n: len(s) for n, s in sorted(worn.items()) if len(s) > 1}
    print(f"{len(scenes)} scenes with costume lines, {len(worn)} characters -> {a.out}")
    print(f"Person-shots: {counts['dressed']} of {counts['person_shots']} get a line; "
          f"{counts['not_on_screen']} are cast mistakes ({counts['not_on_screen_entries']} scene entries)")
    print("Characters with costume changes (distinct outfits):",
          ", ".join(f"{n} {k}" for n, k in changes.items()))


if __name__ == "__main__":
    main()
