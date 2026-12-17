"""Encode stages that replace hand-made decoder inputs (ADR 0011, research 0050).

Each stage reads the encode dir (shots.json, keyframes/, characters.json) and writes a
file the decoder reads, with no hand edits in between:

- ``identity``  -- each character's photographic identity block and its ``design`` flag,
  from keyframes of shots it is alone in (replaces regen_identity.py + hand fixes + keep_name).
- ``costumes``  -- the film's scenes from shot text, then one costume sentence per person
  per outfit from the scene's keyframes (replaces research 0049's agent-drawn file).
- ``style``     -- one style line from keyframes sampled across the film, stored as
  shots.json ``style_prefix`` (replaces the typed --style-prefix).
- ``namefree``  -- the decoder bundle: every proper noun rewritten as a generic visual
  description, characters renamed to neutral ids (p01.., d01..). The encode dir keeps its
  names; only the bundle goes to the decoder.

0021's rule holds throughout: the model sees characters as anonymous ids with their
appearance, never a name, when it is asked what is on screen.

Gemini clients come from ``config.gemini_client`` at call time, so a runner can wrap it
(research 0050's ``run_encode.py`` caps and books every call).
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import config
import manifest
from prompt_format import strip_character_names

CALL_ATTEMPTS = 3
RETRY_WAIT_S = 20


class Refused(Exception):
    """Gemini returned no text: a blocked request. Asking again gives the same answer."""


def _client():
    return config.gemini_client(600_000)


def _ask(client, parts: list, system: str, temperature: float = 0.0) -> dict:
    """One JSON call, retried on transient errors; raises Refused on an empty reply."""
    from google.genai import types

    contents = [types.Content(role="user", parts=[
        types.Part.from_text(text=p) if isinstance(p, str) else p for p in parts])]
    cfg = types.GenerateContentConfig(system_instruction=system, temperature=temperature,
                                      response_mime_type="application/json", max_output_tokens=65536)
    for attempt in range(1, CALL_ATTEMPTS + 1):
        try:
            response = client.models.generate_content(model=config.ENCODE_MODEL, contents=contents, config=cfg)
            try:
                text = response.text or ""
            except Exception:
                text = ""
            if not text.strip():
                raise Refused("empty reply")
            return json.loads(text)
        except Refused:
            raise
        except Exception as e:
            if attempt == CALL_ATTEMPTS:
                raise
            print(f"    call failed ({type(e).__name__}: {str(e)[:120]}); retry in {RETRY_WAIT_S * attempt}s",
                  flush=True)
            time.sleep(RETRY_WAIT_S * attempt)
    raise AssertionError("unreachable")


def _image(path: str):
    from google.genai import types

    with open(path, "rb") as f:
        return types.Part.from_bytes(data=f.read(), mime_type="image/jpeg")


def spread(items: list, limit: int) -> list:
    """Up to ``limit`` items evenly spread through ``items``, in order."""
    if len(items) <= limit:
        return list(items)
    step = len(items) / limit
    return [items[int(step * k + step / 2)] for k in range(limit)]


def _scenes_by_index(src: str) -> dict:
    path = os.path.join(src, "manifest.json")
    if not os.path.exists(path):
        return {}
    with open(path) as f:
        return {s["index"]: s for s in json.load(f).get("scenes", [])}


def _load_characters(src: str) -> dict:
    with open(manifest.characters_path(src)) as f:
        return json.load(f)


def film_cast(characters: list[dict]) -> dict[int, list[str]]:
    """shot index -> names of every character listing it."""
    cast: dict[int, list[str]] = {}
    for c in characters:
        for i in c.get("shots", []):
            cast.setdefault(i, []).append(c["name"])
    return cast


def registry_names(characters: list[dict]) -> set[str]:
    """Every name form the registry knows (key, display name, its words), for stripping."""
    names: set[str] = set()
    for c in characters:
        names.add(c["name"])
        if c.get("display_name"):
            names.add(c["display_name"])
            names.update(p for p in re.split(r"[\s/]+", c["display_name"]) if len(p) > 2)
    return names


# ---------------------------------------------------------------------------
# identity: photographic identity block + design flag, from keyframes
# ---------------------------------------------------------------------------

def identity_system_prompt() -> str:
    from encode import IDENTITY_DESCRIPTION_SPEC

    return (
        "You write the canonical look of one character of a film, for a text-to-image model.\n\n"
        "You get frames from shots this character is believed to be in (alone, as far as is known), "
        "each labelled with the shot's own text, and an earlier text-only description that may be "
        "wrong. Look at the frames: the description must match what they show.\n\n"
        "Return JSON {\"kind\": \"person\" | \"design\", \"description\": \"...\"}.\n"
        "- kind is \"person\" when the character is a human whose bare face is visible and is how "
        "you would recognise them. It is \"design\" when no human face is seen: a masked, helmeted "
        "or fully armoured figure, a robot or droid, or a non-human creature, so that the costume, "
        "shell or body IS the look.\n"
        f"- description: {IDENTITY_DESCRIPTION_SPEC}\n"
        "- Never name the character, the actor or the film. Describe only.\n"
        "- If one character recurs in every frame, describe that one; ignore anyone who appears "
        "only in some frames.\n"
        "Output ONLY valid JSON."
    )


IDENTITY_SHOTS, IDENTITY_FRAMES_PER_SHOT = 6, 2
CLOSE_SHOT_TYPES = ("close-up", "medium close-up", "medium")


def identity_shots(name: str, cast: dict[int, list[str]], shots_by_index: dict, limit: int) -> list[int]:
    """The character's shots to show: alone in the cast first, closer framings first, spread."""
    own = sorted(i for i, names in cast.items() if name in names)
    solo = [i for i in own if len(cast[i]) == 1]
    pool = solo if len(solo) >= limit else own

    def close(i):
        st = ((shots_by_index.get(i) or {}).get("description") or {}).get("shot_type", "")
        return st in CLOSE_SHOT_TYPES

    near = [i for i in pool if close(i)]
    chosen = near if len(near) >= limit else pool
    return spread(chosen, limit)


def run_identity(args) -> None:
    from encode import shot_keyframes

    src = args.output_dir
    data = _load_characters(src)
    chars = data["characters"]
    shots, _ = manifest.load_shots(src)
    shots_by_index = {s["index"]: s for s in shots}
    scenes = _scenes_by_index(src)
    cast = film_cast(chars)
    names = registry_names(chars)
    log_path = os.path.join(src, "identity_pass.json")
    log = json.load(open(log_path)) if os.path.exists(log_path) else {"model": config.ENCODE_MODEL, "characters": {}}
    client = _client()
    system = identity_system_prompt()

    def ask(char: dict) -> dict:
        picked = identity_shots(char["name"], cast, shots_by_index, IDENTITY_SHOTS)
        frames = [(i, p) for i in picked
                  for p in shot_keyframes(src, scenes, i, IDENTITY_FRAMES_PER_SHOT)]
        earlier = strip_character_names(char.get("description", ""), names)
        while True:
            parts: list = [f"Earlier text-only description (may be wrong): {earlier or '(none)'}"]
            for i, path in frames:
                subj = ((shots_by_index.get(i) or {}).get("description") or {}).get("subjects", "")
                parts += [f"Shot {i}: {strip_character_names(str(subj), names)}", _image(path)]
            try:
                answer = _ask(client, parts, system)
                return {"shots": [i for i, _ in frames], **answer}
            except Refused:
                if not frames:
                    return {"shots": [], "refused": True}
                frames = frames[: len(frames) // 2]   # fewer frames; at 0, text only

    todo = [c for c in chars if c["name"] not in log["characters"]]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for char, answer in zip(todo, pool.map(ask, todo)):
            log["characters"][char["name"]] = answer
            manifest.write_json_atomic(log_path, log)
            print(f"  {char['name']}: {answer.get('kind')} ({len(answer.get('shots', []))} frames)", flush=True)

    for char in chars:
        answer = log["characters"].get(char["name"], {})
        desc = (answer.get("description") or "").strip()
        if desc:
            char["description"] = desc
        char["design"] = answer.get("kind") == "design"
        char.pop("keep_name", None)
    manifest.write_json_atomic(manifest.characters_path(src), data)
    print(f"Identity: {sum(c['design'] for c in chars)} design, "
          f"{sum(not c['design'] for c in chars)} person -> {manifest.characters_path(src)}")


# ---------------------------------------------------------------------------
# costumes: film scenes from shot text, outfits from keyframes
# ---------------------------------------------------------------------------

SCENE_SYSTEM = """You split a film's shots into scenes for a costume department.

You get consecutive shots, each with its number, its setting and who/what is in it. A new scene starts at a shot where the place changes (a cut to another location) or where time clearly jumps. A cut back and forth inside one conversation or action is the same scene.

Return JSON {"starts": [shot numbers where a new scene begins]}. The first shot given always starts a scene. Output ONLY valid JSON."""

COSTUME_SYSTEM = """You are the costume supervisor writing continuity notes for one scene of a film.

You get a list of people, each with an id (P1, P2, ...) and a description of their face and build, then frames from shots of the scene. Each frame's label gives the shot number, the ids believed to be in that shot (this list can be wrong) and a short text about the shot (the text can be wrong about colours).

For each id, say what that person is WEARING on screen in this scene.

Rules:
- Only what you can see in these frames. Refer to people by id only.
- "wears" is one plain sentence starting "He wears" or "She wears": garments from top to bottom with their colours, as far down as the frames show. Include a belt, vest, hood, cloak, armour or headgear that is visibly worn. Never mention what you cannot see. No face, hair, pose, action or location. No names of people, places or things.
- Judge colour as the garment's own colour, not the tint of the light: compare it with the best-lit frame. Tell apart white, cream, tan and grey.
- If a person's clothes change during the scene, give one entry per outfit, with the first and last shot number of each.
- A person you cannot find in any frame gets "visible": false.

Return JSON: {"people": [{"id": "P1", "visible": true, "outfits": [{"first_shot": 1, "last_shot": 2, "wears": "He wears ..."}]}]} with one entry for every id given. Output ONLY valid JSON."""

SCENE_BATCH = 150
MAX_SCENE_SHOTS = 60
COSTUME_FRAMES, COSTUME_SHOTS_PER_PERSON = 24, 8
MIN_SPLIT = 3


def scene_ranges(starts: set[int], indices: list[int], max_len: int = MAX_SCENE_SHOTS) -> list[tuple[int, int]]:
    """Contiguous (first, last) shot ranges covering ``indices``, cut at ``starts`` and every
    ``max_len`` shots."""
    out: list[tuple[int, int]] = []
    first = prev = None
    count = 0
    for i in indices:
        if first is None:
            first, count = i, 0
        elif i in starts or count >= max_len:
            out.append((first, prev))
            first, count = i, 0
        prev = i
        count += 1
    if first is not None:
        out.append((first, prev))
    return out


def find_scenes(client, shots: list[dict], names: set[str]) -> list[tuple[int, int]]:
    indices = [s["index"] for s in shots]
    starts: set[int] = set()
    for b in range(0, len(shots), SCENE_BATCH):
        batch = shots[b: b + SCENE_BATCH]
        lines = []
        for s in batch:
            d = s.get("description") or {}
            text = f"Shot {s['index']}: setting: {d.get('setting', '')} | in shot: {d.get('subjects', '')}"
            lines.append(strip_character_names(text, names))
        try:
            got = _ask(client, ["\n".join(lines)], SCENE_SYSTEM).get("starts", [])
        except Refused:
            got = []
        asked = {s["index"] for s in batch}
        starts.update(int(x) for x in got if str(x).lstrip("-").isdigit() and int(x) in asked)
        print(f"  scenes: shots {batch[0]['index']}-{batch[-1]['index']}: {len(got)} starts", flush=True)
    return scene_ranges(starts, indices)


def people_of(indices: list[int], cast: dict[int, list[str]], by_name: dict) -> list[str]:
    """The people (never design characters) cast in any of these shots, most shots first."""
    count: dict[str, int] = {}
    for i in indices:
        for name in cast.get(i, []):
            if not manifest.is_design(by_name[name]):
                count[name] = count.get(name, 0) + 1
    return sorted(count, key=lambda n: (-count[n], n))


def per_shot_lines(first: int, last: int, cast: dict[int, list[str]],
                   outfits: dict[str, list[dict]]) -> list[dict]:
    """A scene's outfit answers -> costume-file entries (run-length merged by identical lines).

    A person gets a line on each shot of the scene they are cast in: the outfit whose range
    holds the shot, else the nearest outfit. Entries cover only shots with at least one line.
    """
    def pick(entries: list[dict], shot: int) -> str | None:
        good = [e for e in entries if isinstance(e.get("wears"), str)
                and e["wears"].strip().startswith(("He wears", "She wears"))]
        if not good:
            return None

        def distance(e):
            try:
                a, b = int(e.get("first_shot", first)), int(e.get("last_shot", last))
            except (TypeError, ValueError):
                a, b = first, last
            return 0 if a <= shot <= b else min(abs(shot - a), abs(shot - b))

        return min(good, key=distance)["wears"].strip()

    out: list[dict] = []
    for shot in range(first, last + 1):
        lines = {}
        for name, entries in outfits.items():
            if name in cast.get(shot, []):
                line = pick(entries, shot)
                if line:
                    lines[name] = line
        if out and out[-1]["costumes"] == lines and out[-1]["last_shot"] == shot - 1:
            out[-1]["last_shot"] = shot
        elif lines:
            out.append({"first_shot": shot, "last_shot": shot, "costumes": lines})
    return out


def run_costumes(args) -> None:
    from encode import shot_keyframes

    src = args.output_dir
    chars = _load_characters(src)["characters"]
    by_name = {c["name"]: c for c in chars}
    if not any("design" in c for c in chars):
        sys.exit("Error: characters.json has no design flags; run `encode.py identity` first.")
    names = registry_names(chars)
    cast = film_cast(chars)
    shots, _ = manifest.load_shots(src)
    subjects = {s["index"]: str((s.get("description") or {}).get("subjects", "")) for s in shots}
    scenes_idx = _scenes_by_index(src)
    log_path = os.path.join(src, "costume_pass.json")
    log = json.load(open(log_path)) if os.path.exists(log_path) else {"model": config.ENCODE_MODEL}
    client = _client()

    if "scenes" not in log:
        log["scenes"] = [list(r) for r in find_scenes(client, shots, names)]
        log["reads"] = {}
        manifest.write_json_atomic(log_path, log)
    print(f"  {len(log['scenes'])} scenes", flush=True)

    def frames_for(indices: list[int], people: list[str]) -> list[tuple[int, str]]:
        chosen: set[int] = set()
        for name in people:
            own = [i for i in indices if name in cast.get(i, [])]
            solo = [i for i in own if len(set(cast[i]) & set(people)) == 1]
            pool = solo if len(solo) >= COSTUME_SHOTS_PER_PERSON else own
            chosen.update(spread(pool, COSTUME_SHOTS_PER_PERSON))
        out = []
        for i in spread(sorted(chosen), COSTUME_FRAMES):
            files = shot_keyframes(src, scenes_idx, i, 8)
            if files:
                out.append((i, files[len(files) // 2]))
        return out

    def read(scene: list[int]) -> dict:
        first, last = scene
        indices = [i for i in sorted(subjects) if first <= i <= last]
        people = people_of(indices, cast, by_name)
        if not people:
            return {"people": {}}
        ids = {f"P{n + 1}": name for n, name in enumerate(people)}
        back = {v: k for k, v in ids.items()}
        header = "People:\n" + "\n".join(
            f"- {pid}: {strip_character_names(by_name[n]['description'], names)}" for pid, n in ids.items())

        def ask(frames):
            parts: list = [header]
            for i, path in frames:
                here = ", ".join(back[n] for n in cast.get(i, []) if n in back) or "none"
                parts += [f"Shot {i} (ids: {here}): {strip_character_names(subjects[i], names)}", _image(path)]
            try:
                return _ask(client, parts, COSTUME_SYSTEM).get("people", []), []
            except (Refused, ValueError):
                if len(frames) <= MIN_SPLIT:
                    return [], [i for i, _ in frames]
            half = len(frames) // 2
            a, b = ask(frames[:half]), ask(frames[half:])
            return a[0] + b[0], a[1] + b[1]

        frames = frames_for(indices, people)
        answer, unread = ask(frames) if frames else ([], [])
        record = {"people": {n: [] for n in people}, "frames": [i for i, _ in frames], "unread": unread}
        for p in answer:
            name = ids.get(str(p.get("id", "")).strip())
            if name and p.get("visible", True):
                record["people"][name] += p.get("outfits", []) or []
        return record

    todo = [s for s in log["scenes"] if str(s[0]) not in log["reads"]]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for scene, record in zip(todo, pool.map(read, todo)):
            log["reads"][str(scene[0])] = record
            manifest.write_json_atomic(log_path, log)
            seen = sum(bool(v) for v in record["people"].values())
            print(f"  shots {scene[0]}-{scene[1]}: {seen}/{len(record['people'])} people dressed", flush=True)

    entries: list[dict] = []
    for first, last in log["scenes"]:
        record = log["reads"].get(str(first), {"people": {}})
        entries += per_shot_lines(first, last, cast, record["people"])
    out = {"scenes": entries}
    path = os.path.join(src, "costumes.json")
    manifest.write_json_atomic(path, out)
    from keyframes import load_costumes
    load_costumes(path, by_name)   # the decoder's own checks
    dressed = sum(e["last_shot"] - e["first_shot"] + 1 for e in entries)
    print(f"Costumes: {len(entries)} entries over {dressed} shots -> {path}")


# ---------------------------------------------------------------------------
# style: one look line for the whole film
# ---------------------------------------------------------------------------

STYLE_SYSTEM = """You see frames sampled evenly across one film. Write the one sentence a video generation model will read before every shot so that its footage matches this film's look.

Say whether it is live-action or animation, whether it shows real actors and physical sets, the era of filmmaking it looks like, and the film stock or format with its visible grain, colour and contrast. Do not name the film, anyone in it, any place or any thing; do not describe the story or a particular shot.

Return JSON {"style": "..."}. Output ONLY valid JSON."""

STYLE_FRAMES = 16


def run_style(args) -> None:
    from encode import shot_keyframes

    src = args.output_dir
    shots, _ = manifest.load_shots(src)
    scenes = _scenes_by_index(src)
    margin = len(shots) // 20      # skip titles and credits
    frames = []
    for s in spread(shots[margin: len(shots) - margin], STYLE_FRAMES):
        files = shot_keyframes(src, scenes, s["index"], 8)
        if files:
            frames.append(_image(files[len(files) // 2]))
    style = _ask(_client(), ["Frames:", *frames], STYLE_SYSTEM)["style"].strip()
    path = manifest.shots_path(src)
    with open(path) as f:
        raw = json.load(f)
    raw["style_prefix"] = style
    manifest.write_json_atomic(path, raw)
    print(f"Style: {style}")


# ---------------------------------------------------------------------------
# namefree: the decoder bundle, with no proper nouns
# ---------------------------------------------------------------------------

NAMEFREE_SYSTEM = """You remove proper nouns from descriptions of a film's shots, so that a video model draws only what the words describe and cannot recall the film.

You get a list of known characters with a short description of their look, then numbered text entries.

In every entry, replace each of these with a plain visual description of what it is:
- names of people or characters (also nicknames, titles used as names, and parts of names), and actors' names;
- the film's title or franchise;
- names of places, planets, ships, vehicles, organisations, ranks used as names, species, droid or robot models, weapons and devices;
- words invented for this fiction (a coined name for a weapon, creature, soldier or machine), even when written in lower case.
Use the known character's look for a named character (e.g. "a young man with light blond hair"). For anything else, describe how it looks if the entry says, otherwise use a common noun (a man, a starship, a laser sword, a desert planet, a space station, an armoured soldier).

Keep everything else exactly as written: same sentences, same order, same details. Do not shorten or reword anything that is not a name. Keep the grammar correct.

Return JSON {"changed": [{"id": "...", "text": "..."}]} listing ONLY the entries you changed, each with its full new text. Output ONLY valid JSON."""

NAMEFREE_BATCH_CHARS = 40_000


@dataclass(frozen=True)
class TextUnit:
    """One string of the bundle that may hold a name: where it lives and what it says."""

    uid: str
    text: str


def neutral_ids(characters: list[dict]) -> dict[str, str]:
    """Registry name -> neutral id: p01.. for people, d01.. for designs, most shots first.

    The id is never a prompt; it only joins characters.json to the shot map, speakers,
    voices and costumes, so it carries nothing but its kind.
    """
    order = sorted(characters, key=lambda c: (-len(c.get("shots", [])), c["name"]))
    out, n = {}, {"p": 0, "d": 0}
    for c in order:
        k = "d" if manifest.is_design(c) else "p"
        n[k] += 1
        out[c["name"]] = f"{k}{n[k]:02d}"
    return out


def text_units(shots: list[dict], characters: list[dict], costumes: dict | None) -> list[TextUnit]:
    """Every string the decoder may put in a prompt. Dialog is not one: it is spoken, not drawn."""
    units = []
    for s in shots:
        for k, v in (s.get("description") or {}).items():
            if isinstance(v, str) and v.strip():
                units.append(TextUnit(f"s{s['index']}.{k}", v))
        for j, seg in enumerate(s.get("temporal_segments") or []):
            for k, v in (seg.get("description") or seg if isinstance(seg, dict) else {}).items():
                if isinstance(v, str) and v.strip() and k not in ("start_s", "end_s"):
                    units.append(TextUnit(f"s{s['index']}.t{j}.{k}", v))
    for c in characters:
        units.append(TextUnit(f"c.{c['name']}", c.get("description", "")))
    for e, entry in enumerate((costumes or {}).get("scenes", [])):
        for name, line in entry.get("costumes", {}).items():
            units.append(TextUnit(f"k{e}.{name}", line))
    return units


def batches(units: list[TextUnit], max_chars: int = NAMEFREE_BATCH_CHARS) -> list[list[TextUnit]]:
    out, cur, size = [], [], 0
    for u in units:
        if cur and size + len(u.text) > max_chars:
            out.append(cur)
            cur, size = [], 0
        cur.append(u)
        size += len(u.text)
    if cur:
        out.append(cur)
    return out


def residual_names(text: str, names: set[str]) -> list[str]:
    """Registry name forms still in ``text`` (whole words, any case)."""
    return [n for n in sorted(names, key=len, reverse=True)
            if re.search(rf"(?<![\w-]){re.escape(n)}(?![\w-])", text, flags=re.IGNORECASE)]


def _seg_desc(seg: dict) -> dict:
    return seg.get("description") if isinstance(seg.get("description"), dict) else seg


def apply_rewrites(shots: list[dict], characters: list[dict], costumes: dict | None,
                   rewrites: dict[str, str]) -> None:
    """Write ``rewrites`` (uid -> text) back into the structures, in place."""
    by_index = {s["index"]: s for s in shots}
    by_name = {c["name"]: c for c in characters}
    for uid, text in rewrites.items():
        head, _, field = uid.partition(".")
        if head.startswith("s"):
            shot = by_index[int(head[1:])]
            if field.startswith("t") and "." in field:
                j, _, key = field.partition(".")
                _seg_desc(shot["temporal_segments"][int(j[1:])])[key] = text
            else:
                shot["description"][field] = text
        elif head == "c":
            by_name[field]["description"] = text
        elif head.startswith("k"):
            costumes["scenes"][int(head[1:])]["costumes"][field] = text


def rename_bundle(characters: list[dict], speakers: dict | None, voice_map: dict | None,
                  costumes: dict | None, ids: dict[str, str]):
    """Characters, speakers, voices and costumes keyed by neutral ids; names dropped."""
    chars = [{"name": ids[c["name"]], "description": c.get("description", ""),
              "design": manifest.is_design(c), "shots": sorted(c.get("shots", []))}
             for c in characters]
    chars.sort(key=lambda c: c["name"])
    spk = None
    if speakers is not None:
        spk = {k: v for k, v in speakers.items() if k != "assignments"}
        spk["assignments"] = {
            idx: {**a, "character": ids.get(a.get("character"), a.get("character"))}
            for idx, a in speakers.get("assignments", {}).items()}
        unknown = {a["character"] for a in spk["assignments"].values()} - set(ids.values()) - {"narrator", None}
        if unknown:
            raise ValueError(f"speakers.json names characters not in the registry: {sorted(unknown)}")
    vm = None if voice_map is None else {ids.get(k, k): v for k, v in voice_map.items()}
    cos = None
    if costumes is not None:
        cos = {"scenes": [{**e, "costumes": {ids[n]: line for n, line in e["costumes"].items()}}
                          for e in costumes.get("scenes", [])]}
    return chars, spk, vm, cos


def run_namefree(args) -> None:
    src, out = args.output_dir, args.out
    if os.path.abspath(src) == os.path.abspath(out):
        sys.exit("Error: --out must differ from the encode dir (it keeps the names).")
    with open(manifest.shots_path(src)) as f:
        raw = json.load(f)
    shots = raw["shots"]
    data = _load_characters(src)
    chars = data["characters"]
    if not all("design" in c for c in chars):
        sys.exit("Error: characters.json has no design flags; run `encode.py identity` first.")
    names = registry_names(chars)

    def load_opt(name):
        p = os.path.join(src, name)
        return json.load(open(p)) if os.path.exists(p) else None

    speakers, costumes = load_opt("speakers.json"), load_opt("costumes.json")
    units = text_units(shots, chars, costumes)
    log_path = os.path.join(src, "namefree_pass.json")
    log = json.load(open(log_path)) if os.path.exists(log_path) else {"model": config.ENCODE_MODEL, "done": [], "changed": {}}
    done = set(log["done"])
    glossary = "Known characters:\n" + "\n".join(
        f"- {c.get('display_name') or c['name']}: {strip_character_names(c.get('description', ''), names)[:200]}"
        for c in chars)
    client = _client()

    def rewrite(batch: list[TextUnit]) -> tuple[list[str], dict[str, str]]:
        body = "\n".join(json.dumps({"id": u.uid, "text": u.text}) for u in batch)
        try:
            got = _ask(client, [glossary, "Entries:\n" + body], NAMEFREE_SYSTEM).get("changed", [])
        except Refused:
            if len(batch) == 1:
                return [batch[0].uid], {}
            half = len(batch) // 2
            a, b = rewrite(batch[:half]), rewrite(batch[half:])
            return a[0] + b[0], {**a[1], **b[1]}
        asked = {u.uid for u in batch}
        changed = {str(g.get("id")): g.get("text") for g in got
                   if str(g.get("id")) in asked and isinstance(g.get("text"), str) and g["text"].strip()}
        return [u.uid for u in batch], changed

    todo = [b for b in batches([u for u in units if u.uid not in done])]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for n, (asked, changed) in enumerate(pool.map(rewrite, todo), 1):
            log["done"] += asked
            log["changed"].update(changed)
            manifest.write_json_atomic(log_path, log)
            print(f"  batch {n}/{len(todo)}: {len(changed)}/{len(asked)} changed", flush=True)

    # Residual check: a registry name the rewrite left in gets one stricter ask, then the
    # decoder's regex strip as the floor. Nothing with a registry name reaches the bundle.
    current = {u.uid: log["changed"].get(u.uid, u.text) for u in units}
    left = [TextUnit(uid, t) for uid, t in current.items() if residual_names(t, names)]
    if left and "residual" not in log:
        retry = {}
        for b in batches(left, 8_000):
            retry.update(rewrite(b)[1])
        log["residual"] = {"asked": [u.uid for u in left], "changed": retry}
        manifest.write_json_atomic(log_path, log)
    for uid, t in (log.get("residual") or {}).get("changed", {}).items():
        current[uid] = t
    floor = {uid: strip_character_names(t, names) for uid, t in current.items() if residual_names(t, names)}
    current.update(floor)
    original = {u.uid: u.text for u in units}
    rewrites = {uid: t for uid, t in current.items() if t != original[uid]}
    apply_rewrites(shots, chars, costumes, rewrites)

    ids = neutral_ids(chars)
    voice_map = load_opt("voice_map.json") if args.keep_voice_map else None
    chars_out, spk_out, vm_out, cos_out = rename_bundle(chars, speakers, voice_map, costumes, ids)
    os.makedirs(out, exist_ok=True)
    bundle = {k: v for k, v in raw.items() if k != "shots"}
    bundle["shots"] = shots
    manifest.write_json_atomic(manifest.shots_path(out), bundle)
    manifest.write_json_atomic(manifest.characters_path(out), {"characters": chars_out})
    if spk_out is not None:
        manifest.write_json_atomic(manifest.speakers_path(out), spk_out)
    if vm_out is not None:
        manifest.write_json_atomic(manifest.voice_map_path(out), vm_out)
    if cos_out is not None:
        manifest.write_json_atomic(os.path.join(out, "costumes.json"), cos_out)
    # The encoder-side key from neutral ids back to names: stays in the encode dir.
    manifest.write_json_atomic(os.path.join(src, "namefree_ids.json"), ids)
    print(f"Name-free bundle -> {out}: {len(rewrites)} texts rewritten "
          f"({len(floor)} by the regex floor), {len(chars_out)} characters as neutral ids")
