#!/usr/bin/env python3
"""
lossy decoder: prompt manifest -> video clips -> reconstructed film.

Usage:
    python decode.py output/star_wars_iv_v2 [--start-index 7] [--limit 20]
    python decode.py output/star_wars_iv_v2 --stitch [--start-index 7]
    python decode.py output/star_wars_iv_v2 --strategy fal-seedance [--start-index 10]
"""

import argparse
import json
import os
import signal
import sys
import threading
import time
from dataclasses import dataclass

import numpy as np  # noqa: E402
from ingredients import SheetPanel  # noqa: E402
from keyframes import KeyframeSetupError, load_costumes  # noqa: E402
from runpod_pod import GatedModelError, check_gated_access  # noqa: E402

import clip_records  # noqa: E402
import config  # noqa: E402
from config import (  # noqa: E402 -- re-export for backwards compat
    DECODE_AUDIO_STRATEGIES,
    EXIT_ONLY_EXHAUSTED_SHOTS,
    MUSIC_STRATEGIES,
    VIDEO_STRATEGIES,
    VIDEO_STRATEGY_NAMES,
    load_env,
)
from clip_types import (  # noqa: E402,F401 -- re-export for backwards compat
    ClipResult,
    AudioClipResult,
    SpeechClipResult,
)
import manifest  # noqa: E402
from pass_progress import MAX_CONSECUTIVE_FAILURES, FailureStop, PassProgress  # noqa: E402,F401


from prompt_format import (  # noqa: E402,F401 -- re-export for backwards compat
    CAMERA_TERMS,
    format_prompt,
    ordinary_words,
    vary_prompt_for_part,
    _format_prompt_wan,
    _format_prompt_seedance,
)


from strategies_video import (  # noqa: E402 -- re-export for backwards compat
    GenerationStrategy,
    ReplicateWanStrategy,
    FalSeedanceStrategy,
    FalSeedanceProStrategy,
    RunPodWanStrategy,
    RunPodWan22Strategy,
    RunPodWanEnrichedStrategy,
    RunPodVaceStrategy,
    RunPodLtx2Strategy,
    RunPodLtx25Strategy,
    RunPodLtx25IngredientsStrategy,
    RunPodLtx25KeyframeStrategy,
    chaining_enabled,
)


from strategies_audio import (  # noqa: E402 -- re-export for backwards compat
    AudioStrategy,
    ElevenLabsStrategy,
    KokoroSpeechStrategy,
    MMAudioStrategy,
    RunPodMMAudioStrategy,
    ReplicateMusicGenStrategy,
    RunPodMusicGenStrategy,
    SpeechStrategy,
    filter_speech_from_sound,  # noqa: F401 -- re-export for backwards compat
)


# ---------------------------------------------------------------------------
# Portrait generation
# ---------------------------------------------------------------------------


def generate_portraits(characters_path: str, output_dir: str) -> dict:
    """Generate canonical portrait images for each character.

    Returns {character_name: portrait_path} mapping.
    """
    import fal_client
    import httpx

    with open(characters_path) as f:
        characters_data = json.load(f)

    characters_dir = os.path.join(output_dir, "characters")
    os.makedirs(characters_dir, exist_ok=True)

    portraits = {}
    for char in characters_data.get("characters", []):
        name = char["name"]
        portrait_path = os.path.join(characters_dir, f"{name}.png")

        if os.path.exists(portrait_path):
            print(f"  Portrait exists: {name}")
            portraits[name] = portrait_path
            continue

        prompt = (
            f"Professional portrait photograph of {char['description']}. "
            f"Clean background, studio lighting, sharp focus, photorealistic, "
            f"head and shoulders framing, neutral expression."
        )

        print(f"  Generating portrait: {char['display_name']}...")
        try:
            result = fal_client.subscribe(
                "fal-ai/flux/schnell",
                arguments={
                    "prompt": prompt,
                    "image_size": "square_hd",
                    "num_images": 1,
                },
                with_logs=False,
            )

            image_url = result["images"][0]["url"]
            resp = httpx.get(image_url, follow_redirects=True)
            resp.raise_for_status()
            with manifest.writing(portrait_path) as part, open(part, "wb") as f:
                f.write(resp.content)

            portraits[name] = portrait_path
            print(f"    Saved: {portrait_path}")

        except Exception as e:
            print(f"    Error generating portrait for {name}: {e}")

    return portraits


def build_character_shot_map(characters_data: dict) -> dict:
    """Build reverse mapping from shot index to character names."""
    shot_map = {}
    for char in characters_data.get("characters", []):
        for shot_idx in char.get("shots", []):
            shot_map.setdefault(shot_idx, []).append(char["name"])
    return shot_map


def _load_scoped_shots(args, verbose: bool = False) -> tuple[list[dict], list[dict]]:
    """Load shots.json (v2) and apply --start-index / --limit filtering."""
    output_dir = args.output_dir
    try:
        shots, dialog = manifest.load_shots(output_dir)
    except FileNotFoundError:
        print(f"Error: {manifest.shots_path(output_dir)} not found. Run encoder first.")
        sys.exit(1)
    start_index = getattr(args, "start_index", None)
    if start_index:
        shots = [s for s in shots if s["index"] >= start_index]
        if verbose:
            print(f"Starting from shot index {start_index}")
    limit = getattr(args, "limit", None)
    if limit:
        shots = shots[:limit]
        if verbose:
            print(f"Processing {len(shots)} shots")
    return shots, dialog


def _load_characters(
    output_dir: str,
    missing_warning: str | None = "Warning: characters.json not found. Running without prompt enrichment.",
) -> tuple[dict, dict]:
    """Load characters.json and its shot map, or ({}, {}) when absent."""
    characters_path = manifest.characters_path(output_dir)
    if not os.path.exists(characters_path):
        if missing_warning:
            print(missing_warning)
        return {}, {}
    with open(characters_path) as f:
        characters_data = json.load(f)
    # What the name strip may not remove on its own; see prompt_format.ordinary_words.
    if os.path.exists(manifest.shots_path(output_dir)):
        shots, dialog = manifest.load_shots(output_dir)
        characters_data["ordinary_words"] = ordinary_words(
            [line["text"] for line in dialog]
            # A description value is a string, or a list of them (`subjects`).
            + [str(v) for s in shots for v in s.get("description", {}).values()])
    return characters_data, build_character_shot_map(characters_data)


def _lost_clips(output_dir: str, strategy_name: str, progress: dict) -> set[int]:
    """Shots a decode progress file calls finished whose recorded clip files are not all on disk."""
    clips_dir = manifest.clips_dir(output_dir, strategy_name)
    clips = progress.get("clips", {})
    return {idx for idx in progress.get("completed", [])
            if any(not os.path.exists(os.path.join(clips_dir, c["path"])) for c in clips.get(str(idx), []))}


def _record_success(progress: dict, completed_set: set, idx: int, results: list) -> None:
    """Record a successful generation in a bare progress dict (kept for callers that
    hold one; the run loops use ``PassProgress.succeed``)."""
    run = PassProgress("", progress)
    run.done = completed_set
    run.succeed(idx, results)


# ---------------------------------------------------------------------------
# Decode loop
# ---------------------------------------------------------------------------


def _plan_resume(args, strategy: GenerationStrategy, prompts: list[dict], progress: dict,
                 fingerprint: str | None) -> tuple[clip_records.ResumePlan, dict[int, dict]]:
    """What is on disk for the shots in scope, and each one's stamp today. Reads only.

    Prints the clips kept without knowing what they were made from. Exits if finished shots
    have changed and ``--changed-shots`` does not say what to do: rendering them again pays
    twice, and keeping them leaves shots of the old version in the film.
    """
    offset = getattr(args, "seed_offset", 0)
    stamps = {p["index"]: {"encode_fingerprint": fingerprint,
                           "made_from": strategy.made_from(p, p["index"] + offset)} for p in prompts}
    plan = clip_records.plan_resume(
        manifest.clips_dir(args.output_dir, strategy.name), progress, stamps,
        {p["index"]: strategy.expected_part_count(p["duration_s"]) for p in prompts})
    if plan.unknown:
        print(f"Warning: {len(plan.unknown)} finished shot(s) do not record what they were made from and are "
              f"kept as they are: {clip_records.some(plan.unknown)}. If the encode files or the flags changed "
              f"since, delete a shot's clip to have it rendered again.")
    if plan.changed:
        said = clip_records.describe_changed(plan.changed)
        choice = getattr(args, "changed_shots", None)
        if choice is None:
            print(f"{said}\nError: nothing was rendered. Add --changed-shots render to render them again "
                  f"(paid), or --changed-shots keep to leave them as they are and render only the rest "
                  f"(or set {config.CHANGED_SHOTS_ENV} to the same word).", file=sys.stderr)
            sys.exit(config.EXIT_CHANGED_SHOTS)
        print(f"{said}\n  {'Rendering them again' if choice == 'render' else 'Keeping them'} "
              f"(--changed-shots {choice}).")
    return plan, stamps


@dataclass(frozen=True)
class DecodeOutcome:
    """How one decode pass ended.

    ``incomplete``: shots in the --start-index/--limit scope still not decoded
    (failed, or never reached). ``stopped_early``: the loop gave up on too many
    exhausted shots in a row while some shot in scope had never been tried, so a
    resume has work to do.
    """
    incomplete: list[int]
    stopped_early: bool

    @property
    def exit_code(self) -> int:
        """0 finished; 1 stopped early (resume me); EXIT_ONLY_EXHAUSTED_SHOTS when every
        shot was tried and only ones that failed every attempt are left, which a
        supervisor must not relaunch for (review 2026-12-09 F5b)."""
        if not self.incomplete:
            return 0
        return 1 if self.stopped_early else EXIT_ONLY_EXHAUSTED_SHOTS


def run_decode(args, strategy: GenerationStrategy) -> DecodeOutcome:
    """Main decode loop: read prompts, generate clips, track progress.

    Returns a ``DecodeOutcome``; ``main`` exits with its ``exit_code``, so a
    supervisor (``tools/capped_run.py``) can tell a finished decode, one that
    stopped early, and one with only exhausted shots left apart.

    Shot order (research 0047 G1, G6): a pass runs two rounds. The fresh round
    tries every shot not yet in ``progress["failed"]``, in index order, twice 10 s
    apart. The last-try round then gives every failed shot -- failed earlier in this
    pass or in an earlier one -- one more try. So a relaunch reaches the shots after
    a cluster of always-failing ones before it re-grinds the cluster, and a shot that
    failed for a reason lasting longer than 10 s (a short outage, a pod lost near the
    end) gets a later try before the pass gives up on it.

    Retry budget: ``strategy.generate`` retries each *clip* internally (RunPod
    strategies tolerate two wedges per clip); this loop calls it up to three times
    per shot per pass. MAX_CONSECUTIVE_FAILURES exhausted shots in a row stop a
    round. A stop in the fresh round is exit 1 (untried shots remain; capped_run
    relaunches); a pass that tried every shot exits EXIT_ONLY_EXHAUSTED_SHOTS and is
    not relaunched.

    Resume (``clip_records``, research 0064): a finished shot is kept while its prompt,
    settings and cast are the ones it was made from; changed ones stop the run until
    ``--changed-shots`` says what to do. A shot with no record is adopted only if every part is
    on disk and stamped by this encode, which is a crash just after it finished. Anything else
    at its names is set aside. Adopting a shot clears it from ``failed``, and a shot appears in
    ``failed`` at most once.
    """
    output_dir = args.output_dir
    prompts, _ = _load_scoped_shots(args, verbose=True)

    clips_dir = manifest.clips_dir(output_dir, strategy.name)
    os.makedirs(clips_dir, exist_ok=True)

    # Track progress for resume (per-strategy)
    run = PassProgress.load(
        manifest.decode_progress_path(output_dir, strategy.name), output_dir,
        f"decode progress for {strategy.name}",
        fresh={"completed": [], "failed": [], "total_cost_estimate": 0.0, "clips": {}})
    progress, completed_set = run.data, run.done
    plan, stamps = _plan_resume(args, strategy, prompts, progress, progress.get("encode_fingerprint"))
    again = sorted(plan.changed) if getattr(args, "changed_shots", None) == "render" else []
    if again and strategy.name.startswith("runpod-"):
        # main's check ran before the strategy existed and took these for finished.
        skipped = plan.skipped("render")
        require_supervisor(args, sum(strategy.expected_part_count(p["duration_s"])
                                     for p in prompts if p["index"] not in skipped))
    if plan.lost:
        # Skipping them left a hole the stitch could not fill (research 0064).
        print(f"{len(plan.lost)} finished shot(s) have no clip on disk any more and are rendered again: "
              f"{clip_records.some(plan.lost)}")
    if plan.leftover:
        print(f"{len(plan.leftover)} unfinished shot(s) had clips that nothing says are this encode's; moved to "
              f"{os.path.join(clips_dir, clip_records.SET_ASIDE)}: {clip_records.some(plan.leftover)}")
    # Moved before the shot is forgotten: until a new clip lands the stitch must find none, not the old one.
    clip_records.set_aside(clips_dir, again + plan.leftover)
    for idx in plan.lost + again:
        run.forget(idx)
    for idx, (paths, made_from) in plan.adopt.items():
        if idx not in again:
            run.complete(idx, made_from=made_from, clips=[
                {"path": os.path.basename(p), "duration_s": manifest.probe_duration(p)} for p in paths])
    if plan.lost or again or plan.adopt:
        run.save()
    total = len(prompts)
    generated = 0

    print(f"Generating {total} clips via {strategy.name} ({len(completed_set)} already done)...")

    # Inputs a strategy makes ahead of the video pass (keyframes). Runs before the
    # first clip; its preflight runs before any pod exists, so a missing prerequisite
    # stops the run before anything bills (a pod-hosted keyframe pass boots the pod here).
    strategy.prepare([p for p in prompts if p["index"] not in completed_set])

    def decode_shot(entry, tries: int, label: str) -> bool:
        """Generate the shot, up to ``tries`` times 10 s apart. Returns whether it is done;
        a failure is listed in ``failed``."""
        nonlocal generated
        idx = entry["index"]
        clip_records.write_stamp(clips_dir, idx, stamps[idx])   # before the clip: see clip_records

        print(f"  {label} {idx} ({generated + 1}/{total - len(completed_set)} remaining)...")
        prompt_text = strategy.format_prompt(entry)
        seed = idx + getattr(args, "seed_offset", 0)
        for attempt in range(tries):
            if attempt:
                print(f"  Retrying shot {idx} in 10s...")
                time.sleep(10)
            results = strategy.generate(prompt_text, clips_dir, idx, entry["duration_s"], seed=seed, entry=entry)
            if results:
                generated += 1
                run.succeed(idx, results, made_from=stamps[idx]["made_from"])
                return True
            run.fail(idx)
        return False

    def run_round(entries, tries: int, label: str) -> bool:
        """Decode ``entries`` in order. Returns False if it stopped on
        MAX_CONSECUTIVE_FAILURES exhausted shots in a row."""
        stop = FailureStop(MAX_CONSECUTIVE_FAILURES)
        for entry in entries:
            idx = entry["index"]
            if idx in completed_set:
                continue
            ok = decode_shot(entry, tries, label)

            # Save after every shot, not every 5th: an attempt that raises later (out of
            # funds, setup retries exhausted, UnsafeToAllocateError) must still leave its
            # finished shots in the file, or capped_run counts it as no progress
            # (research 0047 G2). The file is small and written atomically.
            run.save()

            if stop.note(ok):
                print(f"{MAX_CONSECUTIVE_FAILURES} shots failed in a row, saving progress and stopping.")
                return False
        return True

    failed_before = set(progress["failed"])
    fresh = [p for p in prompts if p["index"] not in failed_before]
    stopped_early = not run_round(fresh, tries=2, label="Shot")
    if not stopped_early:
        # Every shot has been tried. Each failed one gets one more try, after the
        # rest of the pass, before the pass reports only exhausted shots left. A
        # stop here leaves no untried shot, so it is still exit 7, not a relaunch.
        failed_now = set(progress["failed"])
        last_try = [p for p in prompts if p["index"] in failed_now]
        if last_try:
            print(f"Last try for {len(last_try)} failed shot(s)...")
            run_round(last_try, tries=1, label="Last try, shot")

    # Finish pipelined audio (last shot + wait for thread)
    strategy.finish_audio()

    # Final save
    run.save()

    # Save audio progress if pipelined audio was used
    audio_results, audio_failures = strategy.get_audio_results()
    if audio_results or audio_failures:
        audio_progress_path = manifest.audio_progress_path(output_dir, "runpod-mmaudio-pipelined")
        audio_progress = {
            "completed": sorted(audio_results.keys()),
            "failed": audio_failures,
            "skipped": [],
            "total_cost_estimate": 0.0,
            "clips": {
                str(idx): [
                    {"path": os.path.basename(r.path), "duration_s": r.actual_duration_s}
                    for r in results_list
                ]
                for idx, results_list in audio_results.items()
            },
        }
        manifest.write_json_atomic(audio_progress_path, audio_progress)
        print(f"  Pipelined audio: {len(audio_results)} completed, {len(audio_failures)} failed")

    # Signal clean exit for --keep-pod support
    strategy.mark_clean_exit()

    print(f"\nDone. Generated {generated} clips.")
    print(f"  Total: {len(progress['completed'])} completed, {len(progress['failed'])} failed")
    print(f"  Estimated cost: ${progress['total_cost_estimate']:.2f}")

    incomplete = [p["index"] for p in prompts if p["index"] not in completed_set]
    if incomplete:
        print(f"  INCOMPLETE: {len(incomplete)} shots not decoded: {incomplete[:20]}"
              f"{' ...' if len(incomplete) > 20 else ''}")
        if not stopped_early:
            print("  Every shot was tried; the ones left failed every attempt. Not resuming them "
                  "automatically: re-run decode to try them again.")
    return DecodeOutcome(incomplete, stopped_early)


# ---------------------------------------------------------------------------
# A/B manifest runner (research 0028)
# ---------------------------------------------------------------------------

AB_JOB_KEYS = ("shot", "arm", "seed", "frames", "prompt")


def load_ab_jobs(path: str) -> list[dict]:
    """Read an A/B manifest (``{"jobs": [...]}``) and check every job is runnable."""
    with open(path) as f:
        raw = json.load(f)
    jobs = raw.get("jobs") if isinstance(raw, dict) else None
    if not jobs:
        raise ValueError(f"{path}: expected {{'jobs': [...]}} with at least one job")
    seen = set()
    for i, job in enumerate(jobs):
        missing = [k for k in AB_JOB_KEYS if k not in job]
        if missing:
            raise ValueError(f"{path}: job {i} is missing {missing}")
        key = ab_job_key(job)
        if key in seen:
            raise ValueError(f"{path}: job {i} repeats {key}")
        seen.add(key)
        if job.get("start_image"):
            # Optional I2V first frame (research 0029's keyframe arm), relative
            # to the manifest. Checked here so a missing keyframe fails before
            # a pod is paid for, not at that job's turn.
            img = os.path.join(os.path.dirname(os.path.abspath(path)), job["start_image"])
            if not os.path.isfile(img):
                raise ValueError(f"{path}: job {i} start_image not found: {img}")
            job["start_image"] = img
    return jobs


def ab_job_key(job: dict) -> str:
    return f"{job['arm']}/{job['shot']}"


def dry_run_ab(strategy_cls, jobs: list[dict]) -> None:
    """Print the jobs and build each one's ComfyUI graph. No pod, no network, no spend.

    Building the graph is what rejects a bad frame count or a malformed prompt,
    so a clean dry run means the real run will not fail at submit.
    """
    probe = object.__new__(strategy_cls)  # skip __init__: it creates a RunPod session
    for job in jobs:
        start = os.path.basename(job["start_image"]) if job.get("start_image") else None
        probe._build_workflow(job["prompt"], job["seed"], length=job["frames"], start_image=start)
        print(f"  {ab_job_key(job):<28} seed {job['seed']:<5} {job['frames']:>3} frames  "
              f"{'img ' if start else ''}{job['prompt'][:60]}...")
    print(f"Dry run OK: {len(jobs)} jobs build valid workflows. Nothing was submitted.")
    # Informational: a real run stops on this before any pod is started. One free HEAD request.
    gated = [m for m in getattr(strategy_cls, "PINNED_MODELS", []) if m.gate_url]
    if gated:
        try:
            check_gated_access(gated, os.environ.get("HF_TOKEN"))
            print(f"Gate check OK: HF_TOKEN may download {', '.join(os.path.basename(m.dest) for m in gated)}.")
        except GatedModelError as e:
            print(f"Gate check FAILED (a real run stops here, before any pod): {e}")


def run_ab_manifest(args, strategy: GenerationStrategy, jobs: list[dict]):
    """Render an A/B manifest's jobs: each prompt verbatim at its own seed and frame count.

    Bypasses ``strategy.generate`` and ``format_prompt`` on purpose: the manifest
    carries the exact prompt per arm, and the arms are only comparable if nothing
    rewrites them. Clips land in one directory per arm (``manifest.ab_clips_dir``)
    because arms share shot indices. Progress is saved after every clip, so
    ``tools/capped_run.py`` can restart this after a pod death and pick up where
    it stopped.
    """
    output_dir = args.output_dir
    progress_path = manifest.ab_progress_path(output_dir, strategy.name)
    if os.path.exists(progress_path):
        with open(progress_path) as f:
            progress = json.load(f)
    else:
        progress = {"completed": [], "failed": [], "total_cost_estimate": 0.0}
    done = set(progress["completed"])

    def save():
        manifest.write_json_atomic(progress_path, progress)

    print(f"A/B manifest: {len(jobs)} jobs via {strategy.name} ({len(done)} already done)...")
    for job in jobs:
        key = ab_job_key(job)
        clips_dir = manifest.ab_clips_dir(output_dir, strategy.name, job["arm"])
        clip_name = manifest.clip_filename(job["shot"], None, ".mp4")
        if key in done:
            continue
        if os.path.exists(os.path.join(clips_dir, clip_name)):
            done.add(key)
            progress["completed"].append(key)
            continue
        os.makedirs(clips_dir, exist_ok=True)
        print(f"  {key} (seed {job['seed']}, {job['frames']} frames)...")
        strategy._ensure_pod()
        start_image = strategy._upload_image(job["start_image"]) if job.get("start_image") else None
        if job.get("start_image") and start_image is None:
            # An arm defined by its first frame must not quietly render text-only
            # when the upload fails: that would score as the arm but be the control.
            print(f"  {key}: start image upload failed; marking failed")
            result = None
        else:
            result = strategy._generate_one_clip(
                job["prompt"], clips_dir, clip_name, job["frames"], job["seed"],
                start_image=start_image)
        if result is None:
            if key not in progress["failed"]:
                progress["failed"].append(key)
            save()
            continue
        done.add(key)
        progress["completed"].append(key)
        progress["failed"] = [k for k in progress["failed"] if k != key]
        progress["total_cost_estimate"] += result.cost
        save()

    save()
    strategy.mark_clean_exit()
    print(f"\nDone. {len(progress['completed'])}/{len(jobs)} completed, "
          f"{len(progress['failed'])} failed. Clips under "
          f"{manifest.ab_clips_dir(output_dir, strategy.name, '<arm>')}")
    if progress["failed"]:
        sys.exit(1)


# ---------------------------------------------------------------------------
# Audio generation loop
# ---------------------------------------------------------------------------


def _pass_outcome(incomplete: list[int], stopped_early: bool, unit: str) -> DecodeOutcome:
    """Report an audio/speech pass's leftovers and wrap them for ``main``'s exit code."""
    if incomplete:
        print(f"  INCOMPLETE: {len(incomplete)} {unit} not generated: {incomplete[:20]}"
              f"{' ...' if len(incomplete) > 20 else ''}")
    return DecodeOutcome(incomplete, stopped_early)


def run_audio(args, strategy: AudioStrategy) -> DecodeOutcome:
    """Audio generation loop: read prompts, generate audio clips, track progress.

    Returns a ``DecodeOutcome`` over the selected shots (a shot with no sound
    description counts as done), so ``main`` exits with the same contract as a
    video decode: 1 when the pass stopped early, 7 when only failed shots are left
    (research 0047 G5)."""
    output_dir = args.output_dir
    prompts, _ = _load_scoped_shots(args, verbose=True)

    audio_dir = manifest.audio_dir(output_dir, strategy.name)
    os.makedirs(audio_dir, exist_ok=True)

    # Progress tracking (per audio strategy)
    run = PassProgress.load(
        manifest.audio_progress_path(output_dir, strategy.name), output_dir,
        f"audio progress for {strategy.name}",
        fresh={"completed": [], "failed": [], "skipped": [], "total_cost_estimate": 0.0, "clips": {}})
    progress, completed_set = run.data, run.done
    skipped_set = set(progress["skipped"])
    total = len(prompts)
    generated = 0
    skipped = 0
    stop = FailureStop(MAX_CONSECUTIVE_FAILURES)
    stopped_early = False

    to_generate = total - len(completed_set) - len(skipped_set)
    print(f"Generating audio for {total} shots via {strategy.name} "
          f"({len(completed_set)} done, {len(skipped_set)} skipped)...")

    for entry in prompts:
        idx = entry["index"]

        if idx in completed_set or idx in skipped_set:
            continue

        # Extract description: music strategies read the 'music' field; SFX strategies read 'sound'
        desc_field = "music" if getattr(strategy, "uses_music_field", False) else "sound"
        desc = entry.get("description")
        sound = desc.get(desc_field) if isinstance(desc, dict) else None
        if not sound:
            skipped += 1
            progress["skipped"].append(idx)
            skipped_set.add(idx)
            run.save()
            continue

        # An all-speech description has nothing for an ambience model to make;
        # the strategy would return [] and the loop would count it as a failure.
        if strategy.filters_speech and filter_speech_from_sound(sound) is None:
            skipped += 1
            progress["skipped"].append(idx)
            skipped_set.add(idx)
            if idx in progress["failed"]:
                progress["failed"].remove(idx)
            run.save()
            continue

        # Finished just before a crash if this encode stamped it; otherwise another encode's (0064).
        ext = ".mp3" if isinstance(strategy, ElevenLabsStrategy) else ".flac"
        stamp = {"encode_fingerprint": progress.get("encode_fingerprint")}
        if manifest.clip_exists_for_shot(audio_dir, idx, ext=ext):
            if clip_records.read_stamp(audio_dir, idx) == stamp:
                run.complete(idx)
                run.save()
                continue
            print(f"  Shot {idx}: the sound on disk is not marked as this encode's; moved to "
                  f"{os.path.join(audio_dir, clip_records.SET_ASIDE)}")
            clip_records.set_aside(audio_dir, [idx], ext)
        clip_records.write_stamp(audio_dir, idx, stamp)

        print(f"  Shot {idx} ({generated + 1}/{to_generate} remaining)...")

        results = strategy.generate(sound, audio_dir, idx, entry["duration_s"], seed=idx)

        if results:
            generated += 1
            run.succeed(idx, results)
        else:
            run.fail(idx)
            print(f"  Retrying shot {idx} in 10s...")
            time.sleep(10)
            results = strategy.generate(sound, audio_dir, idx, entry["duration_s"], seed=idx)
            if results:
                generated += 1
                run.succeed(idx, results)

        # Save after every shot, as the video pass does (research 0047 G2): this
        # used to save every 5th clip, so a run that raised in between lost up to
        # 4 finished clips from the file and capped_run saw less progress than there was.
        run.save()

        if stop.note(bool(results)):
            print(f"{MAX_CONSECUTIVE_FAILURES} shots failed in a row, saving progress and stopping.")
            stopped_early = True
            break

    # Final save
    run.save()

    print(f"\nDone. Generated {generated} audio clips, skipped {skipped}.")
    print(f"  Total: {len(progress['completed'])} completed, "
          f"{len(progress.get('skipped', []))} skipped (no sound), "
          f"{len(progress['failed'])} failed")
    print(f"  Estimated cost: ${progress['total_cost_estimate']:.2f}")
    return _pass_outcome([p["index"] for p in prompts
                          if p["index"] not in completed_set and p["index"] not in skipped_set],
                         stopped_early, "shots")


# ---------------------------------------------------------------------------
# Speech generation loop
# ---------------------------------------------------------------------------


def run_speech(args, strategy: "SpeechStrategy | KokoroSpeechStrategy") -> DecodeOutcome:
    """Speech generation loop: one TTS clip per global dialog line.

    Reads prompts.json v2 (``dialog`` is a flat subtitle timeline) and
    generates TTS for each line at its original SRT timestamp, so lines
    that span shot boundaries are spoken exactly once.

    A finished line is kept only while its recorded ``voice`` and ``text`` are the ones
    this run would send; otherwise it is made again (research 0064). A line recorded
    before voices were is kept and reported.

    If ``speakers.json``/``voice_map.json`` exist (see ``encode.py stage4``
    and ``voice_casting.py``), each line is voiced by its attributed
    character's mapped voice; otherwise every line falls back to
    ``strategy`` (the single ``--speech-voice``) unchanged from before.

    Returns a ``DecodeOutcome`` over the selected dialog lines, with the video
    decode's exit-code contract (research 0047 G5).
    """
    output_dir = args.output_dir
    selected_shots, dialog = _load_scoped_shots(args)

    line_indices = range(len(dialog))
    if getattr(args, "start_index", None) or getattr(args, "limit", None):
        if not selected_shots:
            print("No shots selected by --start-index/--limit; nothing to do.")
            return DecodeOutcome([], False)
        window_start = selected_shots[0]["start_s"]
        window_end = selected_shots[-1]["start_s"] + selected_shots[-1]["duration_s"]
        line_indices = [i for i, line in enumerate(dialog)
                        if line["start_s"] < window_end and line["end_s"] > window_start]
        print(f"Restricting speech to shots [{selected_shots[0]['index']}, "
              f"{selected_shots[-1]['index']}] -> {len(line_indices)} dialog lines "
              f"(of {len(dialog)})")

    speakers = manifest.load_speakers(output_dir)
    voice_map = manifest.load_voice_map(output_dir)
    strategies_by_voice: dict[str, "SpeechStrategy | KokoroSpeechStrategy"] = {strategy.voice: strategy}

    # A character mapped to null never speaks a human language (voice_casting.py):
    # a subtitle attributed to one is a misattribution, voiced with the fallback.
    silent = sorted(c for c, v in voice_map.items() if v is None)
    if silent:
        n = sum(1 for i in line_indices if speakers.get(i) in silent)
        print(f"Non-speaking characters ({', '.join(silent)}): {n} attributed lines "
              f"use the fallback voice {strategy.voice}")

    def voice_for_line(line_idx: int) -> str:
        character = speakers.get(line_idx)
        return (voice_map.get(character) or strategy.voice) if character else strategy.voice

    def strategy_for_line(line_idx: int) -> "SpeechStrategy | KokoroSpeechStrategy":
        voice = voice_for_line(line_idx)
        if voice not in strategies_by_voice:
            strategies_by_voice[voice] = type(strategy)(voice=voice)
        return strategies_by_voice[voice]

    speech_dir = manifest.speech_dir(output_dir)
    os.makedirs(speech_dir, exist_ok=True)

    # Speech clips are keyed by dialog-line index, which a re-encode renumbers just
    # as it renumbers shots, so the fingerprint check guards this file too. A file
    # from before the v2 (global dialog) layout is ignored.
    run = PassProgress.load(
        manifest.speech_progress_path(output_dir), output_dir, "speech progress",
        fresh={"format": "v2", "completed": [], "failed": [], "total_cost_estimate": 0.0, "clips": {}},
        accept=lambda loaded: loaded.get("format") == "v2")
    progress, completed_set = run.data, run.done
    generated = 0
    stop = FailureStop(MAX_CONSECUTIVE_FAILURES)
    stopped_early = False
    rejected_this_run: list[int] = []
    overrides = manifest.load_speech_overrides(output_dir)

    def made_from(line_idx: int) -> dict:
        return {"voice": voice_for_line(line_idx),
                "text": overrides.get(line_idx, dialog[line_idx]["text"])}

    changed, lost, unknown = [], [], []
    for i in line_indices:
        if i not in completed_set:
            continue
        clip = progress["clips"].get(str(i), {})
        if clip and not os.path.exists(os.path.join(speech_dir, clip["path"])):
            lost.append(i)
        elif "voice" not in clip:
            unknown.append(i)
        elif {k: clip.get(k) for k in ("voice", "text")} != made_from(i):
            changed.append(i)
    # Forgotten before any is made again: a line that then fails is missing, not in the old voice.
    for i in changed + lost:
        run.forget(i)
    if changed or lost:
        run.save()
        print(f"{len(changed)} finished line(s) changed voice or words, {len(lost)} lost their file: "
              f"making them again")
    if unknown:
        print(f"Warning: {len(unknown)} finished line(s) do not record their voice and are kept as they are. "
              f"If the voice map changed since, delete {speech_dir} and {run.path}")

    print(f"Generating speech for {len(line_indices)} dialog lines via ElevenLabs TTS "
          f"({len(completed_set)} done)...")

    for i in line_indices:
        line = dialog[i]
        if i in completed_set:
            continue

        # A file already there with no record is overwritten: nothing says whose voice it is.
        line_strategy = strategy_for_line(i)
        inputs = made_from(i)
        result = line_strategy.generate(inputs["text"], speech_dir, i, 0, line["start_s"])
        should_stop = False
        if result:
            clip = {
                "path": os.path.basename(result.path),
                "start_s": line["start_s"],
                "end_s": line["end_s"],
                **inputs,
            }
            if i in overrides:
                clip["spoken_from_override"] = True
            progress.setdefault("rejected", [])
            if i in progress["rejected"]:
                progress["rejected"].remove(i)
            run.complete(i, clips=clip, cost=result.cost)
            generated += 1
            stop.note(True)
        elif getattr(line_strategy, "last_rejected_by_policy", False) is True:
            # The filter refused this text: an outage-free, per-line verdict,
            # so it must not count toward the consecutive-failure stop. Listed
            # for rewording via speech_overrides.json.
            rejected = progress.setdefault("rejected", [])
            if i not in rejected:
                rejected.append(i)
            rejected_this_run.append(i)
        else:
            run.fail(i)
            should_stop = stop.note(False)

        run.save()

        if should_stop:
            print(f"{MAX_CONSECUTIVE_FAILURES} lines failed in a row, saving progress and stopping.")
            stopped_early = True
            break

    print(f"\nDone. Generated {generated} speech clips.")
    if rejected_this_run:
        print(f"  Refused by the content filter ({len(rejected_this_run)}): "
              f"{', '.join(f'{i:04d}' for i in rejected_this_run)}; "
              "these lines stay silent in the film (ADR 0011: no rewording by hand)")
    print(f"  Estimated cost: ${progress['total_cost_estimate']:.2f}")
    return _pass_outcome([i for i in line_indices if i not in completed_set], stopped_early, "dialog lines")


from stitch import stitch_clips  # noqa: E402,F811 -- re-export for backwards compat


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# No long RunPod render without a supervisor
# ---------------------------------------------------------------------------


def require_supervisor(args, clips: int) -> None:
    """Exit, before anything is rented, if a long RunPod render has nobody capping its spend."""
    if (clips <= config.UNSUPERVISED_MAX_CLIPS or args.unsupervised
            or os.environ.get(config.SUPERVISED_ENV)):
        return
    sys.exit(
        f"Error: {clips} clips to render on RunPod with no supervisor, and decode.py has no "
        f"spend limit of its own (over {config.UNSUPERVISED_MAX_CLIPS} clips needs one). "
        f"Nothing was rented. Run it under the spend cap:\n"
        f"  uv run python tools/capped_run.py --cap <USD> --output-dir {args.output_dir} -- "
        f"uv run python decode.py {args.output_dir} ...\n"
        f"or pass --unsupervised to run it without one.")


SUPERVISOR_POLL_S = 10


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:   # it exists and is not ours
        pass
    return True


def changed_shots_default() -> str | None:
    """--changed-shots when it is not given: what LOSSY_CHANGED_SHOTS says, or None to stop and ask."""
    choice = os.environ.get(config.CHANGED_SHOTS_ENV) or None
    if choice and choice not in config.CHANGED_SHOTS_CHOICES:
        sys.exit(f"Error: {config.CHANGED_SHOTS_ENV}={choice!r}; it must be one of "
                 f"{' or '.join(config.CHANGED_SHOTS_CHOICES)}")
    return choice


def follow_supervisor() -> None:
    """Stop this process, pod included, soon after the capped_run that started it dies.

    capped_run runs its command in a session of its own, so one that is killed outright
    (out of memory, kill -9) leaves the command renting with nobody enforcing the cap.
    SIGTERM is the way capped_run itself stops it: the pod session's handler ends the pod.
    """
    pid = os.environ.get(config.SUPERVISED_ENV, "")
    if not pid.isdigit():
        return

    def watch():
        while _alive(int(pid)):
            time.sleep(SUPERVISOR_POLL_S)
        try:
            print(f"The supervisor (pid {pid}) is gone, so nothing enforces the spend cap: stopping.", flush=True)
        finally:   # a full disk may be what killed it, and then this line cannot be written either
            os.kill(os.getpid(), signal.SIGTERM)

    threading.Thread(target=watch, daemon=True).start()


def _completed(progress_path: str) -> set:
    """What a progress file says is done; empty when there is none yet."""
    if not os.path.exists(progress_path):
        return set()
    with open(progress_path) as f:
        return set(json.load(f).get("completed", []))


def _finished_shots(output_dir: str, strategy_name: str) -> set:
    """The shots a decode would skip: recorded as done, with their clips still on disk."""
    path = manifest.decode_progress_path(output_dir, strategy_name)
    if not os.path.exists(path):
        return set()
    with open(path) as f:
        progress = json.load(f)
    return set(progress.get("completed", [])) - _lost_clips(output_dir, strategy_name, progress)


def _video_clips_left(args, strategy_cls) -> int:
    prompts, _ = _load_scoped_shots(args)
    done = _finished_shots(args.output_dir, strategy_cls.name)
    probe = object.__new__(strategy_cls)   # the splitting rule is the class's; __init__ is skipped
    return sum(probe.expected_part_count(p["duration_s"]) for p in prompts if p["index"] not in done)


def _audio_clips_left(args, strategy_name: str) -> int:
    """Shots still to generate: at least this many clips (a long shot is several)."""
    prompts, _ = _load_scoped_shots(args)
    done = _completed(manifest.audio_progress_path(args.output_dir, strategy_name))
    field = "music" if "musicgen" in strategy_name else "sound"
    return sum(1 for p in prompts if p["index"] not in done
               and isinstance(p.get("description"), dict) and p["description"].get(field))


def main():
    parser = argparse.ArgumentParser(description="lossy decoder: prompts -> video")
    parser.add_argument("output_dir", help="Output directory containing shots.json")
    parser.add_argument("--start-index", type=int, default=None,
                        help="Skip shots before this index (e.g., 10 to skip credits)")
    parser.add_argument("--limit", type=int, default=None,
                        help="Process only first N shots (after start-index)")
    parser.add_argument("--seed-offset", type=int, default=0, metavar="N",
                        help="Video only: render each shot with seed = shot index + N, for another "
                             "take of the same prompt and keyframe (default 0). Use a separate "
                             "output dir per take: finished shots count as changed (--changed-shots).")
    parser.add_argument("--changed-shots", choices=config.CHANGED_SHOTS_CHOICES, default=changed_shots_default(),
                        help="Video only: what to do with finished shots whose prompt, settings or cast "
                             "are no longer what they were made from. 'render' pays to make them again (the "
                             "old clips move to set_aside/), 'keep' leaves them. Default: LOSSY_CHANGED_SHOTS, "
                             "else list them and stop (exit 8) before anything is rendered.")
    parser.add_argument("--stitch", action="store_true",
                        help="Only run the stitching step (skip generation)")
    parser.add_argument("--strategy", choices=VIDEO_STRATEGY_NAMES,
                        default="runpod-wan",
                        help="Video generation backend (default: runpod-wan)")
    parser.add_argument("--audio", action="store_true",
                        help="Generate audio clips (instead of video)")
    parser.add_argument("--audio-strategy",
                        choices=DECODE_AUDIO_STRATEGIES + ["native"],
                        default=None,
                        help="Audio generation backend (default: auto-detect all for stitch, elevenlabs for generate). "
                             "'native' (stitch only): use each clip's own soundtrack (LTX-2.5 generates one) "
                             "as the ambience track instead of a generated one")
    parser.add_argument("--keep-pod", nargs="?", type=int, const=True, default=False,
                        metavar="MINUTES",
                        help="Keep the RunPod pod alive after decode, for a subsequent audio "
                             "stage (default 30 minutes; pass a number to change it). The pod "
                             "terminates itself once that elapses -- it never stays up "
                             "indefinitely, since a kept pod bills until terminated.")
    parser.add_argument("--speech", action="store_true",
                        help="Generate speech/dialogue clips (instead of video)")
    parser.add_argument("--speech-voice", default="Roger",
                        help="Fallback voice name for lines with no "
                             "per-character voice mapping (default: Roger). If "
                             "speakers.json/voice_map.json exist in output_dir "
                             "(see encode.py stage4 / voice_casting.py), "
                             "attributed lines use their mapped voice instead.")
    parser.add_argument("--speech-strategy", choices=["elevenlabs", "kokoro"],
                        default="elevenlabs",
                        help="TTS backend: elevenlabs (paid, fal.ai) or "
                             "kokoro (free, local, open-weight; requires the "
                             "optional kokoro extra). Voice names in "
                             "--speech-voice/voice_map.json are backend-specific.")
    parser.add_argument("--music-strategy",
                        choices=MUSIC_STRATEGIES,
                        default=None,
                        help="Music generation strategy to overlay on stitch (music-bucket shots only)")
    parser.add_argument("--concurrent-audio", action="store_true",
                        help="Generate audio concurrently with video on RunPod (requires >=24GB VRAM)")
    parser.add_argument("--style-prefix", default=None,
                        help="One sentence placed at the front of every video prompt, ahead of the "
                             "identity blocks, to anchor the film's look (e.g. 'Live-action 1990s "
                             "sitcom footage of real actors, photographed on 35mm film.'). Default: "
                             "the optional top-level style_prefix in shots.json. LTX strategies only.")
    parser.add_argument("--costume-file", default=None, metavar="JSON",
                        help="What each person wears, per scene: {\"scenes\": [{\"first_shot\": n, "
                             "\"last_shot\": n, \"costumes\": {character name: sentence}}, ...]}, or one "
                             "such scene on its own. The sentence follows that "
                             "character's identity block in the video and keyframe prompts of those shots; "
                             "characters.json and the sheets are untouched. Off by default. LTX strategies "
                             "only; finished clips are not redrawn unless --changed-shots render "
                             "(research 0041).")
    parser.add_argument("--describe-left-out", action="store_true",
                        help="LTX strategies: a shot gives full identity blocks to at most two characters; "
                             "with this, each design character (creature, robot, masked) left out also gets "
                             "the first sentence of its description and the one about its face or head, "
                             "in video and keyframe prompts. Off "
                             "by default, as no render has proven it; finished clips are not redrawn "
                             "unless --changed-shots render (research 0066).")
    parser.add_argument("--ab-manifest", default=None, metavar="JSON",
                        help="Render the jobs of an A/B manifest (e.g. "
                             "docs/research/0028-style-drift/ab_manifest.json) instead of the shot "
                             "list: each job's prompt verbatim at its own seed and frame count, "
                             "clips under clips/<strategy>-ab/<arm>/. LTX strategies only.")
    parser.add_argument("--dry-run", action="store_true",
                        help="With --ab-manifest: validate the jobs and build their workflows, "
                             "then exit. With --strategy runpod-ltx25-keyframe: print which shots "
                             "get a keyframe and which fall back to text. No pod is created, no "
                             "network call is made and nothing is spent.")
    parser.add_argument("--ltx-one-stage", action="store_true",
                        help="LTX-2.5 strategies: stage 1 only at 640x352, no latent upsample or refine "
                             "(research 0025's cheapest acceptable config). Use a separate output dir: "
                             "clips are keyed by strategy name, not resolution.")
    parser.add_argument("--allow-missing", action="store_true",
                        help="With --stitch: make the film although some shots have no clip (or lack a "
                             "part). The next shot is slowed to cover each hole. Without it, a missing "
                             "clip stops the stitch before it starts.")
    parser.add_argument("--scale", default=None, metavar="WxH",
                        help="With --stitch: Lanczos-scale every clip to WxH (e.g. 1280x704 for "
                             "--ltx-one-stage clips).")
    parser.add_argument("--keyframe-fal-cap", type=float, default=RunPodLtx25KeyframeStrategy.FAL_CAP_USD,
                        metavar="USD",
                        help="runpod-ltx25-keyframe: hard cap on the estimated fal spend (sheets and "
                             "keyframes) in one run; shots past it decode from text (default: %(default)s). "
                             "tools/capped_run.py caps RunPod only, so this is the fal cap. Spend "
                             "already in <output_dir>/keyframes/cost.jsonl counts against it.")
    parser.add_argument("--keyframe-generator", choices=RunPodLtx25KeyframeStrategy.GENERATORS,
                        default=RunPodLtx25KeyframeStrategy.DEFAULT_GENERATOR,
                        help="runpod-ltx25-keyframe: where FLUX.2 klein draws the sheets and keyframes. "
                             "'fal': fal's API, before any pod (paid per image, capped by "
                             "--keyframe-fal-cap). 'pod': ComfyUI on the LTX pod itself, after boot and "
                             "before the first clip, then unloaded (RunPod time only, so capped_run sees "
                             "it). Images from one are not reused by the other. (default: %(default)s)")
    parser.add_argument("--keyframe-mixed-shots", action="store_true",
                        help="runpod-ltx25-keyframe: also keyframe shots that hold people AND design "
                             "characters (troopers, droids): the editor draws the people from their "
                             "sheets and the design characters from their text blocks (research 0034). "
                             "Off: any design character sends the shot to text.")
    parser.add_argument("--keyframe-anchor-end", type=float, default=0.0, metavar="STRENGTH",
                        help="runpod-ltx25-keyframe: also pin the shot's keyframe as the LAST frame of "
                             "each of its clips, at this guide strength (0-1; 0 = off), so LTX cannot "
                             "drift away from the sheet's face inside the shot. Not recommended: "
                             "on SW4 it held the face by freezing the shot (research 0035).")
    parser.add_argument("--keyframe-anchor-mid", type=float, default=0.0, metavar="STRENGTH",
                        help="runpod-ltx25-keyframe: also guide the clip's middle frame towards the "
                             "keyframe at this strength (0-1; 0 = off). Not recommended (research 0035).")
    parser.add_argument("--keyframe-ingredients", action="store_true",
                        help="runpod-ltx25-keyframe: also condition each keyframed shot on its characters' "
                             "sheets with the LTX-2.5 Ingredients IC-LoRA (needs HF_TOKEN and the gate "
                             "accepted). Not combinable with the keyframe anchors.")
    parser.add_argument("--keyframe-end-frame", type=float, default=0.0, metavar="STRENGTH",
                        help="runpod-ltx25-keyframe: also draw each keyframed shot's END frame (the same "
                             "shot a moment later, from its first frame and sheets) and pin it as the "
                             "clip's last frame at this guide strength (0-1; 0 = off). Single-clip shots "
                             "only; one more klein image each. Not combinable with the keyframe anchors "
                             "or ingredients. Not recommended: on SW4 it damaged 8 of 14 keyframe shots "
                             "(research 0042).")
    parser.add_argument("--unsupervised", action="store_true",
                        help=f"Render more than {config.UNSUPERVISED_MAX_CLIPS} clips on RunPod "
                             "without tools/capped_run.py, so with no spend limit.")
    args = parser.parse_args()

    load_env()
    follow_supervisor()

    if args.dry_run and (args.audio or args.speech):
        sys.exit("--dry-run covers video decodes only; with --audio or --speech it would "
                 "start a real, paid run.")

    if args.stitch:
        stitch_clips(args)
    elif args.audio:
        audio_strategies = {
            "elevenlabs": lambda: ElevenLabsStrategy(),
            "mmaudio": lambda: MMAudioStrategy(),
            "runpod-mmaudio": lambda: RunPodMMAudioStrategy(output_dir=args.output_dir),
            "musicgen": lambda: ReplicateMusicGenStrategy(),
            "runpod-musicgen": lambda: RunPodMusicGenStrategy(output_dir=args.output_dir),
        }
        audio_name = args.audio_strategy or "elevenlabs"
        if audio_name not in audio_strategies:
            sys.exit(f"--audio-strategy {audio_name} is stitch-only: it reuses the clips' own audio.")
        if audio_name.startswith("runpod-"):
            require_supervisor(args, _audio_clips_left(args, audio_name))
        audio_strategy = audio_strategies[audio_name]()
        outcome = run_audio(args, audio_strategy)
        if outcome.exit_code:
            sys.exit(outcome.exit_code)  # stopped early (resume me) or only failed shots left
    elif args.speech:
        if args.speech_strategy == "kokoro":
            # "Roger" is an ElevenLabs name; only honor an explicit --speech-voice
            # override, otherwise fall back to Kokoro's own default voice.
            voice = args.speech_voice if args.speech_voice != "Roger" else "af_heart"
            speech_strategy = KokoroSpeechStrategy(voice=voice)
        else:
            speech_strategy = SpeechStrategy(voice=args.speech_voice)
        outcome = run_speech(args, speech_strategy)
        if outcome.exit_code:
            sys.exit(outcome.exit_code)
    else:
        strategies = {
            "replicate-wan": lambda: ReplicateWanStrategy(),
            "fal-seedance": lambda: FalSeedanceStrategy(),
            "fal-seedance-pro": lambda: FalSeedanceProStrategy(),
            "runpod-wan": lambda: RunPodWanStrategy(
                output_dir=args.output_dir,
                keep_pod=getattr(args, "keep_pod", False),
                concurrent_audio=getattr(args, "concurrent_audio", False),
            ),
            "runpod-wan22": lambda: _create_wan22_strategy(args),
            "runpod-wan-enriched": lambda: _create_wan_enriched_strategy(args),
            "runpod-vace": lambda: _create_vace_strategy(args),
            "runpod-ltx2": lambda: _create_ltx2_strategy(args),
            "runpod-ltx25": lambda: _create_ltx2_strategy(args, RunPodLtx25Strategy),
            "runpod-ltx25-keyframe": lambda: _create_keyframe_strategy(args),
            "runpod-ltx25-ingredients": lambda: _create_ltx2_strategy(args, RunPodLtx25IngredientsStrategy),
        }
        prompt_flags = [flag for flag, given in (("--costume-file", args.costume_file),
                                                 ("--describe-left-out", args.describe_left_out)) if given]
        if prompt_flags and (args.ab_manifest
                             or not issubclass(VIDEO_STRATEGIES[args.strategy].cls, RunPodLtx2Strategy)):
            sys.exit(f"{prompt_flags[0]} applies to a normal decode with an LTX strategy only "
                     "(it would otherwise be silently ignored).")
        if args.ab_manifest:
            _run_ab(args, strategies)
            return
        if VIDEO_STRATEGIES[args.strategy].ab_manifest_only:
            sys.exit(f"{args.strategy} only runs with --ab-manifest (its inputs are per clip).")
        if args.dry_run:
            if args.strategy == RunPodLtx25KeyframeStrategy.name:
                dry_run_keyframes(args)
            elif issubclass(VIDEO_STRATEGIES[args.strategy].cls, RunPodLtx2Strategy):
                dry_run_shot_plan(args)
            else:
                sys.exit("--dry-run needs --ab-manifest or an LTX strategy "
                         "(it would otherwise start a real decode).")
            return
        if args.strategy.startswith("runpod-"):
            require_supervisor(args, _video_clips_left(args, VIDEO_STRATEGIES[args.strategy].cls))
        strategy = strategies[args.strategy]()
        try:
            outcome = run_decode(args, strategy)
        except KeyframeSetupError as e:   # raised by prepare()'s preflight, before any pod exists
            sys.exit(f"Error: {e}")
        if outcome.exit_code:
            sys.exit(outcome.exit_code)  # shots remain failed/undecoded: not a finished film


def _dry_run_inputs(args) -> tuple[list[dict], dict, str | None]:
    """The shots in scope (--start-index/--limit), characters.json and the style prefix."""
    prompts, _ = _load_scoped_shots(args)
    characters_data, _ = _load_characters(args.output_dir, missing_warning=None)
    style = getattr(args, "style_prefix", None) or manifest.load_style_prefix(args.output_dir)
    return prompts, characters_data, style


def _dry_run_probe(args, strategy_cls, characters_data: dict, style: str | None):
    """A strategy instance with its prompt state set and no RunPod session (__init__ is skipped)."""
    probe = object.__new__(strategy_cls)
    probe._init_character_identity(build_character_shot_map(characters_data), characters_data, style,
                                   _load_costume_file(args, characters_data))
    probe.describe_left_out = getattr(args, "describe_left_out", False) is True
    probe._chaining = chaining_enabled()
    if getattr(args, "ltx_one_stage", False) is True:
        if not issubclass(strategy_cls, RunPodLtx25Strategy):
            sys.exit("--ltx-one-stage needs an LTX-2.5 strategy (runpod-ltx25*).")
        probe.one_stage = True
    return probe


def dry_run_shot_plan(args) -> None:
    """Build every remaining shot's prompts and ComfyUI graphs, as a real decode
    would, and print the totals. No pod, no network, nothing written."""
    prompts, characters_data, style = _dry_run_inputs(args)
    strategy_cls = VIDEO_STRATEGIES[args.strategy].cls
    probe = _dry_run_probe(args, strategy_cls, characters_data, style)
    _print_shot_plan(args, probe, prompts, characters_data, style)
    print("Dry run OK. No network call was made and nothing was written.")


class _CostumeReach:
    """Which of the prompts a dry run builds carry their shot's costume sentences.

    A shot's sentences are those of the characters who get an identity block in it."""

    def __init__(self, probe):
        self.probe = probe
        self.counts = {"video": [0, 0], "keyframe editor": [0, 0]}   # kind -> [carrying, due]
        self.shots: set[int] = set()
        self.sample: str | None = None

    def see(self, kind: str, shot: int, prompt: str) -> None:
        costumes = self.probe._costumes
        if costumes is None:
            return
        names = self.probe._cap_to_most_prominent(self.probe._character_shot_map.get(shot, []))
        due = [s for name in names if (s := costumes.line(shot, name))]
        if not due:
            return
        self.shots.add(shot)
        self.counts[kind][1] += 1
        if all(s in prompt for s in due):
            self.counts[kind][0] += 1
            if self.sample is None:
                self.sample = f"shot {shot}: {' '.join(due)}"

    def report(self, todo: int) -> None:
        """Print the counts; exit nonzero if a prompt that is due a sentence lacks it."""
        if self.probe._costumes is None:
            return
        print(f"  Costume lines: {len(self.shots)} of {todo} shots; in "
              + ", ".join(f"{got} of {due} {kind} prompts" for kind, (got, due) in self.counts.items() if due)
              + f". First, {self.sample}")
        if any(got != due for got, due in self.counts.values()):
            sys.exit("Error: a costume sentence did not reach every prompt it belongs in.")


def _print_shot_plan(args, probe, prompts: list[dict], characters_data: dict, style: str | None,
                     first_image=lambda entry: None, editor_prompt=lambda entry: None) -> None:
    """Build the graph of every clip the run would still render, and print the totals.

    The real run's resume check picks the shots, so this skips what that skips and exits where
    that would refuse to start (research 0064, lead 6).
    ``first_image(entry)`` returns the shot's part-0 start image (a placeholder
    name) and sets any per-shot state the probe's graph builder reads.
    ``editor_prompt(entry)`` returns the shot's keyframe prompt, if it gets one.
    """
    label = f"decode progress for {probe.name}"
    progress = PassProgress.read(manifest.decode_progress_path(args.output_dir, probe.name),
                                 args.output_dir, label) or {"completed": []}
    plan, _ = _plan_resume(args, probe, prompts, progress, manifest.encode_fingerprint(args.output_dir))
    done = plan.skipped(getattr(args, "changed_shots", None))
    todo = [p for p in prompts if p["index"] not in done]
    parts = frames = 0
    reach = _CostumeReach(probe)
    for entry in todo:
        counts = probe._target_durations(entry["duration_s"])
        text = probe.format_prompt(entry)
        start = first_image(entry)
        if editor := editor_prompt(entry):
            reach.see("keyframe editor", entry["index"], editor)
        for i, n in enumerate(counts):   # building the graph is what rejects a bad frame count
            prompt = probe._part_prompt(text, entry, i, len(counts))
            reach.see("video", entry["index"], prompt)
            probe._build_clip_workflow(prompt, entry["index"] + i, n,
                                       start_image="chain.png" if i else start)
        parts += len(counts)
        frames += sum(counts)
    print(f"Shot plan for {args.output_dir} via {probe.name}"
          f"{' one-stage 640x352' if getattr(probe, 'one_stage', False) else ''} (dry run):")
    print(f"  {len(prompts)} shots in scope, {len(prompts) - len(todo)} already done, "
          f"{len(todo)} to generate as {parts} clips ({frames / probe.FPS / 60:.1f} min of video).")
    print(f"  Style prefix: {style or '(none)'}; characters: "
          f"{len(characters_data.get('characters', [])) or 'none (no identity blocks)'}")
    if todo:
        print(f"  First prompt (shot {todo[0]['index']}): {probe.format_prompt(todo[0])[:400]}")
    reach.report(len(todo))


def dry_run_keyframes(args) -> None:
    """Print which shots would get a keyframe and which fall back to text, then build
    every remaining clip's graph as dry_run_shot_plan does, with a placeholder first
    frame on keyframe shots. No network, no files written."""
    prompts, characters_data, style = _dry_run_inputs(args)
    probe = _dry_run_probe(args, RunPodLtx25KeyframeStrategy, characters_data, style)
    probe._fal_cap_usd = args.keyframe_fal_cap
    probe._generator_kind = args.keyframe_generator
    probe._mixed_shots = getattr(args, "keyframe_mixed_shots", False)
    probe._end_frame = getattr(args, "keyframe_end_frame", 0.0)
    probe._anchor_end = getattr(args, "keyframe_anchor_end", 0.0)
    probe._anchor_mid = getattr(args, "keyframe_anchor_mid", 0.0)
    probe._ingredients = getattr(args, "keyframe_ingredients", False)
    print(f"Keyframe plan for {len(prompts)} shots of {args.output_dir} (dry run):")
    print("\n".join(probe.describe_plan(prompts)))

    routes = {r.shot: r for r in probe.plan(prompts)}

    def first_image(entry: dict) -> str | None:
        # The state _first_part_start_image would leave after a successful upload.
        route = routes[entry["index"]]
        keyframed = route.keyframe
        probe._anchor = "keyframe.png" if keyframed else None
        probe._end = "end_frame.png" if (keyframed and probe._end_frame > 0
                                          and probe._takes_end_frame(entry)) else None
        probe._sheet = None
        if keyframed and probe._ingredients:   # the sheet prompt reads only the panels' words
            blank = np.zeros((1, 1, 3), np.uint8)
            probe._sheet = ("reference_sheet.png", [
                SheetPanel("Character", probe._characters_by_name[n]["description"] + probe.SHEET_VIEWS, blank)
                for n in route.characters])
        return probe._anchor

    def editor_prompt(entry: dict) -> str | None:
        route = routes[entry["index"]]
        return probe._editor_prompt(entry, route) if route.keyframe else None

    _print_shot_plan(args, probe, prompts, characters_data, style, first_image, editor_prompt)
    print("Dry run OK. No network call was made and nothing was written.")


def _run_ab(args, strategies: dict):
    """Dispatch --ab-manifest: validate, then dry-run or render."""
    strategy_cls = VIDEO_STRATEGIES[args.strategy].cls
    if not issubclass(strategy_cls, RunPodLtx2Strategy):
        sys.exit("--ab-manifest supports the LTX strategies only "
                 "(runpod-ltx2, runpod-ltx25, runpod-ltx25-keyframe, runpod-ltx25-ingredients)")
    jobs = load_ab_jobs(args.ab_manifest)
    if args.dry_run:
        dry_run_ab(strategy_cls, jobs)
        return
    done = _completed(manifest.ab_progress_path(args.output_dir, strategy_cls.name))
    require_supervisor(args, sum(1 for job in jobs if ab_job_key(job) not in done))
    try:   # a gate failure is raised before any pod exists (strategy init) or ends the pod it hit
        run_ab_manifest(args, strategies[args.strategy](), jobs)
    except GatedModelError as e:
        sys.exit(f"Error: {e}")


def _create_wan_enriched_strategy(args):
    characters_data, character_shot_map = _load_characters(args.output_dir)
    return RunPodWanEnrichedStrategy(
        output_dir=args.output_dir,
        keep_pod=getattr(args, "keep_pod", False),
        concurrent_audio=getattr(args, "concurrent_audio", False),
        character_shot_map=character_shot_map,
        characters_data=characters_data,
    )


def _create_keyframe_strategy(args):
    return _create_ltx2_strategy(args, RunPodLtx25KeyframeStrategy,
                                 fal_cap_usd=args.keyframe_fal_cap,
                                 keyframe_generator=args.keyframe_generator,
                                 mixed_shots=getattr(args, "keyframe_mixed_shots", False),
                                 anchor_end=getattr(args, "keyframe_anchor_end", 0.0),
                                 anchor_mid=getattr(args, "keyframe_anchor_mid", 0.0),
                                 ingredients=getattr(args, "keyframe_ingredients", False),
                                 end_frame=getattr(args, "keyframe_end_frame", 0.0))


def _load_costume_file(args, characters_data):
    """The --costume-file's scenes, or None. A wrong file exits here, before any pod."""
    path = getattr(args, "costume_file", None)
    if not isinstance(path, str):
        return None
    try:
        costumes = load_costumes(path, {c["name"]: c for c in characters_data.get("characters", [])})
    except (OSError, ValueError) as e:
        sys.exit(f"Error: --costume-file: {e}")
    scenes = costumes.scenes
    print(f"Costumes: {len(scenes)} scene(s), shots {scenes[0].first_shot}-{scenes[-1].last_shot}, "
          f"{len({name for s in scenes for name in s.lines})} characters")
    return costumes


def _create_ltx2_strategy(args, strategy_cls=RunPodLtx2Strategy, **extra):
    output_dir = args.output_dir
    characters_data, character_shot_map = _load_characters(output_dir)

    style_prefix = getattr(args, "style_prefix", None) or manifest.load_style_prefix(output_dir)
    if style_prefix:
        print(f"Style prefix: {style_prefix}")

    strategy = strategy_cls(
        output_dir=output_dir,
        keep_pod=getattr(args, "keep_pod", False),
        character_shot_map=character_shot_map,
        characters_data=characters_data,
        style_prefix=style_prefix,
        costumes=_load_costume_file(args, characters_data),
        **extra,
    )
    if getattr(args, "describe_left_out", False) is True:
        strategy.describe_left_out = True
        print("Design characters left out by the two-block cap get up to two sentences each")
    if getattr(args, "ltx_one_stage", False) is True:
        if not issubclass(strategy_cls, RunPodLtx25Strategy):
            sys.exit("--ltx-one-stage needs an LTX-2.5 strategy (runpod-ltx25*).")
        strategy.one_stage = True
        print("LTX-2.5 one-stage: 640x352, no upsample/refine (upscale at stitch with --scale)")
    return strategy


def _create_wan22_strategy(args):
    # Character prompt enrichment is on by default when characters.json exists.
    # Set LOSSY_NO_ENRICH=1 to decode from the raw shot descriptions instead.
    enrich = os.environ.get("LOSSY_NO_ENRICH", "").lower() not in ("1", "true", "yes", "on")
    if enrich:
        characters_data, character_shot_map = _load_characters(args.output_dir)
    else:
        print("Character enrichment disabled (LOSSY_NO_ENRICH). Using raw descriptions.")
        characters_data, character_shot_map = {}, {}

    return RunPodWan22Strategy(
        output_dir=args.output_dir,
        keep_pod=getattr(args, "keep_pod", False),
        concurrent_audio=getattr(args, "concurrent_audio", False),
        character_shot_map=character_shot_map,
        characters_data=characters_data,
    )


def _create_vace_strategy(args):
    output_dir = args.output_dir
    characters_path = manifest.characters_path(output_dir)
    characters_data, character_shot_map = _load_characters(
        output_dir,
        "Warning: characters.json not found. Running VACE without reference images (T2V fallback).",
    )
    portraits = generate_portraits(characters_path, output_dir) if os.path.exists(characters_path) else {}

    return RunPodVaceStrategy(
        output_dir=output_dir,
        keep_pod=getattr(args, "keep_pod", False),
        concurrent_audio=getattr(args, "concurrent_audio", False),
        portraits=portraits,
        character_shot_map=character_shot_map,
        characters_data=characters_data,
    )


if __name__ == "__main__":
    main()
