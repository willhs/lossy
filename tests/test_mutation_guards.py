"""Behavioural regression tests closing high-risk mutation survivors across
decode.py, encode.py, encode_stages.py, and strategies_video.py (task 0030).

Every test here was verified to FAIL on its corresponding deliberate fault and
PASS on unmodified main.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import numpy as np
import pytest

import decode
import encode
import encode_stages
import manifest
import strategies_video
from clip_types import AudioClipResult, ClipResult
from keyframes import Fallback, ShotRoute
from strategies_audio import AudioStrategy
from strategies_video import (
    FalSeedanceStrategy,
    GenerationStrategy,
    RunPodLtx25KeyframeStrategy,
    RunPodLtx2Strategy,
    RunPodVaceStrategy,
    RunPodWan22Strategy,
    RunPodWanStrategy,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _write_shots_v2(tmp_path: Path, shots: list[dict], dialog: list[dict] | None = None) -> None:
    manifest.save_shots(str(tmp_path), shots, dialog or [])


def _make_shot(idx: int, start_s: float = 0.0, duration_s: float = 3.0, **desc_extra) -> dict:
    desc = {
        "shot_type": "medium",
        "camera_movement": "static",
        "subjects": f"person in shot {idx}",
        "action": "stands still",
        "lighting": "daylight",
        "color_palette": "warm",
        "mood": "calm",
        "setting": "room",
        "sound": "soft room tone",
        **desc_extra,
    }
    return {
        "index": idx,
        "start_s": start_s,
        "end_s": start_s + duration_s,
        "duration_s": duration_s,
        "description": desc,
    }


def _decode_args(output_dir: Path, **extra) -> SimpleNamespace:
    defaults = {
        "output_dir": str(output_dir),
        "start_index": None,
        "limit": None,
        "seed_offset": 0,
        "unsupervised": True,
    }
    defaults.update(extra)
    return SimpleNamespace(**defaults)


# ===========================================================================
# 1. decode.py guards
# ===========================================================================

class TestDecodeMutationGuards:
    def test_run_decode_calls_finish_audio_and_mark_clean_exit(self, tmp_path):
        """DEC-17, DEC-18: run_decode must flush pipelined audio and signal clean exit."""
        _write_shots_v2(tmp_path, [_make_shot(0)])
        calls: list[str] = []

        class StubStrategy(GenerationStrategy):
            name = "stub-vid"

            def generate(self, prompt, clips_dir, shot_index, target_duration_s, seed=None, entry=None):
                p = os.path.join(clips_dir, f"{shot_index:04d}.mp4")
                Path(p).write_bytes(b"mp4")
                return [ClipResult(path=p, actual_duration_s=3.0, cost=0.01)]

            def finish_audio(self):
                calls.append("finish_audio")

            def mark_clean_exit(self):
                calls.append("mark_clean_exit")

        outcome = decode.run_decode(_decode_args(tmp_path), StubStrategy())
        assert outcome.exit_code == 0
        assert calls == ["finish_audio", "mark_clean_exit"]

    def test_generate_portraits_does_not_save_on_http_error(self, tmp_path, monkeypatch):
        """DEC-02: HTTP error response must not be written as a portrait PNG."""
        chars_path = tmp_path / "characters.json"
        chars_path.write_text(json.dumps({
            "characters": [{"name": "hero", "display_name": "Hero", "description": "tall person", "shots": [0]}]
        }))

        fake_fal = MagicMock()
        fake_fal.subscribe.return_value = {"images": [{"url": "https://example.invalid/err.png"}]}
        fake_resp = MagicMock()
        fake_resp.content = b"<html>502 Bad Gateway</html>"
        fake_resp.raise_for_status.side_effect = RuntimeError("502 Bad Gateway")
        fake_httpx = MagicMock()
        fake_httpx.get.return_value = fake_resp

        monkeypatch.setitem(sys.modules, "fal_client", fake_fal)
        monkeypatch.setitem(sys.modules, "httpx", fake_httpx)

        portraits = decode.generate_portraits(str(chars_path), str(tmp_path))
        assert portraits == {}
        assert not (tmp_path / "characters" / "hero.png").exists()

    def test_run_ab_manifest_skips_already_completed_jobs(self, tmp_path):
        """DEC-22: already-completed A/B jobs must not rent a pod or regenerate."""
        prog_path = manifest.ab_progress_path(str(tmp_path), "stub-ab")
        Path(prog_path).write_text(json.dumps({
            "completed": ["arm_a/0"],
            "failed": [],
            "total_cost_estimate": 0.1,
        }))

        strategy = MagicMock()
        strategy.name = "stub-ab"
        jobs = [{"shot": 0, "arm": "arm_a", "seed": 1, "frames": 25, "prompt": "p"}]

        decode.run_ab_manifest(_decode_args(tmp_path), strategy, jobs)
        strategy._ensure_pod.assert_not_called()
        strategy._generate_one_clip.assert_not_called()

    @pytest.mark.xfail(
        strict=True,
        reason=(
            "Real bug in decode.run_ab_manifest (decode.py:508-512): adopting an "
            "on-disk clip does not remove its key from progress['failed'], so "
            "run_ab_manifest still exits 1 even when every job is complete."
        ),
    )
    def test_run_ab_manifest_adopting_on_disk_clip_clears_failed(self, tmp_path):
        """Real bug: adopting an existing clip on disk should clear it from failed."""
        clips_dir = Path(manifest.ab_clips_dir(str(tmp_path), "stub-ab", "arm_a"))
        clips_dir.mkdir(parents=True, exist_ok=True)
        (clips_dir / manifest.clip_filename(0, None, ".mp4")).write_bytes(b"mp4")

        prog_path = manifest.ab_progress_path(str(tmp_path), "stub-ab")
        Path(prog_path).write_text(json.dumps({
            "completed": [],
            "failed": ["arm_a/0"],
            "total_cost_estimate": 0.0,
        }))

        strategy = MagicMock()
        strategy.name = "stub-ab"
        jobs = [{"shot": 0, "arm": "arm_a", "seed": 1, "frames": 25, "prompt": "p"}]

        # Should not raise SystemExit(1) when all jobs are now complete
        decode.run_ab_manifest(_decode_args(tmp_path), strategy, jobs)
        saved = json.loads(Path(prog_path).read_text())
        assert saved["failed"] == []

    def test_run_audio_skips_previously_skipped_shots_on_resume(self, tmp_path):
        """DEC-24: shots in progress['skipped'] must not be re-processed on resume."""
        _write_shots_v2(tmp_path, [_make_shot(0, sound="wind howling")])
        prog_path = manifest.audio_progress_path(str(tmp_path), "stub-audio")
        Path(prog_path).write_text(json.dumps({
            "completed": [],
            "failed": [],
            "skipped": [0],
            "total_cost_estimate": 0.0,
            "clips": {},
        }))
        manifest.save_shots(str(tmp_path), [_make_shot(0, sound="wind howling")], [])
        # Stamp matching encode fingerprint so PassProgress accepts the file
        prog = json.loads(Path(prog_path).read_text())
        prog["encode_fingerprint"] = manifest.encode_fingerprint(str(tmp_path))
        Path(prog_path).write_text(json.dumps(prog))

        called = []

        class StubAudio(AudioStrategy):
            name = "stub-audio"
            filters_speech = False

            def generate(self, sound_description, audio_dir, shot_index, target_duration_s, seed=None):
                called.append(shot_index)
                return []

        outcome = decode.run_audio(_decode_args(tmp_path), StubAudio())
        assert outcome.exit_code == 0
        assert called == []

    def test_run_audio_uses_music_field_for_music_strategy(self, tmp_path):
        """DEC-25: music strategies must read description['music'], not description['sound']."""
        _write_shots_v2(tmp_path, [_make_shot(0, sound="footsteps", music="sweeping strings 90bpm")])
        seen_prompts: list[str] = []

        class StubMusic(AudioStrategy):
            name = "stub-music"
            uses_music_field = True
            filters_speech = False

            def generate(self, sound_description, audio_dir, shot_index, target_duration_s, seed=None):
                seen_prompts.append(sound_description)
                p = os.path.join(audio_dir, f"{shot_index:04d}.flac")
                Path(p).write_bytes(b"flac")
                return [AudioClipResult(path=p, actual_duration_s=3.0, cost=0.01)]

        outcome = decode.run_audio(_decode_args(tmp_path), StubMusic())
        assert outcome.exit_code == 0
        assert seen_prompts == ["sweeping strings 90bpm"]

    def test_run_audio_retries_once_on_empty_result_and_stops_on_consecutive_failures(self, tmp_path, monkeypatch):
        """DEC-27, DEC-28: run_audio retries once after failure and aborts after MAX_CONSECUTIVE_FAILURES."""
        monkeypatch.setattr(decode.time, "sleep", lambda _: None)
        n_shots = decode.MAX_CONSECUTIVE_FAILURES + 3
        _write_shots_v2(tmp_path, [_make_shot(i, sound="rain") for i in range(n_shots)])
        attempts: dict[int, int] = {}

        class FlakyThenBrokenAudio(AudioStrategy):
            name = "flaky-audio"
            filters_speech = False

            def generate(self, sound_description, audio_dir, shot_index, target_duration_s, seed=None):
                attempts[shot_index] = attempts.get(shot_index, 0) + 1
                # Shot 0 fails attempt 1, succeeds on retry attempt 2 (tests DEC-27)
                if shot_index == 0 and attempts[shot_index] == 2:
                    p = os.path.join(audio_dir, f"{shot_index:04d}.flac")
                    Path(p).write_bytes(b"flac")
                    return [AudioClipResult(path=p, actual_duration_s=3.0, cost=0.01)]
                return []

        outcome = decode.run_audio(_decode_args(tmp_path), FlakyThenBrokenAudio())
        assert attempts[0] == 2
        assert outcome.stopped_early is True
        assert outcome.exit_code == 1
        # Must stop after shot 0 + MAX_CONSECUTIVE_FAILURES failed shots, NOT try all n_shots
        assert len(attempts) == 1 + decode.MAX_CONSECUTIVE_FAILURES

    def test_run_speech_regenerates_completed_line_whose_file_is_missing(self, tmp_path):
        """DEC-32: completed speech line with missing audio file on disk must be regenerated."""
        _write_shots_v2(tmp_path, [_make_shot(0)], dialog=[{"start_s": 0.5, "end_s": 1.5, "text": "Hello"}])
        prog_path = manifest.speech_progress_path(str(tmp_path))
        Path(prog_path).write_text(json.dumps({
            "format": "v2",
            "encode_fingerprint": manifest.encode_fingerprint(str(tmp_path)),
            "completed": [0],
            "failed": [],
            "total_cost_estimate": 0.01,
            "clips": {"0": {"path": "0000.mp3", "start_s": 0.5, "end_s": 1.5, "voice": "Roger", "text": "Hello"}},
        }))

        generated: list[int] = []

        class StubSpeech:
            voice = "Roger"

            def generate(self, text, speech_dir, line_idx, _dur, start_s):
                generated.append(line_idx)
                p = os.path.join(speech_dir, f"{line_idx:04d}.mp3")
                Path(p).write_bytes(b"mp3")
                return SimpleNamespace(path=p, cost=0.01)

        outcome = decode.run_speech(_decode_args(tmp_path), StubSpeech())
        assert outcome.exit_code == 0
        assert generated == [0]

    def test_alive_returns_false_on_process_lookup_error(self, monkeypatch):
        """DEC-36: dead supervisor PID (ProcessLookupError) must return False."""
        def fake_kill(pid, sig):
            raise ProcessLookupError()

        monkeypatch.setattr(decode.os, "kill", fake_kill)
        assert decode._alive(999999) is False

    def test_finished_shots_excludes_lost_clips(self, tmp_path):
        """DEC-37: _finished_shots must subtract completed shots whose clip files are missing."""
        clips_dir = Path(manifest.clips_dir(str(tmp_path), "runpod-wan"))
        clips_dir.mkdir(parents=True, exist_ok=True)
        (clips_dir / "0000.mp4").write_bytes(b"ok")
        # 0001.mp4 is missing on disk
        Path(manifest.decode_progress_path(str(tmp_path), "runpod-wan")).write_text(json.dumps({
            "completed": [0, 1],
            "clips": {
                "0": [{"path": "0000.mp4", "duration_s": 3.0}],
                "1": [{"path": "0001.mp4", "duration_s": 3.0}],
            },
        }))
        assert decode._finished_shots(str(tmp_path), "runpod-wan") == {0}

    def test_main_kokoro_uses_af_heart_default_when_voice_is_roger(self, tmp_path, monkeypatch):
        """DEC-44: --speech --speech-strategy kokoro must map default 'Roger' to 'af_heart'."""
        seen_voices: list[str] = []

        class FakeKokoro:
            def __init__(self, voice):
                seen_voices.append(voice)
                self.voice = voice

        monkeypatch.setattr(decode, "KokoroSpeechStrategy", FakeKokoro)
        monkeypatch.setattr(decode, "run_speech", lambda args, strat: decode.DecodeOutcome([], False))
        monkeypatch.setattr(decode, "load_env", lambda: None)
        monkeypatch.setattr(decode, "follow_supervisor", lambda: None)
        monkeypatch.setattr(sys, "argv", ["decode.py", str(tmp_path), "--speech", "--speech-strategy", "kokoro"])

        decode.main()
        assert seen_voices == ["af_heart"]


# ===========================================================================
# 2. encode.py guards
# ===========================================================================

class TestEncodeMutationGuards:
    def test_aggregate_shot_audio_filters_near_zero_labels(self):
        """ENC-10: labels with mean score <= 0.01 must be excluded."""
        scores = np.zeros((2, 521), dtype=np.float32)
        scores[:, 0] = 0.8   # Speech
        scores[:, 1] = 0.005  # below 0.01 threshold
        names = [f"cls_{i}" for i in range(521)]
        res = encode.aggregate_shot_audio(scores, names, 0.0, 1.0, top_n=5)
        assert res["labels"] == ["cls_0"]

    def test_generate_temporal_segments_stops_immediately_on_error(self, tmp_path):
        """ENC-11: a failed segment call must abort immediately without paying for later segments."""
        kf_dir = tmp_path / "keyframes"
        kf_dir.mkdir()
        frames = ["0001-01.jpg", "0001-02.jpg", "0001-03.jpg", "0001-04.jpg"]
        for f in frames:
            (kf_dir / f).write_bytes(b"\xff\xd8\xff\xd9")

        client = MagicMock()
        client.models.generate_content.side_effect = RuntimeError("boom")
        scene = {"index": 0, "duration_s": 24.0}
        res = encode.generate_temporal_segments(scene, {"setting": "room"}, frames, str(kf_dir), client, n_segments=2)
        assert res == []
        assert client.models.generate_content.call_count == 1

    def test_retry_without_poisoned_frame_works_with_two_images(self):
        """ENC-13: 2-keyframe shot must still retry dropping 1 frame at a time."""
        from google.genai import types

        p1 = types.Part.from_bytes(data=b"bad", mime_type="image/jpeg")
        p2 = types.Part.from_bytes(data=b"good", mime_type="image/jpeg")
        txt = types.Part.from_text(text="describe")

        def fake_gen(model, contents, config):
            parts = contents[0].parts
            if p1 in parts:
                return SimpleNamespace(text="")
            return SimpleNamespace(text='{"setting":"ok"}')

        client = MagicMock()
        client.models.generate_content.side_effect = fake_gen
        resp = encode._retry_without_poisoned_frame(client, types, [p1, p2, txt], MagicMock(), idx=7)
        assert resp is not None
        assert resp.text == '{"setting":"ok"}'

    def test_describe_shot_uses_poisoned_frame_fallback_and_generates_segments(self, tmp_path):
        """ENC-15, ENC-16: _describe_shot retries poisoned frame on empty text and adds temporal_segments for >=8s shots."""
        from google.genai import types

        kf_dir = tmp_path / "keyframes"
        kf_dir.mkdir()
        frames = ["0001-01.jpg", "0001-02.jpg"]
        for f in frames:
            (kf_dir / f).write_bytes(b"\xff\xd8\xff\xd9")

        p1 = types.Part.from_bytes(data=b"bad", mime_type="image/jpeg")
        p2 = types.Part.from_bytes(data=b"good", mime_type="image/jpeg")
        txt = types.Part.from_text(text="describe")

        calls = []

        def fake_gen(model, contents, config):
            calls.append(contents[0].parts)
            if len(calls) == 1:
                return SimpleNamespace(text="")  # initial call blocked
            if len(calls) == 2:
                return SimpleNamespace(text='{"setting":"hall","subjects":"hero"}', usage_metadata=None)
            return SimpleNamespace(text='{"setting":"hall","action":"walks"}')

        client = MagicMock()
        client.models.generate_content.side_effect = fake_gen
        scene = {"index": 0, "start_s": 0.0, "end_s": 10.0, "duration_s": 10.0}
        costs = {"total_input_tokens": 0, "total_output_tokens": 0, "cost_estimate": 0.0, "per_shot": []}

        entry = encode._describe_shot(
            client, types, 0, scene, "static", {}, [], frames, str(kf_dir), "sys", [p1, p2, txt], costs
        )
        assert entry is not None
        assert entry["description"]["setting"] == "hall"
        assert "temporal_segments" in entry
        assert len(entry["temporal_segments"]) == 2

    def test_generate_prompts_retries_429_saves_every_answer_and_aborts_after_50_errors(self, tmp_path, monkeypatch):
        """ENC-18, ENC-19, ENC-20: 429 retry recovers shot, saves every 10 shots, and aborts after >50 errors."""
        monkeypatch.setattr(encode.time, "sleep", lambda _: None)
        kf_dir = tmp_path / "keyframes"
        kf_dir.mkdir()
        (kf_dir / "f.jpg").write_bytes(b"\xff\xd8\xff\xd9")

        # Part A: 10 shots, shot 0 hits 429 once then succeeds; verify incremental save_shots called
        scenes_10 = [
            {"index": i, "start_s": float(i), "end_s": float(i + 1), "duration_s": 1.0, "keyframes": ["f.jpg"]}
            for i in range(10)
        ]
        hit_429 = {"done": False}
        saved_counts: list[int] = []

        def fake_gen_10(model, contents, config):
            if not hit_429["done"]:
                hit_429["done"] = True
                raise RuntimeError("429 RESOURCE_EXHAUSTED")
            return SimpleNamespace(text='{"setting":"ok","subjects":"x"}', usage_metadata=None)

        client = MagicMock()
        client.models.generate_content.side_effect = fake_gen_10
        monkeypatch.setattr(encode, "_require_gemini_client", lambda *a, **k: client)
        orig_save = manifest.save_shots
        monkeypatch.setattr(manifest, "save_shots", lambda d, p, dlg: (saved_counts.append(len(p)), orig_save(d, p, dlg))[1])

        prompts = encode.generate_prompts(scenes_10, {}, {}, {}, str(tmp_path), "gemini")
        assert len(prompts) == 10
        assert saved_counts == list(range(1, 11)), "a kill must not pay for a description twice"

        # Part B: 60 shots all raising generic errors -> must stop at 51 errors (errors > 50)
        out2 = tmp_path / "err_run"
        (out2 / "keyframes").mkdir(parents=True)
        (out2 / "keyframes" / "f.jpg").write_bytes(b"\xff\xd8\xff\xd9")
        scenes_60 = [
            {"index": i, "start_s": float(i), "end_s": float(i + 1), "duration_s": 1.0, "keyframes": ["f.jpg"]}
            for i in range(60)
        ]
        err_client = MagicMock()
        err_client.models.generate_content.side_effect = RuntimeError("server 500")
        monkeypatch.setattr(encode, "_require_gemini_client", lambda *a, **k: err_client)

        encode.generate_prompts(scenes_60, {}, {}, {}, str(out2), "gemini")
        assert err_client.models.generate_content.call_count == 51

    def test_run_cast_refuses_when_most_shots_lack_keyframes(self, tmp_path, monkeypatch):
        """ENC-33: run_cast must fail closed when >50% of asked shots have no keyframes."""
        _write_shots_v2(tmp_path, [_make_shot(0), _make_shot(1), _make_shot(2)])
        Path(manifest.characters_path(str(tmp_path))).write_text(json.dumps({"characters": []}))
        kf_dir = Path(manifest.keyframes_dir(str(tmp_path)))
        kf_dir.mkdir(parents=True)
        # Only 1 of 3 shots has a keyframe (< half)
        (kf_dir / "0001-01.jpg").write_bytes(b"\xff\xd8\xff\xd9")
        monkeypatch.setattr(encode.time, "sleep", lambda _: None)
        monkeypatch.setattr(encode, "_require_gemini_client", lambda *a, **k: MagicMock())

        args = SimpleNamespace(
            output_dir=str(tmp_path), out=None, start_index=None, limit=None,
            frames_per_shot=2, batch=10, workers=1, describe_first=False,
        )
        with pytest.raises(SystemExit) as exc:
            encode.run_cast(args)
        assert exc.value.code == 1

    def test_run_cast_does_not_overwrite_existing_pre_cast_baseline(self, tmp_path, monkeypatch):
        """ENC-34: re-running cast must preserve original characters.pre_cast.json."""
        _write_shots_v2(tmp_path, [_make_shot(0)])
        kf_dir = Path(manifest.keyframes_dir(str(tmp_path)))
        kf_dir.mkdir(parents=True)
        (kf_dir / "0001-01.jpg").write_bytes(b"\xff\xd8\xff\xd9")

        original_pre = {"characters": [{"name": "hero", "display_name": "Hero", "description": "orig", "shots": [99]}]}
        (tmp_path / "characters.pre_cast.json").write_text(json.dumps(original_pre))
        Path(manifest.characters_path(str(tmp_path))).write_text(json.dumps({
            "characters": [{"name": "hero", "display_name": "Hero", "description": "new", "shots": [0]}]
        }))

        client = MagicMock()
        client.models.generate_content.return_value = SimpleNamespace(
            text=json.dumps({"people": [], "shots": [{"shot": 0, "ids": ["P1"]}]}),
            usage_metadata=None,
        )
        monkeypatch.setattr(encode, "_require_gemini_client", lambda *a, **k: client)

        args = SimpleNamespace(
            output_dir=str(tmp_path), out=None, start_index=None, limit=None,
            frames_per_shot=2, batch=10, workers=1, describe_first=False,
        )
        encode.run_cast(args)
        assert json.loads((tmp_path / "characters.pre_cast.json").read_text()) == original_pre

    def test_cast_retrying_raises_refused_immediately_without_retrying(self, monkeypatch):
        """ENC-36: GeminiRefused must propagate on attempt 1 without sleeping or retrying."""
        sleeps: list[float] = []
        monkeypatch.setattr(encode.time, "sleep", lambda s: sleeps.append(s))
        calls = 0

        def refuse():
            nonlocal calls
            calls += 1
            raise encode.GeminiRefused("blocked")

        with pytest.raises(encode.GeminiRefused):
            encode._cast_retrying([0, 1], refuse)
        assert calls == 1
        assert sleeps == []


# ===========================================================================
# 3. encode_stages.py guards
# ===========================================================================

class TestEncodeStagesMutationGuards:
    def test_ask_raises_refused_immediately_and_retries_transient_errors(self, monkeypatch):
        """STG-01, STG-02: _ask must not retry Refused, but must retry transient exceptions."""
        sleeps: list[float] = []
        monkeypatch.setattr(encode_stages.time, "sleep", lambda s: sleeps.append(s))

        # STG-01: empty reply -> Refused on attempt 1, no sleep
        refuse_client = MagicMock()
        refuse_client.models.generate_content.return_value = SimpleNamespace(text="")
        with pytest.raises(encode_stages.Refused):
            encode_stages._ask(refuse_client, ["hi"], "sys")
        assert refuse_client.models.generate_content.call_count == 1
        assert sleeps == []

        # STG-02: transient RuntimeError then valid JSON -> succeeds on attempt 2
        flaky_client = MagicMock()
        flaky_client.models.generate_content.side_effect = [
            RuntimeError("503 unavailable"),
            SimpleNamespace(text='{"ok": true}'),
        ]
        assert encode_stages._ask(flaky_client, ["hi"], "sys") == {"ok": True}
        assert flaky_client.models.generate_content.call_count == 2
        assert len(sleeps) == 1

    def test_input_key_length_framing_prevents_boundary_collisions(self):
        """STG-03: input_key('ab', 'c') must differ from input_key('a', 'bc')."""
        assert encode_stages.input_key("ab", "c") != encode_stages.input_key("a", "bc")

    def test_identity_shots_excludes_contested_when_free_exists_and_prefers_solo(self):
        """STG-08, STG-09: never mix contested shots when non-contested exist; prefer solo shots."""
        # STG-08: char has 1 free shot (0) and 2 contested shots (1, 2); limit=3 -> must return ONLY [0]
        cast = {0: ["alice"], 1: ["alice"], 2: ["alice"]}
        text_cast = {1: ["bob"], 2: ["bob"]}
        picked = encode_stages.identity_shots("alice", cast, {}, limit=3, text_cast=text_cast)
        assert picked == [0]

        # STG-09: 2 solo shots and 2 duo shots, limit=2 -> must pick the 2 solo shots
        cast2 = {0: ["alice"], 1: ["alice", "bob"], 2: ["alice"], 3: ["alice", "bob"]}
        picked2 = encode_stages.identity_shots("alice", cast2, {}, limit=2)
        assert picked2 == [0, 2]

    def test_identity_block_preserves_design_costume_words(self):
        """STG-18: design blocks must NOT be stripped by clean_person_block."""
        raw = "Tall figure of broad build. Wears a white helmet and full uniform."
        assert encode_stages.identity_block({"kind": "design", "description": raw}) == raw

    def test_run_identity_tie_vote_is_person_and_cleans_flags(self, tmp_path, monkeypatch):
        """STG-22, STG-24, STG-25: 50/50 votes -> person; no_frames pops design; frames pops keep_name."""
        _write_shots_v2(tmp_path, [_make_shot(0), _make_shot(1)])
        kf_dir = Path(manifest.keyframes_dir(str(tmp_path)))
        kf_dir.mkdir(parents=True)
        (kf_dir / "0001-01.jpg").write_bytes(b"\xff\xd8\xff\xd9")
        (kf_dir / "0001-02.jpg").write_bytes(b"\xff\xd8\xff\xd9")
        (kf_dir / "0002-01.jpg").write_bytes(b"\xff\xd8\xff\xd9")

        Path(manifest.characters_path(str(tmp_path))).write_text(json.dumps({
            "characters": [
                {"name": "tie_person", "display_name": "Tie", "description": "orig", "shots": [0], "keep_name": True},
                {"name": "refused_char", "display_name": "Ref", "description": "orig", "shots": [1], "design": True},
            ]
        }))

        def fake_ask(client, parts, system, temperature=0.0):
            # Detect which character by frame shot label in parts
            joined = " ".join(p for p in parts if isinstance(p, str))
            if "shot 1" in joined:
                raise encode_stages.Refused("blocked")
            if system == encode_stages.KIND_SYSTEM:
                # Exact 50/50 tie: 1 covered, 1 uncovered -> must be person (not design)
                return {"frames": [{"frame": 1, "covered": True}, {"frame": 2, "covered": False}]}
            return {"kind": "person", "description": "A real woman in her thirties with brown hair."}

        monkeypatch.setattr(encode_stages, "_client", lambda: MagicMock())
        monkeypatch.setattr(encode_stages, "_ask", fake_ask)

        encode_stages.run_identity(SimpleNamespace(output_dir=str(tmp_path), workers=1))
        out = {c["name"]: c for c in json.loads(Path(manifest.characters_path(str(tmp_path))).read_text())["characters"]}

        assert out["tie_person"]["design"] is False
        assert "keep_name" not in out["tie_person"]
        assert out["refused_char"]["identity_basis"] == "no_frames"
        assert "design" not in out["refused_char"]

    def test_people_of_excludes_design_characters(self):
        """STG-31: people_of must exclude design characters."""
        by_name = {
            "hero": {"name": "hero", "design": False},
            "droid": {"name": "droid", "design": True},
        }
        cast = {0: ["hero", "droid"], 1: ["droid"]}
        assert encode_stages.people_of([0, 1], cast, by_name) == ["hero"]

    def test_per_shot_lines_rejects_bad_prefix_and_does_not_merge_across_gap(self):
        """STG-32, STG-33: reject wears not starting with He/She wears; do not merge non-adjacent shots."""
        cast = {0: ["alice"], 1: [], 2: ["alice"]}
        outfits = {
            "alice": [
                {"first_shot": 0, "last_shot": 2, "wears": "Wearing a red coat."},  # invalid prefix
                {"first_shot": 0, "last_shot": 2, "wears": "She wears a blue coat."},
            ]
        }
        entries = encode_stages.per_shot_lines(0, 2, cast, outfits)
        assert entries == [
            {"first_shot": 0, "last_shot": 0, "costumes": {"alice": "She wears a blue coat."}},
            {"first_shot": 2, "last_shot": 2, "costumes": {"alice": "She wears a blue coat."}},
        ]

    def test_run_costumes_requires_design_flags_and_ignores_invisible_people(self, tmp_path, monkeypatch):
        """STG-34, STG-35: refuse without design flags; ignore visible=False outfits."""
        _write_shots_v2(tmp_path, [_make_shot(0)])
        kf_dir = Path(manifest.keyframes_dir(str(tmp_path)))
        kf_dir.mkdir(parents=True)
        (kf_dir / "0001-01.jpg").write_bytes(b"\xff\xd8\xff\xd9")

        # STG-34: missing design flags -> SystemExit naming design flags (before _client)
        monkeypatch.setattr(encode_stages, "_client", lambda: MagicMock())
        Path(manifest.characters_path(str(tmp_path))).write_text(json.dumps({
            "characters": [{"name": "alice", "display_name": "Alice", "description": "real woman", "shots": [0]}]
        }))
        with pytest.raises(SystemExit, match="design flags"):
            encode_stages.run_costumes(SimpleNamespace(output_dir=str(tmp_path), workers=1))

        # STG-35: visible=False -> outfits must not be recorded
        Path(manifest.characters_path(str(tmp_path))).write_text(json.dumps({
            "characters": [
                {"name": "alice", "display_name": "Alice", "description": "real woman", "shots": [0], "design": False},
                {"name": "bob", "display_name": "Bob", "description": "real man", "shots": [0], "design": False},
            ]
        }))
        monkeypatch.setattr(encode_stages, "_client", lambda: MagicMock())
        monkeypatch.setattr(encode_stages, "_ask", lambda client, parts, system, temperature=0.0: {
            "people": [
                {"id": "P1", "visible": False, "outfits": [{"first_shot": 0, "last_shot": 0, "wears": "She wears a red hat."}]},
                {"id": "P2", "visible": True, "outfits": [{"first_shot": 0, "last_shot": 0, "wears": "He wears a grey vest."}]},
            ]
        })

        encode_stages.run_costumes(SimpleNamespace(output_dir=str(tmp_path), workers=1))
        costumes = json.loads((tmp_path / "costumes.json").read_text())
        assert costumes["scenes"] == [{"first_shot": 0, "last_shot": 0, "costumes": {"bob": "He wears a grey vest."}}]

    def test_cosine_handles_empty_vectors_without_zero_division(self):
        """STG-29: _cosine must return 0.0 when either vector is empty."""
        assert encode_stages._cosine({}, {"desert": 1}) == 0.0
        assert encode_stages._cosine({"desert": 1}, {}) == 0.0

    def test_run_style_skips_opening_and_closing_margin(self, tmp_path, monkeypatch):
        """STG-38: run_style must skip len(shots)//20 title and credit margin shots."""
        shots = [_make_shot(i, start_s=float(i), duration_s=1.0) for i in range(40)]
        _write_shots_v2(tmp_path, shots)
        kf_dir = Path(manifest.keyframes_dir(str(tmp_path)))
        kf_dir.mkdir(parents=True)
        for i in range(40):
            (kf_dir / f"{i + 1:04d}-01.jpg").write_bytes(f"frame-{i}".encode())

        seen_bytes: list[bytes] = []

        def fake_ask(client, parts, system, temperature=0.0):
            for p in parts:
                if hasattr(p, "inline_data") and p.inline_data:
                    seen_bytes.append(p.inline_data.data)
            return {"style": "Live-action 1970s 35mm film."}

        monkeypatch.setattr(encode_stages, "_client", lambda: MagicMock())
        monkeypatch.setattr(encode_stages, "_ask", fake_ask)

        encode_stages.run_style(SimpleNamespace(output_dir=str(tmp_path)))
        # Margin is 40 // 20 = 2 -> shots 0, 1, 38, 39 must not be sampled
        assert b"frame-0" not in seen_bytes
        assert b"frame-1" not in seen_bytes
        assert b"frame-38" not in seen_bytes
        assert b"frame-39" not in seen_bytes


# ===========================================================================
# 4. strategies_video.py guards
# ===========================================================================

class TestStrategiesVideoMutationGuards:
    def test_expected_part_count_uses_target_durations_for_long_shots(self):
        """STR-01: expected_part_count must return >1 for shots longer than MAX_FRAMES."""
        probe = object.__new__(RunPodWanStrategy)
        assert probe.expected_part_count(15.0) == len(probe._target_durations(15.0))
        assert probe.expected_part_count(15.0) >= 3

    def test_fal_seedance_varies_seed_and_returns_empty_on_partial_failure(self, tmp_path, monkeypatch):
        """STR-13, STR-14: split parts get distinct seeds; failure on part 2 returns []."""
        seen_seeds: list[int] = []

        def fake_sub(model_id, arguments, with_logs=False):
            seen_seeds.append(arguments["seed"])
            if len(seen_seeds) == 2:
                raise RuntimeError("fal error on part 2")
            return {"video": {"url": "https://example.invalid/v.mp4"}}

        fake_fal = MagicMock()
        fake_fal.subscribe.side_effect = fake_sub
        fake_resp = MagicMock(content=b"mp4")
        fake_httpx = MagicMock()
        fake_httpx.get.return_value = fake_resp

        monkeypatch.setitem(sys.modules, "fal_client", fake_fal)
        monkeypatch.setitem(sys.modules, "httpx", fake_httpx)
        monkeypatch.setattr(manifest, "probe_duration", lambda p: 12.0)

        strat = FalSeedanceStrategy()
        res = strat.generate("a prompt", str(tmp_path), shot_index=5, target_duration_s=18.0, seed=100)
        assert res == []
        assert seen_seeds == [100, 101]

    def test_ensure_pod_is_noop_when_setup_already_done(self):
        """STR-20: _ensure_pod must not re-run with_setup_retry once _setup_done is True."""
        strat = object.__new__(RunPodWanStrategy)
        strat._setup_done = True
        strat._session = MagicMock()
        strat._ensure_pod()
        strat._session.with_setup_retry.assert_not_called()

    def test_setup_audio_disables_below_24gb_vram(self):
        """STR-21: _setup_audio must leave _audio_capable=False when GPU has <24000 MB VRAM."""
        strat = object.__new__(RunPodWanStrategy)
        strat._audio_capable = False
        strat._session = MagicMock()
        strat._session.ssh_cmd.return_value = subprocess.CompletedProcess([], 0, "16384\n", "")
        strat._setup_audio()
        assert strat._audio_capable is False
        assert strat._session.ssh_cmd.call_count == 1

    def test_queue_pending_audio_filters_speech_only_descriptions(self, tmp_path):
        """STR-50: speech-only sound description must not be queued for pipelined ambience."""
        strat = object.__new__(RunPodWanStrategy)
        strat._audio_capable = True
        strat._audio_dir = str(tmp_path)
        strat._pending_audio = None
        entry = {"description": {"sound": "Two people talking and speaking in dialogue"}}
        strat._queue_pending_audio(0, 3.0, 0, str(tmp_path), entry)
        assert strat._pending_audio is None

    def test_generate_audio_ssh_handles_errors_and_escapes_quotes(self, tmp_path):
        """STR-47, STR-48, STR-49: non-zero SSH or empty download returns []; quotes are escaped."""
        strat = object.__new__(RunPodWanStrategy)
        strat._session = MagicMock()

        # STR-47: remote command fails -> returns [] without downloading
        strat._session.ssh_cmd.return_value = subprocess.CompletedProcess([], 1, "", "err")
        assert strat._generate_audio_ssh(0, "hero's theme", 3.0, 1, str(tmp_path)) == []
        strat._session.ssh_bytes.assert_not_called()
        # STR-49: single quote escaped as '\'' in shell command
        sent_cmd = strat._session.ssh_cmd.call_args[0][0]
        assert "hero'\\''s theme" in sent_cmd

        # STR-48: remote succeeds, binary download empty -> returns []
        strat._session.ssh_cmd.return_value = subprocess.CompletedProcess([], 0, "", "")
        strat._session.ssh_bytes.return_value = subprocess.CompletedProcess([], 0, b"", b"")
        assert strat._generate_audio_ssh(0, "wind", 3.0, 1, str(tmp_path)) == []

    def test_upload_image_and_start_frame_return_none_on_failure(self, tmp_path):
        """STR-22, STR-53: failed scp_to or failed _extract_last_frame must return None."""
        strat = object.__new__(RunPodWanStrategy)
        strat._session = MagicMock(ssh_host="1.2.3.4")
        strat._session.scp_to.return_value = subprocess.CompletedProcess([], 1, "", "perm denied")
        img = tmp_path / "f.png"
        img.write_bytes(b"png")
        assert strat._upload_image(str(img)) is None

        strat._extract_last_frame = MagicMock(return_value=False)
        strat._upload_image = MagicMock(return_value="should_not_be_called.png")
        assert strat._upload_start_frame(str(tmp_path / "c.mp4"), 0, 0) is None
        strat._upload_image.assert_not_called()

    def test_generate_one_clip_caps_wedge_strikes_forgets_pod_and_reprovisions(self, tmp_path, monkeypatch):
        """STR-24, STR-25, STR-27: cap wedged pods at CLIP_WEDGE_STRIKES, forget pod, and reprovision dead pod."""
        monkeypatch.setattr(strategies_video.time, "sleep", lambda _: None)

        # STR-24 & STR-25: pod wedges twice -> stops after 2 strikes and forgets pod
        strat = object.__new__(RunPodWanStrategy)
        strat._setup_done = True
        strat._session = MagicMock(wedged=True, pod_id="pod-1")
        strat._attempt_one_clip = MagicMock(return_value=None)
        strat._reprovision_if_pod_gone = MagicMock(return_value=True)

        assert strat._generate_one_clip("p", str(tmp_path), "0000.mp4", 33, 0) is None
        assert strat._attempt_one_clip.call_count == 2
        strat._session.forget_pod.assert_called_once()
        assert strat._setup_done is False

        # STR-27: dead pod reprovisions and retry succeeds on replacement pod
        strat2 = object.__new__(RunPodWanStrategy)
        strat2._setup_done = True
        strat2._session = MagicMock(wedged=False, pod_id="pod-dead")
        ok = ClipResult(path=str(tmp_path / "0000.mp4"), actual_duration_s=2.0, cost=0.05)
        strat2._attempt_one_clip = MagicMock(side_effect=[None, ok])
        strat2._reprovision_if_pod_gone = MagicMock(return_value=True)

        assert strat2._generate_one_clip("p", str(tmp_path), "0000.mp4", 33, 0) == ok
        strat2._reprovision_if_pod_gone.assert_called_once()

    def test_attempt_one_clip_frees_vram_and_falls_back_to_raw_on_ffmpeg_failure(self, tmp_path, monkeypatch):
        """STR-31, STR-54: _attempt_one_clip calls free_vram() and keeps raw_path if ffmpeg fails."""
        strat = object.__new__(RunPodWanStrategy)
        strat._session = MagicMock(pod_start_time=0, gpu_hourly_rate=0.5)
        strat._session.submit_workflow.return_value = {
            "outputs": {"10": {"images": [{"filename": "out.mp4"}]}}
        }
        strat._session.download_output.return_value = b"raw-mp4-bytes"
        monkeypatch.setattr(strategies_video.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess([], 1, b"", b"err"))
        monkeypatch.setattr(manifest, "probe_duration", lambda p: 2.0)

        res = strat._attempt_one_clip("p", str(tmp_path), "0000.mp4", 33, 0)
        assert res is not None
        assert Path(res.path).read_bytes() == b"raw-mp4-bytes"
        strat._session.free_vram.assert_called_once()

    def test_part_prompt_advances_temporal_segments_and_generate_fails_whole_shot_on_part_error(self, tmp_path):
        """STR-32, STR-33: _part_prompt advances through segments; generate returns [] if any part fails."""
        strat = object.__new__(RunPodWanStrategy)
        strat._setup_done = True
        strat._chaining = False
        strat._audio_capable = False
        strat._pending_audio = None
        entry = {
            "index": 0,
            "description": {"setting": "base"},
            "temporal_segments": [
                {"setting": "first hall", "action": "enters"},
                {"setting": "second hall", "action": "exits"},
            ],
        }
        p0 = strat._part_prompt("base", entry, 0, 2)
        p1 = strat._part_prompt("base", entry, 1, 2)
        assert p0 != p1
        assert "first hall" in p0 and "second hall" in p1

        # STR-33: part 0 succeeds, part 1 returns None -> generate returns []
        ok0 = ClipResult(path=str(tmp_path / "0000-01.mp4"), actual_duration_s=5.0, cost=0.05)
        strat._generate_one_clip = MagicMock(side_effect=[ok0, None])
        assert strat.generate("base", str(tmp_path), 0, 12.0, seed=0, entry=entry) == []

    def test_wan22_workflow_wires_start_image_for_chaining(self):
        """STR-35: RunPodWan22Strategy._build_workflow must wire LoadImage when start_image is set."""
        strat = object.__new__(RunPodWan22Strategy)
        wf = strat._build_workflow("p", 0, length=49, start_image="chain_0000_00.png")
        assert wf["11"]["class_type"] == "LoadImage"
        assert wf["11"]["inputs"]["image"] == "chain_0000_00.png"
        assert wf["7"]["inputs"]["start_image"] == ["11", 0]

    def test_ltx2_install_custom_nodes_skips_when_already_installed(self):
        """STR-56: _install_custom_nodes must not git clone when ComfyUI-LTXVideo already exists."""
        strat = object.__new__(RunPodLtx2Strategy)
        strat._session = MagicMock()
        strat._session.ssh_cmd.return_value = subprocess.CompletedProcess([], 0, "exists\n", "")
        strat._install_custom_nodes()
        assert strat._session.ssh_cmd.call_count == 1

    def test_keyframe_strategy_guards_conflicting_flags_split_end_frame_and_upload_errors(self, tmp_path):
        """STR-40, STR-42, STR-44, STR-59, STR-61, STR-66: keyframe strategy validation, stripping, and fail-closed uploads."""
        # STR-40: end_frame + anchor_end conflict rejected in __init__
        with pytest.raises(ValueError):
            RunPodLtx25KeyframeStrategy(output_dir=str(tmp_path), end_frame=0.5, anchor_end=0.5)

        probe = object.__new__(RunPodLtx25KeyframeStrategy)
        probe._init_character_identity(
            character_shot_map={0: ["alice", "trooper"]},
            characters_data={"characters": [
                {"name": "alice", "display_name": "Alice Smith", "description": "A real woman.", "shots": [0]},
                {"name": "trooper", "display_name": "Trooper", "description": "White armour in widescreen frame.", "shots": [0], "design": True},
            ]},
        )
        # STR-42: split shot (>MAX_FRAMES) does not take an end frame
        assert probe._takes_end_frame({"duration_s": 12.0, "description": {"action": "runs"}}) is False
        assert probe._takes_end_frame({"duration_s": 3.0, "description": {"action": "runs"}}) is True

        # STR-59: _end_job strips personal character name
        kf_png = tmp_path / "kf.png"
        kf_png.write_bytes(b"png")
        route = ShotRoute(shot=0, characters=("alice",), designs=("trooper",), fallback=None)
        job = probe._end_job(route, {"description": {"action": "Alice Smith turns around", "camera_movement": "static"}}, str(kf_png))
        assert "Alice" not in job.prompt

        # STR-66: _editor_prompt strips frame-shape words from design character text
        editor_p = probe._editor_prompt(
            {"index": 0, "duration_s": 3.0, "description": {"subjects": "Alice", "setting": "hall"}},
            ShotRoute(shot=0, characters=("alice",), designs=("trooper",), fallback=None),
        )
        assert "widescreen" not in editor_p.lower()

        # STR-44: ingredients=True with failed keyframe upload must raise RuntimeError
        probe._ingredients = True
        probe._keyframes = {0: str(kf_png)}
        probe._end_frames = {}
        probe._upload_image = MagicMock(return_value=None)
        probe.fallbacks = {}
        with pytest.raises(RuntimeError, match="keyframe upload failed"):
            probe._first_part_start_image(0)

        # STR-61: _upload_reference_sheet raises RuntimeError when upload returns None
        probe._output_dir = str(tmp_path)
        probe._panels_for = {0: ("alice",)}
        sheets_dir = Path(manifest.character_sheets_dir(str(tmp_path)))
        sheets_dir.mkdir(parents=True)
        import cv2
        cv2.imwrite(str(sheets_dir / "alice_sheet.png"), np.zeros((16, 16, 3), dtype=np.uint8))
        with pytest.raises(RuntimeError, match="reference sheet upload failed"):
            probe._upload_reference_sheet(0)

    def test_vace_portrait_upload_failure_lookup_and_workflow_routing(self, tmp_path):
        """STR-62, STR-63, STR-64: VACE ignores failed scp, looks up uploaded portrait, and uses VACE workflow."""
        strat = object.__new__(RunPodVaceStrategy)
        strat._portraits = {"hero": str(tmp_path / "hero.png")}
        strat._uploaded_portraits = {}
        strat._character_shot_map = {0: ["hero"]}
        strat._session = MagicMock()

        # STR-62: failed scp_to must not mark portrait uploaded
        strat._session.scp_to.return_value = subprocess.CompletedProcess([], 1, "", "err")
        strat._upload_portraits()
        assert strat._uploaded_portraits == {}

        # STR-63: uploaded portrait returned by _first_part_start_image
        strat._uploaded_portraits = {"hero": "hero.png"}
        assert strat._first_part_start_image(0) == "hero.png"

        # STR-64: start_image routes to VACE workflow (WanVaceToVideo)
        wf = strat._build_clip_workflow("p", 0, 33, start_image="hero.png")
        assert any(n["class_type"] == "WanVaceToVideo" for n in wf.values())
