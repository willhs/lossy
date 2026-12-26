"""How long are a run's prompts, in the tokens the pod's text encoders count? $0, read-only.

Builds every video clip prompt and keyframe editor prompt as `decode.py --dry-run` does, and
tokenizes them with the tokenizer each model loads on the pod:

    uv run --with tokenizers --with transformers python docs/research/0066-sw4-prompt-length/measure.py \
        count RUN_DIR --gemma gemma4_tokenizer.json --qwen qwen25_tokenizer/
    uv run python docs/research/0066-sw4-prompt-length/measure.py manifest RUN_DIR ab_manifest.json

`--gemma` is the `tokenizer_json` tensor of the pinned LTX-2.5 text encoder file, `--qwen` is
ComfyUI's `comfy/text_encoders/qwen25_tokenizer` folder (README, "Sources").

`manifest` writes the proposed paid A/B test (README): no model call, nothing rendered.
"""
import argparse
import json
import os
import re
import statistics
import sys
from types import SimpleNamespace
from typing import Any

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, REPO)

import decode  # noqa: E402
import manifest  # noqa: E402
from strategies_video import RunPodLtx25KeyframeStrategy  # noqa: E402

LTX_CAP = 1024        # ltx-core's TOKENIZER_MAX_LENGTH: what Lightricks' own code reads
KLEIN_CAP = 512       # the FLUX.2 klein reference pipeline's max_sequence_length
KLEIN_TEMPLATE = "<|im_start|>user\n{}<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"
TEST_SHOTS, TEST_SEED = 6, 42
SHORT_DROPS = ("lighting", "color_palette", "mood")   # the style line already says how it looks


def build(run: str) -> tuple[Any, list[dict], dict]:
    """(probe, shots, routes by shot): the keyframe run's prompt state, as the dry run sets it up."""
    args = SimpleNamespace(output_dir=run, start_index=None, limit=None, style_prefix=None,
                           costume_file=os.path.join(run, "costumes.json"), ltx_one_stage=False)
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
    from transformers import Qwen2Tokenizer

    gemma = Tokenizer.from_file(args.gemma)
    qwen = Qwen2Tokenizer.from_pretrained(args.qwen)

    def ltx_tokens(text: str) -> int:   # one BOS, no chat template (ComfyUI and ltx-core alike)
        return len(gemma.encode(text, add_special_tokens=False).ids) + 1

    probe, shots, routes = build(args.run_dir)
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
        if route.keyframe:
            text = probe._editor_prompt(entry, route)
            editor.append(len(qwen(KLEIN_TEMPLATE.format(text))["input_ids"]))
    print(json.dumps({
        "run": os.path.basename(os.path.abspath(args.run_dir)),
        "video_words": spread_of([len(p.split()) for p, _ in video], 200),
        "video_tokens_gemma4": spread_of([t for _, t in video], LTX_CAP),
        "tokens_before_the_shots_own_text": spread_of(before),
        "keyframe_editor_tokens_qwen3": spread_of(editor, KLEIN_CAP),
    }, indent=1))


def first_sentence(text: str) -> str:
    return re.split(r"(?<=[.!?])\s+", text.strip())[0]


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
    with manifest.writing(args.out) as part:
        with open(part, "w") as f:
            json.dump({"jobs": jobs}, f, indent=2)
    for i in full:
        print(f"shot {i}: full {len(full[i][0].split())} words, short {len(short[i][0].split())}, "
              f"{full[i][1]} frames")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("count")
    c.add_argument("run_dir")
    c.add_argument("--gemma", required=True)
    c.add_argument("--qwen", required=True)
    c.set_defaults(fn=count)
    m = sub.add_parser("manifest")
    m.add_argument("run_dir")
    m.add_argument("out")
    m.set_defaults(fn=write_manifest)
    args = ap.parse_args()
    args.run_dir = os.path.abspath(os.path.expanduser(args.run_dir))
    args.fn(args)


if __name__ == "__main__":
    main()
