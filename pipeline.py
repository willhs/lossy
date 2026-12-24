#!/usr/bin/env python3
"""Pipeline orchestrator — chains encode → decode → stitch in one command."""

import argparse
import io
import json
import os
import shutil
import subprocess
import sys
import time

import manifest
import pod_ssh
import runpod_account
from config import AUDIO_STRATEGIES, CONCURRENT_AUDIO_STRATEGIES, VIDEO_STRATEGIES, load_env

STAGES = ["encode1", "encode2", "encode3", "decode", "audio", "speech", "stitch"]

# Strategies that only decode.py --ab-manifest can drive are not offered here.
STRATEGIES = [name for name, spec in VIDEO_STRATEGIES.items() if not spec.ab_manifest_only]

# What a stage needs before it can run: (environment variable, rough cost).
_GPU_HOUR = "billed per GPU hour, about $0.33-0.63/hr on an A6000"
VIDEO_NEEDS = {
    "replicate-wan": ("REPLICATE_API_TOKEN", "about $0.05 per clip"),
    "fal-seedance": ("FAL_KEY", "about $0.02 per second of video"),
    "fal-seedance-pro": ("FAL_KEY", "about $0.05 per second of video"),
    **{name: ("RUNPOD_API_KEY", _GPU_HOUR) for name in STRATEGIES if name.startswith("runpod-")},
}
AUDIO_NEEDS = {
    "elevenlabs": ("FAL_KEY", "about $0.002 per second of audio"),
    "mmaudio": ("FAL_KEY", "about $0.001 per second of audio"),
    "runpod-mmaudio": ("RUNPOD_API_KEY", _GPU_HOUR),
}


def skipped_stages(args) -> set[str]:
    """The stages this run leaves out: asked for, or not needed by the options."""
    skip: set[str] = set(args.skip or [])
    if not args.audio_strategy:
        skip.add("audio")
    # Skip separate audio stage when decode handles it concurrently
    if args.strategy in CONCURRENT_AUDIO_STRATEGIES and args.audio_strategy == "runpod-mmaudio":
        skip.add("audio")
    if not args.speech_voice:
        skip.add("speech")
    # encode3 (character registry) is only needed for VACE
    if args.strategy != "runpod-vace":
        skip.add("encode3")
    return skip


def _has_key(name: str) -> bool:
    if name == "GEMINI_API_KEY" and os.environ.get("LOSSY_GEMINI_BACKEND") == "vertex":
        return True  # Vertex uses Google Application Default Credentials
    if name == "FAL_KEY":
        fal_home = os.environ.get("FAL_HOME_DIR") or os.path.expanduser("~/.fal")
        return bool(os.environ.get("FAL_KEY")
                    or (os.environ.get("FAL_KEY_ID") and os.environ.get("FAL_KEY_SECRET"))
                    or os.path.exists(os.path.join(fal_home, "auth0_token")))
    return bool(os.environ.get(name))


def preflight(args) -> list[str]:
    """What this run is missing, one line each. Empty means it can start.

    Checked before the first stage, so a missing decode key is found before
    the encode stages have been paid for.
    """
    run = set(STAGES) - skipped_stages(args)
    needs = []  # (stage, what it does, (variable, cost))
    if "encode2" in run:
        needs.append(("encode2", "describe the shots with Gemini",
                      ("GEMINI_API_KEY", "about $1 or less per feature film")))
    if "encode3" in run:
        needs.append(("encode3", "character registry with Gemini",
                      ("GEMINI_API_KEY", "a few cents")))
    if "decode" in run:
        needs.append(("decode", f"video with {args.strategy}", VIDEO_NEEDS[args.strategy]))
        # decode runs runpod-mmaudio itself when both share a pod
        if args.audio_strategy == "runpod-mmaudio" and args.strategy in CONCURRENT_AUDIO_STRATEGIES:
            needs.append(("decode", "audio on the same pod", AUDIO_NEEDS["runpod-mmaudio"]))
    if "audio" in run:
        needs.append(("audio", f"audio with {args.audio_strategy}", AUDIO_NEEDS[args.audio_strategy]))
    if "speech" in run:
        needs.append(("speech", "dialogue with ElevenLabs via fal",
                      ("FAL_KEY", "about $0.05 per 1,000 characters")))

    missing = [f"{key:<20} for {stage} ({what}): {cost}"
               for stage, what, (key, cost) in needs if not _has_key(key)]
    if run:
        missing += [f"{tool:<20} not found on PATH: install FFmpeg"
                    for tool in ("ffmpeg", "ffprobe") if not shutil.which(tool)]
    if any(key == "RUNPOD_API_KEY" for _, _, (key, _) in needs):
        try:
            pod_ssh.resolve_ssh_identity()
        except pod_ssh.SshKeyError as e:
            missing.append(f"{'SSH key':<20} for RunPod pods: {e}")
    return missing


def build_commands(args):
    """Build the subprocess command list for each stage."""
    commands = {}

    commands["encode1"] = [
        sys.executable, "encode.py", "stage1", args.video,
        "-o", args.output,
    ]
    if args.detector:
        commands["encode1"] += ["-d", args.detector]
    if args.threshold is not None:
        commands["encode1"] += ["-t", str(args.threshold)]

    commands["encode2"] = [
        sys.executable, "encode.py", "stage2", args.output,
    ]
    if args.limit:
        commands["encode2"] += ["--limit", str(args.limit)]

    commands["encode3"] = [
        sys.executable, "encode.py", "stage3", args.output,
    ]

    commands["decode"] = [
        sys.executable, "decode.py", args.output,
        "--strategy", args.strategy,
    ]
    # When both video and audio are on RunPod, run audio concurrently on the same pod
    if args.strategy in CONCURRENT_AUDIO_STRATEGIES and args.audio_strategy == "runpod-mmaudio":
        commands["decode"].append("--concurrent-audio")
        commands["decode"].append("--keep-pod")
    if args.start_index is not None:
        commands["decode"] += ["--start-index", str(args.start_index)]
    if args.limit:
        commands["decode"] += ["--limit", str(args.limit)]

    commands["audio"] = [
        sys.executable, "decode.py", args.output,
        "--audio", "--audio-strategy", args.audio_strategy or "elevenlabs",
    ]
    if args.start_index is not None:
        commands["audio"] += ["--start-index", str(args.start_index)]
    if args.limit:
        commands["audio"] += ["--limit", str(args.limit)]
    if getattr(args, "unsupervised", False):
        commands["decode"].append("--unsupervised")
        commands["audio"].append("--unsupervised")

    commands["speech"] = [
        sys.executable, "decode.py", args.output,
        "--speech", "--speech-voice", args.speech_voice or "Roger",
    ]
    if args.start_index is not None:
        commands["speech"] += ["--start-index", str(args.start_index)]
    if args.limit:
        commands["speech"] += ["--limit", str(args.limit)]

    commands["stitch"] = [
        sys.executable, "decode.py", args.output,
        "--strategy", args.strategy,
        "--stitch",
    ]
    # The shots decode was asked for; the stitch refuses a scope with clips missing.
    if args.start_index is not None:
        commands["stitch"] += ["--start-index", str(args.start_index)]
    if args.limit:
        commands["stitch"] += ["--limit", str(args.limit)]
    if args.audio_strategy:
        commands["stitch"] += ["--audio-strategy", args.audio_strategy]
    if args.speech_voice:
        commands["stitch"] += ["--speech-voice", args.speech_voice]

    return commands


def run_pipeline(args):
    """Run each stage in sequence, stopping on first failure."""
    skip = skipped_stages(args)
    commands = build_commands(args)
    timings = []

    for stage in STAGES:
        if stage in skip:
            print(f"\n{'='*60}")
            print(f"SKIP: {stage}")
            print(f"{'='*60}")
            timings.append((stage, 0, "skipped"))
            continue

        cmd = commands[stage]

        if args.dry_run:
            print(f"[dry-run] {' '.join(cmd)}")
            timings.append((stage, 0, "dry-run"))
            continue

        print(f"\n{'='*60}")
        print(f"STAGE: {stage}")
        print(f"{'='*60}")
        print(f"Running: {' '.join(cmd)}\n")

        start = time.time()
        result = subprocess.run(cmd)
        elapsed = time.time() - start

        if result.returncode != 0:
            timings.append((stage, elapsed, "FAILED"))
            print(f"\n{'='*60}")
            print(f"PIPELINE FAILED at stage: {stage}")
            print(f"Exit code: {result.returncode}")
            print(f"{'='*60}")
            print_summary(timings, args)
            sys.exit(1)

        timings.append((stage, elapsed, "ok"))

    if not args.dry_run:
        end_leftover_pod(args.output)

    print_summary(timings, args)


def end_leftover_pod(output_dir: str) -> None:
    """Safety net: a pod still in the state file after the last stage is terminated.

    The file is removed only when the account confirms the pod is gone; on any
    doubt (no key, API error, half-written file) it stays, and we say so.
    """
    pod_state = os.path.join(output_dir, "runpod_pod.json")
    if not os.path.exists(pod_state):
        return
    check = "Check https://www.runpod.io/console/pods"
    try:
        with open(pod_state) as f:
            pod_id = str(json.load(f)["pod_id"])
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"  Warning: cannot read the pod id in {pod_state} ({e!r}); file kept. {check}")
        return
    verdict = runpod_account.terminate(pod_id)
    if not verdict.gone:
        print(f"  Warning: pod {pod_id} is not confirmed terminated ({verdict.error}); it may "
              f"still be billing. Kept in {pod_state}. {check}")
        return
    print(f"  Safety net: pod {pod_id} is gone.")
    try:
        os.remove(pod_state)
    except OSError as e:
        print(f"  Warning: could not remove {pod_state} ({e})")


def aggregate_costs(output_dir, strategy, audio_strategy, timings):
    """Read per-stage cost files and write a unified costs.json."""
    timing_map = {stage: elapsed for stage, elapsed, status in timings if status not in ("skipped", "dry-run")}
    costs = {"stages": {}, "total_cost_estimate": 0.0, "total_wall_clock_s": 0.0}

    # Encode (Gemini) costs
    encode_costs_path = os.path.join(output_dir, "encode_costs.json")
    if os.path.exists(encode_costs_path):
        with open(encode_costs_path) as f:
            enc = json.load(f)
        costs["stages"]["encode2"] = {
            "provider": "gemini",
            "model": enc.get("model", "unknown"),
            "cost_estimate": enc.get("cost_estimate", 0.0),
            "wall_clock_s": round(timing_map.get("encode2", 0.0), 1),
            "shots": len(enc.get("per_shot", [])),
            "total_input_tokens": enc.get("total_input_tokens", 0),
            "total_output_tokens": enc.get("total_output_tokens", 0),
        }
        costs["total_cost_estimate"] += enc.get("cost_estimate", 0.0)

    # Decode (video) costs
    decode_progress_path = manifest.decode_progress_path(output_dir, strategy)
    if os.path.exists(decode_progress_path):
        with open(decode_progress_path) as f:
            dec = json.load(f)
        costs["stages"]["decode"] = {
            "provider": strategy,
            "cost_estimate": dec.get("total_cost_estimate", 0.0),
            "wall_clock_s": round(timing_map.get("decode", 0.0), 1),
            "shots_completed": len(dec.get("completed", [])),
            "shots_failed": len(dec.get("failed", [])),
        }
        costs["total_cost_estimate"] += dec.get("total_cost_estimate", 0.0)

    # Audio costs
    if audio_strategy:
        audio_progress_path = manifest.audio_progress_path(output_dir, audio_strategy)
        if os.path.exists(audio_progress_path):
            with open(audio_progress_path) as f:
                aud = json.load(f)
            costs["stages"]["audio"] = {
                "provider": audio_strategy,
                "cost_estimate": aud.get("total_cost_estimate", 0.0),
                "wall_clock_s": round(timing_map.get("audio", 0.0), 1),
                "shots_completed": len(aud.get("completed", [])),
                "shots_skipped": len(aud.get("skipped", [])),
                "shots_failed": len(aud.get("failed", [])),
            }
            costs["total_cost_estimate"] += aud.get("total_cost_estimate", 0.0)

    # Speech (dialogue TTS) costs
    speech_progress_path = manifest.speech_progress_path(output_dir)
    if os.path.exists(speech_progress_path):
        with open(speech_progress_path) as f:
            speech = json.load(f)
        costs["stages"]["speech"] = {
            "provider": "elevenlabs",
            "cost_estimate": speech.get("total_cost_estimate", 0.0),
            "wall_clock_s": round(timing_map.get("speech", 0.0), 1),
            "lines_completed": len(speech.get("completed", [])),
        }
        costs["total_cost_estimate"] += speech.get("total_cost_estimate", 0.0)

    costs["total_cost_estimate"] = round(costs["total_cost_estimate"], 4)
    costs["total_wall_clock_s"] = round(sum(timing_map.values()), 1)

    costs_path = os.path.join(output_dir, "costs.json")
    os.makedirs(output_dir, exist_ok=True)
    with open(costs_path, "w") as f:
        json.dump(costs, f, indent=2)

    return costs


def print_summary(timings, args):
    """Print a summary of all stages."""
    print(f"\n{'='*60}")
    print("PIPELINE SUMMARY")
    print(f"{'='*60}")

    total = 0
    for stage, elapsed, status in timings:
        if status == "skipped":
            print(f"  {stage:10s}  skipped")
        elif status == "dry-run":
            print(f"  {stage:10s}  dry-run")
        elif status == "FAILED":
            print(f"  {stage:10s}  FAILED  ({elapsed:.1f}s)")
            total += elapsed
        else:
            print(f"  {stage:10s}  ok      ({elapsed:.1f}s)")
            total += elapsed

    print(f"  {'':10s}  -------")
    print(f"  {'total':10s}  {total:.1f}s ({total / 60:.1f}min)")

    # Aggregate and print costs
    if not args.dry_run:
        costs = aggregate_costs(args.output, args.strategy, args.audio_strategy, timings)
        if costs["total_cost_estimate"] > 0:
            print(f"\n  Estimated total cost: ${costs['total_cost_estimate']:.2f}")
            for stage_name, stage_data in costs["stages"].items():
                print(f"    {stage_name}: ${stage_data['cost_estimate']:.4f} ({stage_data['provider']})")
            print(f"\n  Cost breakdown: {args.output}/costs.json")

    # Print output paths
    print(f"\nOutput directory: {args.output}")
    print(f"Strategy: {args.strategy}")
    reconstructed = manifest.reconstructed_path(args.output, args.strategy, args.audio_strategy)
    if args.dry_run:
        print(f"Would write: {reconstructed}")
    elif os.path.exists(reconstructed):
        print(f"Reconstructed video: {reconstructed}")


def main():
    parser = argparse.ArgumentParser(
        description="Run the full lossy pipeline: encode → decode → stitch"
    )
    parser.add_argument("video", help="Path to source video file")
    parser.add_argument("--output", "-o", default="output",
                        help="Output directory (default: output)")
    parser.add_argument("--strategy", choices=STRATEGIES,
                        default="runpod-wan",
                        help="Video generation backend (default: runpod-wan)")
    parser.add_argument("--audio-strategy", choices=AUDIO_STRATEGIES,
                        default=None,
                        help="Audio generation backend (default: none, skip audio)")
    parser.add_argument("--speech-voice", default=None,
                        help="ElevenLabs voice for speech generation (default: none, skip speech)")

    # Encode options
    parser.add_argument("--detector", "-d", choices=["adaptive", "content"],
                        default=None, help="Shot detection method")
    parser.add_argument("--threshold", "-t", type=float, default=None,
                        help="Shot detection threshold")

    # Decode options
    parser.add_argument("--start-index", type=int, default=None,
                        help="Skip shots before this index")
    parser.add_argument("--limit", type=int, default=None,
                        help="Process only first N shots")

    # Pipeline control
    parser.add_argument("--skip", nargs="+", choices=STAGES,
                        help="Stages to skip (e.g., --skip encode1 encode2)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Print commands without executing")
    parser.add_argument("--unsupervised", action="store_true",
                        help="Let decode.py render a long RunPod job with no spend cap. Otherwise "
                             "run this whole command under tools/capped_run.py.")

    args = parser.parse_args()
    # Stages write straight to the terminal; keep our headers in order with them in a log.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(line_buffering=True)
    load_env()
    if not args.dry_run:
        missing = preflight(args)
        if missing:
            print("Error: this run can't start; nothing was spent. Missing:")
            for line in missing:
                print(f"  {line}")
            print("Set keys in the environment or in a .env file at the repo root "
                  "(README, \"Setup\"), or --skip the stages that need them.")
            sys.exit(1)
    run_pipeline(args)


if __name__ == "__main__":
    main()
