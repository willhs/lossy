"""Telling speakers apart for encode stage 4 (research 0050, section 4, steps 2 and 3).

Step 2, "who is who" (no model): each candidate in the stage-4 prompt is shown as its display
name plus one distinguishing clause -- sex, age, build, hair and the scene's costume -- read
from its ``characters.json`` description and ``costumes.json``, so a two-hander is not two
identical "A real man, 20s ..." slices.

Step 3, the voice of each line (``encode.py voices``): Gemini hears each subtitle line's audio
(the line +/- 1 s) and reports only voice traits: sex, age band, accent, and whether it is the
same voice as the previous line. The pick is made here in code (``pick_speakers``) from those
traits, the line's candidates and stage 4's text pick. Nothing is tuned to a film or a label
(ADR 0011).
"""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import sys
import wave
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass

import manifest

AGE_BANDS = ("child", "teen", "young adult", "adult", "older")
PAD_S = 1.0            # audio either side of a line
BATCH = 20             # lines per call
TRAITS_FILE = "voice_traits.json"
TEXT_PICKS_FILE = "speakers_text.json"   # stage 4's text-only output, kept once by `voices`


# ---------------------------------------------------------------------------
# Step 2: who is who
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CharacterTraits:
    name: str
    display_name: str
    design: bool
    sex: str | None          # "male" | "female" | None
    age: str | None          # the description's own words ("early 20s")
    age_band: int | None     # index into AGE_BANDS
    build: str | None
    hair: str | None
    first_sentence: str


def age_band(years: int) -> int:
    return 0 if years < 13 else 1 if years < 20 else 2 if years < 30 else 3 if years < 50 else 4


_SENTENCE = re.compile(r"(?<=[.!?])\s+")
_AGE = re.compile(r"\b((?:early |mid-?|late )?(\d{2})s|(\d{1,3}) years old)\b", re.I)
_BUILD = re.compile(r"\b(?:a|an)\s+([a-z][a-z ,-]{0,40}?)\s+build\b", re.I)
_HAIR_BEFORE = re.compile(r"((?:[a-z-]+,?\s+){1,4})hair\b", re.I)
_HAIR_IS = re.compile(r"\bhair is ([^.;]+)", re.I)
_HAIR_STOP = {"a", "an", "and", "the", "with", "has", "have", "his", "her", "its", "their",
              "he", "she", "of", "is", "short-", "under"}


def _hair(text: str) -> str | None:
    m = _HAIR_IS.search(text)
    if m:   # "His hair is dark brown, medium-length, and wavy, brushed back ...": keep the short chunks
        kept = []
        for chunk in m.group(1).split(","):
            if len(chunk.split()) > 4:
                break
            kept.append(chunk.strip())
        if kept:
            return ", ".join(kept) + " hair"
    m = _HAIR_BEFORE.search(text)
    if not m:
        return None
    words = m.group(1).split()
    kept: list[str] = []
    for w in reversed(words):           # walk back from "hair" until a function word
        if w.lower().strip(",") in _HAIR_STOP:
            break
        kept.insert(0, w)
    return (" ".join(kept).strip(" ,") + " hair") if kept else None


def traits_of(character: dict) -> CharacterTraits:
    """Read the distinguishing traits from a character's description (no model)."""
    desc = (character.get("description") or "").strip()
    first = _SENTENCE.split(desc, maxsplit=1)[0] if desc else ""
    design = bool(character.get("design"))
    sex = None
    if not design:
        if re.search(r"\b(woman|girl|female)\b", first, re.I):
            sex = "female"
        elif re.search(r"\b(man|boy|male)\b", first, re.I):
            sex = "male"
    age = band = None
    m = _AGE.search(first) if not design else None
    if m:
        age = m.group(1)
        band = age_band(int(m.group(2) or m.group(3)))
    build = hair = None
    if not design:
        b = _BUILD.search(desc)
        build = b.group(1).strip(" ,") + " build" if b else None
        hair = _hair(desc)
    return CharacterTraits(name=character["name"], display_name=character.get("display_name") or character["name"],
                           design=design, sex=sex, age=age, age_band=band, build=build, hair=hair,
                           first_sentence=first)


def costume_at(scenes: list[dict], shot_index: int, name: str) -> str | None:
    """The costume sentence for ``name`` in the scene holding ``shot_index``, as 'wears ...'."""
    for scene in scenes:
        if scene["first_shot"] <= shot_index <= scene["last_shot"]:
            line = (scene.get("costumes") or {}).get(name)
            if not line:
                return None
            line = line.strip().rstrip(".")
            return re.sub(r"^(?:he|she|it|they)\s+(?:is wearing|are wearing|wears|wear)\s+", "wears ", line, flags=re.I)
    return None


def who_is_who(t: CharacterTraits, costume: str | None = None) -> str:
    """The one clause stage 4 shows for a candidate: display name, then what tells it apart."""
    if t.design:
        parts = [t.first_sentence.rstrip(".")[:80]]
    else:
        person = {"male": "man", "female": "woman"}.get(t.sex or "", "person")
        parts = [f"{person}, {t.age}" if t.age else person]
        parts += [p for p in (t.build, t.hair) if p]
    if costume:
        parts.append(costume)
    return f"{t.display_name}: " + "; ".join(p for p in parts if p)


def load_costume_scenes(output_dir: str) -> list[dict]:
    path = os.path.join(output_dir, "costumes.json")
    if not os.path.exists(path):
        return []
    with open(path) as f:
        data = json.load(f)
    return data.get("scenes", []) if isinstance(data, dict) else []


# ---------------------------------------------------------------------------
# Step 3: voice traits per line, pick in code
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class VoiceTraits:
    sex: str                       # "male" | "female" | "unclear"
    age_band: int | None
    accent: str
    same_as_previous: bool | None  # None = unclear


def parse_voice_entry(entry: dict) -> VoiceTraits:
    """One reply entry -> VoiceTraits; anything outside the vocabulary reads as unclear."""
    sex = str(entry.get("sex", "")).strip().lower()
    sex = sex if sex in ("male", "female") else "unclear"
    age = str(entry.get("age", "")).strip().lower()
    band = AGE_BANDS.index(age) if age in AGE_BANDS else None
    same = str(entry.get("same_voice_as_previous", "")).strip().lower()
    return VoiceTraits(sex=sex, age_band=band, accent=str(entry.get("accent", "") or "").strip()[:60],
                       same_as_previous=True if same == "yes" else False if same == "no" else None)


def fits(t: CharacterTraits, v: VoiceTraits) -> bool:
    """Could this character have this voice? Design characters' voices are not described: any."""
    if t.design:
        return True
    if t.sex and v.sex != "unclear" and t.sex != v.sex:
        return False
    if t.age_band is not None and v.age_band is not None and abs(t.age_band - v.age_band) > 1:
        return False
    return True


@dataclass(frozen=True)
class Pick:
    character: str | None
    basis: str


def pick_line(text_pick: str | None, cands: list[str], voice: VoiceTraits | None,
              prev: str | None, traits: Mapping[str, CharacterTraits]) -> Pick:
    """The rule (plan 0021): same voice keeps the previous speaker; otherwise the text pick if the
    voice fits it (and it is not the previous speaker on a change of voice), else the first
    candidate that fits; with nothing that fits, the text pick stands."""
    if voice is None:
        return Pick(text_pick, "text: no voice read")

    def ok(c: str) -> bool:
        return c in traits and fits(traits[c], voice)

    if voice.same_as_previous is True and prev is not None and (prev == "narrator" or (prev in cands and ok(prev))):
        return Pick(prev, "voice: same as previous")
    pool = [c for c in cands if ok(c)]
    if voice.same_as_previous is False and prev in pool:
        pool.remove(prev)
    if text_pick in pool:
        return Pick(text_pick, "text, voice fits")
    if pool:
        return Pick(pool[0], "voice: first fitting candidate")
    return Pick(text_pick, "text: no candidate fits the voice")


def pick_speakers(n_lines: int, text_picks: Mapping[int, str | None], candidates: Mapping[int, list[str]],
                  voices: Mapping[int, VoiceTraits], traits: Mapping[str, CharacterTraits]) -> dict[int, Pick]:
    """Every line in film order; each pick may lean on the one before (turn-taking)."""
    out: dict[int, Pick] = {}
    prev: str | None = None
    for i in range(n_lines):
        if i not in text_picks and i not in voices:
            prev = None
            continue
        p = pick_line(text_picks.get(i), candidates.get(i, []), voices.get(i), prev, traits)
        out[i] = p
        prev = p.character
    return out


def clip_wav(wav: wave.Wave_read, start_s: float, end_s: float, pad_s: float = PAD_S) -> bytes:
    """The line +/- pad, as WAV bytes in the source's own format."""
    rate, total = wav.getframerate(), wav.getnframes()
    a = max(int((start_s - pad_s) * rate), 0)
    b = min(int((end_s + pad_s) * rate), total)
    wav.setpos(a)
    frames = wav.readframes(max(b - a, 0))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as out:
        out.setnchannels(wav.getnchannels())
        out.setsampwidth(wav.getsampwidth())
        out.setframerate(rate)
        out.writeframes(frames)
    return buf.getvalue()


def batches(todo: list[int], size: int = BATCH) -> list[list[int]]:
    return [todo[k:k + size] for k in range(0, len(todo), size)]


VOICE_SYSTEM = """You are a dialogue editor listening to subtitle lines of a film. Each line comes as a short audio clip (the line with about one second either side, so a clip may also hold a bit of another voice) and the subtitle text being spoken.

For each numbered line, describe ONLY the voice that speaks that subtitle text. Do not name or guess who the speaker is.

Return a JSON object {"lines": [...]} with one entry per numbered line (not for a CONTEXT clip):
- "line": the line number (integer)
- "sex": "male", "female" or "unclear"
- "age": one of "child", "teen", "young adult", "adult", "older", "unclear"
- "accent": a few words (e.g. "American", "British RP", "processed / electronic", "unclear")
- "same_voice_as_previous": "yes", "no" or "unclear" -- is this the same voice that spoke the line immediately before it in the order given (the CONTEXT clip counts as the line before the first numbered line)?

Output ONLY valid JSON."""


def _voice_parts(idxs: list[int], dialog: list[dict], wav: wave.Wave_read, context: int | None) -> list:
    from google.genai import types

    parts: list = []
    if context is not None:
        parts.append(f'CONTEXT clip (the line before; do not report it): "{dialog[context]["text"].strip()}"')
        parts.append(types.Part.from_bytes(data=clip_wav(wav, dialog[context]["start_s"], dialog[context]["end_s"]),
                                           mime_type="audio/wav"))
    for i in idxs:
        parts.append(f'Line {i}: "{dialog[i]["text"].strip()}"')
        parts.append(types.Part.from_bytes(data=clip_wav(wav, dialog[i]["start_s"], dialog[i]["end_s"]),
                                           mime_type="audio/wav"))
    return parts


def run_voices(args) -> None:
    """encode.py voices: voice traits per dialog line from the film's audio, then the pick in code."""
    import config
    import encode
    import encode_stages

    out_dir = args.output_dir
    shots, dialog = manifest.load_shots(out_dir)
    with open(manifest.characters_path(out_dir)) as f:
        characters = json.load(f)["characters"]
    text_path = os.path.join(out_dir, TEXT_PICKS_FILE)
    speakers = manifest.speakers_path(out_dir)
    if os.path.exists(speakers):
        with open(speakers) as f:
            fresh = "voices" not in json.load(f)    # no "voices" key: stage4 wrote it, (re)keep it
        if fresh:
            shutil.copyfile(speakers, text_path)
    if not os.path.exists(text_path):
        sys.exit("Error: speakers.json not found. Run stage4 first.")
    with open(text_path) as f:
        text_data = json.load(f)
    text_picks = {int(k): v.get("character") for k, v in text_data.get("assignments", {}).items()}

    wav_path = encode.extract_audio(args.video, out_dir)
    traits_path = os.path.join(out_dir, TRAITS_FILE)
    log = {"model": config.ENCODE_MODEL, "pad_s": PAD_S, "lines": {}}
    if os.path.exists(traits_path):
        with open(traits_path) as f:
            prev_log = json.load(f)
        if prev_log.get("model") == log["model"] and prev_log.get("pad_s") == PAD_S:
            log = prev_log
    todo = [i for i in range(len(dialog)) if str(i) not in log["lines"]]
    print(f"Voice traits: {len(dialog) - len(todo)} cached, {len(todo)} to ask, in batches of {BATCH}", flush=True)

    import threading
    lock = threading.Lock()

    def ask(idxs: list[int]) -> None:
        client = encode_stages._client()
        with wave.open(wav_path, "rb") as wav:
            parts = _voice_parts(idxs, dialog, wav, idxs[0] - 1 if idxs[0] > 0 else None)
        try:
            reply = encode_stages._ask(client, parts, VOICE_SYSTEM)
        except encode_stages.Refused:
            print(f"  lines {idxs[0]}-{idxs[-1]}: refused", flush=True)
            return
        got = {}
        for entry in reply.get("lines", []) if isinstance(reply, dict) else []:
            try:
                i = int(entry.get("line"))
            except (TypeError, ValueError):
                continue
            if i in idxs:
                got[str(i)] = asdict(parse_voice_entry(entry))
        with lock:
            log["lines"].update(got)
            manifest.write_json_atomic(traits_path, log)
        print(f"  lines {idxs[0]}-{idxs[-1]}: {len(got)}/{len(idxs)} read", flush=True)

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        list(pool.map(ask, batches(todo)))

    voices = {int(k): VoiceTraits(**v) for k, v in log["lines"].items()}
    traits = {c["name"]: traits_of(c) for c in characters}
    cast = encode._build_shot_character_map(characters)
    cands = {i: encode._candidate_characters_for_line(line, shots, cast, args.candidate_pad)
             for i, line in enumerate(dialog)}
    picks = pick_speakers(len(dialog), text_picks, cands, voices, traits)
    text_assign = text_data.get("assignments", {})
    data = {
        "format": "v1",
        "model": text_data.get("model"),
        "voices": {"model": log["model"], "pad_s": PAD_S, "candidate_pad": args.candidate_pad,
                   "lines_read": len(voices)},
        "assignments": {str(i): {"character": p.character,
                                 "confidence": text_assign.get(str(i), {}).get("confidence", 0.0),
                                 "text_pick": text_picks.get(i), "basis": p.basis}
                        for i, p in sorted(picks.items())},
    }
    manifest.write_json_atomic(manifest.speakers_path(out_dir), data)
    changed = sum(p.character != text_picks.get(i) for i, p in picks.items())
    print(f"speakers.json: {len(picks)} lines, {changed} changed from the text pick, "
          f"{len(dialog) - len(voices)} with no voice read")
