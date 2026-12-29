"""On-disk contract for the lossy pipeline.

Single source of truth for:
  * The ``shots.json`` v2 schema (see ``load_shots`` / ``save_shots``)
  * Filename and directory conventions for clips, audio, speech, and progress
    files (see the ``*_path`` / ``*_dir`` helpers)

Stages communicate by files on disk (ADR-002). Historically the v1/v2 format
check and ``f"{idx:04d}.mp4"`` string literals were reinvented in every
reader, so a schema tweak meant grepping five modules. This module removes
the duplication.

The two top-level encode artifacts:
  * ``shot_index.json`` — shot boundaries + keyframe filenames (stage 1, from
    PySceneDetect). Where the shots are.
  * ``shots.json`` — per-shot descriptions + the dialog timeline (stage 2).
    What the shots are: the compressed film itself.

v1 ``shots.json`` (a flat list of shots) is no longer supported on the
decode side. Encode stage 2 has emitted v2 since the format was introduced,
so the only places v1 still lives are stage 3's fixture tests.
"""

import contextlib
import json
import os
import subprocess


PROMPTS_FORMAT_VERSION = "v2"


@contextlib.contextmanager
def writing(path: str, may_write_nothing: bool = False):
    """A name beside ``path`` to write to, which becomes ``path`` when the block ends cleanly.

    A kill mid-write then leaves ``path`` as it was (usually absent), never half a new file that
    a resume takes for a finished one. ``tools/rules_check.py`` fails a write that goes round it.
    The name keeps the extension, which ffmpeg and numpy read. A block that writes nothing
    raises, unless ``may_write_nothing``.
    """
    root, ext = os.path.splitext(path)
    part = f"{root}.part{ext}"
    try:
        yield part
    except BaseException:
        if os.path.exists(part):
            os.remove(part)
        raise
    if may_write_nothing and not os.path.exists(part):
        return
    os.replace(part, path)


def write_json_atomic(path: str, payload) -> None:
    """Write JSON so a kill mid-write leaves the old file or the new one, never half.

    Progress files are rewritten every few shots for days. capped_run stops a
    run with SIGTERM, then SIGKILL after a grace; a signal landing inside a
    plain ``json.dump`` left a truncated file that every resume then failed to
    parse, so the run could not restart without a human (research 0030).
    """
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(payload, f, indent=2)
    os.replace(tmp, path)


# ---------------------------------------------------------------------------
# Top-level file paths
# ---------------------------------------------------------------------------

def shot_index_path(output_dir: str) -> str:
    return os.path.join(output_dir, "shot_index.json")


def shots_path(output_dir: str) -> str:
    return os.path.join(output_dir, "shots.json")


def characters_path(output_dir: str) -> str:
    return os.path.join(output_dir, "characters.json")


def character_sheets_dir(output_dir: str) -> str:
    """Per-character reference sheets (``<name>_sheet.png``), a decode cache, next to the portraits."""
    return os.path.join(output_dir, "characters")


def keyframes_dir(output_dir: str) -> str:
    """Per-shot first frames (``kf_NNNN.png``) for the keyframe strategy, a decode cache."""
    return os.path.join(output_dir, "keyframes")


def decode_progress_path(output_dir: str, strategy: str) -> str:
    return os.path.join(output_dir, f"decode_progress_{strategy}.json")


def ab_progress_path(output_dir: str, strategy: str) -> str:
    return os.path.join(output_dir, f"ab_progress_{strategy}.json")


def audio_progress_path(output_dir: str, strategy: str) -> str:
    return os.path.join(output_dir, f"audio_progress_{strategy}.json")


def speech_progress_path(output_dir: str) -> str:
    return os.path.join(output_dir, "speech_progress.json")


def speakers_path(output_dir: str) -> str:
    return os.path.join(output_dir, "speakers.json")


def voice_map_path(output_dir: str) -> str:
    return os.path.join(output_dir, "voice_map.json")


def reconstructed_path(output_dir: str, strategy: str, audio_strategy: str | None = None) -> str:
    """Final stitched video path, prefixed with the film name for VLC distinguishability."""
    film = os.path.basename(os.path.normpath(output_dir))
    suffix = f"+{audio_strategy}" if audio_strategy else ""
    return os.path.join(output_dir, f"{film}_reconstructed_{strategy}{suffix}.mp4")


# ---------------------------------------------------------------------------
# Directories
# ---------------------------------------------------------------------------

def clips_dir(output_dir: str, strategy: str) -> str:
    return os.path.join(output_dir, "clips", strategy)


def ab_clips_dir(output_dir: str, strategy: str, arm: str) -> str:
    """Clips of one A/B arm. Arms share shot indices, so each gets its own dir."""
    return os.path.join(output_dir, "clips", f"{strategy}-ab", arm)


def audio_dir(output_dir: str, strategy: str) -> str:
    return os.path.join(output_dir, "audio", strategy)


def speech_dir(output_dir: str) -> str:
    return os.path.join(output_dir, "speech")


# ---------------------------------------------------------------------------
# Clip / audio / speech filename conventions
# ---------------------------------------------------------------------------
#
# Single-part shots use ``{idx:04d}.ext``. Split shots (long shots broken
# into N parts by a strategy) use ``{idx:04d}-{part:02d}.ext`` with part
# numbering starting at 1. Speech clips are one per global dialog line:
# ``{line_idx:04d}-{sub:02d}.mp3``, where sub is always 0 in v2.

def clip_filename(shot_idx: int, part: int | None = None, ext: str = ".mp4") -> str:
    if part is None:
        return f"{shot_idx:04d}{ext}"
    return f"{shot_idx:04d}-{part:02d}{ext}"


def clip_path(clips_dir_path: str, shot_idx: int, part: int | None = None,
              ext: str = ".mp4") -> str:
    return os.path.join(clips_dir_path, clip_filename(shot_idx, part, ext))


def audio_clip_filename(shot_idx: int, part: int | None = None,
                        ext: str = ".flac") -> str:
    return clip_filename(shot_idx, part, ext)


def audio_clip_path(audio_dir_path: str, shot_idx: int,
                    part: int | None = None, ext: str = ".flac") -> str:
    return os.path.join(audio_dir_path, audio_clip_filename(shot_idx, part, ext))


def speech_clip_filename(line_idx: int, sub_idx: int = 0) -> str:
    return f"{line_idx:04d}-{sub_idx:02d}.mp3"


def speech_clip_path(speech_dir_path: str, line_idx: int, sub_idx: int = 0) -> str:
    return os.path.join(speech_dir_path, speech_clip_filename(line_idx, sub_idx))


def _run_ffmpeg(cmd: list[str], context: str) -> subprocess.CompletedProcess:
    """Run an ffmpeg/ffprobe command, raising with its stderr if it fails.

    A failed encode that goes unchecked silently yields a missing or empty
    output file downstream, so every call site should route through here
    instead of a bare ``subprocess.run(..., capture_output=True)``.
    """
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"{context} failed: {result.stderr.strip()}")
    return result


def ffmpeg_to(cmd: list[str], context: str, may_write_nothing: bool = False) -> None:
    """Run an ffmpeg command whose last argument is its output file, which appears only once whole.

    A stitch takes hours, and one stopped half way used to leave a cut-off file that the next
    either choked on or took for the whole thing (research 0064).
    """
    with writing(cmd[-1], may_write_nothing) as part:
        _run_ffmpeg([*cmd[:-1], part], context)


def probe_duration(path: str) -> float:
    """Get a media file's real duration via ffprobe (ground truth, not nominal)."""
    result = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "csv=p=0",
            path,
        ],
        capture_output=True,
        text=True,
    )
    return float(result.stdout.strip())


def clip_exists_for_shot(clips_dir_path: str, shot_idx: int,
                         ext: str = ".mp4") -> bool:
    """True if either the single-part clip or the first split part exists.

    Presence of the *first* part says nothing about the rest, so this is not
    enough on its own to call a split shot done -- see ``existing_clip_parts``.
    """
    primary = clip_path(clips_dir_path, shot_idx, None, ext)
    first_part = clip_path(clips_dir_path, shot_idx, 1, ext)
    return os.path.exists(primary) or os.path.exists(first_part)


def existing_clip_parts(clips_dir_path: str, shot_idx: int,
                        expected_parts: int, ext: str = ".mp4") -> list[str]:
    """Paths of the clips on disk for a shot, or [] if any are missing.

    A shot is only resumable when every one of its parts survived: an
    interrupted long shot leaves the first part(s) written and the rest
    absent, and adopting that as complete would silently truncate the film.
    Returns paths in part order, matching how generation emits them.
    """
    if expected_parts <= 1:
        primary = clip_path(clips_dir_path, shot_idx, None, ext)
        return [primary] if os.path.exists(primary) else []

    paths = [clip_path(clips_dir_path, shot_idx, p + 1, ext)
             for p in range(expected_parts)]
    return paths if all(os.path.exists(p) for p in paths) else []


# ---------------------------------------------------------------------------
# shots.json (v2 format)
# ---------------------------------------------------------------------------
#
# Shape:
#   {
#     "format": "v2",
#     "shots": [ { "index", "start_s", "end_s", "duration_s",
#                  "description": { "shot_type", "camera_movement", ...,
#                                   "sound" },
#                  "dialogue": [...],
#                  "camera_motion_detected": ..., "audio_detected": ...,
#                  "temporal_segments"?: [...] },
#                ... ],
#     "dialog":  [ { "text", "start_s", "end_s", "part"?: [k, n] }, ... ],
#     "style_prefix"?: "Live-action ... footage ..."   (encode.py style, optional)
#   }
#
# ``shots`` is the per-shot list. ``dialog`` is a global subtitle timeline
# used by speech TTS so that lines spanning shot boundaries are only spoken
# once.


def _read_v2(output_dir: str) -> dict:
    path = shots_path(output_dir)
    with open(path) as f:
        raw = json.load(f)

    if not (isinstance(raw, dict) and raw.get("format") == PROMPTS_FORMAT_VERSION):
        raise ValueError(
            f"{path}: expected v2 shots.json "
            f"({{'format': 'v2', 'shots': [...], 'dialog': [...]}}). "
            f"Re-run `python encode.py stage2 {output_dir}` to regenerate."
        )
    return raw


def load_shots(output_dir: str) -> tuple[list[dict], list[dict]]:
    """Read shots.json (v2) and return ``(shots, dialog)``, shots in index order.

    Raises ``FileNotFoundError`` if the file is missing, ``ValueError`` if
    it is not in v2 format. v1 flat-list shots are no longer supported on
    the decode side — re-run ``encode stage2`` to regenerate.
    """
    raw = _read_v2(output_dir)
    # Film order, whatever order the file is in. A resumed or retried stage 2
    # appends late shots at the end: the Star Wars IV encode lists 97 after 401,
    # 334 after 97 and 451 last. Every consumer walks this list in order, and
    # the stitch's boundary-locked timeline put those shots in the wrong place
    # in the film (research 0030).
    return sorted(raw["shots"], key=lambda s: s["index"]), raw.get("dialog", [])


def file_order(output_dir: str) -> list[int]:
    """Shot indices as `shots.json` lists them, which `encode_fingerprint` hashes."""
    return [s["index"] for s in _read_v2(output_dir)["shots"]]


def subtitle_of(dialog: list[dict]) -> list[int]:
    """The source subtitle's index for each dialog line.

    A subtitle holding two speakers is split into one dialog line per turn
    (``dialog_turns.split_turns``); each turn carries ``"part": [k, n]`` and
    the turns of one subtitle share its index. Unsplit dialog maps to itself.
    """
    out, s = [], -1
    for d in dialog:
        part = d.get("part")
        if part is None or part[0] == 0:
            s += 1
        out.append(s)
    return out


def load_style_prefix(output_dir: str) -> str:
    """The film's style prefix from shots.json's optional top-level ``style_prefix``.

    One sentence that anchors the render's look ("Live-action 1990s sitcom
    footage ... photographed on 35mm film"), placed ahead of the identity
    blocks on every shot. Empty when absent or the file is missing.
    """
    try:
        with open(shots_path(output_dir)) as f:
            raw = json.load(f)
    except FileNotFoundError:
        return ""
    value = raw.get("style_prefix", "") if isinstance(raw, dict) else ""
    return value.strip() if isinstance(value, str) else ""


def is_design(char: dict) -> bool:
    """A design character: masked, armoured, mechanical or a creature, whose look is its
    costume or shell (no human face to draw a sheet from).

    ``design`` is written by the encoder (``encode.py identity``, research 0050).
    ``keep_name`` is the older hand-set flag from before the no-manual-tweaks rule
    (ADR 0011); it is still read so old run dirs decode the same.
    """
    return bool(char.get("design") or char.get("keep_name"))


def save_shots(output_dir: str, shots: list[dict], dialog: list[dict]) -> str:
    path = shots_path(output_dir)
    data = {"format": PROMPTS_FORMAT_VERSION, "shots": shots, "dialog": dialog}
    # A re-encode rewrites this file wholesale; the style prefix comes from
    # its own stage (`encode.py style`) and must survive it.
    prefix = load_style_prefix(output_dir)
    if prefix:
        data["style_prefix"] = prefix
    write_json_atomic(path, data)
    return path


# ---------------------------------------------------------------------------
# Encode fingerprint
# ---------------------------------------------------------------------------
#
# Clips, audio and speech are all keyed by shot (or dialog-line) index, and
# nothing in those filenames says which *encode* produced them. Re-encoding a
# film renumbers shots -- a July re-encode of Star Wars IV shifted 1618 of
# 2069 -- so March audio for "shot 794" silently became audio for entirely
# different footage. A stitch happily muxed it and reported no error.
#
# The fingerprint pins a set of generated artifacts to the shot list they were
# made from, so that mismatch becomes an error instead of a wrong soundtrack.


def encode_fingerprint(output_dir: str) -> str:
    """Short stable hash of the current shot list's identity.

    Derived from the shot boundaries rather than stored in the file, so it
    works retroactively on output dirs encoded before this existed. Any
    re-encode that changes shot count, ordering or timings changes the hash.
    """
    import hashlib

    # File order, not load_shots' sorted order: fingerprints already stamped on
    # progress files (Star Wars IV: 8855b97c449f) were computed over the list
    # as stored, and must still match after load_shots started sorting.
    raw = _read_v2(output_dir)
    shots, dialog = raw["shots"], raw.get("dialog", [])
    h = hashlib.sha1()
    h.update(f"{len(shots)}|{len(dialog)}".encode())
    for s in shots:
        h.update(f"{s['index']}:{s['start_s']:.3f}:{s['end_s']:.3f};".encode())
    return h.hexdigest()[:12]


def check_encode_fingerprint(progress: dict, output_dir: str, label: str) -> bool:
    """True if `progress` belongs to the current shot list.

    Stamps the fingerprint when absent so existing progress files become
    protected from here on. Legacy files that predate stamping cannot be
    verified by hash, so they are also checked by mtime: a shots.json newer
    than the progress file means the encode moved on without it.
    """
    current = encode_fingerprint(output_dir)
    stored = progress.get("encode_fingerprint")

    if stored is None:
        shots_mtime = os.path.getmtime(shots_path(output_dir))
        progress["encode_fingerprint"] = current
        stale_by_time = progress.get("_mtime") and progress["_mtime"] < shots_mtime
        if stale_by_time:
            print(f"  Warning: {label} predates the current shots.json and cannot be "
                  f"verified; treat its contents as suspect.")
            return False
        return True

    if stored != current:
        print(f"  Error: {label} was generated from a different encode "
              f"({stored} != {current}).")
        print("  Its shot indices refer to different footage. Archive or delete it "
              "before regenerating, or the output will silently mix two encodes.")
        return False
    return True


# ---------------------------------------------------------------------------
# speakers.json / voice_map.json (decode-side sidecars; shots.json stays
# untouched). Both are optional: their loaders return {} when the file is
# absent, which is what makes speech generation's single-voice fallback work
# unchanged for output dirs that haven't run speaker attribution / casting.
# ---------------------------------------------------------------------------

def load_speakers(output_dir: str) -> dict[int, str | None]:
    """Read speakers.json (encode stage4 output) as ``{line_idx: character}``.

    ``character`` is a ``characters.json`` name, ``"narrator"``, or ``None``
    for lines Gemini couldn't confidently attribute. Returns ``{}`` if the
    file doesn't exist.
    """
    path = speakers_path(output_dir)
    if not os.path.exists(path):
        return {}
    with open(path) as f:
        data = json.load(f)
    return {
        int(idx): entry.get("character")
        for idx, entry in data.get("assignments", {}).items()
    }


def load_speech_overrides(output_dir: str) -> dict[int, str]:
    """Read the optional speech_overrides.json as ``{line_idx: spoken text}``.

    An override replaces the subtitle text sent to TTS (for example to reword
    a line the provider's content filter refuses); the clip keeps the line's
    own index and timing. Returns ``{}`` if the file doesn't exist.
    """
    path = os.path.join(output_dir, "speech_overrides.json")
    if not os.path.exists(path):
        return {}
    with open(path) as f:
        data = json.load(f)
    return {int(idx): text for idx, text in data.items()
            if isinstance(text, str) and text.strip()}


def load_voice_map(output_dir: str) -> dict[str, str | None]:
    """Read voice_map.json (voice_casting.py output) as ``{character: voice}``.

    A ``None`` voice marks a character who does not speak a human language.

    Returns ``{}`` if the file doesn't exist.
    """
    path = voice_map_path(output_dir)
    if not os.path.exists(path):
        return {}
    with open(path) as f:
        return json.load(f)
