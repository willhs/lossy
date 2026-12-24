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
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, replace

import numpy as np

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


MIN_VOTERS = 2     # a neighbour vote decides only with at least this many voices behind its winner


def pick_line(text_pick: str | None, cands: list[str], voice: VoiceTraits | None,
              prev: str | None, traits: Mapping[str, CharacterTraits],
              silent: frozenset[str] = frozenset(), votes: Mapping[str, int] | None = None) -> Pick:
    """The rule (plans 0021, 0022): same voice keeps the previous speaker; else the neighbour vote
    if it has a clear winner; else the text pick if the voice fits it (and it is not the previous
    speaker on a change of voice); else the first fitting *person*; with nothing that fits, the
    text pick stands.

    Design characters (task 0022): one the casting rule calls ``silent`` is never picked by the
    voice (only a text pick with nothing fitting keeps it), and a design is never the fallback,
    because a design "fits" any voice and so absorbed human lines (R2-D2 5 -> 44 lines on SW4).
    ``votes``: how many film-wide neighbours with this voice stage 4 gave to each character."""
    if voice is None:
        return Pick(text_pick, "text: no voice read")

    def ok(c: str) -> bool:
        return c in traits and c not in silent and fits(traits[c], voice)

    if voice.same_as_previous is True and prev is not None and (prev == "narrator" or (prev in cands and ok(prev))):
        return Pick(prev, "voice: same as previous")
    pool = [c for c in cands if ok(c)]
    if voice.same_as_previous is False and prev in pool:
        pool.remove(prev)
    if votes:
        tally = sorted(((votes.get(c, 0), c) for c in pool), key=lambda t: -t[0])
        total = sum(n for n, _ in tally)
        if tally and tally[0][0] >= MIN_VOTERS and 2 * tally[0][0] > total:
            return Pick(tally[0][1], "voice: neighbours")
    if text_pick in pool:
        return Pick(text_pick, "text, voice fits")
    people = [c for c in pool if not traits[c].design]
    if people:
        return Pick(people[0], "voice: first fitting person")
    return Pick(text_pick, "text: no candidate fits the voice")


def pick_speakers(n_lines: int, text_picks: Mapping[int, str | None], candidates: Mapping[int, list[str]],
                  voices: Mapping[int, VoiceTraits], traits: Mapping[str, CharacterTraits],
                  silent: frozenset[str] = frozenset(), links: Mapping[int, bool | None] | None = None,
                  votes: Mapping[int, Mapping[str, int]] | None = None) -> dict[int, Pick]:
    """Every line in film order; each pick may lean on the one before (turn-taking).

    ``links`` (from voice embeddings, ``turn_links``) replace the model's own "same voice as the
    previous line?" read wherever they are given: a line with no link is "unclear"."""
    out: dict[int, Pick] = {}
    prev: str | None = None
    for i in range(n_lines):
        if i not in text_picks and i not in voices:
            prev = None
            continue
        v = voices.get(i)
        if links is not None:
            v = replace(v or VoiceTraits("unclear", None, "", None), same_as_previous=links.get(i))
        p = pick_line(text_picks.get(i), candidates.get(i, []), v, prev, traits, silent,
                      (votes or {}).get(i))
        out[i] = p
        prev = p.character
    return out


# ---------------------------------------------------------------------------
# Task 0022: same speaker from voice embeddings (measured distances, not a yes/no read)
# ---------------------------------------------------------------------------

EMBED_FILE = "voice_embeddings.npz"
SAME_QUANTILE = 0.95   # same_cut: above 95% of cosines between voices read as opposite sexes
DIFF_QUANTILE = 0.10   # diff_cut: below 90% of cosines between the two halves of one line


@dataclass(frozen=True)
class Embeddings:
    model: str
    vecs: dict[int, np.ndarray]      # line index -> unit vector
    half_cosines: list[float]        # cosine between the two halves of each long line


def load_embeddings(out_dir: str) -> Embeddings:
    with np.load(os.path.join(out_dir, EMBED_FILE)) as z:
        vecs = {int(i): v for i, v in zip(z["lines"], z["vecs"])}
        halves = z["halves"]
        model = str(z["model"])
    return Embeddings(model=model, vecs=vecs,
                      half_cosines=[float(np.dot(a, b)) for a, b in halves] if len(halves) else [])


def save_embeddings(out_dir: str, model: str, vecs: Mapping[int, np.ndarray],
                    halves: Sequence[tuple[np.ndarray, np.ndarray]]) -> str:
    path = os.path.join(out_dir, EMBED_FILE)
    lines = sorted(vecs)
    dim = len(next(iter(vecs.values()))) if vecs else 0
    tmp = path + ".tmp.npz"
    np.savez(tmp, model=np.array(model), lines=np.array(lines, dtype=np.int64),
             vecs=np.array([vecs[i] for i in lines], dtype=np.float32).reshape(len(lines), dim),
             halves=np.array(halves, dtype=np.float32).reshape(len(halves), 2, dim))
    os.replace(tmp, path)
    return path


@dataclass(frozen=True)
class Cuts:
    same: float     # cosine at or above: same speaker
    diff: float     # cosine below: a different speaker; between the two: unclear


def _quantile(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    if not xs:
        raise ValueError("no cosines to calibrate from")
    k = min(int(q * len(xs)), len(xs) - 1)
    return xs[k]


def calibrate(vecs: Mapping[int, np.ndarray], voices: Mapping[int, VoiceTraits],
              half_cosines: Sequence[float]) -> Cuts:
    """Label-free cuts. Different speakers by construction: two lines whose voices were read as
    opposite sexes. Same speaker by construction: the two halves of one long line."""
    male = [vecs[i] for i, v in voices.items() if v.sex == "male" and i in vecs]
    female = [vecs[i] for i, v in voices.items() if v.sex == "female" and i in vecs]
    cross = (np.array(male) @ np.array(female).T).ravel().tolist() if male and female else []
    same = _quantile(cross, SAME_QUANTILE)
    diff = min(_quantile(list(half_cosines), DIFF_QUANTILE), same)
    return Cuts(same=same, diff=diff)


def _cos(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.dot(a, b))     # vectors are stored unit-length


def turn_links(n_lines: int, vecs: Mapping[int, np.ndarray], cuts: Cuts) -> dict[int, bool | None]:
    """Same speaker as the line before? True / False / None (unclear, or a line has no vector)."""
    out: dict[int, bool | None] = {}
    for i in range(1, n_lines):
        if i in vecs and i - 1 in vecs:
            c = _cos(vecs[i], vecs[i - 1])
            out[i] = True if c >= cuts.same else False if c < cuts.diff else None
    return out


def neighbour_votes(vecs: Mapping[int, np.ndarray], text_picks: Mapping[int, str | None],
                    cuts: Cuts) -> dict[int, dict[str, int]]:
    """For each line, the text picks of every other line whose voice is at least ``cuts.same``
    close: a film-wide vote on whose voice this is."""
    idx = sorted(vecs)
    if not idx:
        return {}
    close = (np.array([vecs[i] for i in idx]) @ np.array([vecs[i] for i in idx]).T) >= cuts.same
    np.fill_diagonal(close, False)
    out: dict[int, dict[str, int]] = {}
    for r, a in enumerate(idx):
        tally: dict[str, int] = {}
        for c in np.flatnonzero(close[r]):
            name = text_picks.get(idx[c])
            if name:
                tally[name] = tally.get(name, 0) + 1
        if tally:
            out[a] = tally
    return out


# ---------------------------------------------------------------------------
# Task 0023: name voices from certain lines, then name every line by the nearest named voice
# ---------------------------------------------------------------------------

MIN_SEEDS = 2      # a name gets a voice only from at least this many certain lines
SEED = "seed: certain line"   # the basis of a seed's pick


def seed_lines(vecs: Mapping[int, np.ndarray], text_picks: Mapping[int, str | None],
               candidates: Mapping[int, list[str]], voices: Mapping[int, VoiceTraits],
               traits: Mapping[str, CharacterTraits], silent: frozenset[str] = frozenset()) -> dict[int, str]:
    """Lines whose speaker is near certain: with a vector, exactly one candidate left once silent
    designs and names whose sex/age does not fit the line's voice read are dropped, and stage 4's
    text pick is that same name. Two independent sources agreeing; a disagreement is no seed."""
    seeds: dict[int, str] = {}
    for i in vecs:
        v = voices.get(i)
        pool = [c for c in candidates.get(i, []) if c in traits and c not in silent
                and (v is None or fits(traits[c], v))]
        if len(pool) == 1 and text_picks.get(i) == pool[0]:
            seeds[i] = pool[0]
    return seeds


@dataclass(frozen=True)
class VoiceCentroid:
    vec: np.ndarray     # unit mean of the name's seed vectors
    bias: float         # its mean cosine to every line in the film: how "average" this voice is
    seeds: int


def voice_centroids(vecs: Mapping[int, np.ndarray], seeds: Mapping[int, str],
                    min_seeds: int = MIN_SEEDS) -> dict[str, VoiceCentroid]:
    """One voice per seeded name. ``bias`` is subtracted when scoring: a role name that is many
    people ("stormtrooper") averages to a vector close to everyone and would win by being average."""
    by: dict[str, list[np.ndarray]] = {}
    for i, name in seeds.items():
        if i in vecs:
            by.setdefault(name, []).append(vecs[i])
    if not by:
        return {}
    film = np.array([vecs[i] for i in sorted(vecs)])
    out: dict[str, VoiceCentroid] = {}
    for name, vs in by.items():
        if len(vs) < min_seeds:
            continue
        c = np.mean(vs, axis=0)
        c = c / np.linalg.norm(c)
        out[name] = VoiceCentroid(vec=c, bias=float((film @ c).mean()), seeds=len(vs))
    return out


def pick_seeded(i: int, vec: np.ndarray | None, text_pick: str | None, cands: list[str],
                seeds: Mapping[int, str], cents: Mapping[str, VoiceCentroid], fallback: Pick) -> Pick:
    """A seed keeps its name. Otherwise the candidate whose seeded voice is nearest (cosine minus
    bias), but only when stage 4's own pick can be scored too: a name with no voice cannot be
    compared, so a line whose text pick has none (or is not a candidate, e.g. narrator) keeps
    ``fallback`` rather than being forced onto a name that merely has seeds."""
    if i in seeds:
        return Pick(seeds[i], SEED)
    if vec is None or text_pick not in cands or text_pick not in cents:
        return fallback
    scored = [c for c in cands if c in cents]
    if len(scored) < 2:
        return fallback
    best = max(scored, key=lambda c: float(vec @ cents[c].vec) - cents[c].bias)
    return Pick(best, VOICE_NEAREST)


VOICE_NEAREST = "voice: nearest seeded voice"
OTHER_TURN = "voice: runner-up, other turn of the subtitle"


def seeded_scores(vec: np.ndarray, cands: list[str], cents: Mapping[str, VoiceCentroid]) -> list[tuple[float, str]]:
    """(cosine minus bias, name) for each candidate with a seeded voice, best first."""
    return sorted(((float(vec @ cents[c].vec) - cents[c].bias, c) for c in cands if c in cents), reverse=True)


def distinct_turns(picks: Mapping[int, Pick], dialog: list[dict], vecs: Mapping[int, np.ndarray],
                   candidates: Mapping[int, list[str]], cents: Mapping[str, VoiceCentroid]) -> dict[int, Pick]:
    """Task 0024: the turns of one split subtitle ("- A - B") are different speakers, by the
    subtitle convention. When two turns hold the same name and at least one was named by the
    voice, the voice-named turn with the smaller margin (best minus runner-up) takes its best
    candidate not held by another turn. Seeds and text/v6 picks are never moved."""
    out = dict(picks)
    groups: dict[int, list[int]] = {}
    for j, s in enumerate(manifest.subtitle_of(dialog)):
        if "part" in dialog[j] and j in out:
            groups.setdefault(s, []).append(j)
    for group in groups.values():
        for _ in range(len(group)):
            names = [out[j].character for j in group]
            dup = next((n for n in names if n is not None and names.count(n) > 1), None)
            if dup is None:
                break
            movable = []
            for j in group:
                if out[j].character != dup or out[j].basis != VOICE_NEAREST or j not in vecs:
                    continue
                held = {out[k].character for k in group if k != j}
                sc = seeded_scores(vecs[j], candidates.get(j, []), cents)
                alt = next(((s, c) for s, c in sc if c not in held), None)
                if alt is not None:
                    movable.append((sc[0][0] - alt[0], j, alt[1]))
            if not movable:
                break
            _, j, name = min(movable)
            out[j] = Pick(name, OTHER_TURN)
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
            with manifest.writing(text_path) as part:
                shutil.copyfile(speakers, part)
    if not os.path.exists(text_path):
        sys.exit("Error: speakers.json not found. Run stage4 first.")
    with open(text_path) as f:
        text_data = json.load(f)
    text_picks = {int(k): v.get("character") for k, v in text_data.get("assignments", {}).items()}

    no_ask = getattr(args, "no_ask", False)    # re-pick from the saved reads only: no model call
    traits_path = os.path.join(out_dir, TRAITS_FILE)
    log = {"model": config.ENCODE_MODEL, "pad_s": PAD_S, "lines": {}}
    if os.path.exists(traits_path):
        with open(traits_path) as f:
            prev_log = json.load(f)
        if no_ask or (prev_log.get("model") == log["model"] and prev_log.get("pad_s") == PAD_S):
            log = prev_log
    todo = [] if no_ask else [i for i in range(len(dialog)) if str(i) not in log["lines"]]
    print(f"Voice traits: {len(log['lines'])} cached, {len(todo)} to ask, in batches of {BATCH}", flush=True)
    wav_path = encode.extract_audio(args.video, out_dir) if todo else ""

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

    import voice_casting

    voices = {int(k): VoiceTraits(**v) for k, v in log["lines"].items()}
    traits = {c["name"]: traits_of(c) for c in characters}
    cast = encode._build_shot_character_map(characters)
    cands = {i: encode._candidate_characters_for_line(line, shots, cast, args.candidate_pad)
             for i, line in enumerate(dialog)}
    silent = frozenset(voice_casting.silent_designs(characters, text_picks))
    links = votes = None
    emb: Embeddings | None = None
    embed_info: dict = {}
    if getattr(args, "embeddings", True) and os.path.exists(os.path.join(out_dir, EMBED_FILE)):
        emb = load_embeddings(out_dir)
        cuts = calibrate(emb.vecs, voices, emb.half_cosines)
        links = turn_links(len(dialog), emb.vecs, cuts)
        if getattr(args, "neighbour_votes", True):
            votes = neighbour_votes(emb.vecs, text_picks, cuts)
        embed_info = {"model": emb.model, "lines": len(emb.vecs), "same_cut": round(cuts.same, 4),
                      "diff_cut": round(cuts.diff, 4), "votes": votes is not None}
        print(f"Embeddings: {len(emb.vecs)} lines, same >= {cuts.same:.3f}, different < {cuts.diff:.3f}, "
              f"links {sum(v is True for v in links.values())} same / {sum(v is False for v in links.values())} "
              f"different, neighbour votes {'on' if votes is not None else 'off'}")
    picks = pick_speakers(len(dialog), text_picks, cands, voices, traits, silent, links, votes)
    if getattr(args, "seeded", False):
        if emb is None:
            sys.exit(f"Error: --seeded needs {EMBED_FILE} (run `encode.py voice-embed` first).")
        # a pick a split turn inherited from its whole subtitle (task 0024) never seeds a voice
        own = {i: p for i, p in text_picks.items()
               if not text_data.get("assignments", {}).get(str(i), {}).get("inherited")}
        seeds = seed_lines(emb.vecs, own, cands, voices, traits, silent)
        cents = voice_centroids(emb.vecs, seeds)
        picks = {i: pick_seeded(i, emb.vecs.get(i), text_picks.get(i), cands.get(i, []), seeds, cents, p)
                 for i, p in picks.items()}
        if getattr(args, "distinct_turns", True):
            picks = distinct_turns(picks, dialog, emb.vecs, cands, cents)
        embed_info["seeded"] = {"seeds": len(seeds), "min_seeds": MIN_SEEDS,
                                "inherited_text_picks": len(text_picks) - len(own),
                                "distinct_turns": getattr(args, "distinct_turns", True),
                                "voices": {n: c.seeds for n, c in sorted(cents.items())}}
        print(f"Seeded: {len(seeds)} certain lines, {len(cents)} named voices")
        if getattr(args, "sight", False):
            import speaker_sight
            if not os.path.exists(os.path.join(out_dir, speaker_sight.SIGHT_FILE)):
                sys.exit(f"Error: --sight needs {speaker_sight.SIGHT_FILE} (run `encode.py sight` first).")
            tracks, lines_done = speaker_sight.load_tracks(out_dir)
            sight, sight_info = speaker_sight.line_sights(tracks, characters, cands)
            rule = speaker_sight.DEFAULT_RULE
            before = picks
            orders = speaker_sight.voice_orders(emb.vecs, cands, cents, silent)
            picks = speaker_sight.fuse(picks, sight, cands, orders, rule)
            sight_info.update({"rule": rule.label, "lines_done": len(lines_done),
                               "changed": sum(picks[i].character != before[i].character for i in picks)})
            embed_info["sight"] = sight_info
            print(f"Sight: {sight_info['named_tracks']} of {len(tracks)} face tracks named, "
                  f"{sight_info['changed']} picks changed ({rule.label})")
    text_assign = text_data.get("assignments", {})
    data = {
        "format": "v1",
        "model": text_data.get("model"),
        "voices": {"model": log["model"], "pad_s": PAD_S, "candidate_pad": args.candidate_pad,
                   "lines_read": len(voices), "silent_designs": sorted(silent),
                   "embeddings": embed_info or None},
        "assignments": {str(i): {"character": p.character,
                                 "confidence": text_assign.get(str(i), {}).get("confidence", 0.0),
                                 "text_pick": text_picks.get(i), "basis": p.basis}
                        for i, p in sorted(picks.items())},
    }
    manifest.write_json_atomic(manifest.speakers_path(out_dir), data)
    changed = sum(p.character != text_picks.get(i) for i, p in picks.items())
    print(f"speakers.json: {len(picks)} lines, {changed} changed from the text pick, "
          f"{len(dialog) - len(voices)} with no voice read")
