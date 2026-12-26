"""$0 go/no-go machine checks for the SW4 full run (research 0048). Read-only.

Run on budgie from the lossy checkout the run will use:

    uv run python docs/research/0048-sw4-dress-rehearsal/check_ready.py ~/lossy-runs/star_wars_iv_v11

It passes only on the run the launch block names: `LAUNCH_INPUTS` pins the files by sha256.

`--before-speech` is for the pass before `decode.py --speech` is paid for: lines with no clip yet
only WARN, everything else still FAILs (so a run dir with no voice_map.json stops there).

The run dir is research 0050's automated encode output (ADR 0011: no manual tweaks). The
render is native 1280x704 (two-stage LTX-2.5, no --ltx-one-stage, no --scale at the stitch).

Run it under `op run --env-file .env.sw4.tpl --` (`--env-template` names another file) so the keys in
that template are set. No network call except `git fetch` (skipped with --no-fetch), no pod, no paid model, no write.
Prints one PASS/FAIL/WARN line per check and exits 1 if any check FAILs.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, REPO)

import faces  # noqa: E402
import manifest  # noqa: E402
import pod_ssh  # noqa: E402

# ADR 0011: the decoder reads only what the encode wrote. These files are hand-made and must
# not be in a run dir (speech_overrides: hand rewordings; scenes.json: hand-picked stitch cuts).
HAND_MADE = ("speech_overrides.json", "scenes.json")
FINGERPRINT = "fa5351e7cfe9"   # the shot list, split dialog (20 Dec): v7, v10 and v11 all have it
SHOTS, CLIPS = 2070, 2687
# sha256 of what tells the encodes apart: the launch run is sw4_v11 (research 0065, style line of 26 Dec).
LAUNCH_INPUTS = {
    # cast and identity blocks
    "characters.json": "c40c208ce8926f9dda88aff6e8a8a7f29a8b30e379887937534ea40c59d9552e",
    # costume lines
    "costumes.json": "8a14bfc59da142637a61c94bbeeb314b17f7912cc1dc6db2b1c15b959446d48c",
    # shot prompts and style line
    "shots.json": "7d3aa7c1578b146e6417bd4e76189997703347ac575552545c51d57076061b3b",
    # who says each line
    "speakers.json": "9e175d2e56d5828be650321ce0e4f043a15b5a20ae66fd8527a49fa4408384b2",
    # their voices
    "voice_map.json": "03c7add874a104a13afc7ed56a083bc3652d8bf204c0631bbea684bab192b56e",
}
MIN_FREE_GB = 30

# The env keys the SW4 path reads (README, "Secrets"): RUNPOD_API_KEY for the pod, its keyframes and
# capped_run's balance; FAL_KEY for `decode.py --speech`. GEMINI_API_KEY, HF_TOKEN, TMDB_API_KEY and
# REPLICATE_API_TOKEN are not read by it. Each key is checked against the template it is loaded from.
SW4_KEYS = ("RUNPOD_API_KEY", "FAL_KEY")
DEFAULT_TEMPLATE = os.path.join(REPO, ".env.sw4.tpl")

results: list[tuple[str, str, str]] = []


def read_template(path: str) -> dict[str, str]:
    """`KEY=op://...` lines of an env template, as {KEY: ref}. Values are references, never secrets."""
    refs: dict[str, str] = {}
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, ref = line.partition("=")
                refs[key.strip()] = ref.strip()
    return refs


def check(name: str, ok: bool | None, detail: str) -> None:
    results.append(("PASS" if ok else "WARN" if ok is None else "FAIL", name, detail))


CHECKOUT = REPO   # --checkout overrides: the git checks only, e.g. when this script runs from a copy


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", CHECKOUT, *args], capture_output=True, text=True, check=False).stdout.strip()


def load_json(path: str):
    with open(path) as f:
        return json.load(f)


def by_name(data: dict) -> dict:
    chars = data.get("characters", data)
    return {c["name"]: c for c in chars} if isinstance(chars, list) else chars


def registry_status(chars: dict) -> tuple[bool, str]:
    """Whether the registry is the encode's own: `identity`'s design flags, no hand flag (ADR 0011).

    An entry with no shots is never drawn (no identity block, sheet or costume line), and
    `identity` has no frame to read it from, so it says `no_frames` and writes no flag. That is fine.
    A drawn entry needs its flag.
    """
    undrawn = {n for n, c in chars.items()
               if not c.get("shots") and c.get("identity_basis") == "no_frames" and "design" not in c}
    hand = [n for n, c in chars.items()
            if "keep_name" in c or not (isinstance(c.get("design"), bool) or n in undrawn)]
    return (not hand, f"{len(chars)} characters, {sum(c.get('design') is True for c in chars.values())} design, "
            f"{len(undrawn)} with no shots (never drawn); hand-set or unflagged: {hand or 'none'}")


def sha256_of(path: str) -> str | None:
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


def inputs_status(paths: dict[str, str], pins: dict[str, str]) -> tuple[bool, str]:
    """Whether the files the run reads are the ones the launch block was written for.

    The fingerprint only covers the shot list, so encodes of the same film with another cast,
    other prompts or other speakers share it. The checksum is what
    `shasum -a 256 <the files, by name> | shasum -a 256` prints.
    """
    have = {name: sha256_of(paths[name]) for name in pins}
    wrong = [f"{name} is {(have[name] or 'missing')[:12]}"
             for name in sorted(pins) if have[name] != pins[name]]
    if wrong:
        return False, f"not the launch run's: {', '.join(wrong)}"
    listing = "".join(f"{have[name]}  {name}\n" for name in sorted(pins))
    return True, f"{len(pins)} files match; checksum {hashlib.sha256(listing.encode()).hexdigest()}"


def voice_status(voice_map: dict, speakers: dict) -> tuple[bool | None, str]:
    """Whether `decode.py --speech` would cast the film, not read it all in one voice.

    It falls back to the single `--speech-voice` for any speaker it cannot look up, so a missing
    or all-null voice_map.json (or no speakers.json) is a FAIL. A few unmapped speakers only WARN.
    A speaker mapped to null is a silent design and is fine.
    """
    if not any(speakers.values()):
        return False, "speakers.json is missing or names nobody: every line would use the fallback voice"
    if not any(voice_map.values()):
        return False, ("voice_map.json is missing or casts nobody: every line would use the fallback "
                       "voice (make it with `voice_casting.py`, on a machine with Gemini access)")
    unvoiced = sorted({c for c in speakers.values() if c and c not in voice_map})
    n_unvoiced = sum(1 for c in speakers.values() if c in unvoiced)
    return (not unvoiced or None,
            f"{len(voice_map)} voices; {n_unvoiced} lines by {unvoiced or 'nobody'} use the fallback voice")


def speech_status(dialog: list[dict], progress: dict, before_speech: bool) -> tuple[bool | None, str]:
    """Whether every dialog line has a speech clip, or never can.

    A line the TTS provider's content filter refused stays silent: ADR 0011 bans rewording it, so
    it only WARNs. Any other line with no clip FAILs, or WARNs with `before_speech`.
    """
    done = set(progress["completed"])
    refused = set(progress.get("rejected", [])) - done
    missing = [i for i in range(len(dialog)) if i not in done and i not in refused]
    chars_left = sum(len(dialog[i]["text"]) for i in missing)
    ok = (None if before_speech else False) if missing else (None if refused else True)
    return ok, (f"{len(done)}/{len(dialog)} done; {len(refused)} refused by the content filter (silent); "
                f"{len(missing)} left, {chars_left} chars (~${chars_left * 0.05 / 1000:.2f} fal ElevenLabs); "
                f"progress fingerprint {progress.get('encode_fingerprint')}")


def plan_covers_film(plan: list[str]) -> bool:
    """Whether the dry run's totals cover the whole film, on a first launch or a resume.

    The dry run counts only the clips still to render, so CLIPS is expected only while no shot
    is done; a resume must still have every shot in scope.
    """
    for line in plan:
        m = re.search(r"(\d+) shots in scope, (\d+) already done, \d+ to generate as (\d+) clips", line)
        if m:
            shots, done, clips = map(int, m.groups())
            return shots == SHOTS and (done > 0 or clips == CLIPS)
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("--before-speech", action="store_true",
                    help="speech not generated yet: lines with no clip WARN instead of FAIL")
    ap.add_argument("--no-fetch", action="store_true")
    ap.add_argument("--env-template", default=DEFAULT_TEMPLATE,
                    help="env template the run's keys come from (default .env.sw4.tpl); its keys are "
                         "the ones checked to be set in the environment")
    ap.add_argument("--checkout", default=REPO, help="lossy checkout the run launches from (git checks)")
    ap.add_argument("--costume-file", default=None,
                    help="the run's --costume-file (default RUN_DIR/costumes.json, research 0049)")
    a = ap.parse_args()
    run = os.path.abspath(os.path.expanduser(a.run_dir))
    costumes = os.path.abspath(os.path.expanduser(a.costume_file or os.path.join(run, "costumes.json")))
    global CHECKOUT
    CHECKOUT = os.path.abspath(os.path.expanduser(a.checkout))

    # 1. code: the checkout the run uses is main's tip
    if not a.no_fetch:
        subprocess.run(["git", "-C", CHECKOUT, "fetch", "-q", "origin"], capture_output=True, check=False)
    behind = git("rev-list", "--count", "HEAD..origin/main")
    dirty = git("status", "--porcelain", "--untracked-files=no")
    check("checkout at origin/main", behind == "0" and not dirty,
          f"{git('rev-parse', '--short', 'HEAD')}, {behind} behind origin/main, "
          f"{'dirty' if dirty else 'clean'}")
    check("checkout is not a job worktree", "/workspaces/" not in CHECKOUT,
          f"{CHECKOUT} (Manager reaps processes whose cwd is under a removed job worktree)")

    # 2. encode inputs
    shots, dialog = manifest.load_shots(run)
    fp = manifest.encode_fingerprint(run)
    check("shots.json", len(shots) == SHOTS and fp == FINGERPRINT,
          f"{len(shots)} shots, {len(dialog)} dialog lines, fingerprint {fp}")
    check("registry is encode-made (design flags from `encode.py identity`, no keep_name; ADR 0011)",
          *registry_status(by_name(load_json(manifest.characters_path(run)))))
    paths = {"characters.json": manifest.characters_path(run), "costumes.json": costumes,
             "shots.json": manifest.shots_path(run), "speakers.json": manifest.speakers_path(run),
             "voice_map.json": manifest.voice_map_path(run)}
    check("cast, prompts and speakers are the launch run's inputs", *inputs_status(paths, LAUNCH_INPUTS))
    present = [f for f in HAND_MADE if os.path.exists(os.path.join(run, f))]
    check("no hand-made input in the run dir", not present, f"found: {present or 'none'}")
    style = manifest.load_style_prefix(run)
    check("style line from the encode (shots.json style_prefix)", bool(style), style or "missing")

    # 3. speech: a cast voice map, and every dialog line voiced before the stitch
    sp_path = manifest.speech_progress_path(run)
    sp = load_json(sp_path) if os.path.exists(sp_path) else {"completed": [], "encode_fingerprint": None}
    check("speech covers every dialog line", *speech_status(dialog, sp, a.before_speech))
    check("every attributed speaker has a voice",
          *voice_status(manifest.load_voice_map(run), manifest.load_speakers(run)))

    # 4. keyframe-phase inputs, checked as prepare() checks them
    try:
        faces.FaceIdentity.from_env().preflight()
        check("face models (LOSSY_FACE_MODELS)", True, os.environ.get(faces.MODELS_ENV, "<unset>"))
    except faces.FaceModelsMissing as e:
        check("face models (LOSSY_FACE_MODELS)", False, str(e))
    try:
        ident = pod_ssh.resolve_ssh_identity()
        check("pod ssh key", True, f"{ident.private_path} {ident.fingerprint}")
    except (pod_ssh.SshKeyError, OSError) as e:
        check("pod ssh key", False, str(e))
    template = os.path.abspath(os.path.expanduser(a.env_template))
    try:
        refs = read_template(template)
    except OSError as e:
        refs = None
        check("env template", False, str(e))
    if refs is not None:
        absent, extra = [k for k in SW4_KEYS if k not in refs], sorted(set(refs) - set(SW4_KEYS))
        check("env template lists the keys SW4 reads", not absent and (not extra or None),
              f"{os.path.basename(template)}: {sorted(refs)}"
              + (f"; missing {absent}" if absent else "")
              + (f"; not read by SW4: {extra} (wider than the run needs)" if extra else ""))
        for k in refs:
            check(f"{k} in env", bool(os.environ.get(k)) or None,
                  "set" if os.environ.get(k) else
                  f"unset here; run under `op run --env-file {os.path.basename(template)} --`")

    # 5. the free decode plan, with the costume lock the launch command passes
    check("costume file", os.path.isfile(costumes), costumes)
    dry = subprocess.run(
        [sys.executable, os.path.join(REPO, "decode.py"), run, "--strategy", "runpod-ltx25-keyframe",
         "--keyframe-generator", "pod", "--costume-file", costumes, "--dry-run"],
        capture_output=True, text=True, cwd=REPO, check=False)
    plan = [ln.strip() for ln in dry.stdout.splitlines()
            if "keyframe shots" in ln or "to generate as" in ln or "Pod klein" in ln
            or "Costume lines:" in ln]
    check("keyframe dry-run (native 1280x704)", dry.returncode == 0 and plan_covers_film(plan)
          and any("Costume lines:" in ln for ln in plan) and not any("640x352" in ln for ln in plan),
          f"rc {dry.returncode}; " + " | ".join(ln.split(". First,")[0] for ln in plan) if plan
          else dry.stderr[-300:])

    # 6. machine state
    free_gb = shutil.disk_usage(run).free / 1e9
    check("disk free", free_gb >= MIN_FREE_GB, f"{free_gb:.0f} GB free (need ~{MIN_FREE_GB})")
    busy = subprocess.run(
        ["pgrep", "-af", "tools/capped_run.py"], capture_output=True, text=True, check=False
    ).stdout.strip()
    check("no other capped_run (balance is account-wide)", not busy, busy or "none")
    journal = os.path.join(run, "runpod_journal")
    check("no pod journal claims left", not os.path.isdir(journal) or not os.listdir(journal),
          journal if os.path.isdir(journal) else "no journal yet")

    width = max(len(n) for _, n, _ in results)
    for verdict, name, detail in results:
        print(f"{verdict:4}  {name:<{width}}  {detail}")
    fails = sum(v == "FAIL" for v, _, _ in results)
    print(f"\n{fails} FAIL, {sum(v == 'WARN' for v, _, _ in results)} WARN, "
          f"{sum(v == 'PASS' for v, _, _ in results)} PASS")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
