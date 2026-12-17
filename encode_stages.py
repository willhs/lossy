"""Encode stages that replace hand-made decoder inputs (ADR 0011, research 0050).

Each stage reads the encode dir (shots.json, keyframes/, characters.json) and writes a
file the decoder reads, with no hand edits in between:

- ``identity``  -- each character's photographic identity block and its ``design`` flag,
  from keyframes of shots it is alone in (replaces regen_identity.py + hand fixes + keep_name).
- ``costumes``  -- the film's scenes from shot text, then one costume sentence per person
  per outfit from the scene's keyframes (replaces research 0049's agent-drawn file).
- ``style``     -- one style line from keyframes sampled across the film, stored as
  shots.json ``style_prefix`` (replaces the typed --style-prefix).

The stages' outputs go to the decoder as written. Names the describe pass wrote stay (Will,
17 Dec: no post-hoc name strip; model familiarity with a famous film is a known limitation).
When the model is asked what is *on screen* (costumes), it sees characters as anonymous ids
with their appearance (0021), so the answer rests on the frames.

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

import config
import manifest
from prompt_format import strip_character_names

CALL_ATTEMPTS = 3
PRE_CAST = "characters.pre_cast.json"   # `encode.py cast` keeps stage 3's registry here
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
        "shell or body IS the look. Decide by the majority of the frames: if in most frames the "
        "figure's face is covered (helmet, mask, armour) it is \"design\", and you describe that "
        "covered look, even if one frame shows someone with the helmet off.\n"
        f"- description: {IDENTITY_DESCRIPTION_SPEC}\n"
        "- The shot list can be wrong. Describe the character who recurs across most of the "
        "frames and matches the earlier description; ignore anyone seen in only a few frames.\n"
        "Output ONLY valid JSON."
    )


IDENTITY_SHOTS, IDENTITY_FRAMES_PER_SHOT = 8, 2

KIND_SYSTEM = """You get numbered frames from shots believed to show one character of a film (the shot list can be wrong), and an earlier description of that character.

For each frame, find the figure that best fits the description and say whether its face is covered: true for a helmet visor, mask or full armour hiding the face, or a robot, droid or creature with no human face; false when a human face is visible, including under an open-face helmet, a hood or a hat. If no figure fits, judge the most prominent figure.

Return JSON {"frames": [{"frame": 1, "covered": true}, ...]} with one entry per frame, in order. Output ONLY valid JSON."""
CLOSE_SHOT_TYPES = ("close-up", "medium close-up", "medium")


def identity_shots(name: str, cast: dict[int, list[str]], shots_by_index: dict, limit: int,
                   text_cast: dict[int, list[str]] | None = None) -> list[int]:
    """The character's shots to show, spread through the film.

    Most trusted first: shots where the frame-based cast pass and stage 3's text-based
    lists agree the character is there (two independent reads; on SW4 the cast pass
    alone put a minor character on others' shots), then shots it is alone in, then the
    rest. Closer framings are preferred within that pool.
    """
    own = sorted(i for i, names in cast.items() if name in names)
    agree = [i for i in own if text_cast is None or name in text_cast.get(i, [])]
    pools = [[i for i in agree if len(cast[i]) == 1], agree,
             [i for i in own if len(cast[i]) == 1], own]
    pool = next((p for p in pools if len(p) >= limit), agree or own)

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
    pre = os.path.join(src, PRE_CAST)
    text_cast = film_cast(json.load(open(pre))["characters"]) if os.path.exists(pre) else None
    log_path = os.path.join(src, "identity_pass.json")
    log = json.load(open(log_path)) if os.path.exists(log_path) else {"model": config.ENCODE_MODEL, "characters": {}}
    client = _client()
    system = identity_system_prompt()

    def frame_parts(frames: list) -> list:
        parts: list = []
        for k, (i, path) in enumerate(frames, 1):
            subj = ((shots_by_index.get(i) or {}).get("description") or {}).get("subjects", "")
            parts += [f"Frame {k} (shot {i}): {strip_character_names(str(subj), names)}", _image(path)]
        return parts

    def asked(build, system_prompt: str, frames: list):
        """(answer dict or None, the frames it was asked with): fewer frames on a refusal."""
        while True:
            try:
                answer = _ask(client, build(frames), system_prompt)
                if isinstance(answer, list):   # the model sometimes wraps the object in a list
                    answer = next((a for a in answer if isinstance(a, dict)), {})
                return answer, frames
            except Refused:
                if not frames:
                    return None, []
                frames = frames[: len(frames) // 2]   # fewer frames; at 0, text only

    def ask(char: dict) -> dict:
        picked = identity_shots(char["name"], cast, shots_by_index, IDENTITY_SHOTS, text_cast)
        frames = [(i, p) for i in picked
                  for p in shot_keyframes(src, scenes, i, IDENTITY_FRAMES_PER_SHOT)]
        earlier = f"Earlier text-only description (may be wrong): {strip_character_names(char.get('description', ''), names) or '(none)'}"
        # 1. Kind by majority of frames, counted here: asked as one free choice, the model
        # followed the single bare face among armoured frames (SW4's armoured soldiers).
        votes_answer, frames = asked(lambda f: [earlier, *frame_parts(f)], KIND_SYSTEM, frames)
        votes = [bool(v.get("covered")) for v in (votes_answer or {}).get("frames", []) if isinstance(v, dict)]
        design = sum(votes) * 2 > len(votes) if votes else None
        keep = ([f for f, v in zip(frames, votes) if v == design]
                if votes and len(votes) == len(frames) else frames)
        # 2. The block, from the frames that agree with the majority.
        told = ([] if design is None else
                [f"This character is a {'design (face covered, machine or creature)' if design else 'person (bare human face)'}."])
        answer, used = asked(lambda f: [earlier, *told, *frame_parts(f)], system, keep or frames)
        answer = answer or {}
        kind = answer.get("kind") if design is None else ("design" if design else "person")
        return {"shots": [i for i, _ in used], "votes": votes, "kind": kind,
                "description": answer.get("description"), "refused": not answer}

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

You get consecutive shots, each with its number, its setting and who/what is in it. A new scene starts at a shot where the place changes (a cut to another location) or where time clearly jumps. A cut back and forth inside one conversation or action is the same scene, and so is a change of camera angle or of who is in frame in the same place. Most scenes run 10 to 80 shots; a film has dozens of scenes, not hundreds.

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
MIN_SCENE_SHOTS = 12   # bounds the calls: on SW4 the model marked up to 148 starts in 150 shots
COSTUME_FRAMES, COSTUME_SHOTS_PER_PERSON = 24, 8
MIN_SPLIT = 3


def scene_ranges(starts: set[int], indices: list[int], max_len: int = MAX_SCENE_SHOTS,
                 min_len: int = 1) -> list[tuple[int, int]]:
    """Contiguous (first, last) shot ranges covering ``indices``, cut at ``starts`` once a scene
    has ``min_len`` shots, and every ``max_len`` shots. A costume read handles an outfit change
    inside a scene, so a scene too long costs accuracy only; one too short costs a call."""
    out: list[tuple[int, int]] = []
    first = prev = None
    count = 0
    for i in indices:
        if first is None:
            first, count = i, 0
        elif (i in starts and count >= min_len) or count >= max_len:
            out.append((first, prev))
            first, count = i, 0
        prev = i
        count += 1
    if first is not None:
        out.append((first, prev))
    return out


def find_scenes(client, shots: list[dict]) -> list[tuple[int, int]]:
    indices = [s["index"] for s in shots]
    starts: set[int] = set()
    for b in range(0, len(shots), SCENE_BATCH):
        batch = shots[b: b + SCENE_BATCH]
        lines = []
        for s in batch:
            d = s.get("description") or {}
            text = f"Shot {s['index']}: setting: {d.get('setting', '')} | in shot: {d.get('subjects', '')}"
            lines.append(text)
        try:
            got = _ask(client, ["\n".join(lines)], SCENE_SYSTEM).get("starts", [])
        except Refused:
            got = []
        asked = {s["index"] for s in batch}
        starts.update(int(x) for x in got if str(x).lstrip("-").isdigit() and int(x) in asked)
        print(f"  scenes: shots {batch[0]['index']}-{batch[-1]['index']}: {len(got)} starts", flush=True)
    return scene_ranges(starts, indices, MAX_SCENE_SHOTS, MIN_SCENE_SHOTS)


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
        log["scenes"] = [list(r) for r in find_scenes(client, shots)]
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
