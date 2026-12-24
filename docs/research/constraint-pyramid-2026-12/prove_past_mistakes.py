"""Run tools/rules_check.py on the real code that had each past mistake.

    python3 docs/research/constraint-pyramid-2026-12/prove_past_mistakes.py

For each case the rule must fire on the code with the mistake and stay quiet on the code that
fixed it. Reads old trees out of git, so it needs the full history. Exit 1 if any case fails.
"""

import os
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(REPO, "tools"))
import rules_check  # noqa: E402

NOW = "the working tree"
BEFORE_THIS_CHECK = "b756f41"

# (rule, mistake, ref with it, ref that fixed it, path, "what in scope")
CASES = [
    ("reuse", "stage 4 re-run, old voice picks kept", "d0a7102~1", "d0a7102",
     "speaker_voices.py", "text_path in run_voices"),
    ("reuse", "identity blocks reused by name", "17aebfc~1", "17aebfc",
     "encode_stages.py", "log_path in run_identity"),
    ("reuse", "costume lines reused by name", "17aebfc~1", "17aebfc",
     "encode_stages.py", "log_path in run_costumes"),
    ("reuse", "cast log resumed against another registry", "bd629e5~1", "bd629e5",
     "encode.py", "log_path in run_cast"),
    ("reuse", "old speech adopted (0064 bug 5)", "b756f41~1", "b756f41",
     "decode.py", "expected_path in run_speech"),
    ("cut-off", "half a progress file blocked every resume (0030)", "212e651~1", "212e651",
     "decode.py", "progress_path in run_decode"),
    ("cut-off", "cut-off clip taken as finished (0064 bug 6)","b756f41~1", "b756f41",
     "strategies_video.py", "clip_path in RunPodWanStrategy._attempt_one_clip"),
    ("cut-off", "stitch stopped half way (0064 bug 10)", "b756f41~1", "b756f41",
     "stitch.py", "out in extract_native_audio"),
    ("cut-off", "stitch stopped half way (0064 bug 10)", "b756f41~1", "b756f41",
     "stitch.py", "adjusted_path in _retime_clip"),
    ("lost-output", "silent film with exit 0 (0064 bug 11)", "b756f41~1", "b756f41",
     "stitch.py", "except RuntimeError in _mux_audio"),
    ("dropped-outcome", "failed audio pass exits 0 (live until this check)", BEFORE_THIS_CHECK, NOW,
     "tools/gen_segments.py", "run_audio in stage_audio"),
    ("dropped-outcome", "failed audio pass exits 0 (live until this check)", BEFORE_THIS_CHECK, NOW,
     "tools/run_local_audio.py", "run_audio in main"),
    ("unchecked-run", "ffmpeg failures ignored", "d506278~1", "d506278",
     "stitch.py", "subprocess.run in _mux_audio"),
    ("own-client", "Gemini client the spend cap never saw", "b8d05cd~1", "b8d05cd",
     "eval.py", "genai.Client in compare_all"),
]

# No past commit holds these exactly, so the mistake is put into today's code:
# (rule, mistake, path, "what in scope", old text, new text)
PLANTED = [
    ("dropped-outcome", "0047 G5 fix undone in main()", "decode.py", "run_audio in main",
     "outcome = run_audio(args, audio_strategy)", "run_audio(args, audio_strategy)"),
    ("paid-call", "a new paid call (no past incident)", "eval.py", "fal_client.subscribe in planted",
     "", "\n\ndef planted():\n    fal_client.subscribe('model', {})\n"),
]


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", REPO, *args], capture_output=True, text=True, check=True).stdout


def files_at(ref: str) -> dict[str, str]:
    if ref == NOW:
        return rules_check.sources(REPO)
    return {path: git("show", f"{ref}:{path}") for path in git("ls-tree", "-r", "--name-only", ref).splitlines()
            if path.endswith(".py") and not path.startswith(rules_check.OUT_OF_SCOPE)}


def fires(problems: list[str], rule: str, path: str, site: str) -> bool:
    return any(line.startswith(f"{path}:") and f"[{rule}] {site}" in line for line in problems)


def main() -> int:
    judged: dict[str, list[str]] = {}

    def at(ref: str) -> list[str]:
        if ref not in judged:
            judged[ref] = rules_check.judge(files_at(ref))
        return judged[ref]

    failed = 0
    for rule, mistake, bad, good, path, site in CASES:
        ok = fires(at(bad), rule, path, site) and not fires(at(good), rule, path, site)
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {rule:<16} fires on {bad}, quiet on {good}: {path} {site} ({mistake})")

    today = rules_check.sources(REPO)
    for rule, mistake, path, site, old, new in PLANTED:
        planted = {**today, path: today[path].replace(old, new, 1) if old else today[path] + new}
        ok = fires(rules_check.judge(planted), rule, path, site) and not fires(at(NOW), rule, path, site)
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {rule:<16} fires on a plant, quiet on {NOW}: {path} {site} ({mistake})")

    fixed_now = [line for line in at(BEFORE_THIS_CHECK) if not line.startswith("tools/rules_check.py:")]
    print(f"\nOn {BEFORE_THIS_CHECK} (before this check) it reports {len(fixed_now)} sites that are now fixed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
