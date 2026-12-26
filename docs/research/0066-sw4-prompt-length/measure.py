"""How long are a run's prompts, in the tokens the pod's text encoders count? $0, read-only.

Builds every video clip prompt and keyframe editor prompt as `decode.py --dry-run` does, and
tokenizes them with the tokenizer each model loads on the pod:

    uv run --with 'tokenizers<1' --with transformers python docs/research/0066-sw4-prompt-length/measure.py \
        count RUN_DIR --gemma gemma4_tokenizer.json --qwen qwen25_tokenizer/ [--describe-left-out]
    uv run python docs/research/0066-sw4-prompt-length/measure.py manifest RUN_DIR ab_manifest.json
    uv run python docs/research/0066-sw4-prompt-length/measure.py left-out RUN_DIR left_out_manifest.json \
        --reuse ~/lossy-test/0066
    uv run python docs/research/0066-sw4-prompt-length/measure.py left-out-rerun RUN_DIR left_out_face_manifest.json \
        --previous left_out_manifest.json --first ~/lossy-test/0066 --second ~/lossy-test/0066-left-out

`--gemma` is the `tokenizer_json` tensor of the pinned LTX-2.5 text encoder file, `--qwen` is
ComfyUI's `comfy/text_encoders/qwen25_tokenizer` folder (README, "Sources"); without `--qwen`
the editor prompts are not counted.

`manifest`, `left-out` and `left-out-rerun` write the paid A/B tests (README): no model call,
nothing rendered.
"""
import argparse
import json
import os
import statistics
import sys
from types import SimpleNamespace
from typing import Any

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, REPO)

import decode  # noqa: E402
import manifest  # noqa: E402
from prompt_format import first_sentence  # noqa: E402
from strategies_video import RunPodLtx25KeyframeStrategy  # noqa: E402

LTX_CAP = 1024        # ltx-core's TOKENIZER_MAX_LENGTH: what Lightricks' own code reads
KLEIN_CAP = 512       # the FLUX.2 klein reference pipeline's max_sequence_length
KLEIN_TEMPLATE = "<|im_start|>user\n{}<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"
TEST_SHOTS, TEST_SEED = 6, 42
LEFT_OUT_SHOTS = 8    # the left-out test: the reused shots, topped up to this many
SHORT_DROPS = ("lighting", "color_palette", "mood")   # the style line already says how it looks


def build(run: str, describe_left_out: bool = False) -> tuple[Any, list[dict], dict]:
    """(probe, shots, routes by shot): the keyframe run's prompt state, as the dry run sets it up."""
    args = SimpleNamespace(output_dir=run, start_index=None, limit=None, style_prefix=None,
                           costume_file=os.path.join(run, "costumes.json"), ltx_one_stage=False,
                           describe_left_out=describe_left_out)
    shots, characters, style = decode._dry_run_inputs(args)
    probe = decode._dry_run_probe(args, RunPodLtx25KeyframeStrategy, characters, style)
    return probe, shots, {r.shot: r for r in probe.plan(shots)}


def clip_prompts(probe, entry: dict) -> list[tuple[str, int]]:
    """[(prompt, frames)] for the shot's clips."""
    counts = probe._target_durations(entry["duration_s"])
    text = probe.format_prompt(entry)
    return [(probe._part_prompt(text, entry, i, len(counts)), n) for i, n in enumerate(counts)]


def spread_of(values: list[int], cap: int | None = None) -> dict:
    ordered = sorted(values)
    out = {"prompts": len(values), "median": int(statistics.median(ordered)),
           "p99": ordered[int(0.99 * (len(ordered) - 1))], "max": ordered[-1]}
    if cap:
        out[f"over_{cap}"] = sum(v > cap for v in ordered)
    return out


def count(args) -> None:
    from tokenizers import Tokenizer

    gemma = Tokenizer.from_file(args.gemma)
    qwen = None
    if args.qwen:
        from transformers import Qwen2Tokenizer
        qwen = Qwen2Tokenizer.from_pretrained(args.qwen)

    def ltx_tokens(text: str) -> int:   # one BOS, no chat template (ComfyUI and ltx-core alike)
        return len(gemma.encode(text, add_special_tokens=False).ids) + 1

    probe, shots, routes = build(args.run_dir, args.describe_left_out)
    video, editor, before = [], [], []
    for entry in shots:
        for prompt, _ in clip_prompts(probe, entry):
            video.append((prompt, ltx_tokens(prompt)))
        # Tokens ahead of the shot's own text: the style line, identity blocks and costume lines.
        base = probe.format_prompt({k: v for k, v in entry.items() if k != "index"})
        whole = probe.format_prompt(entry)
        start = whole.rfind(base[len(probe.style_prefix):].strip()[:60])
        if start >= 0:
            before.append(ltx_tokens(whole[:start]))
        route = routes[entry["index"]]
        if qwen and route.keyframe:
            text = probe._editor_prompt(entry, route)
            editor.append(len(qwen(KLEIN_TEMPLATE.format(text))["input_ids"]))
    out = {
        "run": os.path.basename(os.path.abspath(args.run_dir)),
        "describe_left_out": args.describe_left_out,
        "video_words": spread_of([len(p.split()) for p, _ in video], 200),
        "video_tokens_gemma4": spread_of([t for _, t in video], LTX_CAP),
        "tokens_before_the_shots_own_text": spread_of(before),
    }
    if editor:
        out["keyframe_editor_tokens_qwen3"] = spread_of(editor, KLEIN_CAP)
    print(json.dumps(out, indent=1))


def test_shots(probe, shots: list[dict], routes: dict) -> list[dict]:
    """The hardest cases for a long prompt: the longest one-clip, text-only shots with two
    identity blocks. Text-only, so no drawn first frame holds the people and the action; six
    of them, never two within ten shots of each other, so six scenes are not one scene."""
    hard = [e for e in shots
            if len(probe._character_shot_map.get(e["index"], [])) >= 2
            and not routes[e["index"]].keyframe
            and len(probe._target_durations(e["duration_s"])) == 1]
    hard.sort(key=lambda e: (-len(probe.format_prompt(e).split()), e["index"]))
    chosen: list[dict] = []
    for e in hard:
        if all(abs(e["index"] - c["index"]) > 10 for c in chosen):
            chosen.append(e)
        if len(chosen) == TEST_SHOTS:
            break
    return sorted(chosen, key=lambda e: e["index"])


def write_jobs(path: str, jobs: list[dict]) -> None:
    with manifest.writing(path) as part, open(part, "w") as f:
        json.dump({"jobs": jobs}, f, indent=2)


def write_manifest(args) -> None:
    """Two arms per shot at one seed, in the same order of parts. `full` is the run's prompt;
    `short` cuts every identity block to its first sentence and drops lighting, palette and mood."""
    probe, shots, routes = build(args.run_dir)
    chosen = test_shots(probe, shots, routes)
    full = {e["index"]: clip_prompts(probe, e)[0] for e in chosen}
    for char in probe._characters_by_name.values():
        char["description"] = first_sentence(char.get("description", ""))
    short = {e["index"]: clip_prompts(probe, dict(e, description={
        k: v for k, v in e["description"].items() if k not in SHORT_DROPS}))[0] for e in chosen}
    jobs = [{"shot": i, "arm": arm, "seed": TEST_SEED + i, "frames": frames, "prompt": prompt}
            for arm, prompts in (("full", full), ("short", short))
            for i, (prompt, frames) in prompts.items()]
    write_jobs(args.out, jobs)
    for i in full:
        print(f"shot {i}: full {len(full[i][0].split())} words, short {len(short[i][0].split())}, "
              f"{full[i][1]} frames")


def write_left_out_manifest(args) -> None:
    """The --describe-left-out test: `current` (the run's prompt) against `new` (option on), one seed.

    A shot the first test rendered with today's prompt, seed and frame count keeps that clip as
    its `current` and gets a `new` job only. The set is topped up to eight with both arms, by rule:
    the text-only one-clip shots that gain the most sentences (where blending is likeliest to come
    back), then the longest prompt, no two shots within ten of each other."""
    probe, shots, routes = build(args.run_dir)
    new_probe = build(args.run_dir, describe_left_out=True)[0]
    old = {e["index"]: clip_prompts(probe, e)[0] for e in shots}
    new = {e["index"]: clip_prompts(new_probe, e)[0] for e in shots}
    affected = {e["index"]: e for e in shots if old[e["index"]] != new[e["index"]]
                and len(probe._target_durations(e["duration_s"])) == 1}

    with open(os.path.join(args.reuse, "ab_manifest.json")) as f:
        rendered = {j["shot"]: (j["prompt"], j["frames"]) for j in json.load(f)["jobs"]
                    if j["arm"] == "full" and j["seed"] == TEST_SEED + j["shot"]}
    clips = manifest.ab_clips_dir(args.reuse, "runpod-ltx25", "full")
    reused = [i for i in sorted(affected) if rendered.get(i) == old[i]
              and os.path.exists(os.path.join(clips, manifest.clip_filename(i, None, ".mp4")))]

    def gained(i: int) -> int:   # sentences the option adds: the left-out design characters
        cast = probe._character_shot_map[i]
        kept = probe._cap_to_most_prominent(cast)
        return sum(manifest.is_design(probe._characters_by_name[n]) for n in cast if n not in kept)

    chosen = list(reused)
    for i in sorted(affected, key=lambda i: (-gained(i), -len(old[i][0].split()), i)):
        if len(chosen) >= LEFT_OUT_SHOTS:
            break
        if not routes[i].keyframe and all(abs(i - c) > 10 for c in chosen):
            chosen.append(i)

    jobs = [{"shot": i, "arm": arm, "seed": TEST_SEED + i, "frames": frames, "prompt": prompt}
            for arm, prompts in (("current", old), ("new", new))
            for i in sorted(chosen) if arm == "new" or i not in reused
            for prompt, frames in [prompts[i]]]
    write_jobs(args.out, jobs)
    for i in sorted(chosen):
        print(f"shot {i}: cast {len(probe._character_shot_map[i])}, +{gained(i)} sentence(s), "
              f"{old[i][1]} frames, current clip {'reused' if i in reused else 'to render'}")
    print(f"{len(jobs)} clips to render, {sum(j['frames'] for j in jobs) / probe.FPS:.1f} s of video")


def write_face_manifest(args) -> None:
    """The rerun of the left-out test: same shots and seeds, only the `new` arm to render.

    A shot's `current` clip is the first test's `full` one or the left-out test's `current` one.
    It is reused only if it is on disk and was made from today's prompt, seed and frame count."""
    probe, shots, _ = build(args.run_dir)
    new_probe = build(args.run_dir, describe_left_out=True)[0]
    by_shot = {e["index"]: e for e in shots}

    rendered = {}   # shot -> (its `current` job, the clip)
    for test, path, arm in ((args.first, os.path.join(args.first, "ab_manifest.json"), "full"),
                            (args.second, args.previous, "current")):
        clips = manifest.ab_clips_dir(os.path.expanduser(test), "runpod-ltx25", arm)
        with open(os.path.expanduser(path)) as f:
            for j in json.load(f)["jobs"]:
                if j["arm"] == arm:
                    rendered[j["shot"]] = (j, os.path.join(clips, manifest.clip_filename(j["shot"], None, ".mp4")))

    with open(args.previous) as f:
        previous = sorted((j for j in json.load(f)["jobs"] if j["arm"] == "new"), key=lambda j: j["shot"])
    jobs = []
    for before in previous:
        i = before["shot"]
        current, clip = rendered[i]
        if (current["prompt"], current["frames"]) != clip_prompts(probe, by_shot[i])[0] \
                or current["seed"] != before["seed"] or not os.path.exists(clip):
            sys.exit(f"shot {i}: {clip} is missing or was not made from today's prompt, seed and frames")
        prompt, frames = clip_prompts(new_probe, by_shot[i])[0]
        jobs.append({"shot": i, "arm": "new", "seed": before["seed"], "frames": frames, "prompt": prompt})
        print(f"shot {i}: {frames} frames, prompt {'as' if prompt == before['prompt'] else 'changed from'} "
              f"the last test's, current clip {clip}")
    write_jobs(args.out, jobs)
    print(f"{len(jobs)} clips to render, {sum(j['frames'] for j in jobs) / probe.FPS:.1f} s of video")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("count")
    c.add_argument("run_dir")
    c.add_argument("--gemma", required=True)
    c.add_argument("--qwen")
    c.add_argument("--describe-left-out", action="store_true")
    c.set_defaults(fn=count)
    m = sub.add_parser("manifest")
    m.add_argument("run_dir")
    m.add_argument("out")
    m.set_defaults(fn=write_manifest)
    left = sub.add_parser("left-out")
    left.add_argument("run_dir")
    left.add_argument("out")
    left.add_argument("--reuse", required=True, help="the first test's dir, for its `full` clips")
    left.set_defaults(fn=write_left_out_manifest)
    face = sub.add_parser("left-out-rerun")
    face.add_argument("run_dir")
    face.add_argument("out")
    face.add_argument("--previous", required=True, help="the left-out test's manifest")
    face.add_argument("--first", required=True, help="the first test's dir, for its `full` clips")
    face.add_argument("--second", required=True, help="the left-out test's dir, for its `current` clips")
    face.set_defaults(fn=write_face_manifest)
    args = ap.parse_args()
    args.run_dir = os.path.abspath(os.path.expanduser(args.run_dir))
    args.fn(args)


if __name__ == "__main__":
    main()
