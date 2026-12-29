"""`encode.py check-text`: check every shot description against its frames, describe the wrong ones again.

    uv run python encode.py check-text ENCODE_DIR                                     # Gemini, paid
    uv run python tools/claude_encode.py encode.py check-text ENCODE_DIR --workers 6  # Claude, $0

Stage 2 describes each shot once and nothing looks at the answer again; on SW4 about 1 text in 6 was
plainly wrong (research 0069). Three requests, the same for any film:

1. check: a few shots per call, frames then text. It sees no cast, name, speech or earlier reasoning.
2. rewrite: a shot with a plain fault is described again from its frames, given the faults, the look of
   the people cast in it and one frame of the shot before and after.
3. check again. At most MAX_REWRITES rewrites, then the last one stands.

ENCODE_DIR/text_pass.json holds one record per shot; what a shot needs next is read from it (`step_of`):

    key     hash of the first text, the frames, the prompts and the model
    was     the text before this step
    rounds  each text tried, with the faults found in it (None: not checked yet)
    state   None while there is work left, then "ok", "fixed", "unresolved" or "unread"

A Text is what this step may change: {"description": ..., "temporal_segments": ...}. shots.json is written
once, when every shot has a state, and only where the text changed. `music` is kept: stage 2 heard it.
Run again, it asks nothing and changes nothing. A shot whose text or frames changed since is checked anew.
"""
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import partial

import config
import encode_stages
import manifest
from encode_stages import Refused, input_key
from prompt_format import _subject_to_str, strip_character_names

LOG = "text_pass.json"
CHECK_BATCH = 6
MAX_REWRITES = 2
PARTS = ("action", "people", "place", "objects", "camera")
SHOT_TYPES = ("extreme wide", "wide", "medium wide", "medium", "medium close-up", "close-up", "extreme close-up",
              "insert")
# What the check reads. Frames cannot show sound or music.
SEEN_FIELDS = ("shot_type", "camera_movement", "subjects", "action", "setting", "lighting", "color_palette", "mood")
WRITTEN_FIELDS = (*SEEN_FIELDS, "sound")

CHECK_SYSTEM = """You check written shot descriptions against frames of the shot, for quality control. A video will be made from the words alone, so a wrong description puts the wrong picture in the film.

You get some shots. Each has a few frames in time order, then its description. A long shot's description may come in segments, each with its own frames: judge each segment on its own frames. The shots are independent: never use one to judge another. Many descriptions are right, some are plainly wrong.

For each shot, first look at the frames without the words and write "see": one line on who or what is there (how many figures, what kind), what they do, where, how close the camera is. Then compare the description, claim by claim.

A fault is "plain" when a video drawn faithfully from the words would show something a viewer of the shot would call wrong at a glance:
- "action": the main thing said to happen is not what the frames show, or is an event they rule out
- "people": a different kind of figure (a robot for a man, a soldier for a pilot), a main figure who is not there, a main figure left out, or a clearly wrong number of main figures
- "place": another kind of place
- "objects": a main object that is not there, or is taken for something else
- "camera": the shot size is two or more steps out on the scale extreme wide, wide, medium wide, medium, medium close-up, close-up, extreme close-up; or a camera move that the frames contradict

A fault is "slight" when it is real but a viewer would let it pass: hair shade, age, a small gesture, a small prop, exact crowd size, one step of shot size, a slight or doubtful camera move, a vaguer or fancier word for the same thing.

Not a fault at all:
- anything the frames cannot settle: movement that could happen between frames, tone, things too dark or blurred to tell
- a character's name, or a guess at story
- lighting, colour and mood, unless they put the shot in another place or time of day
- when the frames show two different camera views joined by a cut (set "joined" to true): a description that fits either view

Return ONLY JSON: {"shots": [{"shot": <number>, "see": "...", "joined": false, "faults": [{"part": "people", "level": "plain", "where": "main" or "segment 2", "says": "<what the words say>", "shows": "<what the frames show>"}]}]} with one entry for every shot given, in order. "faults" is [] when there are none."""  # noqa: E501

REWRITE_SYSTEM = """You are a film analysis expert. Given frames from a single shot of a film, in time order, describe the shot for use as a video generation prompt. An earlier description of this shot was wrong; you are told what was wrong with it.

Return a JSON object with these fields, all plain strings:
- "shot_type": one of "extreme wide", "wide", "medium wide", "medium", "medium close-up", "close-up", "extreme close-up", "insert"
- "camera_movement": the camera's motion, a few words (e.g. "static", "slow pan left", "tracking forward")
- "subjects": who or what is in the shot, how many, what they look like and wear (up to 40 words)
- "action": what happens from the first frame to the last (up to 50 words). It must make sense read alone, so say who acts ("the older man in the brown robe", not "he")
- "lighting": quality and direction (up to 25 words)
- "color_palette": the dominant colours (up to 20 words)
- "mood": two or three words
- "setting": the place (up to 30 words)
- "sound": likely sound effects and ambience, never speech or music (up to 25 words)
If the frames come in segments, add "segments": a list with one object per segment, in order, each with all the same fields, describing only that segment's frames. The top-level fields then describe the whole shot.

Rules:
- Describe only what this shot's frames show. If something is too dark or blurred to tell, describe the shape, light and colour you can see and do not guess what it is.
- The frames win over everything else you are given. The notes on what was wrong come from another reader and may themselves be off.
- You may get how the people believed to be on screen look, from a separate step. Use it to describe them the same way, but only for people you can see in the frames.
- You may get one frame from the shot before and one from the shot after. Use them only to understand the place. Never describe what is only in them.
- Never use a character's, actor's or film's name. Describe people and machines by how they look.
- If the frames show two different camera views joined by a cut, describe the view that fills most frames.
- Do not mention frames, images, or the earlier description.

Output ONLY valid JSON, no markdown."""  # noqa: E501


# -- a shot's text --------------------------------------------------------------------------------

def text_of(entry: dict) -> dict:
    """The Text of a shots.json entry."""
    text = {"description": entry.get("description") or {}}
    if entry.get("temporal_segments"):
        text["temporal_segments"] = entry["temporal_segments"]
    return text


def segments_of(text: dict) -> list[dict]:
    return text.get("temporal_segments") or []


def words_of(description: dict) -> str:
    """One description as the check reads it."""
    lines = []
    for field in SEEN_FIELDS:
        value = description.get(field) or ""
        value = "; ".join(map(_subject_to_str, value)) if isinstance(value, list) else _subject_to_str(value)
        if value:
            lines.append(f"{field}: {value}")
    return "\n".join(lines)


def split_frames(frames: list[str], n_segments: int) -> list[list[str]]:
    """The frames of each segment, as stage 2's `generate_temporal_segments` shares them out."""
    n, parts = len(frames), max(n_segments, 1)
    return [frames[k * n // parts:(k + 1) * n // parts] for k in range(parts)]


def plain(faults: list[dict]) -> list[dict]:
    return [f for f in faults if f["level"] == "plain"]


# -- the record -----------------------------------------------------------------------------------

def new_record(key: str, text: dict) -> dict:
    return {"key": key, "was": text, "rounds": [{"text": text, "faults": None}], "state": None}


def final_text(record: dict) -> dict:
    return record["rounds"][-1]["text"]


def step_of(record: dict) -> str | None:
    """What this shot needs next: "check", "rewrite" or nothing."""
    if record["state"]:
        return None
    return "check" if record["rounds"][-1]["faults"] is None else "rewrite"


def add_check(record: dict, answer: dict | None) -> None:
    """Store a check's answer (None: the model would not look). Settles the state if nothing is left to do."""
    if answer is None:
        record["state"] = "unread" if len(record["rounds"]) == 1 else "unresolved"
        return
    record["rounds"][-1].update(answer)
    if not plain(answer["faults"]):
        record["state"] = "ok" if len(record["rounds"]) == 1 else "fixed"
    elif len(record["rounds"]) > MAX_REWRITES:
        record["state"] = "unresolved"


def add_rewrite(record: dict, text: dict | None) -> None:
    """Store a rewrite (None: the model gave none, so the last text stands)."""
    if text is None:
        record["state"] = "unresolved"
    else:
        record["rounds"].append({"text": text, "faults": None})


# -- replies --------------------------------------------------------------------------------------

def parse_check(reply: dict, asked: list[int]) -> dict[int, dict]:
    """{shot: answer} for each asked shot with a usable answer. The rest are asked again alone."""
    out = {}
    for e in reply.get("shots") or []:
        try:
            shot = int(e["shot"])
            faults = [{"part": f["part"], "level": f["level"], "where": str(f.get("where") or "main"),
                       "says": str(f["says"]), "shows": str(f["shows"])} for f in e["faults"]]
        except (KeyError, TypeError, ValueError):
            continue
        if shot in asked and all(f["part"] in PARTS and f["level"] in ("plain", "slight") for f in faults):
            out[shot] = {"faults": faults, "see": str(e.get("see") or ""), "joined": bool(e.get("joined"))}
    return out


def parse_rewrite(reply: dict, was: dict) -> dict:
    """The model's answer as a Text shaped like `was`. ValueError says what is wrong with it."""
    def one(got, old: dict) -> dict:
        if not isinstance(got, dict):
            raise ValueError("a description is not an object")
        bad = [f for f in WRITTEN_FIELDS if not (isinstance(got.get(f), str) and got[f].strip())]
        if bad:
            raise ValueError(f"missing or not a string: {', '.join(bad)}")
        if got["shot_type"] not in SHOT_TYPES:
            raise ValueError(f"shot_type {got['shot_type']!r} is not in the list")
        return {**old, **{f: got[f].strip() for f in WRITTEN_FIELDS}}

    text: dict = {"description": one(reply, was["description"])}
    old = segments_of(was)
    if old:
        new = reply.get("segments")
        if not isinstance(new, list) or len(new) != len(old):
            raise ValueError(f'"segments" must be a list of {len(old)}')
        text["temporal_segments"] = [one(n, o) for n, o in zip(new, old, strict=True)]
    return text


# -- requests -------------------------------------------------------------------------------------

class Film:
    """One encode dir: what each request is made from. Only reads."""

    def __init__(self, src: str):
        self.src = src
        self.shots, self.dialog = manifest.load_shots(src)
        self.by_index = {s["index"]: s for s in self.shots}
        self.order = [s["index"] for s in self.shots]
        self.scenes = encode_stages._scenes_by_index(src)
        self.looks: dict[str, str] = {}
        self.cast: dict[int, list[str]] = {}
        if os.path.exists(manifest.characters_path(src)):   # none yet when run straight after stage 2
            chars = encode_stages._load_characters(src)["characters"]
            names = encode_stages.registry_names(chars)
            self.cast = encode_stages.film_cast(chars)
            self.looks = {c["name"]: strip_character_names(c.get("description") or "", names) for c in chars}

    def frames(self, shot: int) -> list[str]:
        from encode import shot_keyframes
        return shot_keyframes(self.src, self.scenes, shot, 99)

    def key(self, shot: int, text: dict) -> str:
        return input_key(config.ENCODE_MODEL, CHECK_SYSTEM, REWRITE_SYSTEM, json.dumps(text, sort_keys=True),
                         *map(encode_stages._read, self.frames(shot)))

    def check_parts(self, texts: dict[int, dict]) -> list:
        parts: list = []
        for shot, text in texts.items():
            segments = segments_of(text)
            parts.append(f"Shot {shot}")
            for k, paths in enumerate(split_frames(self.frames(shot), len(segments)), 1):
                parts.append(f"Frames of segment {k}:" if segments else "Frames:")
                parts += [encode_stages._image(p) for p in paths]
            parts.append(f"Description of shot {shot} (main):\n{words_of(text['description'])}")
            parts += [f"Description of shot {shot}, segment {k}:\n{words_of(s)}" for k, s in enumerate(segments, 1)]
        return parts

    def rewrite_parts(self, shot: int, record: dict) -> list:
        entry, at = self.by_index[shot], self.order.index(shot)
        parts: list = []
        for label, k in (("before", at - 1), ("after", at + 1)):
            near = self.frames(self.order[k]) if 0 <= k < len(self.order) else []
            if near:
                parts += [f"One frame of the shot {label} (another shot, only to understand the place):",
                          encode_stages._image(near[len(near) // 2])]
        segments = segments_of(record["was"])
        for k, paths in enumerate(split_frames(self.frames(shot), len(segments)), 1):
            parts.append(f"THIS shot, frames of segment {k} of {len(segments)}:" if segments else "THIS shot's frames:")
            parts += [encode_stages._image(p) for p in paths]
        notes = [f"Duration: {entry['duration_s']:.1f} s. "
                 f"Camera motion measured by a program: {entry.get('camera_motion_detected') or 'unknown'}."]
        audio = entry.get("audio_detected") or {}
        if audio.get("labels"):
            notes.append(f"Sounds detected by a program: {', '.join(audio['labels'])}.")
        looks = [self.looks[n] for n in self.cast.get(shot, []) if self.looks.get(n)]
        if looks:
            notes.append("People believed to be on screen:\n" + "\n".join(f"- {look}" for look in looks))
        faults = [f for r in record["rounds"] for f in plain(r["faults"])]
        notes.append("What was wrong with the earlier description:\n" + "\n".join(
            f"- {f['part']}: it said {f['says']!r}; the frames show {f['shows']!r}" for f in faults))
        return [*parts, "\n".join(notes)]


def ask_check(client, film: Film, texts: dict[int, dict]) -> dict[int, dict | None]:
    """An answer for every shot asked about. One left out or refused in a batch is asked alone;
    one with no usable answer even then is None."""
    try:
        got: dict[int, dict | None] = {**parse_check(
            encode_stages._ask(client, film.check_parts(texts), CHECK_SYSTEM), list(texts))}
    except (Refused, ValueError):   # no answer, or one that is not JSON
        got = {}
    if len(texts) == 1:
        return {shot: got.get(shot) for shot in texts}
    for shot, text in texts.items():
        if shot not in got:
            got.update(ask_check(client, film, {shot: text}))
    return got


def ask_rewrite(client, film: Film, shot: int, record: dict) -> dict[int, dict | None]:
    parts = film.rewrite_parts(shot, record)
    for _ in range(2):
        try:
            return {shot: parse_rewrite(encode_stages._ask(client, parts, REWRITE_SYSTEM), record["was"])}
        except Refused:
            break
        except ValueError as err:
            parts = [*parts, f"Your last answer could not be used: {err}. Answer again in full."]
    return {shot: None}


# -- the step -------------------------------------------------------------------------------------

def load_records(film: Film, logged: dict[str, dict]) -> dict[int, dict]:
    """A record per shot of the film: the logged one if it was made from today's text and frames."""
    out = {}
    for shot, entry in film.by_index.items():
        text, old = text_of(entry), logged.get(str(shot))
        first = old["was"] if old and text == final_text(old) else text
        key = film.key(shot, first)
        out[shot] = old if old and old["key"] == key else new_record(key, first)
        if not film.frames(shot):
            out[shot]["state"] = "unread"
    return out


def run_check_text(args) -> None:
    src = args.output_dir
    encode_stages._require_keyframes(src)
    film, log_path = Film(src), os.path.join(src, LOG)
    logged = {}
    if os.path.exists(log_path):
        with open(log_path) as f:
            logged = json.load(f)["shots"]
    records = load_records(film, logged)
    log = {"model": config.ENCODE_MODEL, "shots": {str(s): r for s, r in records.items()}}
    manifest.write_json_atomic(log_path, log)
    client = encode_stages._client()

    def ask_all(step: str) -> None:
        """Every shot waiting for `step`, asked in parallel, the log saved after each answer."""
        todo = [s for s in film.order if step_of(records[s]) == step]
        if step == "check":
            batches = [todo[i:i + CHECK_BATCH] for i in range(0, len(todo), CHECK_BATCH)]
            jobs = [partial(ask_check, client, film, {s: final_text(records[s]) for s in b}) for b in batches]
        else:
            jobs = [partial(ask_rewrite, client, film, s, records[s]) for s in todo]
        store = add_check if step == "check" else add_rewrite
        print(f"  {step}: {len(todo)} shots in {len(jobs)} calls", flush=True)
        pool = ThreadPoolExecutor(args.workers)
        try:
            for n, done in enumerate(as_completed([pool.submit(job) for job in jobs]), 1):
                for shot, answer in done.result().items():
                    store(records[shot], answer)
                manifest.write_json_atomic(log_path, log)
                if n % 20 == 0:
                    print(f"    {n}/{len(jobs)}", flush=True)
        finally:
            pool.shutdown(wait=True, cancel_futures=True)

    ask_all("check")
    flagged = sum(bool(plain(r["rounds"][0]["faults"] or [])) for r in records.values())
    print(f"  {flagged} of {len(records)} texts have a plain fault")
    if args.check_only:
        return
    while any(step_of(r) for r in records.values()):
        ask_all("rewrite")
        ask_all("check")

    changed = [s for s, r in records.items() if text_of(film.by_index[s]) != final_text(r)]
    for shot in changed:
        film.by_index[shot].update(final_text(records[shot]))
    if changed:
        # In the file's order, not the sorted one: the encode fingerprint covers it.
        manifest.save_shots(src, [film.by_index[i] for i in manifest.file_order(src)], film.dialog)
    count = {state: sum(r["state"] == state for r in records.values())
             for state in ("ok", "fixed", "unresolved", "unread")}
    print(f"Shot text: {count}; {len(changed)} texts written -> {manifest.shots_path(src)}")
    if count["unread"]:
        print(f"WARNING: {count['unread']} shots have no usable check; their text is unchanged.", file=sys.stderr)
