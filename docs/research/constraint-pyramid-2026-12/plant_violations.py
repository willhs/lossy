"""Prove the guards in research.md: break a rule in a scratch copy and see what fails.

    git archive HEAD | tar -x -C SCRATCH        # tracked files only: no env file, no keys
    cd SCRATCH && uv sync --frozen
    sandbox-exec -p '(version 1)(allow default)(deny network-outbound)(allow network-outbound (remote ip "localhost:*"))(allow network-outbound (remote unix-socket))' \
        .venv/bin/python <this file> SCRATCH

SCRATCH is edited and restored in place, so never point this at a real checkout (it refuses
a directory holding .git). Three parts:

  M  one mutation per claimed guard, run against that guard's test files: FAIL = guard real
  P  every rule with no guard broken at once, then the full suite: green = nothing catches it
  R  reproductions of three pod bugs the audit found (they "pass" while the bug is there)

No pods, no paid calls: RunPod is faked and the sandbox blocks the network.
"""

import os
import signal
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

TIMEOUT_S = 300   # per pytest run; a mutation can make a supervisor test wait forever


class Mutation(NamedTuple):
    id: str
    rule: str
    file: str
    old: str
    new: str
    tests: tuple[str, ...]


CAP = ("test_capped_run", "test_review_0047")
POD = ("test_runpod_pod", "test_pod_review_scenarios")

MUTATIONS = [
    Mutation("M1", "cap fails closed on an unreadable balance", "tools/capped_run.py",
             "if stale > self.max_stale_s:", "if False:", CAP),
    Mutation("M2", "sweep scope must be named", "tools/capped_run.py",
             "if bool(a.output_dir) == a.sweep_account:", "if False:", CAP),
    Mutation("M3", "stop line is under the cap", "tools/capped_run.py",
             "limit = a.cap - reserve", "limit = a.cap * 100", CAP),
    Mutation("M4", "supervisor sweeps on the way out", "tools/capped_run.py",
             "leftover = sweep(scope)", "leftover = []", CAP),
    Mutation("M5", "sweep only this run's pods", "tools/capped_run.py",
             "return [p.id for p in pods if p.id in own.ids or (p.name and p.name in own.names)]",
             "return [p.id for p in pods]", CAP),
    Mutation("M6", "no rent while an abandoned pod is unconfirmed", "runpod_pod.py",
             "unsettled = self._settle_abandoned()", "unsettled = []", POD),
    Mutation("M7", "dead runs' pods settled before renting", "runpod_pod.py",
             "        self.reconcile_journals()\n\n        if self.pod_id is not None:",
             "        if self.pod_id is not None:", POD),
    Mutation("M8", "claim written before create", "runpod_pod.py",
             "self._journal.open_window(self.pod_name, time.time() + LATE_CREATE_GRACE_S)", "pass", POD),
    Mutation("M9", "a timeout is UNKNOWN, never GONE", "runpod_account.py",
             "return Verdict(Presence.UNKNOWN, err)", "return Verdict(Presence.GONE, err)",
             ("test_runpod_account", *POD)),
    Mutation("M10", "forget_pod terminates", "runpod_pod.py",
             "            self._terminate_quietly(pod_id)\n", "            pass\n", POD),
    Mutation("M11", "owned pod ids are append-only", "runpod_pod.py",
             "            self._terminate_quietly(pod_id)\n",
             "            self._terminate_quietly(pod_id)\n            self._owned_pod_ids.discard(pod_id)\n", POD),
    Mutation("M12", "a timed-out ComfyUI job is cancelled", "runpod_pod.py",
             "        self.cancel_job(prompt_id)\n        return None", "        return None",
             ("test_runpod_pod", "test_ltx25", "test_decode")),
    Mutation("M13", "kept pod without a reaper is terminated", "runpod_pod.py",
             "                    keeping = False\n                    self._terminate_guarded()",
             "                    pass", POD),
    Mutation("M14", "exit handler registered", "runpod_pod.py",
             "atexit.register(self._cleanup)", "pass", POD),
    Mutation("M15", "fal keyframe cap", "keyframes.py",
             "if self.spent + price > self.cap_usd:", "if False:", ("test_keyframes", "test_keyframe_anchor")),
    Mutation("M16", "resume refuses a changed encode", "pass_progress.py",
             "                    sys.exit(1)", "                    pass",
             ("test_pass_progress", "test_decode")),
    Mutation("M17", "key check never prints a value", "tools/with_keys.py",
             "{'set' if os.environ.get(name) else 'MISSING'}", "{os.environ.get(name) or 'MISSING'}",
             ("test_with_keys",)),
    Mutation("M18", "no hand-made input file (ADR 0011)",
             "docs/research/0048-sw4-dress-rehearsal/check_ready.py",
             'HAND_MADE = ("speech_overrides.json", "scenes.json")', "HAND_MADE = ()", ("test_sw4_check_ready",)),
]

LAN = ".".join(["192", "168", "0", "1"])   # built from parts so this file holds no address
NEW_FN = "\n\ndef _planted():\n    {}\n"

# (rule, file, old or None to append / create, new)
PLANTS = [
    ("pipeline.py never imports encode/decode", "pipeline.py", None,
     NEW_FN.format("from decode import build_character_shot_map  # noqa")),
    ("RunPodSession is the only creator of pods", "strategies_audio.py", None,
     NEW_FN.format("import runpod\n    runpod.create_pod(name='x', image_name='y', gpu_type_id='z')")),
    ("runpod_account is the only asker", "tools/seam_ratio.py", None,
     NEW_FN.format("import runpod\n    return runpod.get_pods()")),
    ("clip names come from manifest.py", "stitch.py", None,
     NEW_FN.format("idx = 1\n    return f'{idx:04d}.mp4'")),
    ("AGENTS.md under 8192 bytes", ".gent/rules.md", None, "\n" + "padding " * 400 + "\n"),
    ("no LAN addresses in a public repo", "docs/design/key-files.md", None, f"\nHost: {LAN}\n"),
    ("no footage in a public repo", "docs/research/planted/clip.mp4", None, "not really a film"),
    ("env templates hold op:// references only", ".env.tpl",
     "GEMINI_API_KEY=op://", "GEMINI_API_KEY=planted-literal-"),
    ("generated content is ASCII", "manifest.py", None, "\n# caf\u00e9\n"),
    ("docs/philosophy is human-owned", "docs/philosophy/principles.md", None, "\n6. Planted by an agent.\n"),
]

REPRO = '''\
"""Planted by plant_violations.py: each test passes while the bug is present."""
import argparse
import json

import pipeline
from runpod_pod import RunPodSession
from test_runpod_pod import TestNoAbandonedPodStaysLive as Base


def dry_run(out):
    pipeline.run_pipeline(argparse.Namespace(
        video="x.mp4", output=str(out), strategy="runpod-wan", audio_strategy=None, speech_voice=None,
        detector=None, threshold=None, start_index=None, limit=None, skip=None, dry_run=True, scale=None))


class TestRepro(Base):
    def test_reconnect_timeout_throws_away_a_healthy_kept_pod(self, tmp_path, fleet, monkeypatch):
        monkeypatch.setattr(RunPodSession, "arm_self_destruct", lambda self, minutes: True)
        first = self._session(tmp_path, keep_pod=30)
        first.create_pod()
        first.mark_clean_exit()
        first._cleanup()                              # kept alive on purpose
        real_get_pod, calls = fleet.get_pod, []

        def flaky(pod_id):
            calls.append(pod_id)
            if len(calls) == 1:
                raise TimeoutError("API hiccup")
            return real_get_pod(pod_id)

        monkeypatch.setattr(fleet, "get_pod", flaky)
        self._session(tmp_path).ensure_pod()
        assert fleet.events == [("create", "pod-1"), ("terminate", "pod-1"), ("create", "pod-2")]

    def test_pipeline_dry_run_terminates_a_live_pod(self, tmp_path, fleet, monkeypatch):
        state = tmp_path / "runpod_pod.json"
        state.write_text(json.dumps({"pod_id": "pod-1"}))
        fleet.create_pod("lossy-comfyui-other")
        monkeypatch.setattr(pipeline, "print_summary", lambda *a: None)
        dry_run(tmp_path)
        assert fleet.live == {} and not state.exists()

    def test_pipeline_without_a_key_forgets_a_live_pod(self, tmp_path, fleet, monkeypatch):
        state = tmp_path / "runpod_pod.json"
        state.write_text(json.dumps({"pod_id": "pod-1"}))
        fleet.create_pod("lossy-comfyui-other")
        monkeypatch.delenv("RUNPOD_API_KEY")
        monkeypatch.setattr(pipeline, "print_summary", lambda *a: None)
        dry_run(tmp_path)
        assert list(fleet.live) == ["pod-1"] and not state.exists()
'''


def pytest(scratch: Path, *targets: str, stop: bool = True) -> tuple[int, str]:
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *(["-x"] if stop else []), *targets]
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    p = subprocess.Popen(cmd, cwd=scratch, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, start_new_session=True)
    try:
        out, err = p.communicate(timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        p.communicate()
        return 124, f"HUNG: tests still running after {TIMEOUT_S}s"
    r = subprocess.CompletedProcess(cmd, p.returncode, out, err)
    lines = r.stdout.strip().splitlines()
    failed = [ln for ln in lines if ln.startswith(("FAILED", "ERROR"))]
    return r.returncode, "; ".join([*failed[:2], lines[-1] if lines else r.stderr[-300:]])


def files(names: tuple[str, ...]) -> list[str]:
    return [f"tests/{n}.py" for n in names]


def main() -> int:
    scratch = Path(sys.argv[1]).resolve()
    if (scratch / ".git").exists():
        sys.exit("refusing to mutate a git checkout: give a `git archive` copy")

    every = tuple(sorted({t for m in MUTATIONS for t in m.tests}))
    rc, tail = pytest(scratch, *files(every), stop=False)
    print(f"baseline (unmutated, {len(every)} test files): exit {rc} | {tail}", flush=True)

    for m in MUTATIONS:
        path = scratch / m.file
        original = path.read_text()
        assert original.count(m.old) == 1, f"{m.id}: {m.old!r} found {original.count(m.old)} times"
        path.write_text(original.replace(m.old, m.new))
        try:
            rc, tail = pytest(scratch, *files(m.tests))
        finally:
            path.write_text(original)
        print(f"{m.id} {'CAUGHT' if rc else 'NOT CAUGHT'} | {m.rule} | {tail}", flush=True)

    repro = scratch / "tests" / "test_zz_repro.py"
    repro.write_text(REPRO)
    rc, tail = pytest(scratch, "tests/test_zz_repro.py", "-k",
                      "test_reconnect_timeout or test_pipeline_", stop=False)
    print(f"R repro: exit {rc} (0 = all three bugs present) | {tail}", flush=True)
    repro.unlink()

    originals: dict[Path, str | None] = {}
    for rule, name, old, new in PLANTS:
        path = scratch / name
        current = path.read_text() if path.exists() else None
        originals.setdefault(path, current)
        path.parent.mkdir(parents=True, exist_ok=True)
        if old is not None:
            assert current and current.count(old) == 1, f"{rule}: {old!r} not found once"
            path.write_text(current.replace(old, new))
        else:
            path.write_text((current or "") + new)
        print(f"P planted: {rule} ({name})", flush=True)
    try:
        rc, tail = pytest(scratch, stop=False)
    finally:
        for path, text in originals.items():
            path.write_text(text) if text is not None else path.unlink()
    print(f"P full suite with all plants: exit {rc} | {tail}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
