"""Encode stages that replace hand-made decoder inputs (ADR 0011, research 0050).

Each stage reads the encode dir (shots.json, keyframes/, characters.json) and writes a
file the decoder reads, with no hand edits in between:

- ``identity``  -- each character's photographic identity block and its ``design`` flag,
  from keyframes of shots it is alone in (replaces regen_identity.py + hand fixes + keep_name).
- ``costumes``  -- the film's scenes from shot text, then one costume sentence per person
  per outfit from the scene's keyframes (replaces research 0049's agent-drawn file).
- ``style``     -- one style line from keyframes sampled across the film, stored as
  shots.json ``style_prefix`` (replaces the typed --style-prefix).

``identity`` and ``costumes`` keep a pass log, and each answer in it records a key of what
it was made from. A re-run asks again only where the key differs. An answer with no key (a log
from before keys) is kept and reported: asking again costs money.

The stages' outputs go to the decoder as written. Names the describe pass wrote stay (Will,
17 Dec: no post-hoc name strip; model familiarity with a famous film is a known limitation).
When the model is asked what is *on screen* (costumes), it sees characters as anonymous ids
with their appearance (0021), so the answer rests on the frames.

Gemini clients come from ``config.gemini_client`` at call time, so a runner can wrap it
(research 0050's ``run_encode.py`` caps and books every call).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import statistics
import sys
import time
from collections import Counter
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


def _read(path: str) -> bytes:
    with open(path, "rb") as f:
        return f.read()


def _image(path: str):
    from google.genai import types

    return types.Part.from_bytes(data=_read(path), mime_type="image/jpeg")


def input_key(*inputs: str | bytes) -> str:
    """The key a pass log records for one answer: a hash of what it was made from."""
    digest = hashlib.sha256()
    for item in inputs:
        data = item.encode() if isinstance(item, str) else item
        digest.update(len(data).to_bytes(8, "big") + data)
    return digest.hexdigest()


def outdated(entry: dict, key: str) -> bool:
    """Was this logged answer made from something else? One with no key cannot be told,
    so it is not: it was paid for and is kept (``report_unkeyed``)."""
    return entry.get("key", key) != key


def report_unkeyed(log_name: str, entries: list[dict], mismatched: list[str]) -> None:
    """Say which reused answers have no key, and which of those visibly no longer fit."""
    count = sum("key" not in e for e in entries)
    if not count:
        return
    stale = f" {len(mismatched)} no longer match the cast: {', '.join(mismatched)}." if mismatched else ""
    print(f"WARNING: {log_name}: {count} answer(s) with no record of their inputs (an older log), "
          f"kept as they are.{stale} To ask them all again (paid), move the log aside.", file=sys.stderr)


def _require_keyframes(src: str) -> None:
    """Without the frames every key would differ, and paid answers would be replaced by none."""
    if not os.path.isdir(manifest.keyframes_dir(src)):
        sys.exit(f"Error: {manifest.keyframes_dir(src)} not found; run stage1 or restore the keyframes.")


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

    Filled by trust, tier after tier until ``limit``: shots where the frame-based cast
    pass and stage 3's text-based lists agree the character is there (two independent
    reads), then shots stage 3 gives to nobody else. A *contested* shot, one stage 3 reads
    as another character's and not this one's, is shown only when the character has no
    other shot: on SW4 v7 all eight of Dodonna's frames were contested (two were stage 3's
    Tarkin shots) and his block came out as Tarkin's look (research 0052, task 0027).
    Inside a tier, shots the character is alone in and closer framings come first.
    """
    own = sorted(i for i, names in cast.items() if name in names)
    if text_cast is None:
        tiers = [own]
    else:
        agree = [i for i in own if name in text_cast.get(i, [])]
        contested = [i for i in own if name not in text_cast.get(i, []) and text_cast.get(i)]
        free = [i for i in own if i not in agree and i not in contested]
        tiers = [agree, free] if agree or free else [contested]

    def close(i):
        st = ((shots_by_index.get(i) or {}).get("description") or {}).get("shot_type", "")
        return st in CLOSE_SHOT_TYPES

    def pick(tier: list[int], need: int) -> list[int]:
        if len(tier) <= need:
            return tier
        solo = [i for i in tier if len(cast[i]) == 1]
        pool = solo if len(solo) >= need else tier
        near = [i for i in pool if close(i)]
        return spread(near if len(near) >= need else pool, need)

    chosen: list[int] = []
    for tier in tiers:
        if len(chosen) >= limit:
            break
        chosen += pick(tier, limit - len(chosen))
    return sorted(chosen)


# What a person block must not hold (research 0052, task 0027). The block is prepended to
# every shot the person is in, so a fixed expression or a helmet is wrong in most of them,
# and talk about the frames ("is seen", "is captured") is text a video model cannot draw.
# The spec asks for none of it; this is the deterministic backstop, per clause.
_EXPRESSION = re.compile(r"\b(expressions?|gaze|demeanou?r)\b(?!\s+lines)", re.IGNORECASE)
_FRAMES_TALK = re.compile(r"\b(seen|captured|often in|in profile|consistent with|the frames?|this character)\b",
                          re.IGNORECASE)
_WORN = re.compile(r"\b(helmets?|helmeted|caps?|hats?|hoods?|headsets?|headgear|visors?|goggles|berets?|"
                   r"uniforms?|robes?|tunics?|dress|shirts?|jackets?|cloaks?|coats?|collars?(?!-)|vests?|"
                   r"attire|clothing|clothes|outfits?|suits?|spacesuits?|aprons?|blazers?|sweaters?|blouses?|"
                   r"dressed)\b",
                   re.IGNORECASE)
# A clause with nothing left to draw: a bare verb ("He is", "appears") or only adverbs ("often").
_ADVERB = r"(?:typically|often|usually|sometimes|frequently|generally|mostly|always)"
_BARE_VERB = re.compile(rf"^\s*(?:(?:he|she|they|it)\s+)?(?:(?:appears?|looks?|is|are|seems?)(?:\s+{_ADVERB})*"
                        rf"|{_ADVERB}(?:\s+{_ADVERB})*)\s*$", re.IGNORECASE)
# Clause boundaries: "and"/"with", ", but", a comma that starts a new phrase (not an adjective
# list), or clothing hung on a phrase with no comma ("a man in his forties in a black uniform").
_CLAUSE = re.compile(r"(,?\s+(?:and|with)\s+|,\s+but\s+|,\s+(?=(?:a|an|the|his|her|their|its|visible|"
                     r"often|seen|consistent|giving|framed|which|wearing|dressed|in|typically|usually|"
                     r"sometimes|frequently|generally|mostly)\b)|"
                     r"\s+(?=(?:wearing|dressed|clad in|encased in|in (?:a|an|the))\b))",
                     re.IGNORECASE)
# A clause ending so needs what follows it: no split without a comma there ("is often set | in a
# neutral expression" would leave "His brow is often set.").
_DANGLING = re.compile(r"\b(?:is|are|set|shown|depicted|portrayed|dressed|clad|encased)$", re.IGNORECASE)
_HAS = re.compile(r"^(He|She|They|It) (has|have) ")
# What starts a new phrase after "and", rather than finishing an adjective pair ("a determined
# and focused expression" is one phrase, "a firm mouth and a straight nose" two).
_NOUN_START = re.compile(r"^(?:a|an|the|his|her|their|its|one|two|some|no)\b", re.IGNORECASE)
_PREDICATE_START = re.compile(r"^(?:he|she|they|it|is|are|was|were|has|have|wears?|appears?|seems?|looks?|"
                              r"typically|often|usually|sometimes|frequently|generally|mostly)\b", re.IGNORECASE)
# The spec's caricature intensifiers that delete cleanly as words; adverbs keep the comma
# before them ("pale, very thin" -> "pale, thin"), adjectives take it ("high, sharp
# cheekbones" -> "high cheekbones").
_CARICATURE_ADVERB = re.compile(r"\b(very|extremely|exaggeratedly|sharply)\s+", re.IGNORECASE)
_ADJ = r"(?:exaggerated|wild|sharp|pointed|angular|lanky|gangly|hunched)"
# Paired with another adjective, the word goes with its "and": "angular and thin" -> "thin".
_CARICATURE_PAIR = re.compile(rf"\b{_ADJ}\s+and\s+|\s+and\s+{_ADJ}\b(?=\s*(?:[,.;]|$))", re.IGNORECASE)
# Before a noun only. One left as a predicate ("the jaw is pointed, and") or after "and" stays:
# deleting it would break the sentence.
_CARICATURE_ADJ = re.compile(rf"(,\s*)?(?<!\band )\b({_ADJ})\b(,\s*|\s+)(?!\s*(?:and|with|but|or)\b)",
                             re.IGNORECASE)


def _breaks_rule(clause: str) -> bool:
    return bool(_EXPRESSION.search(clause) or _FRAMES_TALK.search(clause) or _WORN.search(clause)
                or _BARE_VERB.match(clause))


def _clean_sentence(sentence: str) -> str:
    body, end = (sentence[:-1], sentence[-1]) if sentence[-1:] in ".!?" else (sentence, ".")
    parts = _CLAUSE.split(body)
    clauses, seps = [parts[0]], [""]
    for sep, clause in zip(parts[1::2], parts[2::2]):
        # A bare "and" inside one phrase ("a determined and focused expression") is not a
        # boundary: split there, the rule word takes only its own half and leaves
        # "He has a determined." behind.
        one_phrase = sep.strip().lower() == "and" and not (
            _NOUN_START.match(clause) or _PREDICATE_START.match(clause))
        if one_phrase or (not sep.strip() and _DANGLING.search(clauses[-1])):
            clauses[-1] += sep + clause
        else:
            clauses.append(clause)
            seps.append(sep)
    bad = [_breaks_rule(c) for c in clauses]
    if not any(bad):
        return sentence
    # A comma phrase that is not a noun phrase hangs on the one before it ("tunics, often
    # white"): it goes with a dropped one, or it would attach to the wrong thing.
    for k in range(1, len(clauses)):
        if bad[k - 1] and not bad[k] and seps[k].strip() == "," and not _NOUN_START.match(clauses[k]):
            bad[k] = True
    kept = [k for k in range(1, len(clauses)) if not bad[k]]
    if not bad[0]:
        # "a man with <bad> and <good>": the good one takes over the dropped "with".
        for k in kept:
            if bad[k - 1] and "with" in seps[k - 1] and "and" in seps[k]:
                seps[k] = seps[k - 1]
        return clauses[0] + "".join(seps[k] + clauses[k] for k in kept) + end
    has = _HAS.match(clauses[0])
    if not has or not kept or _PREDICATE_START.match(clauses[kept[0]]):
        return ""   # the main clause breaks a rule (and nothing he "has" is left): the sentence goes
    # "He has <a fixed expression> with <a firm mouth> and <...>": keep what he has.
    return has.group(0) + clauses[kept[0]] + "".join(seps[k] + clauses[k] for k in kept[1:]) + end


def _drop_caricature(text: str) -> str:
    # A degree word goes with the intensifier it grades: "a somewhat angular face" -> "a face".
    text = re.sub(rf"\b(?:somewhat|slightly|rather|quite|fairly)\s+(?={_ADJ}\b)", "", text, flags=re.IGNORECASE)
    text = _CARICATURE_PAIR.sub("", _CARICATURE_ADVERB.sub("", text))
    text = _CARICATURE_ADJ.sub(lambda m: ", " if m.group(1) and "," in m.group(3) else
                               (" " if m.group(1) else ""), text)
    text = re.sub(r"\b([Aa])n ([^aeiouAEIOU\W])", r"\1 \2", text)   # an exaggerated nose -> a nose
    return re.sub(r"\b([Aa]) ([aeiouAEIOU])", r"\1n \2", text)       # a sharp, angular eye -> an eye


def clean_person_block(text: str) -> str:
    """A person's identity block without what one may not hold: a fixed expression or gaze,
    clothing or headgear, talk about the frames, caricature intensifiers. Clause by clause;
    a sentence whose main clause breaks a rule is dropped. Never used on a design block,
    whose costume or shell is its look."""
    text = _drop_caricature(text)
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]
    return " ".join(c for c in (_clean_sentence(s) for s in sentences) if c)


TWIN_RUNS = 8         # shared four-word runs that make two blocks twins (research 0052's measure)
TWIN_SENTENCE = 25    # a shared sentence longer than this many characters


def twin_blocks(chars: list[dict]) -> list[dict]:
    """Pairs of person blocks that read as one person: a shared sentence or >= TWIN_RUNS shared
    four-word runs. On SW4 v7 Dodonna's block was Tarkin's look (research 0052)."""
    people = [c for c in chars if not manifest.is_design(c) and c.get("description")]

    def sentences(c):
        return {s.strip() for s in re.split(r"(?<=[.!?])\s+", c["description"]) if len(s.strip()) > TWIN_SENTENCE}

    def runs(c):
        w = re.findall(r"[a-z0-9'-]+", c["description"].lower())
        return {tuple(w[i:i + 4]) for i in range(len(w) - 3)}

    out = []
    for k, a in enumerate(people):
        for b in people[k + 1:]:
            shared, n = sorted(sentences(a) & sentences(b)), len(runs(a) & runs(b))
            if shared or n >= TWIN_RUNS:
                out.append({"characters": [a["name"], b["name"]], "shared_sentences": shared, "shared_runs": n})
    return out


NO_FRAMES = {"shots": [], "votes": [], "kind": None, "description": None, "refused": True,
             "status": "no_frames"}


def _read_from_frames(entry: dict | None) -> bool:
    """Whether a pass-log entry holds an answer made from frames (logs before ``status`` count
    an entry with frames as one, and one with none as the text-only block it was)."""
    if not entry:
        return False
    return entry.get("status", "frames" if entry.get("shots") else "no_frames") == "frames"


def identity_block(answer: dict) -> str:
    """The description ``identity`` writes for a logged answer ("" leaves the registry's)."""
    desc = (answer.get("description") or "").strip()
    if desc and answer.get("kind") != "design":
        # The log keeps the model's own answer; a block the cleaner would empty is kept whole.
        desc = clean_person_block(desc) or desc
    return desc


def ask_surviving(call, frames: list):
    """``call(frames)`` -> answer, on as many of ``frames`` as the model will look at.

    A refused request (``Refused``) is split in halves and each half asked on its own, so
    frames that were never the problem are not lost with the ones that were; the answer
    that kept the most frames wins (ties go to the earlier half). One refused frame is
    dropped. Returns ``(None, [])`` when every frame is refused: never an answer made
    without frames (a text-only block would be recorded as if it came from them).
    """
    if not frames:
        return None, []
    try:
        return call(frames), frames
    except Refused:
        if len(frames) == 1:
            return None, []
    mid = len(frames) // 2
    first, second = ask_surviving(call, frames[:mid]), ask_surviving(call, frames[mid:])
    return second if len(second[1]) > len(first[1]) else first


def run_identity(args) -> None:
    from encode import shot_keyframes

    src = args.output_dir
    _require_keyframes(src)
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
        """(answer dict or None, the frames it was asked with); see ``ask_surviving``."""
        def call(subset):
            answer = _ask(client, build(subset), system_prompt)
            if isinstance(answer, list):   # the model sometimes wraps the object in a list
                answer = next((a for a in answer if isinstance(a, dict)), {})
            return answer
        return ask_surviving(call, frames)

    def chosen(char: dict) -> list[tuple[int, str]]:
        picked = identity_shots(char["name"], cast, shots_by_index, IDENTITY_SHOTS, text_cast)
        return [(i, p) for i in picked
                for p in shot_keyframes(src, scenes, i, IDENTITY_FRAMES_PER_SHOT)]

    def key_of(frames: list) -> str:
        # Not the description: this stage rewrites it, so every re-run would look changed.
        return input_key(config.ENCODE_MODEL, KIND_SYSTEM, system,
                         *[x for i, path in frames for x in (str(i), _read(path))])

    def ask(char: dict) -> dict:
        frames = chosen(char)
        # A redo starts from the text the last answer started from, not from the block that
        # answer wrote (which may be the stale look being replaced).
        last = log["characters"].get(char["name"]) or {}
        current = char.get("description", "")
        source = last["earlier"] if "earlier" in last and current == identity_block(last) else current
        stripped = strip_character_names(source, names) or "(none)"
        earlier = f"Earlier text-only description (may be wrong): {stripped}"
        key = key_of(frames)
        # 1. Kind by majority of frames, counted here: asked as one free choice, the model
        # followed the single bare face among armoured frames (SW4's armoured soldiers).
        votes_answer, frames = asked(lambda f: [earlier, *frame_parts(f)], KIND_SYSTEM, frames)
        if votes_answer is None:
            return NO_FRAMES   # every frame refused: say so, write no block
        votes = [bool(v.get("covered")) for v in (votes_answer or {}).get("frames", []) if isinstance(v, dict)]
        design = sum(votes) * 2 > len(votes) if votes else None
        keep = ([f for f, v in zip(frames, votes) if v == design]
                if votes and len(votes) == len(frames) else frames)
        # 2. The block, from the frames that agree with the majority.
        kind_hint = (
            "design (face covered, machine or creature)" if design else "person (bare human face)"
        )
        told = [] if design is None else [f"This character is a {kind_hint}."]
        answer, used = asked(lambda f: [earlier, *told, *frame_parts(f)], system, keep or frames)
        if not answer:
            return NO_FRAMES
        kind = answer.get("kind") if design is None else ("design" if design else "person")
        return {"shots": [i for i, _ in used], "votes": votes, "kind": kind,
                "description": answer.get("description"), "refused": False, "status": "frames",
                "key": key, "earlier": source}

    # A character with no usable frame is asked again on a re-run (a refusal can be transient);
    # one with an answer only when its key differs.
    todo, reused, mismatched = [], [], []
    for char in chars:
        entry = log["characters"].get(char["name"])
        if not _read_from_frames(entry):
            todo.append(char)
            continue
        frames = chosen(char)
        if outdated(entry, key_of(frames)):
            todo.append(char)
            continue
        reused.append(entry)
        if "key" not in entry and not set(entry.get("shots", [])) <= {i for i, _ in frames}:
            mismatched.append(char["name"])
    print(f"  {len(todo)} to ask, {len(reused)} reused", flush=True)
    report_unkeyed("identity_pass.json", reused, mismatched)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for char, answer in zip(todo, pool.map(ask, todo)):
            log["characters"][char["name"]] = answer
            manifest.write_json_atomic(log_path, log)
            print(f"  {char['name']}: {answer.get('kind') or 'NO FRAMES (every frame refused)'} "
                  f"({len(answer.get('shots', []))} frames)", flush=True)

    unread = []
    for char in chars:
        answer = log["characters"].get(char["name"], {})
        if not _read_from_frames(answer):
            # No frame was readable: keep stage 3's text description and say so in the file,
            # so nothing downstream mistakes it for a description made from frames.
            char["identity_basis"] = "no_frames"
            char.pop("design", None)
            unread.append(char["name"])
            continue
        desc = identity_block(answer)
        char["design"] = answer.get("kind") == "design"
        if desc:
            char["description"] = desc
        char["identity_basis"] = "frames"
        char.pop("keep_name", None)
    manifest.write_json_atomic(manifest.characters_path(src), data)
    log["twins"] = twin_blocks(chars)
    manifest.write_json_atomic(log_path, log)
    for t in log["twins"]:
        print(f"WARNING: twin identity blocks {' / '.join(t['characters'])}: "
              f"{t['shared_runs']} shared four-word runs, {len(t['shared_sentences'])} shared sentences",
              file=sys.stderr)
    print(f"Identity: {sum(bool(c.get('design')) for c in chars)} design, "
          f"{sum(c.get('design') is False for c in chars)} person, "
          f"{len(unread)} with no frames -> {manifest.characters_path(src)}")
    if unread:
        print(f"WARNING: no frame of these could be read, their description is stage 3's text only: "
              f"{', '.join(unread)}", file=sys.stderr)


# ---------------------------------------------------------------------------
# costumes: film scenes from shot text, outfits from keyframes
# ---------------------------------------------------------------------------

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

MAX_SCENE_SHOTS = 60
MIN_SCENE_SHOTS = 3    # a cut closer than this to the last one is a wobble in the curve, not a scene
SCENE_WINDOW = 6       # shots each side of a candidate cut that are compared (TextTiling's block size)
SCENE_CUT_SD = 1.0     # a cut must be this many standard deviations deeper than the average valley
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


_STOP = frozenset(
    "a an the of and in with to on at is are its it as by from or that this which his her their into out up "
    "over while behind near under visible background foreground can be seen appears appear some several "
    "large small white black dark light bright".split())


def _setting_words(shot: dict) -> list[str]:
    text = str((shot.get("description") or {}).get("setting", "")).lower()
    return [w for w in re.findall(r"[a-z]+", text) if len(w) > 2 and w not in _STOP]


def _cosine(a: dict, b: dict) -> float:
    dot = sum(n * b[w] for w, n in a.items() if w in b)
    norm = (sum(n * n for n in a.values()) * sum(n * n for n in b.values())) ** 0.5
    return dot / norm if norm else 0.0


def scene_cuts(shots: list[dict], window: int = SCENE_WINDOW, cut_sd: float = SCENE_CUT_SD) -> set[int]:
    """Shot indices where the setting changes (TextTiling, Hearst 1997, on the shots' setting text).

    A scene is a run of shots that keep describing the same place. At each gap between two
    shots, compare the setting words of the ``window`` shots before it with the ``window``
    after (cosine), smooth the curve over one gap each side, and score every valley by its
    depth below the nearest peaks on both sides. A valley deeper than the average by
    ``cut_sd`` standard deviations is a cut. No model call, no per-film setting: it was
    written after the model, asked for scene starts, marked 75 to 150 of every 150 shots
    (research 0050), so the minimum length, not the model, had picked SW4's cuts.
    """
    if len(shots) < 3:
        return set()
    words = [Counter(_setting_words(s)) for s in shots]

    def side(lo: int, hi: int) -> Counter:
        total: Counter = Counter()
        for c in words[max(lo, 0):hi]:
            total.update(c)
        return total

    sim = [_cosine(side(g - window, g), side(g, g + window)) for g in range(1, len(shots))]
    sim = [sum(sim[max(0, g - 1): g + 2]) / len(sim[max(0, g - 1): g + 2]) for g in range(len(sim))]
    depth = []
    for g, v in enumerate(sim):
        left = g
        while left > 0 and sim[left - 1] >= sim[left]:
            left -= 1
        right = g
        while right < len(sim) - 1 and sim[right + 1] >= sim[right]:
            right += 1
        depth.append((sim[left] - v) + (sim[right] - v))
    cut_at = statistics.mean(depth) + cut_sd * statistics.pstdev(depth)
    return {shots[g + 1]["index"] for g, d in enumerate(depth)
            if d > cut_at and sim[g] <= min(sim[max(0, g - 1)], sim[min(len(sim) - 1, g + 1)])}


SCENES_BY = "setting-text-tiling"


def load_costume_log(path: str) -> dict:
    """The costume pass log to resume, or a fresh one. A log whose scenes were not cut by the
    current method (the model-marked 12-shot grid of 17 Dec) starts over: its reads are keyed
    by those scenes, so keeping them would leave the grid in the file."""
    log = json.load(open(path)) if os.path.exists(path) else {}
    if log.get("scenes_by") != SCENES_BY:
        log = {"model": config.ENCODE_MODEL}
    return log


def find_scenes(shots: list[dict]) -> list[tuple[int, int]]:
    """The film's scenes: cuts where the setting text changes,
    none shorter than MIN_SCENE_SHOTS or longer than MAX_SCENE_SHOTS."""
    return scene_ranges(scene_cuts(shots), [s["index"] for s in shots], MAX_SCENE_SHOTS, MIN_SCENE_SHOTS)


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
    _require_keyframes(src)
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
    log = load_costume_log(log_path)
    client = _client()

    if "scenes" not in log:
        log["scenes"] = [list(r) for r in find_scenes(shots)]
        log["scenes_by"] = SCENES_BY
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

    def request(scene: list[int]) -> tuple[list[str], str, list[tuple[int, str, str]]]:
        """What a scene's read is made from: its people, the header, and (shot, label, frame)s."""
        first, last = scene
        indices = [i for i in sorted(subjects) if first <= i <= last]
        people = people_of(indices, cast, by_name)
        back = {name: f"P{n + 1}" for n, name in enumerate(people)}
        header = "People:\n" + "\n".join(
            f"- {pid}: {strip_character_names(by_name[n]['description'], names)}" for n, pid in back.items())
        frames = []
        for i, path in frames_for(indices, people) if people else []:
            here = ", ".join(back[n] for n in cast.get(i, []) if n in back) or "none"
            frames.append((i, f"Shot {i} (ids: {here}): {strip_character_names(subjects[i], names)}", path))
        return people, header, frames

    def key_of(header: str, frames: list) -> str:
        return input_key(config.ENCODE_MODEL, COSTUME_SYSTEM, header,
                         *[x for _, label, path in frames for x in (label, _read(path))])

    def read(scene: list[int]) -> dict:
        people, header, frames = request(scene)
        key = key_of(header, frames)
        if not people:
            return {"people": {}, "key": key}
        ids = {f"P{n + 1}": name for n, name in enumerate(people)}

        def ask(frames):
            parts: list = [header]
            for _, label, path in frames:
                parts += [label, _image(path)]
            try:
                return _ask(client, parts, COSTUME_SYSTEM).get("people", []), []
            except (Refused, ValueError):
                if len(frames) <= MIN_SPLIT:
                    return [], [i for i, _, _ in frames]
            half = len(frames) // 2
            a, b = ask(frames[:half]), ask(frames[half:])
            return a[0] + b[0], a[1] + b[1]

        answer, unread = ask(frames) if frames else ([], [])
        record = {"people": {n: [] for n in people}, "frames": [i for i, _, _ in frames], "unread": unread,
                  "key": key}
        for p in answer:
            name = ids.get(str(p.get("id", "")).strip())
            if name and p.get("visible", True):
                record["people"][name] += p.get("outfits", []) or []
        return record

    todo, reused, mismatched = [], [], []
    for scene in log["scenes"]:
        record = log["reads"].get(str(scene[0]))
        if record is None:
            todo.append(scene)
            continue
        people, header, frames = request(scene)
        if outdated(record, key_of(header, frames)):
            todo.append(scene)
            continue
        reused.append(record)
        if "key" not in record and (set(record["people"]) != set(people)
                                    or record.get("frames", []) != [i for i, _, _ in frames]):
            mismatched.append(f"shots {scene[0]}-{scene[1]}")
    print(f"  {len(todo)} to read, {len(reused)} reused", flush=True)
    report_unkeyed("costume_pass.json", reused, mismatched)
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
    from keyframes import load_costumes
    draft = path + ".draft"
    manifest.write_json_atomic(draft, out)
    try:
        load_costumes(draft, by_name)   # the decoder's own checks, before it becomes costumes.json
    except ValueError:
        os.remove(draft)
        raise
    os.replace(draft, path)
    dressed = sum(e["last_shot"] - e["first_shot"] + 1 for e in entries)
    print(f"Costumes: {len(entries)} entries over {dressed} shots -> {path}")


# ---------------------------------------------------------------------------
# style: one look line for the whole film
# ---------------------------------------------------------------------------

STYLE_SYSTEM = """You see frames sampled evenly across one film. Write the one sentence a video generation model will read before every shot so that its footage matches this film's look.

Say whether it is live-action or animation, whether it shows real actors and physical sets, the era of filmmaking it looks like, and the film stock with its visible grain, colour and contrast. Do not name the film, anyone in it, any place or any thing; do not describe the story or a particular shot.

Say nothing about the shape of the picture: no aspect ratio, and none of widescreen, anamorphic, letterbox, black bars or the name of a widescreen or large-screen format. The video model draws the words it reads, at a frame size that is already set.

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
