#!/usr/bin/env python3
"""
lossy encoder: video → shot manifest → prompt manifest.

Usage:
    python encode.py stage1 media/star_wars_iv.mp4 -o output/star_wars_iv
    python encode.py stage2 output/star_wars_iv [--limit 20]
    python encode.py stage3 output/star_wars_iv [--tmdb-id 11]
    python encode.py stage4 output/star_wars_iv  # speaker attribution -> speakers.json
"""

import argparse
import json
import math
import os
import re
import subprocess
import sys
import time

import cv2
import numpy as np
from scenedetect import open_video, SceneManager, AdaptiveDetector, ContentDetector

import cast_match
import config
import dialog_turns
import manifest
from config import ENCODE_MODEL, GEMINI_BACKEND, load_env

# Gemini Flash Lite pricing (per token)
GEMINI_INPUT_COST = 0.075 / 1_000_000   # $0.075 per 1M input tokens
GEMINI_OUTPUT_COST = 0.30 / 1_000_000   # $0.30 per 1M output tokens


# ---------------------------------------------------------------------------
# Stage 1: Shot detection & keyframe extraction
# ---------------------------------------------------------------------------

def detect_shots(video_path: str, detector: str = "adaptive", threshold: float | None = None):
    """Detect shot boundaries in a video file."""
    video = open_video(video_path)

    manager = SceneManager()
    if detector == "adaptive":
        manager.add_detector(AdaptiveDetector(adaptive_threshold=threshold or 3.0))
    elif detector == "content":
        manager.add_detector(ContentDetector(threshold=threshold or 27.0))
    else:
        raise ValueError(f"Unknown detector: {detector}")

    print(f"Detecting shots with {detector} detector...")
    start = time.time()
    manager.detect_scenes(video, show_progress=True)
    elapsed = time.time() - start

    scenes = manager.get_scene_list()
    print(f"Found {len(scenes)} shots in {elapsed:.1f}s")

    return scenes


def frames_for_duration(duration_s: float) -> int:
    """Determine how many frames to extract based on shot duration."""
    if duration_s < 1.0:
        return 2
    elif duration_s < 3.0:
        return 4
    elif duration_s < 8.0:
        return 6
    else:
        return 8


def extract_keyframes(video_path: str, scenes: list, output_dir: str):
    """Extract multiple uniformly-sampled frames per shot at 512px using ffmpeg."""
    keyframes_dir = os.path.join(output_dir, "keyframes")
    os.makedirs(keyframes_dir, exist_ok=True)

    total = len(scenes)
    for i, (start, end) in enumerate(scenes):
        start_s = start.get_seconds()
        end_s = end.get_seconds()
        duration_s = end_s - start_s
        n_frames = frames_for_duration(duration_s)

        # Uniform sampling: evenly spaced timestamps within the shot
        if n_frames == 1:
            timestamps = [start_s + duration_s / 2]
        else:
            step = duration_s / (n_frames + 1)
            timestamps = [start_s + step * (j + 1) for j in range(n_frames)]

        for j, ts in enumerate(timestamps):
            out_path = os.path.join(keyframes_dir, f"{i + 1:04d}-{j + 1:02d}.jpg")
            if os.path.exists(out_path):
                continue
            manifest.ffmpeg_to(
                [
                    "ffmpeg", "-ss", f"{ts:.3f}", "-i", video_path,
                    "-vframes", "1",
                    "-vf", "scale='if(gt(iw,ih),512,-2)':'if(gt(ih,iw),512,-2)'",
                    "-q:v", "2", "-y", out_path,
                ],
                f"keyframe extraction for shot {i + 1} frame {j + 1}",
                may_write_nothing=True,   # a seek past the last frame yields none
            )

        if (i + 1) % 100 == 0 or i + 1 == total:
            print(f"  Extracted frames for {i + 1}/{total} shots")


def build_manifest(scenes, video_path: str) -> dict:
    """Build a scene manifest JSON from detected shots."""
    manifest = {
        "source": {
            "file": os.path.basename(video_path),
            "path": video_path,
        },
        "shot_count": len(scenes),
        "scenes": [],
    }

    for i, (start, end) in enumerate(scenes):
        duration_s = (end - start).get_seconds()
        n_frames = frames_for_duration(duration_s)
        keyframe_files = [f"{i + 1:04d}-{j + 1:02d}.jpg" for j in range(n_frames)]

        scene_entry = {
            "index": i,
            "start_timecode": start.get_timecode(),
            "end_timecode": end.get_timecode(),
            "start_s": round(start.get_seconds(), 3),
            "end_s": round(end.get_seconds(), 3),
            "duration_s": round(duration_s, 3),
            "start_frame": start.get_frames(),
            "end_frame": end.get_frames(),
            "keyframes": keyframe_files,
        }
        manifest["scenes"].append(scene_entry)

    return manifest


# ---------------------------------------------------------------------------
# Stage 2: Subtitle extraction
# ---------------------------------------------------------------------------

def extract_subtitles(video_path: str, output_dir: str) -> str | None:
    """Extract subtitles from video using ffmpeg. Returns path to SRT file or None."""
    srt_path = os.path.join(output_dir, "subtitles.srt")
    if os.path.exists(srt_path):
        print(f"Subtitles already extracted: {srt_path}")
        return srt_path

    # Check if subtitle streams exist
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "s",
         "-show_entries", "stream=index", "-of", "csv=p=0", video_path],
        capture_output=True, text=True,
    )
    if not result.stdout.strip():
        print("No subtitle streams found in video.")
        return None

    # Extract first subtitle stream
    manifest.ffmpeg_to(
        ["ffmpeg", "-i", video_path, "-map", "0:s:0", "-y", srt_path],
        "subtitle extraction",
    )
    print(f"Subtitles extracted to {srt_path}")
    return srt_path


def parse_srt(srt_path: str) -> list[dict]:
    """Parse SRT file into list of {start_s, end_s, text} dicts."""
    with open(srt_path, "r", encoding="utf-8", errors="replace") as f:
        content = f.read()

    entries = []
    # SRT blocks separated by blank lines
    blocks = re.split(r"\n\s*\n", content.strip())
    for block in blocks:
        lines = block.strip().split("\n")
        if len(lines) < 3:
            continue
        # Line 2: timestamp line "00:01:23,456 --> 00:01:25,789"
        ts_match = re.match(
            r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})",
            lines[1],
        )
        if not ts_match:
            continue
        g = [int(x) for x in ts_match.groups()]
        start_s = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
        end_s = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
        text = " ".join(lines[2:]).strip()
        # Strip HTML tags sometimes found in SRT
        text = re.sub(r"<[^>]+>", "", text)
        entries.append({"start_s": start_s, "end_s": end_s, "text": text})

    return entries


def align_subtitles_to_shots(subtitles: list[dict], scenes: list[dict]) -> dict[int, list[dict]]:
    """Map shot indices to overlapping subtitle entries with timing.

    Returns {shot_index: [{text, start_s, end_s}]} where start_s/end_s
    are offsets relative to the shot start time.
    """
    dialogue_map = {}
    for scene in scenes:
        shot_start = scene["start_s"]
        shot_end = scene["end_s"]
        entries = []
        for sub in subtitles:
            if sub["start_s"] < shot_end and sub["end_s"] > shot_start:
                # Clamp to shot boundaries, convert to shot-relative offset
                rel_start = max(0, sub["start_s"] - shot_start)
                rel_end = min(shot_end - shot_start, sub["end_s"] - shot_start)
                entries.append({
                    "text": sub["text"],
                    "start_s": round(rel_start, 3),
                    "end_s": round(rel_end, 3),
                })
        if entries:
            dialogue_map[scene["index"]] = entries
    return dialogue_map


# ---------------------------------------------------------------------------
# Stage 2: Camera motion detection via optical flow
# ---------------------------------------------------------------------------

def classify_motion(angles: np.ndarray, magnitudes: np.ndarray, threshold: float = 2.0) -> str:
    """Classify camera motion from optical flow statistics."""
    avg_mag = np.mean(magnitudes)
    if avg_mag < threshold:
        return "static"

    # Compute dominant direction from flow angles
    dx = np.mean(np.cos(angles) * magnitudes)
    dy = np.mean(np.sin(angles) * magnitudes)
    dominant_angle = np.degrees(np.arctan2(dy, dx)) % 360

    # Check for zoom: divergent/convergent flow
    mag_std = np.std(magnitudes)
    if mag_std > avg_mag * 0.8:
        return "zoom"

    # Classify pan/tilt by dominant angle
    if 315 <= dominant_angle or dominant_angle < 45:
        return "pan right"
    elif 45 <= dominant_angle < 135:
        return "tilt down"
    elif 135 <= dominant_angle < 225:
        return "pan left"
    elif 225 <= dominant_angle < 315:
        return "tilt up"

    return "moving"


def detect_camera_motion(video_path: str, scenes: list[dict], output_dir: str) -> dict:
    """Detect camera motion for each shot using Farneback optical flow."""
    motion_path = os.path.join(output_dir, "camera_motion.json")
    if os.path.exists(motion_path):
        print(f"Camera motion already detected: {motion_path}")
        with open(motion_path) as f:
            return json.load(f)

    cap = cv2.VideoCapture(video_path)
    motion_labels = {}

    total = len(scenes)
    for i, scene in enumerate(scenes):
        start_frame = scene["start_frame"]
        end_frame = scene["end_frame"]
        n_frames = end_frame - start_frame

        # Sample every 10th of the shot's frames, cap at 20
        step = max(1, n_frames // 10)
        sample_frames = list(range(start_frame, end_frame, step))[:20]

        if len(sample_frames) < 2:
            motion_labels[str(i)] = "static"
            continue

        all_angles = []
        all_mags = []
        prev_gray = None

        for frame_idx in sample_frames:
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
            ret, frame = cap.read()
            if not ret:
                break
            # Downscale for speed
            small = cv2.resize(frame, (320, 180))
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)

            if prev_gray is not None:
                flow = cv2.calcOpticalFlowFarneback(
                    prev_gray, gray, None,
                    pyr_scale=0.5, levels=3, winsize=15,
                    iterations=3, poly_n=5, poly_sigma=1.2, flags=0,
                )
                mag, ang = cv2.cartToPolar(flow[..., 0], flow[..., 1])
                all_angles.append(ang.flatten())
                all_mags.append(mag.flatten())

            prev_gray = gray

        if all_angles:
            angles = np.concatenate(all_angles)
            mags = np.concatenate(all_mags)
            motion_labels[str(i)] = classify_motion(angles, mags)
        else:
            motion_labels[str(i)] = "static"

        if (i + 1) % 100 == 0 or i + 1 == total:
            print(f"  Camera motion: {i + 1}/{total} shots")

    cap.release()

    manifest.write_json_atomic(motion_path, motion_labels)
    print(f"Camera motion saved to {motion_path}")

    return motion_labels


# ---------------------------------------------------------------------------
# Audio: YAMNet classification and per-shot aggregation
# ---------------------------------------------------------------------------

# YAMNet hop between successive classification frames
YAMNET_HOP_S = 0.48
YAMNET_WINDOW_S = 0.96


def class_to_bucket(class_index: int) -> str:
    """Map a YAMNet class index (0-520) to one of 6 high-level audio buckets.

    Buckets: speech, music, effects, ambient, silence, other.
    Mapping follows AudioSet ontology groupings in yamnet_class_map.csv.
    """
    # Speech: human vocal sounds (0-23), body/crowd sounds (33-66)
    # Excludes singing (24-32) which goes to music
    if class_index <= 23 or 33 <= class_index <= 66:
        return "speech"
    # Music: singing (24-32), instruments and genres (132-276)
    if 24 <= class_index <= 32 or 132 <= class_index <= 276:
        return "music"
    # Ambient: natural environment — wind, water, thunder, fire (277-293)
    if 277 <= class_index <= 293:
        return "ambient"
    # Effects: vehicles, engines, doors, tools, weapons, impacts, liquids,
    # mechanical sounds, alarms, electronic tones (294-493)
    if 294 <= class_index <= 493:
        return "effects"
    # Silence
    if class_index == 494:
        return "silence"
    # Other: animals (67-131), signal processing artifacts (495-520)
    return "other"


def aggregate_shot_audio(
    scores: np.ndarray,
    class_names: list[str],
    shot_start_s: float,
    shot_end_s: float,
    top_n: int = 5,
) -> dict:
    """Aggregate YAMNet scores for a single shot into bucket + top labels.

    Args:
        scores: Full YAMNet output, shape [N, 521].
        class_names: List of 521 class display names.
        shot_start_s: Shot start time in seconds.
        shot_end_s: Shot end time in seconds.
        top_n: Number of top class labels to include.

    Returns:
        {"bucket": str, "labels": [str]}
    """
    # Find YAMNet frames overlapping this shot
    frame_indices = []
    for i in range(len(scores)):
        frame_start = i * YAMNET_HOP_S
        frame_end = frame_start + YAMNET_WINDOW_S
        if frame_start < shot_end_s and frame_end > shot_start_s:
            frame_indices.append(i)

    if not frame_indices:
        return {"bucket": "silence", "labels": []}

    # Mean scores across overlapping frames -> [521]
    mean_scores = scores[frame_indices].mean(axis=0)

    # Sum mean scores per bucket
    bucket_scores = {
        "speech": 0.0, "music": 0.0, "effects": 0.0,
        "ambient": 0.0, "silence": 0.0, "other": 0.0,
    }
    for idx, score in enumerate(mean_scores):
        bucket_scores[class_to_bucket(idx)] += float(score)

    # Dominant bucket
    bucket = max(bucket_scores, key=bucket_scores.get)

    # Top-N labels by mean score, skip near-zero
    top_indices = np.argsort(mean_scores)[::-1][:top_n]
    labels = [class_names[i] for i in top_indices if mean_scores[i] > 0.01]

    return {"bucket": bucket, "labels": labels}


def extract_shot_audio(wav_path: str, start_s: float, end_s: float) -> bytes | None:
    """Extract a shot's audio segment as WAV bytes via ffmpeg stdout pipe."""
    result = subprocess.run(
        [
            "ffmpeg", "-ss", str(start_s), "-t", str(end_s - start_s),
            "-i", wav_path, "-f", "wav", "-ac", "1", "-ar", "16000", "pipe:1", "-y",
        ],
        capture_output=True,
    )
    return result.stdout if result.returncode == 0 and result.stdout else None


def extract_audio(video_path: str, output_dir: str) -> str:
    """Extract audio track to mono 16kHz WAV. Returns path to WAV file."""
    wav_path = os.path.join(output_dir, "audio.wav")
    if os.path.exists(wav_path):
        print(f"Audio already extracted: {wav_path}")
        return wav_path

    print("Extracting audio track...")
    with manifest.writing(wav_path) as part:
        result = subprocess.run(
            [
                "ffmpeg", "-i", video_path,
                "-ac", "1", "-ar", "16000", "-vn",
                "-y", part,
            ],
            capture_output=True, text=True,
        )
        if result.returncode != 0:
            print(f"Error extracting audio: {result.stderr}")
            sys.exit(1)

    print(f"Audio extracted to {wav_path}")
    return wav_path


def run_yamnet(audio_path: str, output_dir: str) -> tuple[np.ndarray, list[str]]:
    """Run YAMNet classification on audio file. Returns (scores, class_names).

    Scores shape: [N, 521] where N is the number of ~0.48s frames.
    Caches raw scores to yamnet_scores.npz for resume support.
    """
    import tensorflow_hub as hub
    import tensorflow as tf
    import csv

    # Work around macOS Python SSL certificate issue
    try:
        import certifi
        os.environ.setdefault("SSL_CERT_FILE", certifi.where())
    except ImportError:
        pass

    print("Loading YAMNet model...")
    model = hub.load("https://tfhub.dev/google/yamnet/1")

    class_map_path = model.class_map_path().numpy()
    class_names = []
    with tf.io.gfile.GFile(class_map_path) as csvfile:
        reader = csv.DictReader(csvfile)
        for row in reader:
            class_names.append(row["display_name"])

    # Check cache
    scores_path = os.path.join(output_dir, "yamnet_scores.npz")
    if os.path.exists(scores_path):
        print(f"YAMNet scores already computed: {scores_path}")
        data = np.load(scores_path)
        return data["scores"], class_names

    # Load audio
    from scipy.io import wavfile

    print("Running YAMNet classification...")
    sample_rate, wav_data = wavfile.read(audio_path)
    waveform = wav_data.astype(np.float32) / 32768.0

    start = time.time()
    scores, embeddings, spectrogram = model(waveform)
    scores = scores.numpy()
    elapsed = time.time() - start
    print(f"  Classified {len(scores)} frames in {elapsed:.1f}s")

    # Cache scores
    with manifest.writing(scores_path) as part:
        np.savez_compressed(part, scores=scores)
    print(f"  Scores cached to {scores_path}")

    return scores, class_names


def detect_audio_labels(
    video_path: str, scenes: list[dict], output_dir: str,
) -> dict[str, dict]:
    """Classify audio for each shot using YAMNet. Returns {shot_index: {bucket, labels}}.

    Caches per-shot labels to audio_labels.json (same pattern as camera_motion.json).
    """
    labels_path = os.path.join(output_dir, "audio_labels.json")
    if os.path.exists(labels_path):
        print(f"Audio labels already detected: {labels_path}")
        with open(labels_path) as f:
            return json.load(f)

    # Extract audio and run YAMNet
    wav_path = extract_audio(video_path, output_dir)
    scores, class_names = run_yamnet(wav_path, output_dir)

    # Aggregate per shot
    audio_labels = {}
    total = len(scenes)
    for i, scene in enumerate(scenes):
        audio_labels[str(scene["index"])] = aggregate_shot_audio(
            scores, class_names, scene["start_s"], scene["end_s"],
        )
        if (i + 1) % 100 == 0 or i + 1 == total:
            print(f"  Audio labels: {i + 1}/{total} shots")

    manifest.write_json_atomic(labels_path, audio_labels)
    print(f"Audio labels saved to {labels_path}")

    return audio_labels


# ---------------------------------------------------------------------------
# Stage 2: Gemini vision API prompt generation
# ---------------------------------------------------------------------------

# What a canonical character description has to be, in one place.
#
# These descriptions are the ONLY identity signal the video model gets, now
# that character names are stripped before the prompt is sent
# (prompt_format.strip_character_names). So every word has to be something a
# diffusion model can actually draw.
#
# The earlier wording asked for "distinctive facial features and bearing",
# and "bearing" is what invited the unrenderable half. Han came back as "a
# smuggler and pilot: cocky and cynical in manner, quick-moving and
# physically confident" -- roughly half the description describing personality
# and profession, which the model silently dropped, falling back on a generic
# handsome lead. Luke's "open, boyish face that reads clearly from eager
# determination to alarm" is an acting note, not a face.
#
# Naming the character was previously papering over this: the name pointed at
# a face the model had memorised, so a vague description did not matter. With
# names gone the description has to carry the whole load, and specificity has
# to come from geometry -- face shape, brow, nose, jaw, skin -- rather than
# from adjectives about temperament.
#
# The second failure is register. Kramer's block ("very thin, angular build",
# "voluminous mop of dark, curly hair that stands up high", "wide, expressive
# mouth") is a caricature, and 55 of the 62 shots carrying it came out
# cartoon against 25 of 237 without (research 0028). So for humans the spec
# asks for a real actor in photographic terms and bans the intensifiers that
# make a model draw a character instead of a person.
IDENTITY_DESCRIPTION_SPEC = (
    "a canonical IDENTITY description (~50-80 words) that a text-to-image "
    "model could draw from cold. Give concrete, visible geometry: age range, "
    "gender, skin tone, hair colour and cut, eye colour, build, face shape, "
    "brow, nose, jaw, mouth, and any distinctive marks, scars or asymmetries. "
    "Write only what is VISIBLE IN A STILL FRAME. Do NOT include personality, "
    "temperament, profession, role, mood, backstory or how the character "
    "moves or behaves -- a model cannot draw 'cocky', 'cynical', 'confident' "
    "or 'quick-moving', and those words crowd out the ones it can use. "
    "Prefer 'asymmetric half-smile, heavy brow, broad straight nose' over "
    "'sardonic and rugged'. "
    "Do NOT describe clothing or costume, headgear included (helmet, cap, "
    "hat, hood, headset, visor), for human characters, and do NOT give them an "
    "expression, gaze or mood ('a neutral, focused expression', 'a steady "
    "gaze') -- this one description is prepended to every shot they appear "
    "in, so a costume, helmet or expression named here is wrong everywhere "
    "they wear or show something else. Describe hair as it is, not as seen "
    "under a helmet. Describe the person, never the frames or how they are "
    "shown: no 'is seen', 'is captured', 'appears', 'often in profile', "
    "'consistent with'. Exception: when "
    "the costume or shell IS the character and never changes (droids, masked "
    "or armoured figures, non-human creatures), describe it. "
    "For a character with no human skeleton (a droid or robot), describe it "
    "as a mechanical robot -- plating, joints, lenses, vents -- and never as "
    "'humanoid' or in terms of a human body. 'Humanoid' reliably renders as a "
    "person in a costume rather than a machine, even when the rest of the "
    "description is accurate. "
    "For a human, describe a real actor as a photographer would: natural skin "
    "texture, visible age, ordinary asymmetries, hair as it lies. Open with "
    "'A real man' or 'A real woman' and an age. Do NOT use caricature "
    "intensifiers -- 'very', 'extremely', 'exaggerated', 'wild', 'sharp', "
    "'pointed', 'angular', 'lanky', 'gangly', 'hunched', 'mop' of hair, "
    "'wide expressive mouth', hair that 'stands up' -- because an image or "
    "video model reads them as a drawn character: a 'very thin, angular' man "
    "with a 'mop of hair' rendered as a cartoon. Say 'tall and slim, thick "
    "dark curly hair brushed back from a high forehead, natural skin "
    "texture' instead. That ban is for humans: on a creature or droid a "
    "literal feature ('sharp teeth', a 'hunched' posture) may be named."
)


# Every Gemini call gets a deadline.
#
# The client was built with no http_options, so generate_content had no
# timeout and could block forever. Re-encoding the film hung on shot ~400 and
# sat there for 21 hours: process alive, 0% CPU, 5s of CPU consumed, nothing
# written, no error. Indistinguishable from "still working" to anything
# watching progress, and it burns wall-clock rather than money, so nothing
# else catches it either.
#
# 180s is generous for a describe call that normally takes a few seconds --
# it is a hang detector, not a latency budget. The loop already retries and
# tolerates a failed shot, so a timeout costs one shot, not the run.
GEMINI_TIMEOUT_MS = 180_000


def _gemini_client(api_key: str | None = None):
    """Gemini client with a request deadline. Use instead of genai.Client.

    ``config.gemini_client`` is looked up at call time, so a wrapper that replaces it (the spend
    cap) reaches every encode call on either backend. ``api_key`` is unused, kept for old
    callers: config reads the key from the environment.
    """
    return config.gemini_client(GEMINI_TIMEOUT_MS)


def _require_gemini_client(hint: str | None = None):
    """Return a Gemini client or exit when GEMINI_API_KEY is unset (non-Vertex)."""
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key and GEMINI_BACKEND != "vertex":
        print("Error: GEMINI_API_KEY not set")
        if hint:
            print(hint)
        sys.exit(1)
    return _gemini_client(api_key)


def _jpeg_parts(paths: list[str], types) -> list:
    """Read existing JPEG paths into Gemini image Part objects."""
    parts = []
    for path in paths:
        if os.path.exists(path):
            with open(path, "rb") as f:
                parts.append(types.Part.from_bytes(data=f.read(), mime_type="image/jpeg"))
    return parts


SYSTEM_PROMPT = """You are a film analysis expert. Given frames from a single shot of a film, describe the shot for use as a video generation prompt.

Return a JSON object with these fields:
- "shot_type": one of "extreme wide", "wide", "medium wide", "medium", "medium close-up", "close-up", "extreme close-up", "insert"
- "camera_movement": description of camera motion (e.g., "static", "slow pan left", "tracking forward", "handheld")
- "subjects": who/what is in the shot and what they are doing
- "action": what happens during the shot (describe the motion/change from start to end)
- "lighting": description of lighting quality and direction
- "color_palette": dominant colors
- "mood": emotional tone or atmosphere
- "setting": location/environment description
- "sound": description of the non-speech soundtrack — music, sound effects, ambient sounds, and atmosphere only. Do NOT include dialogue, voices, or speech — those are handled by a separate system. If silence or near-silence, say so.

Be specific and cinematic. Describe what changes between frames, not just what's visible in one frame.

You may also be given the previous shot's setting/lighting/color continuity as context. Use it only to keep the location and visual style consistent across the cut. It deliberately excludes character identity — do not infer, reuse, or guess who a person is from it. Identify who/what is in THIS shot from these frames alone; if you don't recognize someone, describe them by visible appearance rather than guessing a name.

Output ONLY valid JSON, no markdown."""

MUSIC_SYSTEM_PROMPT = """You are a film analysis expert. Given frames and audio from a single shot of a film, describe the shot for use as a video generation prompt.

Return a JSON object with these fields:
- "shot_type": one of "extreme wide", "wide", "medium wide", "medium", "medium close-up", "close-up", "extreme close-up", "insert"
- "camera_movement": description of camera motion (e.g., "static", "slow pan left", "tracking forward", "handheld")
- "subjects": who/what is in the shot and what they are doing
- "action": what happens during the shot (describe the motion/change from start to end)
- "lighting": description of lighting quality and direction
- "color_palette": dominant colors
- "mood": emotional tone or atmosphere
- "setting": location/environment description
- "sound": description of the non-speech soundtrack — music, sound effects, ambient sounds, and atmosphere only. Do NOT include dialogue, voices, or speech — those are handled by a separate system. If silence or near-silence, say so.
- "music": description of the music/score heard in this shot — mood, estimated tempo (e.g., ~80bpm), instrumentation, and how the music functions in the scene (e.g., "builds tension", "underscores triumph"). Describe only the musical elements; exclude SFX and ambient sounds. Listen carefully to the audio provided.

Be specific and cinematic. Describe what changes between frames, not just what's visible in one frame.

You may also be given the previous shot's setting/lighting/color continuity as context. Use it only to keep the location and visual style consistent across the cut. It deliberately excludes character identity — do not infer, reuse, or guess who a person is from it. Identify who/what is in THIS shot from these frames alone; if you don't recognize someone, describe them by visible appearance rather than guessing a name.

Output ONLY valid JSON, no markdown."""

SEGMENT_THRESHOLD_S = 8.0   # shots longer than this get temporal_segments generated
SEGMENT_DURATION_S = 12.0  # one segment per this many seconds of shot duration

SEGMENT_SYSTEM_PROMPT = """You are a film analysis expert. Given frames from a specific temporal portion of a longer film shot, describe what happens in THESE frames for use as a video generation prompt.

The full shot description is provided as context. Your task: describe this specific portion as if it were its own shot, using the same JSON schema. Focus on what specifically happens or changes in these frames.

Return a JSON object with these fields: shot_type, camera_movement, subjects, action, lighting, color_palette, mood, setting, sound.

Output ONLY valid JSON, no markdown."""


def generate_temporal_segments(
    scene: dict,
    main_description: dict,
    frame_files: list[str],
    keyframes_dir: str,
    client,
    n_segments: int | None = None,
) -> list[dict]:
    """Generate N segment descriptions for a long shot by dividing keyframes evenly.

    Each segment is described using its keyframes plus the whole-shot description
    as context, so Gemini can focus on temporal specifics while staying coherent.

    n_segments defaults to ceil(duration_s / SEGMENT_DURATION_S), capped at keyframe count.

    Returns a list of n_segments description dicts (same JSON schema as main description),
    or [] on failure or too few keyframes.
    """
    from google.genai import types

    n = len(frame_files)
    if n < 2:
        return []

    if n_segments is None:
        n_segments = max(2, math.ceil(scene["duration_s"] / SEGMENT_DURATION_S))
    n_segments = min(n_segments, n)

    # Split frames into n_segments groups as evenly as possible
    groups = [frame_files[i * n // n_segments : (i + 1) * n // n_segments] for i in range(n_segments)]

    descriptions = []
    for seg_idx, files in enumerate(groups):
        parts = _jpeg_parts([os.path.join(keyframes_dir, fname) for fname in files], types)
        if not parts:
            return []

        label = f"segment {seg_idx + 1} of {n_segments}"
        context = (
            f"Full shot duration: {scene['duration_s']:.1f}s. "
            f"You are describing {label} ({len(files)} of {n} keyframes).\n"
            f"Full shot description for context: {json.dumps(main_description)}\n"
            f"Describe what specifically happens in these {len(parts)} frames."
        )
        user_content = parts + [types.Part.from_text(text=context)]

        try:
            response = client.models.generate_content(
                model=ENCODE_MODEL,
                contents=[types.Content(role="user", parts=user_content)],
                config=types.GenerateContentConfig(
                    system_instruction=SEGMENT_SYSTEM_PROMPT,
                    temperature=0.3,
                    response_mime_type="application/json",
                ),
            )
            text = response.text
            if not text:
                return []
            descriptions.append(json.loads(text.strip()))
        except Exception as e:
            print(f"  Segment description failed ({label}): {e}")
            return []

    return descriptions if len(descriptions) == n_segments else []


# Fields safe to carry forward as continuity context. Deliberately excludes
# "subjects"/"action" (and "mood"/"sound"/"music") — those are where Gemini's
# world-knowledge bias hallucinates character identity, and once a wrong name
# rides forward it gets echoed back as "consistent" by the next shot too.
CONTINUITY_CONTEXT_FIELDS = ("setting", "lighting", "color_palette")


def _continuity_context(description: dict | None) -> dict:
    """Extract only the non-identity continuity fields from a shot description."""
    if not description:
        return {}
    return {k: description[k] for k in CONTINUITY_CONTEXT_FIELDS if description.get(k)}


def _retry_without_poisoned_frame(client, types, user_content, config, idx):
    """Retry a blocked describe call, dropping one keyframe at a time.

    A single frame can poison a whole shot. Shot 451 of Star Wars IV -- the
    Tusken Raider standing over Luke -- came back empty on every encode the
    project has ever run, and its absence is the cause of the known "index
    diverges from list position from 451 onward" defect. The block is
    `BlockedReason.OTHER`, which relaxing safety_settings does NOT lift, so it
    read as permanently un-describable.

    It is not. Only the first of its four keyframes trips the filter; frames
    2, 3 and 4 each describe fine on their own. Dropping the offending frame
    keeps the shot, at the cost of describing it from slightly less coverage
    -- which is strictly better than losing it and silently renumbering every
    shot after it.

    Tries the largest subsets first (drop exactly one frame), so the retained
    description is built from as much of the shot as possible.
    """
    images = [p for p in user_content if getattr(p, "inline_data", None) is not None]
    if len(images) < 2:
        return None

    for dropped, image in enumerate(images):
        attempt = [p for p in user_content if p is not image]
        try:
            response = client.models.generate_content(
                model=ENCODE_MODEL,
                contents=[types.Content(role="user", parts=attempt)],
                config=config,
            )
        except Exception:
            continue
        if response.text:
            print(f"  Shot {idx}: recovered by dropping keyframe {dropped + 1} "
                  f"of {len(images)}")
            return response
    return None


def _describe_shot(client, types, idx, scene, camera, audio_labels, dialogue,
                   frame_files, keyframes_dir, system_prompt, user_content,
                   encode_costs) -> dict | None:
    """Call Gemini for one shot, track cost, and build its shots.json entry.

    Returns ``None`` if Gemini returned an empty response. Raises on API
    errors so the caller can decide whether to retry (e.g. on a 429).
    """
    config = types.GenerateContentConfig(
        system_instruction=system_prompt,
        temperature=0.3,
        response_mime_type="application/json",
    )
    response = client.models.generate_content(
        model=ENCODE_MODEL,
        contents=[types.Content(role="user", parts=user_content)],
        config=config,
    )
    text = response.text
    if not text:
        response = _retry_without_poisoned_frame(
            client, types, user_content, config, idx)
        text = response.text if response is not None else None
    if not text:
        return None
    description = json.loads(text.strip())

    usage = getattr(response, "usage_metadata", None)
    if usage:
        in_tok = getattr(usage, "prompt_token_count", 0) or 0
        out_tok = getattr(usage, "candidates_token_count", 0) or 0
        shot_cost = in_tok * GEMINI_INPUT_COST + out_tok * GEMINI_OUTPUT_COST
        encode_costs["total_input_tokens"] += in_tok
        encode_costs["total_output_tokens"] += out_tok
        encode_costs["cost_estimate"] += shot_cost
        encode_costs["per_shot"].append(
            {"index": idx, "input_tokens": in_tok, "output_tokens": out_tok, "cost": round(shot_cost, 6)})

    prompt_entry = {
        "index": idx,
        "start_s": scene["start_s"],
        "end_s": scene["end_s"],
        "duration_s": scene["duration_s"],
        "camera_motion_detected": camera,
        "audio_detected": audio_labels.get(str(idx)),
        "dialogue": dialogue if dialogue else None,
        "description": description,
    }

    # Generate temporal segments for long shots so decode can vary prompts per split part
    if scene["duration_s"] >= SEGMENT_THRESHOLD_S:
        segs = generate_temporal_segments(scene, description, frame_files, keyframes_dir, client)
        if segs:
            prompt_entry["temporal_segments"] = segs

    return prompt_entry


def generate_prompts(
    scenes: list[dict],
    dialogue_map: dict[int, list[str]],
    motion_labels: dict,
    audio_labels: dict,
    output_dir: str,
    provider: str,
    dialog: list[dict] | None = None,
    wav_path: str | None = None,
) -> list[dict]:
    """Generate descriptive prompts for each shot via vision API."""
    from google.genai import types

    dialog = dialog or []

    client = _require_gemini_client("Get one at https://aistudio.google.com/apikey")
    keyframes_dir = os.path.join(output_dir, "keyframes")

    # Load existing shots for resume support (v2 shots.json, per the manifest contract)
    try:
        existing, _ = manifest.load_shots(output_dir)
    except FileNotFoundError:
        existing = []
    existing_indices = {p["index"] for p in existing}
    existing_by_index = {p["index"]: p for p in existing}

    prompts = list(existing)
    total = len(scenes)
    errors = 0
    prev_description = None

    # Cost tracking
    encode_costs = {"model": ENCODE_MODEL, "per_shot": [],
                    "total_input_tokens": 0, "total_output_tokens": 0, "cost_estimate": 0.0}
    costs_path = os.path.join(output_dir, "encode_costs.json")

    for scene in scenes:
        idx = scene["index"]
        if idx in existing_indices:
            prev_description = existing_by_index[idx].get("description")
            continue

        # Load keyframe images
        frame_files = scene.get("keyframes", [])
        parts = _jpeg_parts([os.path.join(keyframes_dir, fname) for fname in frame_files], types)

        if not parts:
            print(f"  Shot {idx}: no keyframes found, skipping")
            continue

        # Build user prompt with metadata context
        context_lines = [f"Shot {idx + 1} of {total}. Duration: {scene['duration_s']:.1f}s."]

        camera = motion_labels.get(str(idx), "unknown")
        context_lines.append(f"Detected camera motion: {camera}.")

        audio = audio_labels.get(str(idx), {})
        if audio.get("labels"):
            audio_desc = f"{audio['bucket']} ({', '.join(audio['labels'])})"
            context_lines.append(f"Detected audio: {audio_desc}.")

        dialogue = dialogue_map.get(idx, [])
        if dialogue:
            texts = [d["text"] if isinstance(d, dict) else d for d in dialogue]
            context_lines.append(f"Dialogue during this shot: \"{' / '.join(texts)}\"")

        is_music_shot = audio.get("bucket") == "music"

        # For music shots, prepend raw audio so Gemini can describe the score
        audio_parts = []
        if is_music_shot and wav_path and os.path.exists(wav_path):
            shot_audio = extract_shot_audio(wav_path, scene["start_s"], scene["end_s"])
            if shot_audio:
                audio_parts = [types.Part.from_bytes(data=shot_audio, mime_type="audio/wav")]

        context_lines.append(f"These are {len(parts)} uniformly-sampled frames from the shot, in chronological order.")
        if is_music_shot and audio_parts:
            context_lines.append("The audio for this shot is also provided. Use it to fill the 'music' field.")
        prev_continuity = _continuity_context(prev_description)
        if prev_continuity:
            context_lines.append(f"Previous shot's setting/lighting continuity (context only): {json.dumps(prev_continuity)}")
        context_lines.append("Analyze the frames and return the JSON description.")

        user_content = audio_parts + parts + [types.Part.from_text(text="\n".join(context_lines))]
        system_prompt = MUSIC_SYSTEM_PROMPT if is_music_shot else SYSTEM_PROMPT

        def describe_once():
            return _describe_shot(
                client, types, idx, scene, camera, audio_labels, dialogue,
                frame_files, keyframes_dir, system_prompt, user_content, encode_costs)

        try:
            prompt_entry = describe_once()
            if prompt_entry is None:
                print(f"  Shot {idx}: empty response, skipping")
                continue
            prompts.append(prompt_entry)
            prev_description = prompt_entry["description"]

            new_count = len(prompts) - len(existing)
            # Saved after every paid answer: a kill used to pay for up to 9 of them twice (research 0068)
            manifest.save_shots(output_dir, prompts, dialog)
            if new_count % 10 == 0:
                print(f"  Described {len(prompts)}/{total} shots")

        except Exception as e:
            err_str = str(e)
            if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str:
                # Rate limited — wait and retry
                print(f"  Rate limited at shot {idx}, waiting 30s...")
                time.sleep(30)
                try:
                    prompt_entry = describe_once()
                    if prompt_entry is None:
                        errors += 1
                        print(f"  Shot {idx}: empty response on retry, skipping")
                    else:
                        prompts.append(prompt_entry)
                        prev_description = prompt_entry["description"]
                        manifest.save_shots(output_dir, prompts, dialog)
                except Exception as e2:
                    errors += 1
                    print(f"  Shot {idx}: retry failed - {e2}")
            else:
                errors += 1
                print(f"  Shot {idx}: error - {e}")

            if errors > 50:
                print("Too many errors, saving progress and stopping.")
                break

    # Write encode cost data
    encode_costs["cost_estimate"] = round(encode_costs["cost_estimate"], 6)
    manifest.write_json_atomic(costs_path, encode_costs)
    if encode_costs["per_shot"]:
        print(f"  Encode cost: ${encode_costs['cost_estimate']:.4f} "
              f"({encode_costs['total_input_tokens']} in / {encode_costs['total_output_tokens']} out tokens)")

    return prompts


# ---------------------------------------------------------------------------
# Stage 3: Character registry
# ---------------------------------------------------------------------------


def _normalize_character_name(name):
    """Strip TMDB annotations like '(voice)', '(uncredited)', and ' / alternate'."""
    name = re.sub(r'\s*\([^)]*\)', '', name).strip()
    return name.split(' / ')[0].strip()


def _to_name_key(display_name):
    """Convert a character display name to a lowercase_underscore identifier.

    This is the single source of truth for character identity. Anything that
    stores or looks up a character by id must derive it from display_name here,
    never trust an id supplied by the model.
    """
    normalized = _normalize_character_name(display_name)
    return re.sub(r'[^a-z0-9]+', '_', normalized.lower()).strip('_')


def _character_dedupe_key(name):
    """Punctuation-insensitive identity key, for matching ids that disagree only
    on separators.

    `_to_name_key` turns "C-3PO" into `c_3po`, but the stage-3 model is asked for
    its own short id and freely returns `c3po` for the same character. Comparing
    those as exact strings created two registry entries for one character, each
    with its own locked description and a disjoint half of the shots — so decode
    rendered the droid two ways and voice casting gave it two voices. Collapsing
    every non-alphanumeric makes both forms compare equal.
    """
    return re.sub(r'[^a-z0-9]', '', (name or '').lower())


def _merge_character(merged: dict, char: dict) -> None:
    """Insert or merge a character entry into `merged` by punctuation-insensitive key."""
    display = char.get("display_name") or char.get("name", "")
    key = _character_dedupe_key(display) or _character_dedupe_key(char.get("name", ""))
    if not key:
        return
    if key not in merged:
        entry = dict(char)
        entry["name"] = _to_name_key(display) or char.get("name", "")
        entry["shots"] = sorted(set(char.get("shots", [])))
        merged[key] = entry
        return
    existing = merged[key]
    existing["shots"] = sorted(set(existing["shots"]) | set(char.get("shots", [])))
    if len(char.get("description", "")) > len(existing.get("description", "")):
        existing["description"] = char["description"]


def _collapse_duplicate_characters(chars_list):
    """Merge registry entries that describe the same character.

    Two entries collide when their display names match ignoring punctuation
    ("C-3PO" vs "C 3PO") or when one entry's id matches another's. On collision:
    keep the canonical id derived from display_name, union the shot lists, and
    keep the longest description. Order is preserved so output stays stable.
    """
    merged = {}
    for char in chars_list:
        _merge_character(merged, char)
    return list(merged.values())


def fetch_tmdb_cast(tmdb_id, api_key, media_type="movie"):
    """Fetch top 30 cast members from TMDB API.

    Returns list of dicts: {display_name, actor, name_key}.
    Raises urllib.error.URLError or ValueError on failure.
    """
    import urllib.request
    url = (
        f"https://api.themoviedb.org/3/{media_type}/{tmdb_id}/credits"
        f"?api_key={api_key}&language=en-US"
    )
    with urllib.request.urlopen(url, timeout=10) as resp:
        data = json.loads(resp.read())
    cast = data.get("cast", [])[:30]
    result = []
    for c in cast:
        raw = c.get("character", "")
        if not raw:
            continue
        display = _normalize_character_name(raw)
        if display:
            result.append({
                "display_name": display,
                "actor": c.get("name", ""),
                "name_key": _to_name_key(display),
            })
    return result


def _text_match_cast(cast_entries, subjects_by_shot):
    """Word-boundary match cast character names against shot subject strings.

    Returns:
        pre_assignments: dict mapping shot_idx -> list of matching cast_entry dicts
        unmatched: list of shot strings where no cast member was found
    """
    patterns = [
        (entry, re.compile(r'\b' + re.escape(entry['display_name']) + r'\b', re.IGNORECASE))
        for entry in cast_entries
    ]
    pre_assignments = {}
    unmatched = []
    for shot_text in subjects_by_shot:
        m = re.match(r'Shot (\d+):', shot_text)
        if not m:
            unmatched.append(shot_text)
            continue
        shot_idx = int(m.group(1))
        matched = [entry for entry, pat in patterns if pat.search(shot_text)]
        if matched:
            pre_assignments[shot_idx] = matched
        else:
            unmatched.append(shot_text)
    return pre_assignments, unmatched


def _dialogue_lines(entry: dict) -> list[str]:
    return [((ln.get("text") or "") if isinstance(ln, dict) else str(ln)).strip()
            for ln in entry.get("dialogue") or []]


def _spoken_lines(prompts, dialog=None) -> dict[int, list[str]]:
    """{shot index: [subtitle lines]}, from each shot's `dialogue`. An encode that keeps
    its subtitles only in shots.json's top-level `dialog` has them mapped on by time."""
    if dialog and not any(e.get("dialogue") for e in prompts):
        by_time = align_subtitles_to_shots(dialog, prompts)
        prompts = [{"index": i, "dialogue": lines} for i, lines in by_time.items()]
    return {e["index"]: _dialogue_lines(e) for e in prompts}


# A name set off by punctuation or a turn dash on both sides is someone being spoken to,
# or labelling their own line; after "I'm" or "this is" it is someone saying who they are.
_BEFORE_ADDRESS = re.compile(r'(?:^|[,.!?;:…"]|(?:^|\s)-+)\s*$')
_AFTER_ADDRESS = re.compile(r'\s*(?:$|[,.!?;:…"]|-(?!\w))')
_INTRODUCES = re.compile(r"\b(?:I[’']m|I am|this is|my name is|my name[’']s|call me)\s+$", re.IGNORECASE)


def _name_in_line(pat, line: str) -> tuple[bool, bool]:
    """(named, addressed) for one subtitle line.

    Named: the name is in the line with its last word capitalised, so "a stormtrooper"
    and "hey, man" are not the credits "Stormtrooper" and "Man". Addressed: said to or
    by that character, which puts them in the scene; "Bilbo was meant to find the ring"
    does not.
    """
    named = addressed = False
    for m in pat.finditer(line):
        if m.group().split()[-1][0].islower():
            continue
        named = True
        before, after = line[:m.start()], line[m.end():]
        if _AFTER_ADDRESS.match(after) and (_BEFORE_ADDRESS.search(before) or _INTRODUCES.search(before)):
            addressed = True
    return named, addressed


def _dialogue_named_cast(cast_entries, prompts, dialog=None) -> dict:
    """Credited characters the dialogue speaks to, or has introduce themselves.

    -> {name_key: {"entry": cast entry, "shots": [shot indices], "lines": [spoken lines]}}

    `shots` and `lines` are every one that names them; at least one line must address
    them (research 0055: talk about an absent Bilbo made him a roster entry).

    Stage 3 otherwise only reads shot text, which never names a character the describer
    did not recognise (SW4: Uncle Owen is credited and named in six subtitle lines, but
    no shot text says "Owen", so he had no roster entry and Obi-Wan stood in for him;
    research 0052). Whole display names only: single words of a name are often
    ordinary words ("Red", "Two").
    """
    spoken_by_shot = _spoken_lines(prompts, dialog)
    out = {}
    addressed = set()
    for entry in cast_entries:
        pat = re.compile(r'\b' + re.escape(entry['display_name']) + r'\b', re.IGNORECASE)
        for index, texts in spoken_by_shot.items():
            found = [(t, _name_in_line(pat, t)) for t in texts]
            spoken = [t for t, (named, _) in found if named]
            if not spoken:
                continue
            hit = out.setdefault(entry["name_key"], {"entry": entry, "shots": [], "lines": []})
            hit["shots"].append(index)
            hit["lines"].extend(t for t in spoken if t not in hit["lines"])
            if any(to_them for _, (_, to_them) in found):
                addressed.add(entry["name_key"])
    return {key: hit for key, hit in out.items() if key in addressed}


def _add_dialogue_named(chars_list, cast_entries, prompts, dialog=None) -> list[str]:
    """Add a stub roster entry for each credited character missing from chars_list whom
    the dialogue addresses (`_dialogue_named_cast`). Existing entries are left alone: a
    name spoken in a shot does not put that person on screen. An entry with fewer than 2
    shots counts as missing (the roster filter would drop it), so its stub is merged with
    it by the caller's duplicate collapse. Returns the added names; each stub carries the
    spoken lines in `named_in_dialogue` for its description prompt."""
    kept = [c for c in _collapse_duplicate_characters(chars_list) if len(c["shots"]) >= 2]
    present = {_character_dedupe_key(c.get("display_name") or c["name"]) for c in kept}
    present |= {_character_dedupe_key(c["name"]) for c in kept}
    added = []
    for key, hit in _dialogue_named_cast(cast_entries, prompts, dialog).items():
        dkey = _character_dedupe_key(hit["entry"]["display_name"])
        if dkey in present:
            continue
        present.add(dkey)
        chars_list.append({"name": key, "display_name": hit["entry"]["display_name"], "description": "",
                           "shots": sorted(set(hit["shots"])), "named_in_dialogue": hit["lines"]})
        added.append(key)
    return added


def _stub_description_prompt(stub: dict, subjects_map: dict) -> str | None:
    shot_subjects = [f"Shot {s}: {subjects_map[s]}" for s in stub["shots"] if subjects_map.get(s)]
    if not shot_subjects:
        return None
    spoken = stub.get("named_in_dialogue") or []
    said = ("\nTheir name is spoken in these lines (someone may be talking to them or about them):\n"
            + "\n".join(f"- {t}" for t in spoken[:10]) + "\n") if spoken else ""
    return (
        f"Character: {stub['display_name']}\n"
        f"Appears in these shots:\n" + "\n".join(shot_subjects[:20]) + "\n" + said + "\n"
        f"Write {IDENTITY_DESCRIPTION_SPEC}"
    )


def _make_supervised_system_prompt(cast_entries):
    """Build a Gemini system prompt that includes the TMDB cast list."""
    cast_lines = "\n".join(
        f"- {e['display_name']} (played by {e['actor']})"
        for e in cast_entries
    )
    return (
        "You are a film analysis expert. This film has the following confirmed cast:\n\n"
        f"{cast_lines}\n\n"
        "Given subject descriptions from shots where cast members weren't explicitly named, "
        "identify which cast member appears in each shot.\n\n"
        "Return a JSON object with a \"characters\" array. Each entry has:\n"
        "- \"name\": lowercase identifier matching the cast list (e.g., \"luke_skywalker\") — underscores, no spaces\n"
        "- \"display_name\": character's name as listed in credits\n"
        f"- \"description\": {IDENTITY_DESCRIPTION_SPEC}\n"
        "- \"shots\": list of shot indices (integers) where this character appears\n\n"
        "Rules:\n"
        "- Only match subjects to the provided cast list — do not invent unlisted characters\n"
        "- Merge all descriptions of the same character across shots\n"
        "- Include characters found in even 1 shot (pre-text-matched shots will supplement the count)\n"
        "- Limit to the 15 most prominent cast members found\n\n"
        "Output ONLY valid JSON."
    )


def _run_supervised_stage3(client, cast_entries, subjects_by_shot, prompts, dialog=None):
    """TMDB-seeded two-step character discovery: text match then supervised Gemini."""
    from google.genai import types

    BATCH_SIZE = 200

    # Step 1: text match
    pre_assignments, unmatched = _text_match_cast(cast_entries, subjects_by_shot)
    print(f"  Text-matched: {len(pre_assignments)} shots")
    print(f"  Sending to Gemini: {len(unmatched)} unmatched shots")

    # Step 2: supervised Gemini in batches on unmatched shots
    system_prompt = _make_supervised_system_prompt(cast_entries)
    all_chars = {}  # name_key -> character dict

    for batch_start in range(0, len(unmatched), BATCH_SIZE):
        batch = unmatched[batch_start:batch_start + BATCH_SIZE]
        user_text = (
            f"Subject descriptions from {len(batch)} shots:\n\n" + "\n".join(batch)
        )
        response = client.models.generate_content(
            model=ENCODE_MODEL,
            contents=[types.Content(role="user", parts=[types.Part.from_text(text=user_text)])],
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=0.3,
                response_mime_type="application/json",
            ),
        )
        try:
            batch_data = json.loads(response.text.strip())
        except (json.JSONDecodeError, AttributeError):
            batch_num = batch_start // BATCH_SIZE + 1
            print(f"  Warning: batch {batch_num} response not valid JSON, skipping")
            continue

        for char in batch_data.get("characters", []):
            # Identity comes from display_name, not the model's own id — the id
            # is unstable across batches ("c3po" one batch, "c_3po" the next).
            _merge_character(all_chars, char)

    # Step 3: merge pre-assigned shots into character list
    chars_list = list(all_chars.values())
    for shot_idx, cast_matches in pre_assignments.items():
        for entry in cast_matches:
            key = entry["name_key"]
            # Match on the dedupe key: the TMDB path derives `c_3po` from the
            # credited name while the model may have registered `c3po` for the
            # same character. An exact-string compare here silently appended a
            # duplicate stub instead of merging.
            dkey = _character_dedupe_key(entry["display_name"]) or _character_dedupe_key(key)
            found = next(
                (c for c in chars_list
                 if _character_dedupe_key(c.get("display_name") or c["name"]) == dkey
                 or _character_dedupe_key(c["name"]) == dkey),
                None,
            )
            if found:
                if shot_idx not in found["shots"]:
                    found["shots"].append(shot_idx)
                    found["shots"].sort()
            else:
                # Character seen only via text match — add stub, fill description below
                chars_list.append({
                    "name": key,
                    "display_name": entry["display_name"],
                    "description": "",
                    "shots": [shot_idx],
                })

    # Step 3b: credited characters still missing whose name is spoken in the subtitles.
    added = _add_dialogue_named(chars_list, cast_entries, prompts, dialog)
    if added:
        print(f"  Named only in dialogue, added: {', '.join(added)}")

    # Step 4: collapse any remaining same-character duplicates, then filter to
    # characters appearing in >= 2 shots.
    #
    # The merges above should prevent duplicates, but this is the last gate
    # before the registry becomes the locked identity source for decode and
    # voice casting, so enforce uniqueness here rather than trusting upstream.
    # Union the shots and keep the longest description, matching step 2's rule.
    chars_list = _collapse_duplicate_characters(chars_list)
    chars_list = [c for c in chars_list if len(c["shots"]) >= 2]

    # Step 5: generate descriptions for text-match-only stubs
    stubs = [c for c in chars_list if not c.get("description")]
    if stubs:
        subjects_map = {
            e["index"]: e.get("description", {}).get("subjects", "")
            for e in prompts
        }
        for stub in stubs:
            desc_prompt = _stub_description_prompt(stub, subjects_map)
            if desc_prompt is None:
                continue
            resp = client.models.generate_content(
                model=ENCODE_MODEL,
                contents=[types.Content(role="user", parts=[types.Part.from_text(text=desc_prompt)])],
                config=types.GenerateContentConfig(temperature=0.3),
            )
            stub["description"] = resp.text.strip()

    return {"characters": chars_list}


STAGE3_SYSTEM_PROMPT = """You are a film analysis expert. Given a list of subject descriptions from every shot of a film, identify the distinct named characters and create a canonical appearance description for each.

Return a JSON object with a "characters" array. Each character entry has:
- "name": a short identifier (e.g., "luke", "han_solo", "vader") — lowercase, underscores, no spaces
- "display_name": the character's name as it would appear in credits (e.g., "Luke Skywalker")
- "description": __IDENTITY_SPEC__
- "shots": list of shot indices (integers) where this character appears

Rules:
- Merge different descriptions of the same character across shots (e.g., "a young man with blond hair" and "Luke, wearing a white tunic" are the same person)
- Only include characters who appear in at least 2 shots
- Limit to the 5 most prominent characters (by shot count)
- If a character cannot be identified by name, use a descriptive identifier (e.g., "tall_officer", "bartender")

Output ONLY valid JSON."""

# One definition of what a description must be, shared by all three stage-3
# prompts so they cannot drift apart.
STAGE3_SYSTEM_PROMPT = STAGE3_SYSTEM_PROMPT.replace(
    "__IDENTITY_SPEC__", IDENTITY_DESCRIPTION_SPEC)


REFINE_SYSTEM_PROMPT = """You are a film analysis expert. You are given a character registry and a list of unassigned shots (shots not yet linked to any character). For each unassigned shot, determine if any of the registered characters appear in it based on the subject description.

Return a JSON object with an "assignments" array. Each entry has:
- "shot": the shot index (integer)
- "characters": list of character names (from the registry) that appear in this shot

Rules:
- Only assign characters from the provided registry — do not invent new ones.
- Match based on appearance, role, and context clues (e.g., "a young man in desert robes" is likely the same as a registered character described as a young man with blond hair in desert clothing).
- If no registered character matches, omit that shot from the output.
- Be generous with matching — it's better to include a plausible match than to miss one.

Output ONLY valid JSON."""


# Fields a human curates by hand, which stage 3 must not blow away when it
# regenerates the registry.
CURATED_CHARACTER_FIELDS = ("keep_name",)


def _preserve_curated_fields(characters_path: str, characters_data: dict) -> None:
    """Carry hand-set fields from the existing registry into the new one.

    Stage 3 rewrites characters.json wholesale, so anything a human set by
    hand vanishes on the next run. `keep_name` -- which marks the characters
    whose name is their design rather than a person, and so must survive the
    prompt-time name strip -- was lost exactly this way the first time the
    registry was regenerated. Silently, and the damage only shows up as
    stormtroopers rendering as generic soldiers several dollars later.
    """
    if not os.path.exists(characters_path):
        return
    try:
        with open(characters_path) as f:
            existing = json.load(f)
    except (OSError, json.JSONDecodeError):
        return

    curated = {
        c["name"]: {k: c[k] for k in CURATED_CHARACTER_FIELDS if k in c}
        for c in existing.get("characters", []) if c.get("name")
    }
    kept = 0
    for char in characters_data.get("characters", []):
        fields = curated.get(char.get("name"))
        if fields:
            char.update(fields)
            kept += 1
    if kept:
        print(f"  Preserved hand-set fields on {kept} character(s)")


def _refine_shot_assignments(client, characters_data, prompts, subjects_by_shot):
    """Second pass: assign unassigned shots to existing characters."""
    from google.genai import types

    characters = characters_data.get("characters", [])
    if not characters:
        return characters_data

    assigned_shots = set()
    for char in characters:
        assigned_shots.update(char.get("shots", []))

    unassigned = []
    for entry in prompts:
        idx = entry["index"]
        subjects = entry.get("description", {}).get("subjects", "")
        if subjects and idx not in assigned_shots:
            unassigned.append(f"Shot {idx}: {subjects}")

    if not unassigned:
        print("  All shots with subjects are assigned.")
        return characters_data

    registry_text = "\n".join(
        f"- {c['name']} ({c['display_name']}): {c['description']}"
        for c in characters
    )
    user_text = (
        f"Character registry:\n{registry_text}\n\n"
        f"Unassigned shots ({len(unassigned)}):\n" + "\n".join(unassigned)
    )

    print(f"  Refining: {len(unassigned)} unassigned shots...")
    response = client.models.generate_content(
        model=ENCODE_MODEL,
        contents=[types.Content(role="user", parts=[types.Part.from_text(text=user_text)])],
        config=types.GenerateContentConfig(
            system_instruction=REFINE_SYSTEM_PROMPT,
            temperature=0.3,
            response_mime_type="application/json",
            max_output_tokens=65536,
        ),
    )

    try:
        refinement = json.loads(response.text.strip())
    except (json.JSONDecodeError, AttributeError):
        print("  Warning: refinement response was not valid JSON, skipping.")
        return characters_data

    # Build name -> character index lookup
    char_idx = {c["name"]: i for i, c in enumerate(characters)}
    new_assignments = 0

    for assignment in refinement.get("assignments", []):
        shot_idx = assignment.get("shot")
        for char_name in assignment.get("characters", []):
            if char_name in char_idx:
                ci = char_idx[char_name]
                if shot_idx not in characters[ci]["shots"]:
                    characters[ci]["shots"].append(shot_idx)
                    new_assignments += 1

    if new_assignments:
        # Sort shot lists
        for char in characters:
            char["shots"].sort()
        print(f"  Refinement added {new_assignments} shot assignments:")
        for char in characters:
            print(f"    {char['display_name']}: {len(char['shots'])} shots")

    return characters_data


def run_stage3(args):
    """Stage 3: Build character registry from shots.json subjects."""
    from google.genai import types

    output_dir = args.output_dir
    shots_path = manifest.shots_path(output_dir)

    if not os.path.exists(shots_path):
        print(f"Error: {shots_path} not found. Run stage2 first.")
        sys.exit(1)

    with open(shots_path) as f:
        raw = json.load(f)

    # Support both v2 format ({"format": "v2", "shots": [...]}) and v1 (flat array)
    prompts = raw["shots"] if isinstance(raw, dict) and raw.get("format") == "v2" else raw
    dialog = raw.get("dialog") if isinstance(raw, dict) else None

    # Collect subjects with shot indices
    subjects_by_shot = []
    for entry in prompts:
        subjects = entry.get("description", {}).get("subjects", "")
        if subjects:
            subjects_by_shot.append(f"Shot {entry['index']}: {subjects}")

    if not subjects_by_shot:
        print("No subjects found in shots.json")
        sys.exit(1)

    client = _require_gemini_client()

    # --- TMDB supervised path ---
    tmdb_id = getattr(args, 'tmdb_id', None)
    characters_data = None
    if tmdb_id:
        tmdb_api_key = os.environ.get("TMDB_API_KEY")
        if not tmdb_api_key:
            print("Warning: --tmdb-id set but TMDB_API_KEY not found; using unsupervised mode")
        else:
            media_type = getattr(args, 'tmdb_type', 'movie') or 'movie'
            try:
                cast_entries = fetch_tmdb_cast(tmdb_id, tmdb_api_key, media_type)
            except Exception as e:
                cast_entries = None
                print(f"Warning: TMDB fetch failed ({e}); falling back to unsupervised mode")
            # Only the fetch falls back. An error in the supervised pass itself (a Gemini
            # error, a bug) used to land here too and silently swap the TMDB roster for the
            # unsupervised top-5 one (research 0055).
            if cast_entries is not None:
                print(f"TMDB: fetched {len(cast_entries)} cast members")
                print(f"Analyzing {len(subjects_by_shot)} shots (supervised)...")
                characters_data = _run_supervised_stage3(
                    client, cast_entries, subjects_by_shot, prompts, dialog
                )

    # --- Unsupervised path (fallback or no --tmdb-id) ---
    if characters_data is None:
        user_text = (
            f"Film has {len(prompts)} shots. "
            f"Subject descriptions from each shot:\n\n"
            + "\n".join(subjects_by_shot)
        )

        print(f"Analyzing subjects across {len(prompts)} shots...")
        response = client.models.generate_content(
            model=ENCODE_MODEL,
            contents=[types.Content(role="user", parts=[types.Part.from_text(text=user_text)])],
            config=types.GenerateContentConfig(
                system_instruction=STAGE3_SYSTEM_PROMPT,
                temperature=0.3,
                response_mime_type="application/json",
                max_output_tokens=65536,
            ),
        )

        characters_data = json.loads(response.text.strip())

    # Validate structure
    characters = characters_data.get("characters", [])
    print(f"Found {len(characters)} characters:")
    for char in characters:
        print(f"  {char['display_name']} ({char['name']}): {len(char['shots'])} shots")

    # Refine: assign unassigned shots to characters via second pass
    characters_data = _refine_shot_assignments(
        client, characters_data, prompts, subjects_by_shot
    )
    characters = characters_data.get("characters", [])

    characters_path = manifest.characters_path(output_dir)
    _preserve_curated_fields(characters_path, characters_data)
    manifest.write_json_atomic(characters_path, characters_data)
    # `cast` keeps stage 3's registry as characters.pre_cast.json the first time it runs,
    # and `identity` trusts it as stage 3's read. One from an earlier stage 3 is stale.
    stale = os.path.join(output_dir, "characters.pre_cast.json")
    if os.path.exists(stale):
        os.remove(stale)
        print(f"  Removed {stale}: it was an earlier stage 3's registry")

    print(f"\nCharacter registry saved to {characters_path}")


# ---------------------------------------------------------------------------
# Cast pass: who is on screen in each shot, from the frames (research 0045)
# ---------------------------------------------------------------------------
#
# Stage 3 assigns characters to shots from the `subjects` TEXT alone, and its
# refine step is told to "be generous". On the 0035 window (SW4 1284-1321)
# that put the right cast on 24 of 38 shots: vague text ("a man in a vest")
# matched Uncle Owen and Aunt Beru, a name was carried onto a shot it is not
# in (Luke on 1313, Han on 1315 and 1320), and a person described only by
# costume was missed. The encoder can see the film, so this pass looks.
#
# 0021's rule holds: registry entries reach the model as anonymous ids (P1,
# P2, ...) with their appearance description only, never a name, so who is
# who comes from what is visible, not from the model knowing the film.
#
# Research 0052: with only registry ids to answer in, the model pushed strangers
# onto generic minor entries (Dodonna 58 of 71 entries wrong). Task 0026 gives it
# a first-class answer for "a person who is none of these" (N1, N2, ...), which
# never becomes a cast entry.

CAST_SYSTEM_PROMPT = """You are checking who is visibly on screen in consecutive shots of one stretch of a film.

You get a registry of some of the people, creatures and droids in the film, each with an id (P1, P2, ...) and a description of how they look, then the shots in order, each as a few frames sampled through the shot.

The registry is NOT everyone in the film. Most stretches also hold people who are in none of its entries: extras, crowds, crew, officers, family, minor characters. "None of these" is a normal answer.

First list every distinct person, creature or droid you can see anywhere in these shots. For each, say how they look and what they wear in this stretch, then decide:
- "id": a registry id (P1, P2, ...) only if that entry's description fits this person specifically: sex, age, hair, face and build all fit. Being the same sex and roughly the same age is NOT enough. Say in "fits" what matches.
- otherwise "id": a new id N1, N2, ... meaning "a person who is none of these". Use it whenever you are unsure.
Then, for every shot, list the ids (P or N) of the people visibly on screen in at least one of its frames.

Rules:
- Only what is visible in that shot's frames. Never add someone because the story or a nearby shot suggests they are around.
- Keep one id per person across the stretch. Within one stretch a person keeps the same costume, so someone seen from behind or small in frame can be identified by the costume you already matched to them in another shot.
- Two different people never share a P id. If two registry entries could fit a person, pick the one whose description fits best, or N if neither fits well.
- Someone too small or blurred to tell gets no id.
- Several armoured soldiers of the same design are one id.

Return JSON: {"people": [{"id": "P3", "looks": "...", "costume": "...", "fits": "..."}, {"id": "N1", "looks": "...", "costume": "..."}], "shots": [{"shot": <shot number>, "ids": ["P3", "N1", ...]}]} with one entry in "shots" for every shot given, in order. Output ONLY valid JSON."""

# Bumped when the prompt or answer schema changes: a cast log from another version is not resumed.
CAST_PROMPT_VERSION = 2
# An answer id for "a person who is none of these": never maps to a registry entry.
STRANGER_ID = re.compile(r"^N\d+$")

CAST_FRAMES_PER_SHOT = 4
CAST_BATCH = 40


def cast_registry_ids(characters_data: dict) -> dict[str, str]:
    """Anonymous model-facing id -> registry name, in registry order (P1, P2, ...)."""
    return {f"P{i + 1}": c["name"] for i, c in enumerate(characters_data.get("characters", []))}


def cast_registry_text(characters_data: dict) -> str:
    """The registry as the model sees it: ids and descriptions, no names."""
    chars = characters_data.get("characters", [])
    return "\n".join(f"- P{i + 1}: {c.get('description', '')}" for i, c in enumerate(chars))


def shot_keyframes(output_dir: str, scenes_by_index: dict, idx: int, limit: int) -> list[str]:
    """Up to `limit` of shot idx's keyframe paths, evenly spread.

    The manifest's list first; a shot the manifest lacks (SW4's 1302 was
    split and re-joined after stage 1) falls back to its files on disk,
    which stage 1 names index + 1.
    """
    kdir = manifest.keyframes_dir(output_dir)
    names = (scenes_by_index.get(idx) or {}).get("keyframes")
    if not names:
        prefix = f"{idx + 1:04d}-"
        names = sorted(f for f in os.listdir(kdir)
                       if f.startswith(prefix) and ".part." not in f   # left by a killed ffmpeg
                       ) if os.path.isdir(kdir) else []
    if len(names) > limit:
        step = len(names) / limit
        names = [names[int(step * k + step / 2)] for k in range(limit)]
    return [os.path.join(kdir, n) for n in names if os.path.exists(os.path.join(kdir, n))]


def parse_cast_response(text: str, ids: dict[str, str], shot_indices: list[int]) -> dict[int, list[str]]:
    """Model JSON -> {shot index: [registry names]} for the shots asked about.

    Unknown ids and shots not asked about are dropped; a shot the model did
    not answer is left out, so the caller keeps its existing cast.
    """
    data = json.loads(text.strip())
    asked = set(shot_indices)
    cast: dict[int, list[str]] = {}
    for entry in data.get("shots", []):
        try:
            idx = int(entry.get("shot"))
        except (TypeError, ValueError):
            continue
        if idx not in asked:
            continue
        names = []
        for i in entry.get("ids", []) or []:
            name = ids.get(str(i).strip())
            if name and name not in names:
                names.append(name)
        cast[idx] = names
    return cast


def cast_strangers(text: str) -> dict[int, list[str]]:
    """{shot: ["N1", ...]}: the "none of these" people the model saw, from one reply or
    several concatenated (a refused batch is asked in halves). For the log only."""
    out: dict[int, list[str]] = {}
    dec, pos = json.JSONDecoder(), 0
    while pos < len(text):
        while pos < len(text) and text[pos].isspace():
            pos += 1
        if pos >= len(text):
            break
        try:
            data, pos = dec.raw_decode(text, pos)
        except json.JSONDecodeError:
            break
        for entry in (data.get("shots", []) if isinstance(data, dict) else []):
            ns = [str(i).strip() for i in entry.get("ids", []) or [] if STRANGER_ID.match(str(i).strip())]
            if ns:
                try:
                    out[int(entry.get("shot"))] = ns
                except (TypeError, ValueError):
                    continue
    return out


def apply_cast(characters_data: dict, cast: dict[int, list[str]]) -> dict:
    """A copy of the registry whose shot lists agree with `cast` on its shots.

    Invariant: for every shot in `cast`, the characters listing it are
    exactly cast[shot]; every other shot is untouched; no character is added
    or removed (a character may end with fewer shots).
    """
    out = json.loads(json.dumps(characters_data))
    decided = set(cast)
    for char in out.get("characters", []):
        kept = [s for s in char.get("shots", []) if s not in decided]
        added = [s for s, names in cast.items() if char["name"] in names]
        char["shots"] = sorted(set(kept) | set(added))
    return out


def _cast_shot_parts(types, output_dir, scenes_by_index, batch, frames_per_shot) -> list:
    """Each shot of the batch as its number line, then its frames."""
    parts = []
    for idx in batch:
        frames = shot_keyframes(output_dir, scenes_by_index, idx, frames_per_shot)
        parts.append(types.Part.from_text(text=f"Shot {idx} ({len(frames)} frames):"))
        parts.extend(_jpeg_parts(frames, types))
    return parts


def _cast_call(client, types, system_prompt, parts, batch) -> tuple[str, tuple[int, int]]:
    """One Gemini call about `batch` -> (reply text, (input, output) tokens); GeminiRefused if empty."""
    response = client.models.generate_content(
        model=ENCODE_MODEL,
        contents=[types.Content(role="user", parts=parts)],
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0.0,
            response_mime_type="application/json",
        ),
    )
    text = response.text or ""
    usage = getattr(response, "usage_metadata", None)
    tokens = (getattr(usage, "prompt_token_count", 0) or 0, getattr(usage, "candidates_token_count", 0) or 0)
    if not text.strip():
        raise GeminiRefused(f"shots {batch[0]}-{batch[-1]}: empty reply (blocked or refused)")
    return text, tokens


def _cast_batch(client, types, characters_data, output_dir, scenes_by_index, batch, frames_per_shot):
    """The one-call cast for a run of consecutive shots -> (cast, raw text, usage)."""
    parts = [types.Part.from_text(text="Registry:\n" + cast_registry_text(characters_data)),
             *_cast_shot_parts(types, output_dir, scenes_by_index, batch, frames_per_shot)]

    def ask():
        text, tokens = _cast_call(client, types, CAST_SYSTEM_PROMPT, parts, batch)
        return parse_cast_response(text, cast_registry_ids(characters_data), batch), text, tokens
    return _cast_retrying(batch, ask)


def _cast_batch_describe_first(client, types, characters_data, output_dir, scenes_by_index, batch, frames_per_shot):
    """The two-call cast (`cast_match`): frames without the registry, then the registry without the
    frames. Same return as _cast_batch. Each call retries alone, so a failed match does not pay for
    the frames again."""
    ids = cast_registry_ids(characters_data)

    def describe():
        text, tokens = _cast_call(client, types, cast_match.DESCRIBE_PROMPT, _cast_shot_parts(
            types, output_dir, scenes_by_index, batch, frames_per_shot), batch)
        return cast_match.parse_described(text), tokens

    def match():
        request = cast_match.match_request(cast_registry_text(characters_data), described)
        text, tokens = _cast_call(client, types, cast_match.MATCH_PROMPT, [types.Part.from_text(text=request)], batch)
        return cast_match.join(described, text, ids), tokens

    described, used = _cast_retrying(batch, describe)
    if described["people"]:
        joined, more = _cast_retrying(batch, match)
        used = (used[0] + more[0], used[1] + more[1])
    else:
        joined = cast_match.join(described, None, ids)
    text = json.dumps(joined, ensure_ascii=False)
    return parse_cast_response(text, ids, batch), text, used


def run_cast(args):
    """Cast pass: rewrite a shot range's cast in characters.json from the keyframes.

    Reads OUTPUT_DIR's shots.json, manifest.json, keyframes and
    characters.json; writes characters.json (and cast_pass.json, the raw
    answers) to --out, which defaults to OUTPUT_DIR. Pass --out to leave the
    source encode untouched.

    cast_pass.json is saved after every batch and marked complete at the
    end; a rerun after a failure resumes from an unfinished one and only
    asks about shots it has no answer for. Each call is retried
    CAST_CALL_ATTEMPTS times before the run gives up. --describe-first asks
    in two calls per batch (`cast_match`).
    """
    from google.genai import types

    src = args.output_dir
    out_dir = args.out or src
    shots, _ = manifest.load_shots(src)
    indices = [s["index"] for s in shots if s["index"] >= (args.start_index or 0)]
    if args.limit:
        indices = indices[: args.limit]
    with open(manifest.characters_path(src)) as f:
        characters_data = json.load(f)
    scenes_by_index = {}
    mpath = os.path.join(src, "manifest.json")
    if os.path.exists(mpath):
        with open(mpath) as f:
            scenes_by_index = {s["index"]: s for s in json.load(f).get("scenes", [])}

    client = _require_gemini_client()

    # A shot with no frames is never decided: "who is visibly on screen" with
    # no images answers "nobody" and would wipe its cast. Fail closed.
    asked = indices
    indices = [i for i in asked if shot_keyframes(src, scenes_by_index, i, args.frames_per_shot)]
    no_frames = [i for i in asked if i not in set(indices)]
    if asked and (not os.path.isdir(manifest.keyframes_dir(src)) or len(indices) * 2 < len(asked)):
        print(f"Error: {len(no_frames)}/{len(asked)} shots have no keyframes under "
              f"{manifest.keyframes_dir(src)}; refusing to recast.")
        sys.exit(1)
    if no_frames:
        print(f"  Warning: {len(no_frames)} shots have no keyframes and keep their cast: {no_frames[:10]}")

    log_path = os.path.join(out_dir, "cast_pass.json")
    describe_first = getattr(args, "describe_first", False)
    log = _resume_cast_log(log_path, args.frames_per_shot, cast_registry_key(characters_data),
                           cast_match.VERSION if describe_first else CAST_PROMPT_VERSION)
    cast: dict[int, list[str]] = {int(k): v for k, v in log["cast"].items()}
    done = set(cast) | {i for b in log["batches"] for i in b.get("asked", [])}
    if done:
        print(f"  Resuming from {log_path}: {len(done)} shots already answered")
    log["no_frames"] = no_frames
    os.makedirs(out_dir, exist_ok=True)
    todo = [i for i in indices if i not in done]
    batches = [todo[b: b + args.batch] for b in range(0, len(todo), args.batch)]

    def ask(batch):
        return _cast_batch_with_retry(
            client, types, characters_data, src, scenes_by_index, batch, args.frames_per_shot,
            ask=_cast_batch_describe_first if describe_first else _cast_batch)

    # Batches are independent (each carries its own frames and the whole registry), so
    # --workers asks several at once; answers are still logged in film order.
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=max(1, getattr(args, "workers", 1) or 1)) as pool:
        answers = pool.map(ask, batches)
        for batch, (got, text, (in_tok, out_tok)) in zip(batches, answers):
            _log_cast_batch(log, log_path, cast, batch, got, text, in_tok, out_tok)

    updated = apply_cast(characters_data, cast)
    # The registry before this pass: `encode.py identity` trusts shots both reads agree on.
    pre = os.path.join(out_dir, "characters.pre_cast.json")
    if not os.path.exists(pre):
        manifest.write_json_atomic(pre, characters_data)
    manifest.write_json_atomic(manifest.characters_path(out_dir), updated)
    log["cast"] = {str(k): v for k, v in sorted(cast.items())}
    log["complete"] = True
    manifest.write_json_atomic(log_path, log)
    print(f"Cast pass: {len(cast)}/{len(indices)} shots recast -> {manifest.characters_path(out_dir)}")


def _log_cast_batch(log, log_path, cast, batch, got, text, in_tok, out_tok):
    cast.update(got)
    strangers = {k: v for k, v in cast_strangers(text).items() if k in set(batch)}
    log["batches"].append({"shots": [batch[0], batch[-1]], "asked": batch, "raw": text,
                           "unanswered": [i for i in batch if i not in got],
                           "strangers": {str(k): v for k, v in sorted(strangers.items())}})
    log["input_tokens"] += in_tok
    log["output_tokens"] += out_tok
    log["cast"] = {str(k): v for k, v in sorted(cast.items())}
    # Saved after every batch: a later failure must not throw away paid answers.
    manifest.write_json_atomic(log_path, log)
    print(f"  Shots {batch[0]}-{batch[-1]}: {len(got)}/{len(batch)} answered, "
          f"{len(strangers)} with someone in none of the registry "
          f"({in_tok} in / {out_tok} out tokens)", flush=True)


CAST_CALL_ATTEMPTS = 3
CAST_RETRY_WAIT_S = 30


class GeminiRefused(Exception):
    """Gemini answered with no text: the request was blocked (SW4: PROHIBITED_CONTENT on
    violent frames). Asking again gets the same answer, so a caller narrows the request."""


def _cast_batch_with_retry(client, types, characters_data, output_dir, scenes_by_index, batch, frames_per_shot,
                           ask=_cast_batch):
    """`ask` (_cast_batch or _cast_batch_describe_first) for a batch, narrowed when it is refused.

    A refused batch is split in halves and each half asked; a refused single shot is
    left unanswered (it keeps its stage-3 cast). Unattended runs must not crash on a
    deterministic refusal (research 0045 hit 97 of them film-wide)."""
    try:
        return ask(client, types, characters_data, output_dir, scenes_by_index, batch, frames_per_shot)
    except GeminiRefused:
        if len(batch) == 1:
            print(f"  Shot {batch[0]}: refused; keeps its existing cast")
            return {}, "", (0, 0)
        half = len(batch) // 2
        got, texts, tok_in, tok_out = {}, [], 0, 0
        for part in (batch[:half], batch[half:]):
            g, t, (i, o) = _cast_batch_with_retry(
                client, types, characters_data, output_dir, scenes_by_index, part, frames_per_shot, ask)
            got.update(g)
            texts.append(t)
            tok_in, tok_out = tok_in + i, tok_out + o
        return got, "\n".join(texts), (tok_in, tok_out)


def _cast_retrying(batch, call):
    """call(), tried CAST_CALL_ATTEMPTS times on any error (429, truncated or non-JSON reply) but a refusal."""
    for attempt in range(1, CAST_CALL_ATTEMPTS + 1):
        try:
            return call()
        except GeminiRefused:
            raise
        except Exception as e:
            if attempt == CAST_CALL_ATTEMPTS:
                raise
            wait = CAST_RETRY_WAIT_S * attempt
            print(f"  Shots {batch[0]}-{batch[-1]}: attempt {attempt}/{CAST_CALL_ATTEMPTS} failed ({e}); "
                  f"retrying in {wait}s")
            time.sleep(wait)


def cast_registry_key(characters_data: dict) -> str:
    """Short hash of the registry as the model is asked with it (ids and descriptions)."""
    import hashlib
    text = cast_registry_text(characters_data) + "\n" + json.dumps(cast_registry_ids(characters_data))
    return hashlib.sha1(text.encode()).hexdigest()[:12]


def _resume_cast_log(log_path: str, frames_per_shot: int, registry: str, prompt: int | str) -> dict:
    """The unfinished cast_pass.json at log_path to resume, else a fresh log.

    A finished log or one from another model, prompt version, frame count or registry
    (``cast_registry_key``) starts over: its answers are not comparable to this run's. A
    stage 3 re-run between an interrupted cast and its resume changes the registry: the old
    answers were picked from other entries (research 0055).
    """
    fresh = {"model": ENCODE_MODEL, "prompt": prompt, "frames_per_shot": frames_per_shot,
             "registry": registry, "batches": [],
             "input_tokens": 0, "output_tokens": 0, "cast": {}, "complete": False}
    if not os.path.exists(log_path):
        return fresh
    with open(log_path) as f:
        prev = json.load(f)
    # Only a log this code marked unfinished resumes; older logs have no "complete" key.
    if (prev.get("complete") is not False or prev.get("model") != ENCODE_MODEL
            or prev.get("prompt") != prompt or prev.get("frames_per_shot") != frames_per_shot
            or prev.get("registry") != registry):
        return fresh
    prev.setdefault("cast", {})
    return prev


# ---------------------------------------------------------------------------
# Stage 4: Speaker attribution (dialog line -> character)
# ---------------------------------------------------------------------------
#
# Writes a decode-side sidecar (speakers.json) so shots.json stays untouched.
# Every assigned character name is gated against characters.json's registry
# (or the literal "narrator") — Gemini is never allowed to invent a name.
# This is the concrete mitigation for the character-naming instability
# documented in docs/research/0021-training-data-contamination/research.md.

SPEAKER_ATTRIBUTION_SYSTEM_PROMPT = """You are a film dialogue editor. You are given a batch of subtitle lines from a film, each with the characters known to be on-screen around that moment (candidates), plus neighboring lines for conversational context.

For each line, decide who is speaking. Each candidate is given as `name (display name: sex, age, build, hair; what they wear in this scene)`, candidates separated by `|`; answer with the `name` before the parenthesis.

Return a JSON object with an "assignments" array. Each entry has:
- "line": the line index (integer)
- "character": the speaker — MUST be exactly one of that line's candidate names, or the literal string "narrator" if none of the candidates is plausible (e.g. off-screen narration, or a candidate list that doesn't include the true speaker)
- "confidence": a float from 0.0 to 1.0

Rules:
- Never invent a character name. Only use names from that specific line's candidate list, or "narrator".
- Use the surrounding lines to track turn-taking in a conversation (speakers usually alternate).
- If a line has exactly one candidate, that candidate is almost certainly the speaker (high confidence) unless the content clearly contradicts it.
- If a line has no candidates at all, use "narrator".
- A character who never speaks a human language in the film (a droid that only beeps or whistles, a creature that only growls or roars, aliens speaking an untranslated language) is never the speaker of a subtitle line, even when on screen. Pick the most plausible other candidate, or "narrator".

Output ONLY valid JSON."""


STAGE4_LOG = "speakers_pass.json"   # stage 4's paid replies while a run is unfinished


def _build_shot_character_map(characters: list[dict]) -> dict[int, list[str]]:
    """Reverse characters.json's per-character shot lists into shot -> [names]."""
    shot_map: dict[int, list[str]] = {}
    for char in characters:
        for shot_idx in char.get("shots", []):
            shot_map.setdefault(shot_idx, []).append(char["name"])
    return shot_map


def _candidate_characters_for_line(line: dict, shots: list[dict],
                                    shot_character_map: dict[int, list[str]], pad: int = 0) -> list[str]:
    """Union of character names from every shot overlapping this dialog line's timestamp.

    With ``pad`` > 0, also the characters of the ``pad`` shots on each side of those (after
    them in the list): the speaker is often off screen or just out of the cast list for the
    shot the line falls in (a comlink, a voice behind the camera, a face in a helmet).
    Research 0050, addendum: on the hand-checked lines the speaker is a candidate in 24 of 34
    at pad 0 and in 31 of 34 at pad 2.
    """
    hit = [k for k, shot in enumerate(shots)
           if shot["start_s"] < line["end_s"] and shot["end_s"] > line["start_s"]]
    if not hit:
        return []
    near = list(range(max(hit[0] - pad, 0), hit[0])) + list(range(hit[-1] + 1, min(hit[-1] + pad, len(shots) - 1) + 1))
    candidates: list[str] = []
    for k in [*hit, *near]:
        for name in shot_character_map.get(shots[k]["index"], []):
            if name not in candidates:
                candidates.append(name)
    return candidates


def candidate_clauses(line: dict, shots: list[dict], candidates: list[str], traits: dict, scenes: list[dict]) -> str:
    """Stage 4's candidate text: ``name (who is who)`` per candidate, ``|``-separated.

    Research 0050 step 2: display name plus one distinguishing clause (sex, age, build, hair, and
    the costume of the scene the line starts in), instead of the first 60 characters of the
    description, which read the same for every person.
    """
    import speaker_voices

    hit = [s for s in shots if s["start_s"] < line["end_s"] and s["end_s"] > line["start_s"]]
    first = min(hit, key=lambda s: s["start_s"])["index"] if hit else None
    out = []
    for name in candidates:
        t = traits.get(name)
        if t is None:
            out.append(name)
            continue
        costume = speaker_voices.costume_at(scenes, first, name) if first is not None else None
        out.append(f"{name} ({speaker_voices.who_is_who(t, costume)})")
    return " | ".join(out)


def run_stage4(args):
    """Stage 4: Attribute each dialog line to a character via Gemini."""
    from google.genai import types

    output_dir = args.output_dir
    shots_file = manifest.shots_path(output_dir)
    characters_file = manifest.characters_path(output_dir)

    if not os.path.exists(shots_file):
        print(f"Error: {shots_file} not found. Run stage2 first.")
        sys.exit(1)
    if not os.path.exists(characters_file):
        print(f"Error: {characters_file} not found. Run stage3 first.")
        sys.exit(1)

    shots, dialog = manifest.load_shots(output_dir)
    with open(characters_file) as f:
        characters = json.load(f).get("characters", [])

    if not dialog:
        print("No dialog lines in shots.json; nothing to attribute.")
        sys.exit(0)

    valid_names = {c["name"] for c in characters}
    shot_character_map = _build_shot_character_map(characters)
    import speaker_voices
    traits = {c["name"]: speaker_voices.traits_of(c) for c in characters}
    scenes = speaker_voices.load_costume_scenes(output_dir)
    scene = getattr(args, "scene", False)   # research 0070; it shows the shots, not costume lines
    no_costumes = "" if scenes or scene else (
        f"stage 4 has no costume lines ({os.path.join(output_dir, 'costumes.json')} "
        "is missing or has no scenes), so candidates cannot be told apart by what they wear.")
    if no_costumes:
        if not getattr(args, "without_costumes", False):
            sys.exit(f"Error: {no_costumes} Run `encode.py costumes {output_dir}` first, "
                     "or pass --without-costumes to pay for attribution without them.")
        no_costumes = f"WARNING: {no_costumes}"
        print(no_costumes, file=sys.stderr, flush=True)

    client = _require_gemini_client()
    from encode_stages import input_key

    BATCH_SIZE = 50
    assignments: dict[int, dict] = {}
    # Paid replies, saved after each batch and keyed by what was asked, so a rerun after an error
    # asks only the rest. Removed once every batch is answered; speakers.json is written whole.
    log_path = os.path.join(output_dir, STAGE4_LOG)
    replies: dict[str, str] = {}
    if os.path.exists(log_path):
        with open(log_path) as f:
            replies = json.load(f)
        print(f"  Resuming from {log_path}: {len(replies)} batches saved")
    unreadable = 0

    print(f"Attributing {len(dialog)} dialog lines across {len(characters)} characters...")

    def nearby_batch(batch_start: int) -> tuple[range, str]:
        batch_indices = range(batch_start, min(batch_start + BATCH_SIZE, len(dialog)))
        lines_text = []
        for i in batch_indices:
            line = dialog[i]
            candidates = _candidate_characters_for_line(line, shots, shot_character_map,
                                                        getattr(args, "candidate_pad", 0))
            candidate_desc = candidate_clauses(line, shots, candidates, traits, scenes) or "(none on screen)"
            lines_text.append(
                f"Line {i}: \"{line['text']}\"\n  Candidates: {candidate_desc}"
            )

        return batch_indices, "Subtitle lines (in order):\n\n" + "\n".join(lines_text)

    if scene:
        import speaker_scene
        system_prompt = speaker_scene.SYSTEM
        batches = speaker_scene.batches(shots, dialog, characters, shot_character_map)
    else:
        system_prompt = SPEAKER_ATTRIBUTION_SYSTEM_PROMPT
        batches = [nearby_batch(start) for start in range(0, len(dialog), BATCH_SIZE)]

    for batch_num, (batch_indices, user_text) in enumerate(batches, 1):
        key = input_key(ENCODE_MODEL, system_prompt, user_text)
        reply = replies.get(key)
        if reply is None:
            reply = client.models.generate_content(
                model=ENCODE_MODEL,
                contents=[types.Content(role="user", parts=[types.Part.from_text(text=user_text)])],
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    temperature=0.2,
                    response_mime_type="application/json",
                ),
            ).text

        try:
            batch_data = json.loads(reply.strip())
        except (json.JSONDecodeError, AttributeError):
            print(f"  Warning: batch {batch_num} response not valid JSON, skipping")
            unreadable += 1
            continue

        for entry in batch_data.get("assignments", []):
            try:
                line_idx = int(entry.get("line"))   # some replies quote the number
            except (TypeError, ValueError):
                continue
            character = entry.get("character")
            if line_idx not in batch_indices:   # a line shown only as context, or not shown at all
                continue
            if character not in valid_names and character != "narrator":
                print(f"  Warning: line {line_idx} got unregistered name "
                      f"'{character}', falling back to narrator")
                character = "narrator"
            assignments[line_idx] = {
                "character": character,
                "confidence": entry.get("confidence", 0.0),
            }

        # Saved only once it has been read: a reply that breaks this loop is not asked for again.
        if key not in replies:
            replies[key] = reply
            manifest.write_json_atomic(log_path, replies)

    speakers_data = {
        "format": "v1",
        "model": ENCODE_MODEL,
        "assignments": {str(idx): val for idx, val in sorted(assignments.items())},
    }
    speakers_file = manifest.speakers_path(output_dir)
    manifest.write_json_atomic(speakers_file, speakers_data)

    unattributed = len(dialog) - len(assignments)
    print(f"\nSpeaker attribution saved to {speakers_file}")
    print(f"  {len(assignments)} lines attributed, {unattributed} unattributed (batch failures)")
    if unreadable:
        print(f"  {unreadable} batch(es) unreadable: rerun stage4 to ask only those "
              f"(the rest are saved in {log_path})")
    elif os.path.exists(log_path):
        os.remove(log_path)
    if no_costumes:
        print(no_costumes, file=sys.stderr)   # again: the batch lines above scroll the first away


# ---------------------------------------------------------------------------
# CLI entry points
# ---------------------------------------------------------------------------

def run_stage1(args):
    """Stage 1: Detect shots, extract keyframes, build manifest."""
    if not os.path.exists(args.video):
        print(f"Error: {args.video} not found")
        sys.exit(1)

    os.makedirs(args.output, exist_ok=True)

    scenes = detect_shots(args.video, args.detector, args.threshold)
    if not scenes:
        print("No shots detected. Try lowering the threshold.")
        sys.exit(1)

    print("\nExtracting keyframes (512px, adaptive frame count)...")
    extract_keyframes(args.video, scenes, args.output)

    shot_manifest = build_manifest(scenes, args.video)
    shot_index_path = manifest.shot_index_path(args.output)
    manifest.write_json_atomic(shot_index_path, shot_manifest)

    print(f"\nShot index saved to {shot_index_path}")
    print(f"  {shot_manifest['shot_count']} shots detected")
    durations = [s["duration_s"] for s in shot_manifest["scenes"]]
    print(f"  Average shot duration: {sum(durations) / len(durations):.2f}s")
    print(f"  Shortest: {min(durations):.2f}s / Longest: {max(durations):.2f}s")


def run_stage2(args):
    """Stage 2: Enrich shots with metadata, generate prompts via vision API."""
    output_dir = args.output_dir
    shot_index_path = manifest.shot_index_path(output_dir)

    if not os.path.exists(shot_index_path):
        print(f"Error: {shot_index_path} not found. Run stage1 first.")
        sys.exit(1)

    with open(shot_index_path) as f:
        shot_manifest = json.load(f)

    video_path = shot_manifest["source"]["path"]
    scenes = shot_manifest["scenes"]

    if args.limit:
        scenes = scenes[:args.limit]
        print(f"Processing first {args.limit} shots (of {shot_manifest['shot_count']})")

    # Step 1: Extract subtitles
    srt_path = extract_subtitles(video_path, output_dir)
    # one dialog line per speaker: "- A - B" subtitles are split into turns (task 0024)
    subtitles = dialog_turns.split_turns(parse_srt(srt_path)) if srt_path else []
    dialogue_map = align_subtitles_to_shots(subtitles, scenes)
    print(f"  {len(dialogue_map)} shots have dialogue ({len(subtitles)} total lines)")

    # Step 2: Camera motion detection
    print("Detecting camera motion...")
    motion_labels = detect_camera_motion(video_path, scenes, output_dir)

    # Step 3: Audio classification
    print("Classifying audio...")
    audio_labels = detect_audio_labels(video_path, scenes, output_dir)
    wav_path = os.path.join(output_dir, "audio.wav")

    # Step 4: Generate prompts via vision API
    print("Generating prompts...")
    # dialog is a global subtitle timeline (one entry per SRT line, at its
    # original timestamp) so that speech generation places each line exactly
    # once, even for shots that span subtitle boundaries.
    prompts = generate_prompts(scenes, dialogue_map, motion_labels, audio_labels, output_dir,
                                args.provider, dialog=subtitles, wav_path=wav_path)

    shots_path = manifest.save_shots(output_dir, prompts, subtitles)

    print(f"\nShots saved to {shots_path}")
    print(f"  {len(prompts)} shots described")


def main():
    parser = argparse.ArgumentParser(description="lossy encoder: video → prompts")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # Stage 1
    s1 = subparsers.add_parser("stage1", help="Detect shots and extract keyframes")
    s1.add_argument("video", help="Path to video file")
    s1.add_argument("--output", "-o", default="output", help="Output directory")
    s1.add_argument("--detector", "-d", default="adaptive", choices=["adaptive", "content"])
    s1.add_argument("--threshold", "-t", type=float, default=None)
    s1.set_defaults(func=run_stage1)

    # Stage 2
    s2 = subparsers.add_parser("stage2", help="Generate prompts from detected shots")
    s2.add_argument("output_dir", help="Output directory from stage 1")
    s2.add_argument("--limit", type=int, default=None, help="Process only first N shots")
    s2.add_argument("--provider", default="gemini", choices=["gemini"], help="Vision API provider")
    s2.set_defaults(func=run_stage2)

    # Stage 3
    s3 = subparsers.add_parser("stage3", help="Build character registry from prompts")
    s3.add_argument("output_dir", help="Output directory from stage 2")
    s3.add_argument(
        "--tmdb-id",
        help="TMDB movie/TV ID for cast seeding (e.g. 11 for Star Wars IV)",
    )
    s3.add_argument(
        "--tmdb-type",
        choices=["movie", "tv"],
        default="movie",
        help="TMDB media type (default: movie)",
    )
    s3.set_defaults(func=run_stage3)

    # Stage 4
    s4 = subparsers.add_parser("stage4", help="Attribute dialog lines to characters (speakers.json)")
    s4.add_argument("output_dir", help="Output directory from stage 3")
    s4.add_argument("--candidate-pad", type=int, default=0, metavar="N",
                    help="Also offer the characters of the N shots either side of a line's own shots "
                         "as its candidates (default 0; research 0050 addendum)")
    s4.add_argument("--scene", action="store_true",
                    help="Show the shots' descriptions and the lines around, and let anyone in the registry "
                         "be the speaker (--candidate-pad and costumes are not used; research 0070)")
    s4.add_argument("--without-costumes", action="store_true",
                    help="Run although costumes.json is missing or empty (default: refuse)")
    s4.set_defaults(func=run_stage4)

    import speaker_voices
    sv = subparsers.add_parser(
        "voices", help="After stage4: voice traits per line from the film's audio, the pick made in code")
    sv.add_argument("output_dir", help="Encode dir with speakers.json from stage4")
    sv.add_argument("--video", required=True, help="Source film (its audio is extracted to OUTPUT_DIR/audio.wav)")
    sv.add_argument("--candidate-pad", type=int, default=0, metavar="N", help="As in stage4")
    sv.add_argument("--workers", type=int, default=4, help="Batches asked at once")
    sv.add_argument("--no-ask", action="store_true",
                    help="Re-pick from the saved voice_traits.json only: no model call (task 0022)")
    sv.add_argument("--no-embeddings", dest="embeddings", action="store_false",
                    help="Ignore voice_embeddings.npz (use the model's own same-voice read)")
    sv.add_argument("--no-neighbour-votes", dest="neighbour_votes", action="store_false",
                    help="With embeddings: turn links only, no film-wide neighbour vote")
    sv.add_argument("--seeded", action="store_true",
                    help="With embeddings: name voices from certain lines (one fitting candidate, stage 4 agrees) "
                         "and give other lines the nearest named voice among their candidates (task 0023)")
    sv.add_argument("--no-distinct-turns", dest="distinct_turns", action="store_false",
                    help="With --seeded: let two turns of one split subtitle keep the same name (task 0024)")
    sv.add_argument("--sight", action="store_true",
                    help="With --seeded: let who is seen speaking (visual_tracks.npz, `encode.py sight`) "
                         "change the voice pick (task 0025)")
    sv.set_defaults(func=speaker_voices.run_voices)

    ve = subparsers.add_parser(
        "voice-embed", help="Before voices: a local speaker embedding per dialog line (needs --extra speakers)")
    ve.add_argument("output_dir", help="Encode dir with shots.json")
    ve.add_argument("--video", required=True, help="Source film (its audio is extracted to OUTPUT_DIR/audio.wav)")
    import speaker_embed
    ve.set_defaults(func=speaker_embed.run_voice_embed)

    sg = subparsers.add_parser(
        "sight", help="Before voices --sight: face tracks scored by Light-ASD per dialog line "
                      "(task 0025; needs --extra speakers, LOSSY_ASD_MODEL, LOSSY_FACE_MODELS)")
    sg.add_argument("output_dir", help="Encode dir with shots.json")
    sg.add_argument("--video", required=True, help="Source film")
    sg.add_argument("--lines", help="Only these dialog lines, e.g. 797-824,959-986 (default: all)")
    sg.add_argument("--crops", metavar="DIR", help="Also write one face crop per track here (never into git)")
    sg.add_argument("--fresh", action="store_true", help="Ignore an existing visual_tracks.npz")
    import speaker_sight
    sg.set_defaults(func=speaker_sight.run_sight)

    sd = subparsers.add_parser(
        "split-dialog", help="Split an existing encode's two-speaker subtitles into one line per turn (task 0024)")
    sd.add_argument("output_dir", help="Encode dir with shots.json")
    sd.set_defaults(func=dialog_turns.run_split_dialog)

    # Cast pass (after stage 3): who is on screen, from the keyframes
    sc = subparsers.add_parser(
        "cast", help="Re-decide each shot's cast in characters.json from its keyframes")
    sc.add_argument("output_dir", help="Encode output directory (shots.json, keyframes, characters.json)")
    sc.add_argument("--start-index", type=int, default=None, help="First shot index")
    sc.add_argument("--limit", type=int, default=None, help="Number of shots from --start-index")
    sc.add_argument("--out", default=None,
                    help="Write characters.json + cast_pass.json here instead of OUTPUT_DIR")
    sc.add_argument("--frames-per-shot", type=int, default=CAST_FRAMES_PER_SHOT)
    sc.add_argument("--batch", type=int, default=CAST_BATCH, help="Consecutive shots per Gemini call")
    sc.add_argument("--workers", type=int, default=1, help="Batches asked at once")
    sc.add_argument("--describe-first", action="store_true",
                    help="Two calls per batch: describe the people without the registry, then match them to it")
    sc.set_defaults(func=run_cast)

    # Stages that replace hand-made decoder inputs (ADR 0011, research 0050).
    import encode_stages

    si = subparsers.add_parser(
        "identity", help="Photographic identity block + design flag per character, from its keyframes")
    si.add_argument("output_dir")
    si.add_argument("--workers", type=int, default=4)
    si.set_defaults(func=encode_stages.run_identity)
    sk = subparsers.add_parser(
        "costumes", help="Film scenes from shot text, then costume lines per person from keyframes")
    sk.add_argument("output_dir")
    sk.add_argument("--workers", type=int, default=4)
    sk.set_defaults(func=encode_stages.run_costumes)
    st = subparsers.add_parser(
        "check-text", help="Check every shot description against its keyframes, describe the plainly wrong ones again")
    st.add_argument("output_dir")
    st.add_argument("--workers", type=int, default=4)
    st.add_argument("--check-only", action="store_true",
                    help="Stop after the first check: log the faults, change no text (run again without it to go on)")
    import text_check
    st.set_defaults(func=text_check.run_check_text)
    ss = subparsers.add_parser("style", help="One style line from sampled keyframes -> shots.json style_prefix")
    ss.add_argument("output_dir")
    ss.set_defaults(func=encode_stages.run_style)

    args = parser.parse_args()
    load_env()
    args.func(args)


if __name__ == "__main__":
    main()
