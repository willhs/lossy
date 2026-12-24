"""FFmpeg stitching for the lossy decoder.

Handles concatenating generated video clips into a final reconstructed film,
with optional audio (SFX) and speech track muxing. All operations use FFmpeg
subprocess calls.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

import manifest
from manifest import _run_ffmpeg


def _ffmpeg_to(cmd: list[str], context: str) -> None:
    """Run an ffmpeg command whose last argument is a file a later stitch may reuse.

    Written beside it and renamed once whole: a stitch takes hours, and one stopped half
    way used to leave a cut-off file that the next either choked on or took for the whole
    thing (research 0064).
    """
    out = cmd[-1]
    root, ext = os.path.splitext(out)
    part = f"{root}.part{ext}"
    _run_ffmpeg([*cmd[:-1], part], context)
    os.replace(part, out)


def _copy_to(src: str, out: str) -> None:
    part = out + ".part"
    shutil.copy(src, part)
    os.replace(part, out)


# Speech lines one ffmpeg mixes at once. It opens them all, and Linux's usual limit is 1,024
# open files; it also makes silence for each from the start of its track up to the line, so
# one mix of a whole film's lines costs lines x film length.
SPEECH_MIX_BATCH = 100


def _mix_filter(delays_ms: list[int]) -> str:
    """-filter_complex that starts each input at its delay and sums them at full level."""
    delayed = [f"[{i}]adelay={ms}|{ms}[d{i}]" for i, ms in enumerate(delays_ms)]
    joined = "".join(f"[d{i}]" for i in range(len(delays_ms)))
    return ";".join(delayed) + f";{joined}amix=inputs={len(delays_ms)}:duration=longest:normalize=0"


def _premix_speech(clips: list[tuple[str, int]], work_dir: str) -> list[tuple[str, int]]:
    """Mix each run of SPEECH_MIX_BATCH lines into one float track; returns (track, delay_ms) like the input."""
    clips = sorted(clips, key=lambda c: c[1])
    tracks = []
    for n in range(0, len(clips), SPEECH_MIX_BATCH):
        batch = clips[n:n + SPEECH_MIX_BATCH]
        start = batch[0][1]
        track = os.path.join(work_dir, f"speech_{n:05d}.wav")
        inputs = [arg for path, _ in batch for arg in ("-i", path)]
        _run_ffmpeg(["ffmpeg", "-y", *inputs, "-filter_complex", _mix_filter([ms - start for _, ms in batch]),
                     "-c:a", "pcm_f32le", track], f"speech mix of lines {n}-{n + len(batch) - 1}")
        tracks.append((track, start))
    return tracks


def _stale_for_target(adjusted_path: str, target_duration: float) -> bool:
    """True if adjusted_path is missing or was built for a different target.

    Audio adjusted clips are cut to a target_duration derived from the
    (now shots.json-accurate) video's per-shot duration. Regen is normally
    keyed off source-clip mtime, but that misses the case where the video
    fix changes the *target* without the audio source clip itself changing
    -- without this check, stale audio_adjusted/ files silently keep chasing
    a pre-fix duration.
    """
    if not os.path.exists(adjusted_path):
        return True
    return abs(manifest.probe_duration(adjusted_path) - target_duration) > 1 / 24


def _stitch_audio(output_dir: str, audio_strategy: str, prompts: list[dict],
                  start_index: int | None) -> str | None:
    """Concatenate per-shot audio clips into a single audio track.

    Returns path to the combined audio file, or None if no audio clips exist.
    Audio clips are duration-adjusted to match original shot durations using
    FFmpeg's atrim/apad filters.
    """
    audio_dir = manifest.audio_dir(output_dir, audio_strategy)
    if not os.path.exists(audio_dir):
        return None

    # Load audio progress for clip metadata
    progress_path = manifest.audio_progress_path(output_dir, audio_strategy)
    audio_meta = {}
    if os.path.exists(progress_path):
        with open(progress_path) as f:
            audio_meta = json.load(f).get("clips", {})

    if start_index is not None:
        prompts = [p for p in prompts if p["index"] >= start_index]

    # Build per-shot audio files, adjusting duration to match original
    adjusted_dir = os.path.join(output_dir, "audio_adjusted", audio_strategy)
    os.makedirs(adjusted_dir, exist_ok=True)

    audio_entries = []
    for entry in prompts:
        idx = entry["index"]
        idx_str = str(idx)
        target_duration = entry["duration_s"]

        if idx_str in audio_meta:
            clips = audio_meta[idx_str]
        else:
            # Try to find clips on disk by convention
            clips = []
            for ext in (".mp3", ".flac"):
                filename = manifest.audio_clip_filename(idx, None, ext)
                if os.path.exists(os.path.join(audio_dir, filename)):
                    clips = [{"path": filename, "duration_s": target_duration}]
                    break

        if not clips:
            # Generate silence for this shot
            silence_path = os.path.join(adjusted_dir, manifest.clip_filename(idx, None, ".wav"))
            if _stale_for_target(silence_path, target_duration):
                _ffmpeg_to(
                    ["ffmpeg", "-y", "-f", "lavfi", "-i",
                     "anullsrc=r=44100:cl=stereo",
                     "-t", str(target_duration),
                     silence_path],
                    f"silence generation for shot {idx}",
                )
            audio_entries.append(silence_path)
            continue

        if len(clips) == 1:
            # Single clip -- trim or pad to match target duration
            clip_path = os.path.join(audio_dir, clips[0]["path"])
            adjusted_path = os.path.join(adjusted_dir, manifest.clip_filename(idx, None, ".wav"))
            # Regenerate if source clip is newer than adjusted (stale cache),
            # or the target duration itself changed since adjusted was built.
            needs_regen = _stale_for_target(adjusted_path, target_duration) or (
                os.path.exists(adjusted_path)
                and os.path.getmtime(clip_path) > os.path.getmtime(adjusted_path))
            if needs_regen:
                _ffmpeg_to(
                    ["ffmpeg", "-y", "-i", clip_path,
                     "-af", f"apad=whole_dur={target_duration},atrim=0:{target_duration}",
                     "-ar", "44100", "-ac", "2",
                     "-t", str(target_duration),
                     adjusted_path],
                    f"single-clip audio adjust for shot {idx}",
                )
            audio_entries.append(adjusted_path)
        else:
            # Multiple clips (split shot) -- play the parts back to back, as
            # the picture does (an audio crossfade shortens the sound but not
            # the picture), then adjust. Always rebuilt: a cached file of the
            # right length can still hold short, padded sound.
            adjusted_path = os.path.join(adjusted_dir, manifest.clip_filename(idx, None, ".wav"))
            inputs = []
            for c in clips:
                inputs += ["-i", os.path.join(audio_dir, c["path"])]
            streams = "".join(
                f"[{i}:a]aresample=44100,aformat=sample_fmts=fltp:"
                f"channel_layouts=stereo,asetpts=PTS-STARTPTS[a{i}];"
                for i in range(len(clips))
            )
            streams += "".join(f"[a{i}]" for i in range(len(clips)))
            _ffmpeg_to(
                ["ffmpeg", "-y"] + inputs +
                ["-filter_complex",
                 f"{streams}concat=n={len(clips)}:v=0:a=1,"
                 f"apad=whole_dur={target_duration},atrim=0:{target_duration}",
                 "-ar", "44100", "-ac", "2",
                 "-t", str(target_duration),
                 adjusted_path],
                f"split-shot audio adjust for shot {idx}",
            )
            audio_entries.append(adjusted_path)

    if not audio_entries:
        return None

    # Concatenate all adjusted audio into one track
    concat_file = os.path.join(output_dir, f"audio_concat_{audio_strategy}.txt")
    with open(concat_file, "w") as f:
        for path in audio_entries:
            f.write(f"file '{os.path.abspath(path)}'\n")

    audio_track_path = os.path.join(output_dir, f"audio_track_{audio_strategy}.wav")
    _run_ffmpeg(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0",
         "-i", concat_file, "-c", "copy",
         audio_track_path],
        f"audio concat for {audio_strategy}",
    )

    print(f"  Audio track: {audio_track_path}")
    return audio_track_path


def _stitch_speech(output_dir: str, prompts: list[dict],
                   start_index: int | None) -> str | None:
    """Build a time-aligned speech track from per-line TTS clips.

    Each clip is placed at its global SRT timestamp using FFmpeg adelay and
    mixed into a single track matching the duration of the stitched shots.
    Clips outside the stitched window are excluded.
    """
    speech_dir = manifest.speech_dir(output_dir)
    if not os.path.exists(speech_dir):
        return None

    progress_path = manifest.speech_progress_path(output_dir)
    if not os.path.exists(progress_path):
        return None
    with open(progress_path) as f:
        speech_progress = json.load(f)

    try:
        _, global_dialog = manifest.load_shots(output_dir)
    except (FileNotFoundError, ValueError):
        return None

    return _stitch_speech_global(prompts, speech_dir, output_dir,
                                 speech_progress, global_dialog)


def _stitch_speech_global(shots: list[dict], speech_dir: str, output_dir: str,
                          speech_progress: dict, global_dialog: list[dict]) -> str | None:
    """v2: build speech track by placing clips at global SRT timestamps.

    All clips are mixed into a single continuous track using FFmpeg adelay.
    Clips outside the stitched window are excluded. Delays are relative to
    the start of the first stitched shot so the track aligns with the video.
    """
    if not shots:
        return None

    clips = speech_progress.get("clips", {})

    window_start = shots[0]["start_s"]
    total_duration = sum(p["duration_s"] for p in shots)
    window_end = window_start + total_duration

    # Iterate only generated clips (not all dialog lines) for efficiency
    active_clips = []
    for idx_str, clip_meta in sorted(clips.items(), key=lambda x: int(x[0])):
        i = int(idx_str)
        if i >= len(global_dialog):
            continue
        entry = global_dialog[i]
        if entry["start_s"] >= window_end or entry["end_s"] <= window_start:
            continue
        clip_path = os.path.join(speech_dir, clip_meta["path"])
        if not os.path.exists(clip_path):
            continue
        delay_ms = max(0, int((entry["start_s"] - window_start) * 1000))
        active_clips.append((clip_path, delay_ms))

    speech_track_path = os.path.join(output_dir, "speech_track.wav")

    if not active_clips:
        _run_ffmpeg(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
             "-t", str(total_duration), speech_track_path],
            "speech track silence generation",
        )
        print(f"  Speech track: {speech_track_path} (silence — no clips in window)")
        return speech_track_path

    if len(active_clips) == 1:
        clip_path, delay_ms = active_clips[0]
        _run_ffmpeg(
            ["ffmpeg", "-y", "-i", clip_path,
             "-af", (f"adelay={delay_ms}|{delay_ms},"
                     f"apad=whole_dur={total_duration},"
                     f"atrim=0:{total_duration}"),
             "-ar", "44100", "-ac", "2", "-t", str(total_duration),
             speech_track_path],
            "speech track single-clip build",
        )
    else:
        with tempfile.TemporaryDirectory(dir=output_dir, prefix="speech_mix_") as work_dir:
            if len(active_clips) > SPEECH_MIX_BATCH:
                active_clips = _premix_speech(active_clips, work_dir)
            inputs = [arg for path, _ in active_clips for arg in ("-i", path)]
            _run_ffmpeg(
                ["ffmpeg", "-y", *inputs,
                 "-filter_complex", (f"{_mix_filter([ms for _, ms in active_clips])},"
                                     f"apad=whole_dur={total_duration},atrim=0:{total_duration}[out]"),
                 "-map", "[out]",
                 "-ar", "44100", "-ac", "2", "-t", str(total_duration),
                 speech_track_path],
                "speech track mix",
            )

    print(f"  Speech track: {speech_track_path}")
    return speech_track_path


def _probe_duration(clip_path: str) -> float:
    """Get video duration via ffprobe. Raises if ffprobe cannot parse the file."""
    return manifest.probe_duration(clip_path)


def _retime_clip(clip_path: str, adjusted_path: str, target_duration: float,
                 actual_duration: float) -> None:
    """Trim or slow a single clip to hit target_duration, writing to adjusted_path."""
    # Boundary-locked targets can dip to near-zero (or, in pathological
    # cases, negative) if prior shots ran long -- floor to one frame so
    # ffmpeg always gets a valid trim; any residual gets caught up by
    # later shots rather than producing a degenerate clip here.
    target_duration = max(target_duration, 1 / 24)
    speed_factor = target_duration / actual_duration if actual_duration > 0 else 1.0

    # A relative "close enough" threshold (e.g. 5%) leaves multiple frames
    # of residual on longer clips, which then compounds across shots under
    # boundary-locked retiming. Compare absolute difference against one
    # frame instead so every shot lands as close to its target as ffmpeg's
    # own frame-boundary trim precision allows.
    if abs(target_duration - actual_duration) < 1 / 24:
        _copy_to(clip_path, adjusted_path)
    elif speed_factor < 1.0:
        # Clip is longer than the target. Trim (cut off the tail) instead of
        # speeding it up -- avoids the fast-motion "squeeze" artifact on short
        # shots. Same output duration as the speed-up would give.
        _ffmpeg_to(
            ["ffmpeg", "-i", clip_path, "-t", f"{target_duration}",
             "-an", "-y", adjusted_path],
            f"trim adjust for {clip_path}",
        )
    else:
        # Clip is shorter than the target: slow it down to fill the shot
        # (trimming can't lengthen a clip).
        _ffmpeg_to(
            ["ffmpeg", "-i", clip_path, "-filter:v", f"setpts={speed_factor}*PTS",
             "-an", "-y", adjusted_path],
            f"setpts adjust for {clip_path}",
        )


# Letterbox bars the model bakes into the picture.
#
# The full run's first 50 shots came back with 13 of them (26%) carrying ~23%
# of frame height as black bars top and bottom -- baked into the pixels, not
# container metadata. They are scattered rather than clustered, so consecutive
# shots flip between ~2.35:1 and the native 1.82:1 and the film visibly jumps
# aspect ratio at the cut. No prompt token predicts which shots get them; it
# reads as the model associating "cinematic wide shot" with a widescreen
# matte, and it hits vistas and corridors that the interior-only dress
# rehearsal never exercised.
#
# So the bars are removed at stitch time rather than by re-rendering: detect
# them, crop them off, and scale back to the clip's own dimensions so every
# shot reaches the concat at one consistent size.
#
# Only bars thicker than this fraction of height are treated as a matte. A
# couple of dark rows are ordinary picture content (a night sky, a shadowed
# ceiling) and cropping those would zoom the shot for no reason.
LETTERBOX_MIN_FRACTION = 0.06
LETTERBOX_MAX_FRACTION = 0.40   # beyond this it is not a matte, it is a dark shot
LETTERBOX_LUMA_LIMIT = 24       # cropdetect's black threshold

# On by default -- the flicker is a defect, not a look. Set LOSSY_STRIP_LETTERBOX=0
# to keep the mattes, e.g. to compare a stitch before and after.
STRIP_LETTERBOX = os.environ.get("LOSSY_STRIP_LETTERBOX", "1") not in ("0", "false", "no")


def _detect_letterbox(clip_path: str) -> tuple[int, int, int, int] | None:
    """Detect baked-in letterbox bars. Returns (w, h, x, y) to keep, or None.

    Uses ffmpeg's own cropdetect over a sample of frames rather than a
    hand-rolled luminance scan, so a single bright frame cannot talk the
    whole clip out of a crop it needs.
    """
    try:
        probe = _run_ffmpeg(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", clip_path],
            f"probe size for {clip_path}",
        )
        width, height = (int(v) for v in probe.stdout.strip().split("x")[:2])
    except (RuntimeError, ValueError):
        return None

    # cropdetect reports on stderr; a non-zero exit here is not fatal to the
    # stitch, it just means we leave the clip alone.
    try:
        result = _run_ffmpeg(
            ["ffmpeg", "-i", clip_path,
             "-vf", f"cropdetect=limit={LETTERBOX_LUMA_LIMIT}:round=2:reset=0",
             "-frames:v", "60", "-f", "null", "-"],
            f"cropdetect for {clip_path}",
        )
    except RuntimeError:
        return None

    crop = None
    for line in result.stderr.splitlines():
        marker = line.rfind("crop=")
        if marker != -1:
            crop = line[marker + len("crop="):].strip()
    if not crop:
        return None

    try:
        cw, ch, cx, cy = (int(v) for v in crop.split(":")[:4])
    except ValueError:
        return None
    if cw <= 0 or ch <= 0 or ch > height:
        return None

    trimmed = (height - ch) / height
    if not (LETTERBOX_MIN_FRACTION <= trimmed <= LETTERBOX_MAX_FRACTION):
        return None
    # Only vertical mattes are in scope; a horizontal crop here would be
    # pillarboxing, which this run has never produced.
    if cw != width:
        return None
    return cw, ch, cx, cy


def _strip_letterbox(clip_path: str, out_path: str,
                     box: tuple[int, int, int, int] | None = None) -> bool:
    """Crop detected bars and scale back to the clip's original size.

    Returns True if a crop was applied and written to out_path. The scale-back
    matters: the concat demuxer needs every clip at identical dimensions, and
    a cropped-but-unscaled shot would otherwise force a re-encode of the whole
    film or fail outright.
    """
    if box is None:
        box = _detect_letterbox(clip_path)
    if box is None:
        return False
    cw, ch, cx, cy = box

    probe = _run_ffmpeg(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", clip_path],
        f"probe size for {clip_path}",
    )
    width, height = (int(v) for v in probe.stdout.strip().split("x")[:2])

    _ffmpeg_to(
        ["ffmpeg", "-i", clip_path,
         "-vf", f"crop={cw}:{ch}:{cx}:{cy},scale={width}:{height}:flags=lanczos",
         "-an", "-y", out_path],
        f"letterbox crop for {clip_path}",
    )
    return True


def _strip_letterbox_group(clip_paths: list[str], work_dir: str) -> list[str]:
    """De-letterbox every part of one shot using a single shared crop.

    The crop is detected once, on the first part, and applied to all of them.
    Detecting per part would let two halves of the same shot land on crops a
    few pixels apart, which reintroduces the jump this is meant to remove --
    only now in the middle of a shot rather than at a cut.
    """
    if not clip_paths:
        return clip_paths
    box = _detect_letterbox(clip_paths[0])
    if box is None:
        return clip_paths

    os.makedirs(work_dir, exist_ok=True)
    out_paths = []
    for src in clip_paths:
        dst = os.path.join(work_dir, os.path.basename(src))
        if os.path.exists(dst) and os.path.getmtime(dst) >= os.path.getmtime(src):
            out_paths.append(dst)
            continue
        try:
            out_paths.append(dst if _strip_letterbox(src, dst, box=box) else src)
        except RuntimeError:
            out_paths.append(src)  # a failed crop must not lose the shot
    return out_paths


# Seconds of dissolve over the join between chained parts of one shot.
#
# OFF by default. It was added to hide a visible hitch at each join, but that
# hitch turned out to be a bug: the conditioning frame handed to the next part
# was ~4 frames before the end of the previous one, so every part rewound and
# replayed those frames. With that fixed the join discontinuity fell from 14.4
# to 2.3 and the dissolve has nothing left to hide -- while costing a visible
# doubled-edge artifact, since blending two moments of a moving subject shows
# both positions at once.
#
# Kept because it is the right tool if a join ever needs masking again; set
# LOSSY_CROSSFADE=0.24 to switch it back on.
CROSSFADE_S = float(os.environ.get("LOSSY_CROSSFADE", "0"))
XFADE_FPS = 25  # common rate the parts are normalised onto before dissolving


def _crossfade_parts(part_paths: list[str], out_path: str, fade_s: float) -> str | None:
    """Merge one shot's parts into a single clip, dissolving at each join.

    Returns the merged path, or None if ffmpeg could not do it (in which case
    the caller keeps the un-merged parts and the join stays visible).
    """
    durations = [_probe_duration(p) for p in part_paths]
    if any(d <= fade_s for d in durations):
        return None  # a part shorter than the dissolve cannot host it

    inputs = []
    for p in part_paths:
        inputs += ["-i", p]

    # Retiming leaves each part at its own effective frame rate (setpts changes
    # the timing, not the count), and xfade refuses inputs whose rates differ.
    # Normalise every part onto a common rate and timebase first.
    filters = [f"[{i}:v]fps={XFADE_FPS},settb=AVTB,format=yuv420p[n{i}]"
               for i in range(len(part_paths))]

    # Chain the dissolves: each xfade consumes the running result and the next
    # part, and its offset is where the outgoing clip should start fading.
    label = "n0"
    running = durations[0]
    for i in range(1, len(part_paths)):
        out_label = f"v{i}"
        offset = running - fade_s
        filters.append(
            f"[{label}][n{i}]xfade=transition=fade:duration={fade_s}:offset={offset}[{out_label}]"
        )
        running += durations[i] - fade_s
        label = out_label

    _run_ffmpeg(
        ["ffmpeg", *inputs, "-filter_complex", ";".join(filters),
         "-map", f"[{label}]", "-an", "-y", out_path],
        f"crossfade join for {os.path.basename(out_path)}",
    )
    if os.path.exists(out_path) and os.path.getsize(out_path) > 0:
        return out_path
    return None


def _retime_shot_clips(clip_paths: list[str], original_duration: float,
                       adjusted_dir: str) -> list[str]:
    """Produce this shot's adjusted clip(s), matching original_duration.

    Single-part shots are trimmed/slowed as a whole (existing behavior).
    Split shots (multiple chained parts) get the group's frame-quantization/
    remainder-flooring overshoot spread evenly across every part via a shared
    setpts factor, rather than dumped entirely onto the last part --
    concentrating the whole group's correction on one clip produced visibly
    unnatural speed-ramps (up to ~7x) on that segment. Non-final parts are
    never trimmed (only speed-adjusted): trimming would cut into the frames
    the next part's I2V generation was seeded from, breaking chaining
    continuity, whereas setpts preserves every frame (including the seed
    frame) and just compresses/expands its timing. The last part still
    absorbs a final, now much smaller, correction (via _retime_clip, which
    may trim) to snap the group's total to within one frame of
    original_duration -- the shared factor alone leaves a small residual
    per part from ffmpeg's own frame-boundary rounding on each independent
    setpts re-encode, and that residual compounds across parts.

    original_duration is boundary-locked (the caller passes how much time
    this shot needs to occupy to catch the running timeline back up to its
    true absolute end_s), so it can differ run-to-run even when the source
    clips haven't changed. Cache invalidation therefore checks the existing
    adjusted output's actual duration against the target, not just mtimes.
    """
    adjusted_paths = [
        os.path.join(adjusted_dir, f"{os.path.splitext(os.path.basename(p))[0]}.mp4")
        for p in clip_paths
    ]

    # Strip any baked-in matte before retiming, so the timeline maths and the
    # concat both see one consistent frame size.
    if STRIP_LETTERBOX:
        clip_paths = _strip_letterbox_group(
            clip_paths, os.path.join(adjusted_dir, "unletterboxed"))

    mtime_stale = any(
        not os.path.exists(ap) or os.path.getmtime(cp) > os.path.getmtime(ap)
        for cp, ap in zip(clip_paths, adjusted_paths)
    )
    target_stale = mtime_stale or (
        abs(sum(_probe_duration(p) for p in adjusted_paths) - original_duration) > 1 / 24
    )
    if not target_stale:
        return adjusted_paths

    if len(clip_paths) == 1:
        clip_path, adjusted_path = clip_paths[0], adjusted_paths[0]
        actual_duration = _probe_duration(clip_path)
        _retime_clip(clip_path, adjusted_path, original_duration, actual_duration)
        return adjusted_paths

    # Split shot: distribute the group's correction evenly across all parts.
    raw_durations = [_probe_duration(p) for p in clip_paths]
    raw_total = sum(raw_durations)

    if raw_total <= 0 or original_duration <= 0:
        # Degenerate case -- no sane factor to compute. Copy parts through
        # unchanged rather than produce zero/negative-length clips.
        for clip_path, adjusted_path in zip(clip_paths, adjusted_paths):
            _copy_to(clip_path, adjusted_path)
        return adjusted_paths

    uniform_factor = original_duration / raw_total

    # Apply the shared factor to every part except the last.
    for clip_path, adjusted_path, raw_duration in zip(
        clip_paths[:-1], adjusted_paths[:-1], raw_durations[:-1]
    ):
        part_target = raw_duration * uniform_factor
        if abs(part_target - raw_duration) < 1 / 24:
            _copy_to(clip_path, adjusted_path)
        else:
            _ffmpeg_to(
                ["ffmpeg", "-i", clip_path, "-filter:v", f"setpts={uniform_factor}*PTS",
                 "-an", "-y", adjusted_path],
                f"split-shot setpts adjust for {clip_path}",
            )

    # Last part closes the gap between what the earlier parts actually landed
    # on (post frame-rounding) and the group's true target, so the group's
    # total still snaps to within one frame despite each independent setpts
    # re-encode's own rounding.
    earlier_achieved_total = sum(_probe_duration(p) for p in adjusted_paths[:-1])
    last_clip_path, last_adjusted_path = clip_paths[-1], adjusted_paths[-1]
    remaining_budget = original_duration - earlier_achieved_total

    if remaining_budget <= 0:
        # Earlier parts alone already meet/exceed the shot's budget -- no
        # room left to give the last part. Copy it through unchanged rather
        # than produce a zero/negative-length clip.
        _copy_to(last_clip_path, last_adjusted_path)
    else:
        last_actual = raw_durations[-1]
        _retime_clip(last_clip_path, last_adjusted_path, remaining_budget, last_actual)

    return adjusted_paths


NATIVE_AUDIO = "native"


def _scale_filter(scale: str) -> str:
    """ffmpeg -vf for --scale WxH: Lanczos, as research 0025 upscaled its one-stage clips."""
    m = re.fullmatch(r"(\d+)x(\d+)", scale)
    if not m:
        raise ValueError(f"--scale must be WxH, e.g. 1280x704; got {scale!r}")
    return f"scale={m.group(1)}:{m.group(2)}:flags=lanczos"


def extract_native_audio(output_dir: str, shot_groups: list[tuple[dict, list[str]]]) -> int:
    """Pull each video clip's own soundtrack out as the ``native`` audio strategy.

    LTX-2.5 generates synced audio with every clip, but stitching retimes clips
    with ``-an``, so that sound never reaches the film. This writes it to
    ``audio/native/`` with an ``audio_progress_native.json`` in the same shape an
    audio strategy writes, so ``_stitch_audio`` places, crossfades and pads it
    exactly as it does MMAudio. Clips with no audio stream get no entry (the
    stitch fills silence). Idempotent: a part already extracted and newer than
    its clip is kept. Returns the number of shots with native audio.
    """
    audio_dir = manifest.audio_dir(output_dir, NATIVE_AUDIO)
    os.makedirs(audio_dir, exist_ok=True)
    progress_path = manifest.audio_progress_path(output_dir, NATIVE_AUDIO)
    clips: dict[str, list[dict]] = {}
    if os.path.exists(progress_path):
        with open(progress_path) as f:
            clips = json.load(f).get("clips", {})

    for entry, clip_paths in shot_groups:
        idx = entry["index"]
        parts = []
        for part_idx, clip_path in enumerate(clip_paths):
            part = None if len(clip_paths) == 1 else part_idx + 1
            name = manifest.audio_clip_filename(idx, part, ".flac")
            out = os.path.join(audio_dir, name)
            if not (os.path.exists(out) and os.path.getmtime(out) >= os.path.getmtime(clip_path)):
                if not _has_audio_stream(clip_path):
                    parts = []
                    break
                _ffmpeg_to(["ffmpeg", "-y", "-i", clip_path, "-vn", "-c:a", "flac", out],
                           f"native audio extract for {os.path.basename(clip_path)}")
            parts.append({"path": name, "duration_s": _probe_duration(out)})
        if parts:
            clips[str(idx)] = parts
        else:
            clips.pop(str(idx), None)

    manifest.write_json_atomic(progress_path, {
        "clips": clips, "encode_fingerprint": manifest.encode_fingerprint(output_dir)})
    return sum(1 for entry, _ in shot_groups if str(entry["index"]) in clips)


def _has_audio_stream(path: str) -> bool:
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
         "-of", "csv=p=0", path], capture_output=True, text=True)
    return bool(probe.stdout.strip())


def _stitch_range(output_dir: str, strategy_name: str, prompts_full: list[dict],
                  clips_meta: dict, clips_dir: str, adjusted_dir: str,
                  start_index: int | None, end_index: int | None,
                  output_path: str, audio_strategy: str | None,
                  speech_voice: str | None, music_strategy: str | None = None,
                  label: str = "film", scale: str | None = None) -> str | None:
    """Stitch a range of clips into a single video with optional audio.

    Filters prompts to start_index <= index <= end_index, collects and
    speed-adjusts clips, concatenates via FFmpeg, and optionally muxes
    audio/speech tracks. Returns the output path, or None if no clips found.
    """
    # Filter prompts to range
    prompts = prompts_full
    if start_index is not None:
        prompts = [p for p in prompts if p["index"] >= start_index]
    if end_index is not None:
        prompts = [p for p in prompts if p["index"] <= end_index]

    # Collect existing clips in order, grouped by shot so a split shot's
    # parts can be corrected as a unit (see _retime_shot_clips).
    shot_groups = []  # list of (entry, [clip_path, ...])
    for entry in prompts:
        idx = entry["index"]
        idx_str = str(idx)

        if idx_str in clips_meta:
            paths = [
                os.path.join(clips_dir, clip_info["path"])
                for clip_info in clips_meta[idx_str]
            ]
            paths = [p for p in paths if os.path.exists(p)]
        else:
            single_path = manifest.clip_path(clips_dir, idx)
            paths = [single_path] if os.path.exists(single_path) else []

        if paths:
            shot_groups.append((entry, paths))

    if not shot_groups:
        print(f"  No clips found for {label}.")
        return None

    total_clips = sum(len(paths) for _, paths in shot_groups)
    print(f"Stitching {total_clips} clips ({len(shot_groups)} shots) for {label}...")

    # Speed-adjust each clip (reuses cached adjusted clips). Targets are
    # boundary-locked, not just duration-locked: each shot is retimed to
    # close the gap between the running actual position and this shot's
    # true absolute end_s, so small per-shot rounding residuals (ffmpeg's
    # -t trims to the nearest frame) get corrected out shot-by-shot instead
    # of silently accumulating across the whole scene.
    os.makedirs(adjusted_dir, exist_ok=True)

    concat_list = []
    running_pos = shot_groups[0][0]["start_s"]
    faded = 0
    for entry, clip_paths in shot_groups:
        target_duration = entry["end_s"] - running_pos

        # A dissolve overlaps its two sides, so the shot would come up short
        # by fade x (parts - 1). Ask the retimer for that much extra and the
        # merged result lands back on the boundary-locked target.
        n_joins = len(clip_paths) - 1
        fade = CROSSFADE_S if n_joins > 0 else 0.0
        adjusted_paths = _retime_shot_clips(
            clip_paths, target_duration + fade * n_joins, adjusted_dir)

        if fade and len(adjusted_paths) > 1:
            merged_path = os.path.join(
                adjusted_dir,
                f"{os.path.splitext(os.path.basename(adjusted_paths[0]))[0]}_xf.mp4")
            merged = _crossfade_parts(adjusted_paths, merged_path, fade)
            if merged:
                adjusted_paths = [merged]
                faded += n_joins

        concat_list.extend(adjusted_paths)
        running_pos += sum(_probe_duration(p) for p in adjusted_paths)
    if faded:
        print(f"  Crossfaded {faded} internal joins ({CROSSFADE_S:.2f}s each)")

    # Write range-specific concat file
    range_suffix = ""
    if start_index is not None or end_index is not None:
        range_suffix = f"_{start_index or 'start'}-{end_index or 'end'}"
    concat_file = os.path.join(output_dir, f"concat_{strategy_name}{range_suffix}.txt")
    with open(concat_file, "w") as f:
        for path in concat_list:
            f.write(f"file '{os.path.abspath(path)}'\n")

    # Concatenate video.
    #
    # Re-encode rather than stream-copy. Retiming leaves every clip at its own
    # effective frame rate (setpts changes timing, not frame count) and the
    # crossfaded shots come back at a normalised 25fps, so a copy-concat mixes
    # timebases and emits colliding timestamps -- ffmpeg reports "non
    # monotonically increasing dts" and the result plays choppy with black
    # flashes at shot boundaries. One uniform encode costs a couple of minutes
    # of local CPU and no GPU time.
    _run_ffmpeg(
        [
            "ffmpeg", "-f", "concat", "-safe", "0",
            "-i", concat_file,
            # Picture only: a retimed clip that was copied still has its own
            # sound, and the film's sound is _mux_audio's job.
            "-an",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
            "-pix_fmt", "yuv420p", "-r", str(XFADE_FPS),
            *(["-vf", _scale_filter(scale)] if scale else []),
            "-fps_mode", "cfr", "-y", output_path,
        ],
        f"video concat for {label}",
    )

    print(f"  Saved to {output_path}")

    # Report stats
    total_original = sum(entry["duration_s"] for entry, _ in shot_groups)
    print(f"  Original duration: {total_original:.1f}s ({total_original / 60:.1f}min)")
    print(f"  Clips used: {total_clips}")

    if audio_strategy == NATIVE_AUDIO:
        n = extract_native_audio(output_dir, shot_groups)
        print(f"  Native clip audio: {n} of {len(shot_groups)} shots")

    # Mux audio (auto-discovers all available audio strategies if none specified)
    _mux_audio(output_dir, output_path, concat_list, prompts_full,
               audio_strategy, speech_voice, music_strategy)

    return output_path



def _audio_matches_encode(output_dir: str, strategy: str) -> bool:
    """Whether a strategy's audio belongs to the CURRENT encode.

    Auto-discovery sweeps in every directory under audio/, and clips are keyed
    only by shot index -- nothing in the filename says which encode produced
    them. Re-encoding renumbers shots, so March audio for "shot 794" silently
    became audio for entirely different footage, and the mux reported no
    error. The middle-third render shipped with speech and ambience tracks
    built from clips dated March, June and 1 August, none of which had ever
    been generated for that encode.

    manifest.check_encode_fingerprint already refuses mismatched *progress*
    files; this closes the same hole on the stitch's mux path, which never
    consulted it.
    """
    progress_path = manifest.audio_progress_path(output_dir, strategy)
    if not os.path.exists(progress_path):
        # No progress file means no run-identity to check. Fall back to
        # mtime: audio older than the shot list it claims to describe cannot
        # belong to it.
        audio_root = manifest.audio_dir(output_dir, strategy)
        shots = manifest.shots_path(output_dir)
        if os.path.isdir(audio_root) and os.path.exists(shots):
            if os.path.getmtime(audio_root) < os.path.getmtime(shots):
                print(f"  Skipping {strategy} audio: predates the current encode.")
                return False
        return True

    try:
        with open(progress_path) as f:
            progress = json.load(f)
    except (OSError, json.JSONDecodeError):
        return False

    progress["_mtime"] = os.path.getmtime(progress_path)
    if not manifest.check_encode_fingerprint(
            progress, output_dir, f"{strategy} audio"):
        print(f"  Skipping {strategy} audio: built from a different encode.")
        return False
    return True


# Final-mix peak control. Applied on EVERY audio path right before the AAC mux
# (research 0023 defect 12, 0026: the mux peaked at full scale).
#   * level=disabled: alimiter's default auto-level re-normalises the output
#     back up after limiting, which silently undoes the ceiling.
#   * 4x oversampling (44.1k -> 176.4k): the ceiling then holds on the
#     inter-sample (true) peak, not just the sample peak.
#   * 0.8 linear (-1.9 dBFS): leaves room for AAC encode overshoot, so the
#     muxed file stays at or below -1 dBTP.
TRACK_SAMPLE_RATE = 44100
LIMITER_OVERSAMPLE_RATE = TRACK_SAMPLE_RATE * 4
LIMITER_CEILING = 0.8


def _true_peak_limiter() -> str:
    return (
        f"aresample={LIMITER_OVERSAMPLE_RATE},"
        f"alimiter=limit={LIMITER_CEILING}:level=disabled,"
        f"aresample={TRACK_SAMPLE_RATE}"
    )


def _single_track_filter(vol_db: float) -> str:
    """-af chain for the one-track path: gain, then the true-peak limiter."""
    return f"volume={vol_db}dB,{_true_peak_limiter()}"


def _mix_filter_complex(vols_db: list[float]) -> str:
    """-filter_complex for the multi-track path: per-track gain, amix, limiter."""
    filters = [f"[{i}]volume={vol}dB[v{i}]" for i, vol in enumerate(vols_db)]
    mix_inputs = "".join(f"[v{i}]" for i in range(len(vols_db)))
    filters.append(
        f"{mix_inputs}amix=inputs={len(vols_db)}:duration=longest:normalize=0,"
        f"{_true_peak_limiter()}[out]"
    )
    return ";".join(filters)


def _mux_audio(output_dir: str, video_path: str, concat_list: list[str],
               prompts_full: list[dict], audio_strategy: str | None,
               speech_voice: str | None, music_strategy: str | None = None):
    """Build and mux audio/speech tracks into a video file.

    If audio_strategy is given, only that SFX track is used. Otherwise,
    auto-discovers all audio strategy directories and mixes them together.
    If music_strategy is given, its track is overlaid at full volume on top
    of the SFX track (music dominates for music-bucket shots).
    """
    # Compute actual adjusted video durations per shot
    shot_durations = {}
    for adjusted_path in concat_list:
        basename = os.path.splitext(os.path.basename(adjusted_path))[0]
        idx_str = basename.split("-")[0]
        idx = int(idx_str)
        dur = _probe_duration(adjusted_path)
        shot_durations[idx] = shot_durations.get(idx, 0) + dur

    # Diagnostic tripwire: flag any shot whose corrected video duration still
    # deviates from shots.json by more than ~1 frame (24fps) -- should be rare
    # now that _retime_shot_clips corrects split-shot overshoot, but a
    # regression here would otherwise silently re-desync audio placement.
    FRAME_TOLERANCE_S = 1 / 24
    stitched_prompts = []
    for p in prompts_full:
        if p["index"] in shot_durations:
            actual = shot_durations[p["index"]]
            deviation = actual - p["duration_s"]
            if abs(deviation) > FRAME_TOLERANCE_S:
                print(
                    f"  Warning: shot {p['index']} duration deviates from "
                    f"shots.json by {deviation:+.3f}s ({actual:.3f}s vs "
                    f"{p['duration_s']:.3f}s expected)"
                )
            patched = dict(p)
            patched["duration_s"] = actual
            stitched_prompts.append(patched)

    # Build SFX track(s)
    audio_tracks = []
    if audio_strategy:
        strategies = [audio_strategy]
    else:
        # Auto-discover all audio strategy directories
        audio_root = os.path.join(output_dir, "audio")
        if os.path.isdir(audio_root):
            # native is an alternative to the generated ambience, never mixed
            # in with it unasked (--audio-strategy native selects it).
            strategies = sorted(
                d for d in os.listdir(audio_root)
                if os.path.isdir(os.path.join(audio_root, d)) and d != NATIVE_AUDIO
            )
        else:
            strategies = []

    strategies = [s for s in strategies if _audio_matches_encode(output_dir, s)]

    for strat in strategies:
        track = _stitch_audio(output_dir, strat, stitched_prompts, None)
        if track and os.path.exists(track):
            audio_tracks.append((strat, track))

    # Build music track (music-bucket shots only; silence elsewhere)
    music_track = None
    if music_strategy:
        music_track = _stitch_audio(output_dir, music_strategy, stitched_prompts, None)
        if music_track and not os.path.exists(music_track):
            music_track = None

    # Build speech track
    speech_track = None
    if speech_voice:
        speech_track = _stitch_speech(output_dir, stitched_prompts, None)

    # Collect all tracks to mix, with volume levels:
    #   Music strategies (-4 dB): prominent but not overpowering
    #   SFX strategies (-8 dB): ducked under music and dialogue
    #   Explicit music_strategy track (0 dB): full volume (legacy path)
    #   Speech is boosted to be clearly audible over everything
    SPEECH_VOLUME_DB = 6  # boost speech

    def _strategy_vol(strat: str) -> int:
        return -4 if "music" in strat else -8

    sfx_tracks = [(t, _strategy_vol(strat)) for strat, t in audio_tracks]
    if music_track:
        sfx_tracks.append((music_track, 0))
    if speech_track and os.path.exists(speech_track):
        sfx_tracks.append((speech_track, SPEECH_VOLUME_DB))

    # Determine final audio to mux
    audio_to_mux = None
    if len(sfx_tracks) > 1:
        combined_label = audio_strategy or "all"
        combined_path = os.path.join(output_dir, f"combined_audio_{combined_label}.wav")
        inputs = []
        for t, _vol in sfx_tracks:
            inputs.extend(["-i", t])
        _run_ffmpeg(
            ["ffmpeg", "-y"] + inputs +
            ["-filter_complex", _mix_filter_complex([v for _t, v in sfx_tracks]),
             "-map", "[out]",
             combined_path],
            "combined audio mix",
        )
        audio_to_mux = combined_path
    elif len(sfx_tracks) == 1:
        track, vol = sfx_tracks[0]
        filtered_path = os.path.join(output_dir, "single_audio_filtered.wav")
        _run_ffmpeg(
            ["ffmpeg", "-y", "-i", track, "-af", _single_track_filter(vol), filtered_path],
            "single audio track volume filter",
        )
        audio_to_mux = filtered_path

    if audio_to_mux:
        muxed_path = video_path.replace(".mp4", "_with_audio.mp4")
        # Explicit -t (video's real length) instead of -shortest: audio and
        # video are now built to the same target duration by construction,
        # so any mismatch here indicates a bug upstream rather than expected
        # drift -- -shortest would silently absorb it instead of surfacing it.
        video_duration = _probe_duration(video_path)
        audio_duration = _probe_duration(audio_to_mux)
        if abs(audio_duration - video_duration) > 1 / 24:
            print(
                f"  Warning: muxed audio length ({audio_duration:.3f}s) "
                f"differs from video length ({video_duration:.3f}s) by "
                f"more than 1 frame"
            )
        try:
            _run_ffmpeg(
                ["ffmpeg", "-y",
                 "-i", video_path,
                 "-i", audio_to_mux,
                 "-map", "0:v:0", "-map", "1:a:0",
                 "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                 "-t", f"{video_duration}",
                 muxed_path],
                "final audio/video mux",
            )
        except RuntimeError:
            # The picture took hours, so it is kept; but a silent film is not a finished one.
            print(f"  Error: audio mux failed; {video_path} is kept, without sound")
            if os.path.exists(muxed_path):
                os.remove(muxed_path)
            raise
        else:
            os.replace(muxed_path, video_path)
            labels = [s for s in strategies if any(s in t for t in audio_tracks)]
            if speech_track and os.path.exists(speech_track):
                labels.append("speech")
            print(f"  {'+'.join(labels)} muxed into {video_path}")


def _refuse_other_encode(progress: dict, output_dir: str, label: str) -> None:
    """Exit if a progress file is stamped with another encode: its numbers name other shots or lines."""
    stored = progress.get("encode_fingerprint")
    current = manifest.encode_fingerprint(output_dir)
    if stored is not None and stored != current:
        sys.exit(f"Error: the {label} in {output_dir} were made from another encode ({stored} != {current}). "
                 f"Archive or delete them, then make them again. Nothing was stitched.")


def _shots_missing_clips(prompts: list[dict], clips_meta: dict, clips_dir: str) -> list[int]:
    """Shots with no clip on disk, or with fewer parts than were rendered."""
    missing = []
    for p in prompts:
        listed = clips_meta.get(str(p["index"]))
        paths = ([os.path.join(clips_dir, c["path"]) for c in listed] if listed is not None
                 else [manifest.clip_path(clips_dir, p["index"])])
        if not paths or not all(os.path.exists(path) for path in paths):
            missing.append(p["index"])
    return missing


def stitch_clips(args):
    """Concatenate all clips into a single reconstructed video.

    Speed-adjusts each clip to match original shot duration using FFmpeg's
    setpts filter. Uses clip metadata from decode_progress.json when available,
    falls back to ffprobe for clips without metadata.

    If a scenes.json file exists in the output directory, also produces
    separate videos for each named scene range.
    """
    output_dir = args.output_dir
    strategy_name = args.strategy
    clips_dir = manifest.clips_dir(output_dir, strategy_name)

    if not os.path.exists(clips_dir):
        clips_dir_flat = os.path.join(output_dir, "clips")
        if os.path.exists(clips_dir_flat):
            clips_dir = clips_dir_flat
        else:
            print(f"Error: {clips_dir} not found. Run decode first.")
            sys.exit(1)

    try:
        prompts_full, _ = manifest.load_shots(output_dir)
    except FileNotFoundError:
        print(f"Error: {manifest.shots_path(output_dir)} not found. Run encoder first.")
        sys.exit(1)

    # Load clip metadata from progress (try per-strategy, fall back to legacy)
    progress_path = manifest.decode_progress_path(output_dir, strategy_name)
    if not os.path.exists(progress_path):
        progress_path = os.path.join(output_dir, "decode_progress.json")
    clips_meta = {}
    if os.path.exists(progress_path):
        with open(progress_path) as f:
            progress = json.load(f)
        _refuse_other_encode(progress, output_dir, "clips")
        clips_meta = progress.get("clips", {})

    adjusted_dir = os.path.join(output_dir, "adjusted", strategy_name)
    audio_strategy = getattr(args, "audio_strategy", None)
    speech_voice = getattr(args, "speech_voice", None)
    start_index = getattr(args, "start_index", None)
    music_strategy = getattr(args, "music_strategy", None)

    # --limit means the same thing here as it does when generating: the first N
    # shots at or after --start-index. Without this, stitching a partial run
    # would sweep in every clip after start_index, including ones left over
    # from an earlier, wider run.
    limit = getattr(args, "limit", None)
    end_index = None
    if limit:
        in_range = [p for p in prompts_full
                    if start_index is None or p["index"] >= start_index]
        if in_range:
            end_index = in_range[:limit][-1]["index"]

    # Before the hours of encoding. A shot with no clip used to be left out, the next one
    # slowed down to cover it, and the exit code was 0 (research 0064).
    in_scope = [p for p in prompts_full if (start_index is None or p["index"] >= start_index)
                and (end_index is None or p["index"] <= end_index)]
    missing = _shots_missing_clips(in_scope, clips_meta, clips_dir)
    if missing and len(missing) < len(in_scope):   # none at all is reported below
        what = (f"{len(missing)} of {len(in_scope)} shots have no clip, or lack a part: "
                f"{missing[:20]}{' ...' if len(missing) > 20 else ''}")
        if not getattr(args, "allow_missing", False):
            sys.exit(f"Error: {what}. Nothing was stitched. Render them (run decode again), pick a finished "
                     f"stretch with --start-index/--limit, or pass --allow-missing.")
        print(f"  Warning: {what}")

    # Auto-detect speech if speech_progress.json exists
    if not speech_voice:
        speech_progress = manifest.speech_progress_path(output_dir)
        if os.path.exists(speech_progress):
            speech_voice = "auto"

    speech_path = manifest.speech_progress_path(output_dir)
    if speech_voice and os.path.exists(speech_path):
        with open(speech_path) as f:
            _refuse_other_encode(json.load(f), output_dir, "speech clips")

    # Build output filename
    output_path = manifest.reconstructed_path(output_dir, strategy_name, audio_strategy)

    # Stitch the full (or --start-index filtered) video
    result = _stitch_range(
        output_dir, strategy_name, prompts_full, clips_meta, clips_dir,
        adjusted_dir, start_index, end_index, output_path,
        audio_strategy, speech_voice, music_strategy, label="full reconstruction",
        scale=getattr(args, "scale", None),
    )
    if result is None:
        print("No clips found to stitch.")
        sys.exit(1)

    # Stitch named scenes if scenes.json exists
    scenes_path = os.path.join(output_dir, "scenes.json")
    if os.path.exists(scenes_path):
        with open(scenes_path) as f:
            scenes = json.load(f)

        if scenes:
            print(f"\n{'='*40}")
            print(f"Stitching {len(scenes)} scene(s)...")
            print(f"{'='*40}")

        scene_outputs = []
        for scene in scenes:
            name = scene["name"]
            scene_start = scene["start"]
            scene_end = scene["end"]
            scene_output = os.path.join(
                output_dir, f"scene_{name}_{strategy_name}.mp4"
            )

            scene_result = _stitch_range(
                output_dir, strategy_name, prompts_full, clips_meta, clips_dir,
                adjusted_dir, scene_start, scene_end, scene_output,
                audio_strategy, speech_voice, music_strategy,
                label=f"scene '{name}' (#{scene_start}-#{scene_end})",
                scale=getattr(args, "scale", None),
            )
            if scene_result:
                scene_outputs.append((name, scene_result))

        if scene_outputs:
            print("\nScene videos:")
            for name, path in scene_outputs:
                print(f"  {name}: {path}")
