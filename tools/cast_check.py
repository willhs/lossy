"""Blind visual check of an encode's per-shot cast lists with Claude Opus 5.6 (research 0056).

    uv run python tools/cast_check.py ENCODE_DIR --out REPORT_DIR [--sample 200] [--seed 0]

Shows the model a sample of shots (4 keyframes each) and the character registry, asks who is on
screen, then compares the answers with the cast lists in ENCODE_DIR/characters.json. The model is
never shown a cast list, a shot's `subjects` text or a label. Runs through `claude -p` on the
Claude subscription: no API key, no Gemini, RunPod or fal call. ENCODE_DIR is only read.

It only flags (ADR 0011): nothing the decoder reads may be made or edited from its output. To fix
what it finds, fix the encode step and re-run it.

Writes REPORT_DIR/answers.json (resumable: re-run the same command) and REPORT_DIR/report.md.
Exit 1 when a call fails for a reason that is not the model's answer (usage limit, login, network).
"""
import argparse
import base64
import hashlib
import json
import os
import random
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import manifest  # noqa: E402
from decode import build_character_shot_map  # noqa: E402
from encode import shot_keyframes  # noqa: E402

MODEL = "claude-opus-5-6"
EFFORT = "medium"
FRAMES_PER_SHOT = 4
BATCH = 6
CALL_TIMEOUT_S = 600
# Bumped when the prompt or the answer format changes: answers from another version are not mixed.
PROMPT_VERSION = 1

SYSTEM_PROMPT = """You check who is visibly on screen in shots of a film, for quality control of a cast list.

You get a registry of characters in the film, each with an id (P1, P2, ...) and a description, then some shots, each as a few frames sampled through the shot. The shots are in film order but may be far apart: judge each one on its own frames.

The registry is NOT everyone in the film. Many shots show people who are in none of its entries (extras, crew, officers, crowds), and many show nobody. An empty list is a normal answer.

For every shot give:
- "people": first, one short line saying who or what is on screen and what they look like and wear, before deciding any id.
- "seen": ids of the characters visibly on screen in at least one of its frames. Seen from behind, partly cropped, small, masked or under a helmet still counts if you can tell who it is.
- "unsure": ids of characters who may be the person on screen, when you can see someone but cannot tell whether it is that character. Never an id you also put in "seen", and never someone who is merely likely to be nearby.
- "strangers": how many people, creatures or droids on screen are, as far as you can tell, none of the registry's characters (0 if none; estimate crowds).
- "refused": true only if you will not answer for that shot, otherwise false.

Rules:
- Only what these frames show. Never add someone because the story or another shot suggests they are around.
- Use everything visible: face, age, build, hair, costume, setting.
- Several soldiers of the same design are one id.

Return ONLY JSON: {"shots": [{"shot": <number>, "people": "...", "seen": ["P3"], "unsure": [], "strangers": 0, "refused": false}]} with one entry for every shot given, in order."""  # noqa: E501


@dataclass(frozen=True)
class Answer:
    """What the model said about one shot. A refused shot carries no names, so it can never flag."""
    seen: tuple[str, ...] = ()
    unsure: tuple[str, ...] = ()
    strangers: int = 0
    refused: bool = False


@dataclass(frozen=True)
class Flags:
    """One shot's disagreements with a cast list. `unsure` cast entries are counted, never flagged."""
    wrong: tuple[str, ...]
    missing: tuple[str, ...]
    unsure: tuple[str, ...]


class CallFailed(RuntimeError):
    """`claude -p` failed for a reason that is not an answer: the run stops and can be resumed."""


class BadReply(ValueError):
    """The model replied, but not with usable JSON for the shots asked about."""


# -- pure parts ---------------------------------------------------------------------------------

def registry_text(characters: list[dict], named: bool) -> str:
    """The registry as the model sees it. Never the `shots` lists: they are the answer under test."""
    lines = []
    for i, c in enumerate(characters, 1):
        name = f" {c.get('display_name') or c['name']}" if named else ""
        lines.append(f"- P{i}{name}: {c.get('description', '')}")
    return "\n".join(lines)


def parse_reply(text: str, names: list[str], asked: list[int]) -> dict[int, Answer]:
    """Model text -> an Answer for each asked shot it answered. Unknown ids and shots are dropped."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise BadReply("no JSON object in the reply")
    try:
        entries = json.loads(text[start:end + 1])["shots"]
        ids = {f"P{i}": n for i, n in enumerate(names, 1)}
        out = {}
        for e in entries:
            shot = int(e["shot"])
            if shot not in asked:
                continue
            if e.get("refused"):
                out[shot] = Answer(refused=True)
                continue
            seen = tuple(dict.fromkeys(ids[i] for i in e["seen"] if i in ids))
            unsure = tuple(dict.fromkeys(ids[i] for i in e.get("unsure") or [] if i in ids))
            out[shot] = Answer(seen, tuple(n for n in unsure if n not in seen), int(e.get("strangers") or 0))
    except (KeyError, TypeError, ValueError) as err:
        raise BadReply(f"unusable JSON: {err!r}") from err
    return out


def flag_shot(cast: set[str], answer: Answer) -> Flags:
    if answer.refused:
        return Flags((), (), ())
    return Flags(wrong=tuple(sorted(cast - set(answer.seen) - set(answer.unsure))),
                 missing=tuple(sorted(set(answer.seen) - cast)),
                 unsure=tuple(sorted(cast & set(answer.unsure))))


def pick_sample(cast: dict[int, set[str]], n: int, seed: int) -> tuple[list[int], list[int]]:
    """(even, topup): shots to check. `cast` holds every shot of the film, empty sets included.

    `even` is half the sample, one random shot from each of n/2 equal stretches of the film, so its
    rates stand for the whole film. `topup` then adds shots of whichever character has the fewest
    sampled shots, so minor characters (where 0052 found the wrong names) are covered too.
    """
    rng = random.Random(seed)
    shots = sorted(cast)
    if n >= len(shots):
        return shots, []
    bins = max(1, n // 2)
    even = [rng.choice(shots[k * len(shots) // bins:(k + 1) * len(shots) // bins]) for k in range(bins)]
    taken = set(even)
    left = {name: [s for s in shots if name in cast[s] and s not in taken]
            for name in sorted(set().union(*cast.values()))}
    for pool in left.values():
        rng.shuffle(pool)
    count = Counter(name for s in even for name in cast[s])
    topup: list[int] = []
    while len(topup) < n - bins:
        for name in left:
            left[name] = [s for s in left[name] if s not in taken]
        open_names = [name for name in left if left[name]]
        if not open_names:
            break
        shot = left[min(open_names, key=lambda name: (count[name], name))].pop()
        taken.add(shot)
        topup.append(shot)
        count.update(cast[shot])
    return even, sorted(topup)


# -- the model call -----------------------------------------------------------------------------

def build_message(characters: list[dict], named: bool, frames: dict[int, list[str]]) -> dict:
    """The one user message: registry, then each shot's number and frames. Nothing else."""
    content: list[dict] = [{"type": "text", "text": "Registry:\n" + registry_text(characters, named)}]
    for shot, paths in frames.items():
        content.append({"type": "text", "text": f"Shot {shot} ({len(paths)} frames):"})
        for p in paths:
            with open(p, "rb") as f:
                data = base64.b64encode(f.read()).decode()
            content.append({"type": "image",
                            "source": {"type": "base64", "media_type": "image/jpeg", "data": data}})
    return {"type": "user", "message": {"role": "user", "content": content}}


def call_claude(message: dict, system_prompt: str | None = None) -> tuple[str, dict]:
    """One `claude -p` call -> (reply text, modelUsage). The check's own prompt unless one is given."""
    text, usage, _ = call_claude_limits(message, system_prompt)
    return text, usage


def refuse_paid(events: list[dict]) -> None:
    """CallFailed unless the call's own events show it was the plan's: no API key, no paid overage."""
    keys = {e["apiKeySource"] for e in events if "apiKeySource" in e}
    if keys != {"none"}:
        raise CallFailed(f"not on the subscription: apiKeySource {sorted(keys) or 'not reported'}")
    if any(e.get("rate_limit_info", {}).get("isUsingOverage") for e in events):
        raise CallFailed("the plan's limit is used up and calls are billed as extra usage")


def call_claude_limits(message: dict, system_prompt: str | None = None) -> tuple[str, dict, dict]:
    """`call_claude`, plus the plan's usage windows after the call ({} if not reported).

    Blind by construction: no tools, no settings, no MCP servers, and an empty working directory, so
    neither the repo's labels nor its CLAUDE.md can reach the model. API keys are dropped so the call
    can only use the subscription, and `refuse_paid` stops the run if it ever does not.
    """
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("ANTHROPIC_", "CLAUDE")) or k in ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN")}
    cmd = ["claude", "-p", "--model", MODEL, "--effort", EFFORT, "--tools", "", "--setting-sources", "",
           "--strict-mcp-config", "--no-session-persistence", "--system-prompt", system_prompt or SYSTEM_PROMPT,
           "--input-format", "stream-json", "--output-format", "stream-json", "--verbose"]
    with tempfile.TemporaryDirectory(prefix="cast_check_") as cwd:
        try:
            done = subprocess.run(cmd, input=json.dumps(message) + "\n", capture_output=True, text=True,
                                  cwd=cwd, env=env, timeout=CALL_TIMEOUT_S)
        except subprocess.TimeoutExpired as err:
            raise CallFailed(f"no reply in {CALL_TIMEOUT_S} s") from err
    events = [json.loads(line) for line in done.stdout.splitlines() if line.startswith('{"')]
    result = next((e for e in events if e.get("type") == "result"), None)
    if result is None:
        raise CallFailed(f"exit {done.returncode}, no result: {(done.stderr or done.stdout)[-400:]}")
    if result.get("is_error") and result.get("stop_reason") != "refusal":
        raise CallFailed(str(result.get("result") or result)[:400])
    refuse_paid(events)
    usage = result.get("modelUsage") or {}
    if MODEL not in usage:
        raise CallFailed(f"asked for {MODEL}, modelUsage says {sorted(usage)}")
    limits = [e["rate_limit_info"] for e in events if "rate_limit_info" in e]
    return result.get("result") or "", usage, limits[-1].get("unifiedWindows", {}) if limits else {}


def ask_batch(characters: list[dict], named: bool,
              frames: dict[int, list[str]]) -> tuple[dict[int, Answer], list[dict]]:
    """Answers for every shot in `frames`, plus one record per call.

    Shots a reply leaves out or garbles are asked again one by one; a shot that still has no usable
    answer alone is refused, so every shot asked about ends with exactly one Answer.
    """
    names = [c["name"] for c in characters]
    calls = []

    def once(part):
        text, usage = call_claude(build_message(characters, named, part))
        try:
            got, error = parse_reply(text, names, list(part)), None
        except BadReply as err:
            got, error = {}, str(err)
        calls.append({"shots": list(part), "models": usage, "error": error, "reply": text})
        return got

    answers = once(frames)
    for shot in [s for s in frames if s not in answers]:
        answers[shot] = once({shot: frames[shot]}).get(shot, Answer(refused=True))
    return answers, calls


# -- the answers file ---------------------------------------------------------------------------

def run_key(characters: list[dict], named: bool) -> dict:
    """What makes two runs' answers comparable; a file with another key is never added to."""
    text = registry_text(characters, named) + "\n" + ",".join(c["name"] for c in characters)
    return {"model": MODEL, "effort": EFFORT, "arm": "named" if named else "anonymous",
            "prompt_version": PROMPT_VERSION, "frames_per_shot": FRAMES_PER_SHOT,
            "registry": hashlib.sha256(text.encode()).hexdigest()[:16]}


def load_answers(path: str) -> dict[int, Answer]:
    with open(path) as f:
        data = json.load(f)
    return {int(s): Answer(tuple(a["seen"]), tuple(a["unsure"]), a["strangers"], a["refused"])
            for s, a in data["answers"].items()}


def ask_shots(encode_dir: str, characters: list[dict], shots: list[int], path: str,
              named: bool = True, workers: int = 4) -> dict[int, Answer]:
    """Ask about every shot not already in the answers file at `path`, saving after each batch."""
    log = {"key": run_key(characters, named), "observed_models": {}, "no_frames": [], "calls": [], "answers": {}}
    if os.path.exists(path):
        with open(path) as f:
            old = json.load(f)
        if old["key"] != log["key"]:
            raise SystemExit(f"{path} is from a different run ({old['key']}); use another --out")
        log = old
    with open(os.path.join(encode_dir, "manifest.json")) as f:
        scenes = {s["index"]: s for s in json.load(f)["scenes"]}
    todo = {s: shot_keyframes(encode_dir, scenes, s, FRAMES_PER_SHOT)
            for s in sorted(set(shots)) if str(s) not in log["answers"]}
    log["no_frames"] = sorted(set(log["no_frames"]) | {s for s, paths in todo.items() if not paths})
    todo = {s: paths for s, paths in todo.items() if paths}
    order = list(todo)
    batches = [{s: todo[s] for s in order[i:i + BATCH]} for i in range(0, len(order), BATCH)]

    def save():
        manifest.write_json_atomic(path, log)

    save()
    pool = ThreadPoolExecutor(workers)
    try:
        futures = [pool.submit(ask_batch, characters, named, b) for b in batches]
        for n, fut in enumerate(as_completed(futures), 1):
            answers, calls = fut.result()
            log["calls"] += calls
            for c in calls:
                for m, u in c["models"].items():
                    seen = log["observed_models"].setdefault(m, {"calls": 0, "output_tokens": 0})
                    seen["calls"] += 1
                    seen["output_tokens"] += u.get("outputTokens", 0)
            log["answers"].update({str(s): asdict(a) for s, a in answers.items()})
            save()
            print(f"  batch {n}/{len(batches)}: {len(log['answers'])} shots answered", flush=True)
    except CallFailed as err:
        raise SystemExit(f"stopped: {err}\nAnswers so far are in {path}; run the same command to resume.") from err
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
    return load_answers(path)


# -- report -------------------------------------------------------------------------------------

def report(cast: dict[int, set[str]], answers: dict[int, Answer], even: list[int], topup: list[int],
           log: dict) -> str:
    flags = {s: flag_shot(cast[s], a) for s, a in sorted(answers.items()) if not a.refused}
    asked = set(even) | set(topup)
    refused = sorted(s for s, a in answers.items() if a.refused)

    def share(k, n):
        return f"{k}/{n} ({k / n:.0%})" if n else "0/0"

    def totals(shots):
        rows = [flags[s] for s in shots if s in flags]
        entries = sum(len(cast[s]) for s in shots if s in flags)
        return (f"| {len(rows)} | {share(sum(bool(r.wrong) for r in rows), len(rows))} | "
                f"{share(sum(len(r.wrong) for r in rows), entries)} | "
                f"{share(sum(bool(r.missing) for r in rows), len(rows))} | "
                f"{sum(len(r.missing) for r in rows)} | {sum(len(r.unsure) for r in rows)} |")

    models = ", ".join(f"{m} ({u['calls']} calls)" for m, u in log["observed_models"].items())
    out = ["# Visual cast check", "",
           "Flags only (ADR 0011): never edit a cast list from this. A flag is the model disagreeing, not",
           "proof; how often it is right is in docs/research/0056-opus-visual-cast-check/README.md.", "",
           f"Observed model: {models}. Arm: {log['key']['arm']}. Shots asked: {len(asked)}; "
           f"refused: {len(refused)} {refused or ''}; "
           f"no keyframes: {len(log['no_frames'])} {log['no_frames'] or ''}.", "",
           "| sample | shots | shots with a wrong name | wrong cast entries | shots missing a name | missing names "
           "| cast entries it was unsure of |", "|---|---|---|---|---|---|---|",
           "| even (stands for the film) " + totals(even),
           "| top-up (extra shots of rarer characters) " + totals(topup), "",
           "## Per character", "", "| character | cast in sample | flagged wrong | unsure | flagged missing |",
           "|---|---|---|---|---|"]
    per = {k: Counter(n for f in flags.values() for n in getattr(f, k)) for k in ("wrong", "missing", "unsure")}
    listed = Counter(n for s in flags for n in cast[s])
    worst_first = sorted(set(listed) | set(per["missing"]), key=lambda n: (-per["wrong"][n], -per["missing"][n], n))
    for name in worst_first:
        cells = (name, listed[name], per["wrong"][name], per["unsure"][name], per["missing"][name])
        out.append("| " + " | ".join(map(str, cells)) + " |")
    out += ["", "## Flagged shots", "", "| shot | wrong | missing | cast list | seen |", "|---|---|---|---|---|"]
    for s, f in flags.items():
        if f.wrong or f.missing:
            cells = (f.wrong, f.missing, sorted(cast[s]), answers[s].seen)
            out.append(f"| {s} | " + " | ".join(", ".join(c) or "-" for c in cells) + " |")
    return "\n".join(out) + "\n"


def film_cast(encode_dir: str, characters: list[dict]) -> dict[int, set[str]]:
    """Every shot of the encode -> the names its cast list holds."""
    shots = [s["index"] for s in manifest.load_shots(encode_dir)[0]]
    by_shot = build_character_shot_map({"characters": characters})
    return {s: set(by_shot.get(s, [])) for s in shots}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("encode_dir")
    ap.add_argument("--out", required=True, help="report directory (not inside ENCODE_DIR)")
    ap.add_argument("--sample", type=int, default=200)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    enc, out = os.path.realpath(a.encode_dir), os.path.realpath(a.out)
    if os.path.commonpath([enc, out]) == enc:
        ap.error("--out must be outside ENCODE_DIR: the check never writes to an encode")
    with open(manifest.characters_path(enc)) as f:
        characters = json.load(f)["characters"]
    cast = film_cast(enc, characters)
    even, topup = pick_sample(cast, a.sample, a.seed)
    os.makedirs(out, exist_ok=True)
    answers_path = os.path.join(out, "answers.json")
    answers = ask_shots(enc, characters, even + topup, answers_path, workers=a.workers)
    wanted = set(even) | set(topup)
    with open(answers_path) as f:
        text = report(cast, {s: x for s, x in answers.items() if s in wanted}, even, topup, json.load(f))
    with manifest.writing(os.path.join(out, "report.md")) as part, open(part, "w") as f:
        f.write(text)
    print(f"wrote {os.path.join(out, 'report.md')}")


if __name__ == "__main__":
    main()
