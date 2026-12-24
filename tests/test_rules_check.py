"""The four repeated mistakes (tools/rules_check.py) and the shared writer that avoids one of them.

The snippets are cut down from the code that had each mistake;
docs/research/constraint-pyramid-2026-12/prove_past_mistakes.py runs the check on the real commits.
"""

import os
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

import manifest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
import rules_check  # noqa: E402

# (rule, code with the mistake, the same job done right)
MISTAKES = {
    "speech adopted because its file is there": ("reuse", """
        def run_speech(run, lines):
            for i, line in enumerate(lines):
                expected_path = clip(i)
                if os.path.exists(expected_path):
                    run.complete(i)
                    continue
                speak(line, expected_path)
        """, """
        def run_speech(run, lines):
            for i, line in enumerate(lines):
                if run.made_from(i) == (line.voice, line.text):
                    continue
                speak(line, clip(i))
        """),
    "a text pick kept from an earlier run": ("reuse", """
        def run_voices(picks):
            for name, source in picks:
                text_path = pick_path(name)
                if not os.path.exists(text_path):
                    with manifest.writing(text_path) as part:
                        shutil.copyfile(source, part)
        """, """
        def run_voices(picks):
            for name, source in picks:
                with manifest.writing(pick_path(name)) as part:
                    shutil.copyfile(source, part)
        """),
    "a log resumed by name through a loader": ("reuse", """
        def load_log(path):
            return json.load(open(path)) if os.path.exists(path) else {}
        def run_identity(out):
            log_path = os.path.join(out, "log.json")
            done = load_log(log_path)
            manifest.write_json_atomic(log_path, done)
        """, """
        def run_identity(out):
            manifest.write_json_atomic(os.path.join(out, "log.json"), {})
        """),
    "clips on disk adopted": ("reuse", """
        def run_decode(clips_dir):
            return manifest.existing_clip_parts(clips_dir, 0)
        """, """
        def run_decode(progress):
            return progress.clips(0)
        """),
    "a download straight into the clip's name": ("cut-off", """
        def generate(url, clip_path):
            with open(clip_path, "wb") as f:
                f.write(fetch(url))
        """, """
        def generate(url, clip_path):
            with manifest.writing(clip_path) as part, open(part, "wb") as f:
                f.write(fetch(url))
        """),
    "ffmpeg straight into the adjusted name": ("cut-off", """
        def retime(clip, adjusted_path):
            _run_ffmpeg(["ffmpeg", "-y", "-i", clip, adjusted_path], "retime")
        """, """
        def retime(clip, adjusted_path):
            _ffmpeg_to(["ffmpeg", "-y", "-i", clip, adjusted_path], "retime")
        """),
    "a silent film after the sound failed": ("lost-output", """
        def mux(video, out):
            try:
                _ffmpeg_to(["ffmpeg", "-i", video, out], "mux")
            except RuntimeError as e:
                print(f"Warning: audio mux failed: {e}")
        """, """
        def mux(video, out):
            try:
                _ffmpeg_to(["ffmpeg", "-i", video, out], "mux")
            except RuntimeError as e:
                print(f"audio mux failed: {e}")
                raise
        """),
    "a failed pass that exits 0": ("dropped-outcome", """
        def run_audio(args) -> DecodeOutcome:
            return DecodeOutcome([1], True)
        def main(args):
            run_audio(args)
        """, """
        def run_audio(args) -> DecodeOutcome:
            return DecodeOutcome([1], True)
        def main(args):
            sys.exit(run_audio(args).exit_code)
        """),
    "an ffmpeg failure ignored": ("unchecked-run", """
        def mux(cmd):
            subprocess.run(cmd, capture_output=True)
        """, """
        def mux(cmd):
            subprocess.run(cmd, capture_output=True, check=True)
        """),
    "a Gemini client the cap never sees": ("own-client", """
        def compare(key):
            return genai.Client(api_key=key)
        """, """
        def compare():
            return config.gemini_client()
        """),
    "an unlisted paid call": ("paid-call", """
        def draw(prompt):
            return fal_client.subscribe("model", {"prompt": prompt})
        """, """
        def draw(strategy, prompt):
            return strategy.draw(prompt)
        """),
}


def judge(source: str, kept=None, keyed=None) -> list[str]:
    return rules_check.judge({"x.py": textwrap.dedent(source)}, kept=kept or {}, keyed=keyed or {})


@pytest.mark.parametrize("rule, mistake, fixed", MISTAKES.values(), ids=list(MISTAKES))
def test_the_mistake_fails_and_the_fix_passes(rule, mistake, fixed):
    wrong = judge(mistake)

    assert wrong and all(f"[{rule}]" in line for line in wrong), wrong
    assert judge(fixed) == []


TWO_WRITES = """
def report(path):
    open(path, "w").write("a")
    open(path, "w").write("b")
"""
KEY = ("cut-off", "x.py", "report", "path")


def test_a_kept_finding_passes_but_one_more_of_it_fails():
    assert judge(TWO_WRITES, kept={KEY: (2, "why")}) == []

    [line] = judge(TWO_WRITES, kept={KEY: (1, "why")})
    assert "2 here, 1 kept" in line


def test_a_kept_entry_whose_code_is_gone_fails_so_the_list_only_shrinks():
    [line] = judge("def report(path):\n    pass\n", kept={KEY: (1, "why")})

    assert "lower or remove the entry" in line


def test_a_reuse_that_compares_its_inputs_stops_passing_when_the_comparison_goes():
    keyed = {("x.py", "resume", "path"): ("key_of",)}
    compares = """
    def resume(path, inputs):
        if os.path.exists(path) and saved(path) == key_of(inputs):
            return saved(path)
    """

    assert judge(compares, keyed=keyed) == []
    [line] = judge(compares.replace(" and saved(path) == key_of(inputs)", ""), keyed=keyed)
    assert "no longer calls key_of" in line
    [gone] = judge("def resume():\n    pass\n", keyed=keyed)
    assert "which is gone" in gone


def test_the_check_manager_runs_passes_on_this_tree():
    declared = [line for line in (REPO / ".manager.toml").read_text().splitlines() if line.startswith("check")]
    assert any("tools/rules_check.py" in line for line in declared)

    done = subprocess.run([sys.executable, str(REPO / "tools" / "rules_check.py")], cwd=REPO,
                          capture_output=True, text=True, check=False)

    assert (done.returncode, done.stdout) == (0, "")


def test_a_file_appears_under_its_name_only_once_it_is_whole(tmp_path):
    out = tmp_path / "clip.mp4"

    with pytest.raises(KeyboardInterrupt), manifest.writing(str(out)) as part:
        Path(part).write_bytes(b"half")
        raise KeyboardInterrupt
    assert os.listdir(tmp_path) == []

    with manifest.writing(str(out)) as part:
        assert part.endswith(".mp4"), "ffmpeg and numpy pick a format from the extension"
        Path(part).write_bytes(b"whole")
        assert not out.exists()
    assert out.read_bytes() == b"whole" and os.listdir(tmp_path) == ["clip.mp4"]


def test_a_step_that_wrote_nothing_is_an_error_unless_it_is_allowed_to(tmp_path):
    out = str(tmp_path / "frame.jpg")

    with pytest.raises(FileNotFoundError), manifest.writing(out):
        pass
    with manifest.writing(out, may_write_nothing=True):
        pass
    assert os.listdir(tmp_path) == []


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_a_failed_ffmpeg_leaves_no_output_and_raises(tmp_path):
    out = str(tmp_path / "out.mp4")

    with pytest.raises(RuntimeError):
        manifest.ffmpeg_to(["ffmpeg", "-y", "-i", str(tmp_path / "missing.mp4"), out], "test")

    assert os.listdir(tmp_path) == []
