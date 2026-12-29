"""Research 0070: stage 4 with and without --scene on films that do not exist, so none can be remembered.

    uv run python docs/research/0070-sw4-v13-speakers/invented.py make OUT_DIR     # four encodes, $0 calls
    uv run python tools/claude_encode.py encode.py stage4 OUT_DIR/N --candidate-pad 2 --without-costumes  # then keep
    uv run python tools/claude_encode.py encode.py stage4 OUT_DIR/N --scene                               # its file
    uv run python docs/research/0070-sw4-v13-speakers/invented.py score OUT_DIR    # reads old.json and scene.json

Claude writes each film with its speakers. Code then damages the cast lists the way sw4_v12's are: two
characters (they speak off screen or on a radio) are recognised in no shot, and 15% of the other sightings are lost.
"""
import json
import os
import random
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "..", "..")]
import manifest  # noqa: E402
from analyse import claude, picks_of, read  # noqa: E402

FILMS = ["a rescue on a frozen lake, run by radio from a hut on the shore",
         "a family restaurant on the night of its last service",
         "a cargo submarine whose crew disagree about a distress call",
         "a small-town council inquiry into a collapsed footbridge, with a police search going on outside"]
LOST = 0.15

WRITE = """Write one continuous 8-minute stretch of an invented film: {film}. It must not resemble any existing film.
Nine speaking characters in several groups and places; the film cuts between them. Exactly two of the nine, who
speak at least 8 lines each, are nearly always heard over a radio, a phone or from off screen. About 45 shots and 70 lines.
The talk is natural: names are spoken only now and then, lines are often short, some speakers say two or
three lines in a row, and some lines are heard over a shot of somebody else.
Shot texts describe people by looks only, never by name or role, as seen by someone who does not know the film.
Output ONLY JSON:
{{"characters": [{{"name": "<snake_case id>", "display_name": "<name>", "voice_only": true|false,
"description": "A real man|woman, <age> years old, <build> build, <hair> hair."}}],
"shots": [{{"setting": "...", "subjects": "...", "action": "...", "visible": ["<id>"],
"lines": [{{"speaker": "<id>", "text": "..."}}]}}]}}"""


def make(out: str) -> None:
    ask = claude(os.path.join(out, "replies"))
    with ThreadPoolExecutor(4) as pool:
        films = list(pool.map(lambda f: ask("You write film scenes as data.", WRITE.format(film=f)), FILMS))
    for n, film in enumerate(films):
        rng, folder = random.Random(n), os.path.join(out, str(n))
        os.makedirs(folder, exist_ok=True)
        unseen = {c["name"] for c in film["characters"] if c["voice_only"]}
        cast = {c["name"]: [] for c in film["characters"]}
        shots, dialog, truth, t = [], [], {}, 0.0
        for k, shot in enumerate(film["shots"]):
            start = t
            for line in shot["lines"]:
                truth[len(dialog)] = line["speaker"]
                dialog.append({"text": line["text"], "start_s": t, "end_s": t + 2.5})
                t += 3.0
            t = max(t, start + 3.0)
            shots.append({"index": k, "start_s": start, "end_s": t,
                          "description": {f: shot[f] for f in ("setting", "subjects", "action")}})
            for name in shot["visible"]:
                if name not in unseen and rng.random() > LOST:
                    cast[name].append(k)
        manifest.save_shots(folder, shots, dialog)
        manifest.write_json_atomic(manifest.characters_path(folder), {"characters": [
            {k: c[k] for k in ("name", "display_name", "description")} | {"shots": cast[c["name"]]}
            for c in film["characters"]]})
        manifest.write_json_atomic(os.path.join(folder, "truth.json"), truth)
        print(n, len(shots), "shots", len(dialog), "lines; never recognised:", len(unseen))


def score(out: str) -> dict:
    from encode import _build_shot_character_map, _candidate_characters_for_line
    groups = {"a candidate for the old step": [], "not a candidate": []}
    for n in range(len(FILMS)):
        folder = os.path.join(out, str(n))
        shots, dialog = manifest.load_shots(folder)
        cast = _build_shot_character_map(read(folder, "characters.json")["characters"])
        old, scene = (picks_of(os.path.join(folder, f"{arm}.json")) for arm in ("old", "scene"))
        for i, true in ((int(k), v) for k, v in read(folder, "truth.json").items()):
            near = true in _candidate_characters_for_line(dialog[i], shots, cast, 2)
            groups["a candidate for the old step" if near else "not a candidate"].append(
                (old.get(i) == true, scene.get(i) == true))
    groups["all"] = sum(groups.values(), [])
    return {g: {"lines": len(x), "old": sum(a for a, _ in x), "scene": sum(b for _, b in x),
                "gained": sum(b and not a for a, b in x), "lost": sum(a and not b for a, b in x)}
            for g, x in groups.items()}


if __name__ == "__main__":
    if sys.argv[1] == "make":
        make(sys.argv[2])
    else:
        report = score(sys.argv[2])
        manifest.write_json_atomic(os.path.join(HERE, "invented.json"), report)
        print(json.dumps(report, indent=1))
