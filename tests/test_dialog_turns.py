"""Task 0024: two-speaker subtitles split into one dialog line per turn, and what follows from it."""

import argparse
import json

import numpy as np
import pytest

import dialog_turns as dt
import manifest
import speaker_voices as sv


def line(text, a=0.0, b=2.0):
    return {"text": text, "start_s": a, "end_s": b}


class TestTurnsOf:
    def test_dialogue_dashes_split(self):
        assert dt.turns_of("- Are you safe? - For the moment. ") == ["Are you safe?", "For the moment."]
        assert dt.turns_of("-Where? -Anywhere!") == ["Where?", "Anywhere!"]     # SRT lines joined by a space
        assert dt.turns_of("- One. - Two. - Three.") == ["One.", "Two.", "Three."]

    def test_one_speaker_lines_stay_whole(self):
        for text in ("There's no life-forms.", "- Just one turn.", "I was -- I mean.", "-- trailing off. - no"):
            assert dt.turns_of(text) == [text]

    def test_hyphen_inside_a_turn_is_kept(self):
        assert dt.turns_of("- Life-forms? - None.") == ["Life-forms?", "None."]


class TestSplitTurns:
    def test_turns_share_the_span_by_letters_and_are_marked(self):
        out = dt.split_turns([line("Hello.", 0, 1), line("- Hi. - Hello there.", 10.0, 13.0), line("Bye.", 20, 21)])
        assert [d["text"] for d in out] == ["Hello.", "Hi.", "Hello there.", "Bye."]
        hi, there = out[1], out[2]
        assert (hi["start_s"], hi["end_s"], there["end_s"]) == (10.0, round(10.0 + 3.0 * 3 / 14, 3), 13.0)
        assert there["start_s"] == hi["end_s"]                       # contiguous, covers the subtitle
        assert (hi["part"], there["part"]) == ([0, 2], [1, 2])
        assert "part" not in out[0] and "part" not in out[3]

    def test_idempotent(self):
        once = dt.split_turns([line("- A? - B.")])
        assert dt.split_turns(once) == once

    def test_subtitle_of_maps_turns_back(self):
        out = dt.split_turns([line("x"), line("- A? - B."), line("y"), line("- C. - D. - E.")])
        assert manifest.subtitle_of(out) == [0, 1, 1, 2, 3, 3, 3]
        assert manifest.subtitle_of([line("x"), line("y")]) == [0, 1]


def test_split_dialog_remaps_an_encode(tmp_path):
    shots = [{"index": 0, "start_s": 0.0, "end_s": 10.0, "duration_s": 10.0}]
    manifest.save_shots(str(tmp_path), shots, [line("Hi.", 0, 1), line("- Safe? - For now.", 2, 4), line("Go.", 5, 6)])
    (tmp_path / "speakers_text.json").write_text(json.dumps({"model": "m", "assignments": {
        "0": {"character": "luke"}, "1": {"character": "c3po"}, "2": {"character": "han"}}}))
    (tmp_path / "speakers.json").write_text(json.dumps({"voices": {}, "assignments": {}}))
    (tmp_path / sv.TRAITS_FILE).write_text(json.dumps({"model": "m", "lines": {
        "0": {"sex": "male"}, "1": {"sex": "unclear"}, "2": {"sex": "male"}}}))
    sv.save_embeddings(str(tmp_path), "m", {0: np.ones(3)}, [])
    dt.run_split_dialog(argparse.Namespace(output_dir=str(tmp_path)))

    _, dialog = manifest.load_shots(str(tmp_path))
    assert [d["text"] for d in dialog] == ["Hi.", "Safe?", "For now.", "Go."]
    a = json.loads((tmp_path / "speakers_text.json").read_text())["assignments"]
    assert a == {"0": {"character": "luke"}, "1": {"character": "c3po", "inherited": True},
                 "2": {"character": "c3po", "inherited": True}, "3": {"character": "han"}}
    assert set(json.loads((tmp_path / sv.TRAITS_FILE).read_text())["lines"]) == {"0", "3"}
    assert not (tmp_path / "speakers.json").exists() and not (tmp_path / sv.EMBED_FILE).exists()
    with pytest.raises(SystemExit):
        dt.run_split_dialog(argparse.Namespace(output_dir=str(tmp_path)))     # never split twice


A, B = np.array([1.0, 0, 0]), np.array([0, 1.0, 0])


def unit(*xs):
    v = np.array(xs, dtype=float)
    return v / np.linalg.norm(v)


class TestDistinctTurns:
    CENTS = {"luke": sv.VoiceCentroid(A, 0.0, 3), "han": sv.VoiceCentroid(B, 0.0, 3)}
    DIALOG = [line("x"), {**line("a"), "part": [0, 2]}, {**line("b"), "part": [1, 2]}]
    CANDS = {1: ["luke", "han"], 2: ["luke", "han"]}

    def picks(self, b1=sv.VOICE_NEAREST, b2=sv.VOICE_NEAREST, n1="luke", n2="luke"):
        return {0: sv.Pick("luke", sv.VOICE_NEAREST), 1: sv.Pick(n1, b1), 2: sv.Pick(n2, b2)}

    def test_the_less_certain_turn_takes_its_runner_up(self):
        vecs = {1: unit(1, 0.1, 0), 2: unit(1, 0.8, 0)}       # turn 2 is the closer call
        out = sv.distinct_turns(self.picks(), self.DIALOG, vecs, self.CANDS, self.CENTS)
        assert out[1] == sv.Pick("luke", sv.VOICE_NEAREST)
        assert out[2] == sv.Pick("han", sv.OTHER_TURN)
        assert out[0].character == "luke"                     # an unsplit line is never touched

    def test_seeds_and_text_picks_never_move(self):
        vecs = {1: unit(1, 0.1, 0), 2: unit(1, 0.8, 0)}
        out = sv.distinct_turns(self.picks(b2="seed: certain line"), self.DIALOG, vecs, self.CANDS, self.CENTS)
        assert out[1] == sv.Pick("han", sv.OTHER_TURN)        # the seed keeps luke, the other turn moves
        both_fixed = self.picks(b1="text, voice fits", b2="seed: certain line")
        assert sv.distinct_turns(both_fixed, self.DIALOG, vecs, self.CANDS, self.CENTS) == both_fixed

    def test_different_names_or_no_alternative_left_alone(self):
        vecs = {1: A, 2: B}
        p = self.picks(n2="han")
        assert sv.distinct_turns(p, self.DIALOG, vecs, self.CANDS, self.CENTS) == p
        p = self.picks()
        assert sv.distinct_turns(p, self.DIALOG, vecs, {1: ["luke"], 2: ["luke"]}, self.CENTS) == p


def test_run_voices_inherited_picks_never_seed(tmp_path, monkeypatch):
    """Two Luke-only turns inherit stage 4's 'luke': with their own picks they would seed Luke's voice."""
    shots = [{"index": k, "start_s": 5.0 * k, "end_s": 5.0 * (k + 1), "duration_s": 5.0} for k in range(3)]
    dialog = [line("a", 1, 2), line("b", 6, 7), {**line("c", 11, 12), "part": [0, 2]},
              {**line("d", 12, 13), "part": [1, 2]}]
    manifest.save_shots(str(tmp_path), shots, dialog)
    luke = {"name": "luke", "display_name": "Luke", "design": False, "shots": [0, 1, 2],
            "description": "A real man, early 20s."}
    leia = {"name": "leia", "display_name": "Leia", "design": False, "shots": [],
            "description": "A real woman, 20s."}
    (tmp_path / "characters.json").write_text(json.dumps({"characters": [luke, leia]}))
    assign = {"0": {"character": "luke"}, "1": {"character": "luke"},
              "2": {"character": "luke", "inherited": True}, "3": {"character": "luke", "inherited": True}}
    (tmp_path / "speakers.json").write_text(json.dumps({"format": "v1", "model": "m", "assignments": assign}))
    traits = {"model": "m", "pad_s": sv.PAD_S, "lines": {
        "0": {"sex": "male", "age_band": None, "accent": "", "same_as_previous": None},
        "1": {"sex": "female", "age_band": None, "accent": "", "same_as_previous": None}}}
    (tmp_path / sv.TRAITS_FILE).write_text(json.dumps(traits))
    sv.save_embeddings(str(tmp_path), "m", {0: A, 1: B, 2: A, 3: A}, [(A, A)])
    monkeypatch.setattr("encode_stages._client", lambda: pytest.fail("no model call with --no-ask"))
    sv.run_voices(argparse.Namespace(output_dir=str(tmp_path), video="unused.mp4", candidate_pad=0, workers=1,
                                     no_ask=True, seeded=True))
    seeded = json.loads((tmp_path / "speakers.json").read_text())["voices"]["embeddings"]["seeded"]
    # line 0 is the only own-pick seed (line 1's female read rules Luke out): one seed, no voice
    assert seeded["seeds"] == 1 and seeded["inherited_text_picks"] == 2 and seeded["voices"] == {}
