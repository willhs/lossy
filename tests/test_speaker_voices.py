"""speaker_voices: stage 4's who-is-who clause and the per-line voice pass (task 0021).

Everything here runs with no model call; the Gemini client is faked where a run is driven.
"""

import argparse
import importlib.util
import io
import json
import os
import wave
from types import SimpleNamespace
from unittest.mock import MagicMock

import numpy as np
import pytest

import manifest
import speaker_voices as sv
from encode import candidate_clauses

LUKE = {"name": "luke", "display_name": "Luke", "design": False, "shots": [0, 1],
        "description": "A real man, early 20s. He has a slim build, fair skin, and short, "
                       "light-blonde hair with a side-parted cut. His eyes are blue."}
HAN = {"name": "han", "display_name": "Han", "design": False, "shots": [1],
       "description": "A real man in his 30s with a lean, athletic build. His hair is dark brown, "
                      "medium-length, and wavy, brushed back from his forehead with a natural part."}
LEIA = {"name": "leia", "display_name": "Leia", "design": False, "shots": [2],
        "description": "A real woman, 20s, with fair skin and a slender build. She has dark brown hair."}
BEN = {"name": "ben", "display_name": "Ben", "design": False, "shots": [2],
       "description": "A real man, 60 years old. He has a medium build."}
DROID = {"name": "droid", "display_name": "Droid", "design": True, "shots": [0],
         "description": "A mechanical robot with a polished, golden-hued metallic exterior. The head is round."}
TRAITS = {c["name"]: sv.traits_of(c) for c in (LUKE, HAN, LEIA, BEN, DROID)}


def voice(sex="male", age=None, same=None):
    return sv.VoiceTraits(sex=sex, age_band=None if age is None else sv.AGE_BANDS.index(age),
                          accent="", same_as_previous=same)


# --- step 2: who is who -------------------------------------------------------------------------

class TestTraitsOf:
    def test_person_reads_sex_age_build_hair(self):
        t = TRAITS["luke"]
        assert (t.sex, t.age, t.age_band) == ("male", "early 20s", 2)
        assert t.build == "slim build"
        assert t.hair == "short, light-blonde hair"

    def test_hair_is_sentence_keeps_short_chunks_only(self):
        t = TRAITS["han"]
        assert (t.sex, t.age_band, t.build) == ("male", 3, "lean, athletic build")
        assert t.hair == "dark brown, medium-length, and wavy hair"

    def test_woman_and_years_old(self):
        assert TRAITS["leia"].sex == "female"
        assert (TRAITS["ben"].age, TRAITS["ben"].age_band) == ("60 years old", 4)

    def test_design_has_no_person_traits(self):
        t = TRAITS["droid"]
        assert (t.sex, t.age_band, t.build, t.hair) == (None, None, None, None)

    def test_description_without_matches_gives_none(self):
        t = sv.traits_of({"name": "x", "description": "Someone."})
        assert (t.sex, t.age, t.build, t.hair, t.display_name) == (None, None, None, None, "x")


class TestWhoIsWho:
    def test_two_men_of_a_two_hander_read_differently(self):
        luke, han = sv.who_is_who(TRAITS["luke"]), sv.who_is_who(TRAITS["han"])
        assert luke == "Luke: man, early 20s; slim build; short, light-blonde hair"
        assert han.startswith("Han: man, 30s; lean, athletic build")
        assert luke[5:] != han[4:]

    def test_costume_is_appended(self):
        assert sv.who_is_who(TRAITS["leia"], "wears a white dress").endswith("; wears a white dress")

    def test_design_is_its_first_sentence(self):
        expected = "Droid: A mechanical robot with a polished, golden-hued metallic exterior"
        assert sv.who_is_who(TRAITS["droid"]) == expected


class TestCostumeAt:
    SCENES = [{"first_shot": 0, "last_shot": 4, "costumes": {"luke": "He wears a white tunic."}},
              {"first_shot": 5, "last_shot": 9, "costumes": {"leia": "She is wearing a white dress."}}]

    def test_scene_lookup_and_pronoun_dropped(self):
        assert sv.costume_at(self.SCENES, 3, "luke") == "wears a white tunic"
        assert sv.costume_at(self.SCENES, 7, "leia") == "wears a white dress"

    def test_missing_person_or_scene_is_none(self):
        assert sv.costume_at(self.SCENES, 7, "luke") is None
        assert sv.costume_at(self.SCENES, 99, "luke") is None


def test_stage4_candidate_text_uses_the_scene_of_the_line():
    shots = [{"index": 0, "start_s": 0.0, "end_s": 5.0}, {"index": 1, "start_s": 5.0, "end_s": 10.0}]
    scenes = [{"first_shot": 1, "last_shot": 1, "costumes": {"han": "He wears a black vest."}}]
    text = candidate_clauses({"start_s": 6.0, "end_s": 7.0}, shots, ["luke", "han", "ghost"], TRAITS, scenes)
    assert text == ("luke (Luke: man, early 20s; slim build; short, light-blonde hair) | "
                    "han (Han: man, 30s; lean, athletic build; dark brown, medium-length, and wavy hair; "
                    "wears a black vest) | ghost")


# --- step 3: the voice read and the pick ---------------------------------------------------------

class TestParseVoiceEntry:
    def test_vocabulary(self):
        v = sv.parse_voice_entry({"sex": "Female", "age": "young adult", "accent": "British",
                                  "same_voice_as_previous": "no"})
        assert v == sv.VoiceTraits("female", 2, "British", False)

    def test_anything_else_is_unclear(self):
        v = sv.parse_voice_entry({"sex": "robot", "age": "ancient", "same_voice_as_previous": "maybe"})
        assert (v.sex, v.age_band, v.same_as_previous) == ("unclear", None, None)


class TestFits:
    def test_sex_mismatch_rules_out(self):
        assert not sv.fits(TRAITS["leia"], voice("male"))
        assert sv.fits(TRAITS["leia"], voice("unclear"))

    def test_age_one_band_either_side(self):
        assert sv.fits(TRAITS["luke"], voice(age="adult"))       # 20s vs adult: one band
        assert not sv.fits(TRAITS["luke"], voice(age="older"))
        assert not sv.fits(TRAITS["ben"], voice(age="young adult"))

    def test_design_fits_any_voice(self):
        assert sv.fits(TRAITS["droid"], voice("female", "child"))


class TestPickLine:
    def test_no_voice_keeps_text(self):
        assert sv.pick_line("han", ["han", "luke"], None, None, TRAITS) == sv.Pick("han", "text: no voice read")

    def test_same_voice_keeps_previous_speaker(self):
        p = sv.pick_line("han", ["luke", "han"], voice(same=True), "luke", TRAITS)
        assert p.character == "luke"

    def test_change_of_voice_moves_off_the_previous_speaker(self):
        # the text model picked Luke twice in a row; the voice says the speaker changed
        p = sv.pick_line("luke", ["luke", "han"], voice(same=False), "luke", TRAITS)
        assert p == sv.Pick("han", "voice: first fitting person")

    def test_text_pick_stands_when_the_voice_fits(self):
        assert sv.pick_line("han", ["luke", "han"], voice(same=False), "luke", TRAITS).character == "han"

    def test_sex_overrides_a_wrong_text_pick(self):
        assert sv.pick_line("han", ["han", "leia"], voice("female"), None, TRAITS).character == "leia"

    def test_nothing_fits_keeps_text(self):
        p = sv.pick_line("han", ["han", "luke"], voice("female"), None, TRAITS)
        assert p == sv.Pick("han", "text: no candidate fits the voice")

    def test_same_voice_but_previous_does_not_fit_is_not_kept(self):
        p = sv.pick_line("leia", ["han", "leia"], voice("female", same=True), "han", TRAITS)
        assert p.character == "leia"

    def test_pick_is_always_a_candidate_text_pick_or_narrator(self):
        for prev in (None, "luke", "narrator", "ben"):
            for same in (True, False, None):
                for sex in ("male", "female", "unclear"):
                    p = sv.pick_line("narrator", ["han", "luke"], voice(sex, same=same), prev, TRAITS)
                    assert p.character in {"han", "luke", "narrator"}


def test_pick_speakers_follows_turn_taking_in_film_order():
    # a two-hander: Luke, Han, Luke; the text model said Luke for all three
    text = {0: "luke", 1: "luke", 2: "luke"}
    cands = {i: ["luke", "han"] for i in range(3)}
    voices = {0: voice(), 1: voice(same=False), 2: voice(same=False)}
    picks = sv.pick_speakers(3, text, cands, voices, TRAITS)
    assert [picks[i].character for i in range(3)] == ["luke", "han", "luke"]


def test_pick_speakers_skips_lines_with_nothing_and_resets_turns():
    picks = sv.pick_speakers(3, {0: "luke", 2: "han"}, {0: ["luke"], 2: ["han", "luke"]},
                             {2: voice(same=True)}, TRAITS)
    assert set(picks) == {0, 2}
    assert picks[2].character == "han"     # line 1 has nothing, so "same as previous" has no speaker to keep


# --- task 0022: designs stop absorbing lines ----------------------------------------------------

R2 = {"name": "r2", "display_name": "R2", "design": True, "shots": [0, 1, 2],
      "description": "A small domed astromech robot."}
T2 = {**TRAITS, "r2": sv.traits_of(R2)}


class TestDesignsDoNotAbsorbLines:
    def test_a_design_is_never_the_fallback_for_a_human_voice(self):
        # v5: the text pick (Leia) did not fit a male voice, so the first fitting candidate, a droid, took it
        p = sv.pick_line("leia", ["droid", "leia", "han"], voice("male"), None, TRAITS)
        assert p == sv.Pick("han", "voice: first fitting person")

    def test_only_designs_fit_then_the_text_pick_stands(self):
        p = sv.pick_line("leia", ["droid", "leia"], voice("male"), None, TRAITS)
        assert p == sv.Pick("leia", "text: no candidate fits the voice")

    def test_a_speaking_design_is_kept_as_the_text_pick(self):
        assert sv.pick_line("droid", ["droid", "han"], voice("male"), None, TRAITS).character == "droid"

    def test_a_silent_design_is_never_picked_by_the_voice(self):
        silent = frozenset({"r2"})
        assert sv.pick_line("r2", ["r2", "luke"], voice("male"), None, T2, silent).character == "luke"
        # nor carried by "same voice as previous"
        assert sv.pick_line("luke", ["r2", "luke"], voice(same=True), "r2", T2, silent).character == "luke"

    def test_film_order_the_droid_does_not_spread(self):
        text = {0: "r2", 1: "leia", 2: "leia"}
        cands = {i: ["r2", "leia", "luke"] for i in range(3)}
        voices = {0: voice("male"), 1: voice("male", same=True), 2: voice("male", same=True)}
        picks = sv.pick_speakers(3, text, cands, voices, T2, frozenset({"r2"}))
        assert "r2" not in {p.character for p in picks.values()}


# --- task 0022: same speaker from embeddings --------------------------------------------------------

def unit(*xs):
    v = np.array(xs, dtype=float)
    return v / np.linalg.norm(v)


A, A2, B, C = unit(1, 0, 0), unit(0.95, 0.05, 0), unit(0, 1, 0), unit(0.5, 0.5, 0.7)


class TestCalibrate:
    def test_cuts_from_opposite_sex_reads_and_line_halves(self):
        vecs = {0: A, 1: B, 2: A2}
        voices = {0: voice("male"), 1: voice("female"), 2: voice("male")}
        cuts = sv.calibrate(vecs, voices, half_cosines=[0.9, 0.8, 0.7])
        assert cuts.same == pytest.approx(max(A @ B, A2 @ B))   # 95th percentile of the two cross cosines
        assert cuts.diff == pytest.approx(min(0.7, cuts.same))

    def test_no_opposite_sexes_cannot_calibrate(self):
        with pytest.raises(ValueError):
            sv.calibrate({0: A}, {0: voice("male")}, [0.9])


def test_turn_links_same_different_unclear_and_missing():
    cuts = sv.Cuts(same=0.9, diff=0.3)
    vecs = {0: A, 1: A2, 2: B, 3: C, 5: B}
    links = sv.turn_links(6, vecs, cuts)
    assert links == {1: True, 2: False, 3: None}    # C is ~0.5-0.6 from B: unclear; 4 has no vector


def test_neighbour_votes_count_close_lines_text_picks():
    cuts = sv.Cuts(same=0.9, diff=0.3)
    vecs = {0: A, 1: A2, 2: A, 3: B}
    votes = sv.neighbour_votes(vecs, {0: "han", 1: "han", 2: "luke", 3: "leia"}, cuts)
    assert votes[2] == {"han": 2}
    assert votes[0] == {"han": 1, "luke": 1}
    assert 3 not in votes


class TestNeighbourVoteInThePick:
    def test_a_clear_vote_overrides_the_text_pick(self):
        p = sv.pick_line("han", ["han", "luke"], voice(), None, TRAITS, votes={"luke": 5, "han": 2})
        assert p == sv.Pick("luke", "voice: neighbours")

    def test_a_vote_needs_a_majority_and_two_voters(self):
        tie = {"luke": 3, "han": 3}
        assert sv.pick_line("han", ["han", "luke"], voice(), None, TRAITS, votes=tie).character == "han"
        assert sv.pick_line("han", ["han", "luke"], voice(), None, TRAITS, votes={"luke": 1}).character == "han"

    def test_votes_only_reach_fitting_candidates(self):
        p = sv.pick_line("han", ["han", "leia", "luke"], voice("male"), None, TRAITS, votes={"leia": 9, "luke": 2})
        assert p.character == "luke"      # Leia does not fit a male voice; Luke has the pool's majority

    def test_links_replace_the_models_same_voice_read(self):
        text = {0: "luke", 1: "luke", 2: "luke"}
        cands = {i: ["luke", "han"] for i in range(3)}
        voices = {i: voice(same=True) for i in range(3)}       # the model's read says one voice throughout
        picks = sv.pick_speakers(3, text, cands, voices, TRAITS, links={1: False, 2: False})
        assert [picks[i].character for i in range(3)] == ["luke", "han", "luke"]


def test_embeddings_round_trip(tmp_path):
    path = sv.save_embeddings(str(tmp_path), "m", {3: A, 7: B}, [(A, A2)])
    assert path.endswith(sv.EMBED_FILE)
    emb = sv.load_embeddings(str(tmp_path))
    assert emb.model == "m" and sorted(emb.vecs) == [3, 7]
    assert emb.half_cosines == [pytest.approx(float(A @ A2))]


def test_line_spans_skip_short_lines_and_halve_long_ones():
    import speaker_embed
    whole, long = speaker_embed.line_spans([{"start_s": 0, "end_s": 0.3}, {"start_s": 1, "end_s": 2},
                                           {"start_s": 5, "end_s": 9}])
    assert sorted(whole) == [1, 2] and long == {2: (5.0, 7.0)}


def _wav(seconds: float, rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x01\x00" * int(seconds * rate))
    return buf.getvalue()


class TestClipWav:
    def test_line_plus_pad_clamped_to_the_file(self, tmp_path):
        path = tmp_path / "a.wav"
        path.write_bytes(_wav(10))
        with wave.open(str(path), "rb") as w:
            mid = sv.clip_wav(w, 4.0, 5.0)
            start = sv.clip_wav(w, 0.2, 1.0)
            end = sv.clip_wav(w, 9.5, 10.0)
        lengths = []
        for data in (mid, start, end):
            with wave.open(io.BytesIO(data), "rb") as c:
                assert (c.getframerate(), c.getnchannels()) == (16000, 1)
                lengths.append(c.getnframes() / 16000)
        assert lengths == [3.0, 2.0, 1.5]


def test_batches():
    assert sv.batches(list(range(5)), 2) == [[0, 1], [2, 3], [4]]


def _encode_dir(tmp_path):
    shots = [{"index": 0, "start_s": 0.0, "end_s": 5.0, "duration_s": 5.0},
             {"index": 1, "start_s": 5.0, "end_s": 10.0, "duration_s": 5.0}]
    dialog = [{"text": "Hi.", "start_s": 1.0, "end_s": 2.0},
              {"text": "Hello.", "start_s": 6.0, "end_s": 7.0},
              {"text": "Bye.", "start_s": 8.0, "end_s": 9.0}]
    manifest.save_shots(str(tmp_path), shots, dialog)
    (tmp_path / "characters.json").write_text(json.dumps({"characters": [LUKE, HAN]}))
    (tmp_path / "speakers.json").write_text(json.dumps({"format": "v1", "model": "m", "assignments": {
        "0": {"character": "luke", "confidence": 0.9}, "1": {"character": "luke", "confidence": 0.5},
        "2": {"character": "luke", "confidence": 0.5}}}))
    (tmp_path / "audio.wav").write_bytes(_wav(10))


def test_run_voices_writes_traits_and_picks_and_is_idempotent(tmp_path, monkeypatch):
    _encode_dir(tmp_path)
    reply = {"lines": [{"line": 0, "sex": "male", "age": "young adult", "same_voice_as_previous": "unclear"},
                       {"line": 1, "sex": "male", "age": "adult", "same_voice_as_previous": "no"},
                       {"line": 2, "sex": "male", "age": "young adult", "same_voice_as_previous": "no"}]}
    client = MagicMock()
    client.models.generate_content.return_value = SimpleNamespace(text=json.dumps(reply))
    monkeypatch.setattr("encode_stages._client", lambda: client)
    args = argparse.Namespace(output_dir=str(tmp_path), video="unused.mp4", candidate_pad=1, workers=1)

    sv.run_voices(args)
    out = json.loads((tmp_path / "speakers.json").read_text())
    assert [out["assignments"][k]["character"] for k in "012"] == ["luke", "han", "luke"]
    assert out["assignments"]["1"]["text_pick"] == "luke"
    assert (tmp_path / sv.TEXT_PICKS_FILE).exists()
    sent = client.models.generate_content.call_args.kwargs["contents"][0].parts
    assert sum(1 for p in sent if p.inline_data is not None) == 3      # one clip per line, no context for line 0

    sv.run_voices(args)     # cached traits, text picks from speakers_text.json: same answer, no new call
    assert client.models.generate_content.call_count == 1
    assert json.loads((tmp_path / "speakers.json").read_text()) == out

    # stage4 run again: its new text picks replace the kept ones
    (tmp_path / "speakers.json").write_text(json.dumps({"format": "v1", "model": "m", "assignments": {
        "0": {"character": "han", "confidence": 0.9}}}))
    sv.run_voices(args)
    assert json.loads((tmp_path / "speakers.json").read_text())["assignments"]["0"]["text_pick"] == "han"


# --- the ledger books audio at the audio price ---------------------------------------------------

_path = os.path.join(os.path.dirname(__file__), "..", "docs/research/0050-sw4-automated-name-free-encode/run_encode.py")
_spec = importlib.util.spec_from_file_location("run_encode_0050", _path)


@pytest.fixture
def run_encode():
    mod = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(mod)
    return mod


def test_ledger_prices_audio_tokens_apart(run_encode):
    usage = SimpleNamespace(prompt_tokens_details=[SimpleNamespace(modality="TEXT", token_count=1000),
                                                   SimpleNamespace(modality="MediaModality.AUDIO", token_count=4000)])
    assert run_encode.audio_tokens_of(usage) == 4000
    price = run_encode.price_of("gemini-3.1-flash-lite", "standard")
    assert run_encode.cost(price, 5000, 100, 4000) == pytest.approx(1000 * 0.25e-6 + 4000 * 0.50e-6 + 100 * 1.50e-6)


def test_estimate_counts_audio_by_bytes(run_encode):
    from google.genai import types

    part = types.Part.from_bytes(data=b"\0" * 320_000, mime_type="audio/wav")     # 10 s
    price = run_encode.price_of("gemini-3.1-flash-lite", "standard")
    est = run_encode.estimate([types.Content(role="user", parts=[part])], price)
    assert est == pytest.approx(run_encode.TOKENS_BASE * 0.25e-6 + 321 * 0.50e-6
                                + run_encode.OUT_CEILING * 1.50e-6)


def test_run_voices_no_ask_repicks_from_saved_reads_and_embeddings(tmp_path, monkeypatch):
    _encode_dir(tmp_path)
    traits = {"model": "some-other-model", "pad_s": sv.PAD_S, "lines": {
        str(i): {"sex": "male", "age_band": None, "accent": "", "same_as_previous": True} for i in range(3)}}
    (tmp_path / sv.TRAITS_FILE).write_text(json.dumps(traits))
    monkeypatch.setattr("encode_stages._client", lambda: pytest.fail("no model call with --no-ask"))
    args = argparse.Namespace(output_dir=str(tmp_path), video="unused.mp4", candidate_pad=1, workers=1, no_ask=True)
    sv.run_voices(argparse.Namespace(**{**vars(args), "embeddings": False}))
    out = json.loads((tmp_path / "speakers.json").read_text())
    assert [out["assignments"][k]["character"] for k in "012"] == ["luke"] * 3   # the read says one voice
    assert out["voices"]["embeddings"] is None

    # embeddings say line 1 is a different voice from 0 and 2 (A, B, A); calibration needs a female read
    traits["lines"]["1"]["sex"] = "female"
    (tmp_path / sv.TRAITS_FILE).write_text(json.dumps(traits))
    (tmp_path / "characters.json").write_text(json.dumps({"characters": [LUKE, HAN, {**LEIA, "shots": [1]}]}))
    sv.save_embeddings(str(tmp_path), "m", {0: A, 1: B, 2: A2}, [(A, A2)])
    sv.run_voices(args)
    out = json.loads((tmp_path / "speakers.json").read_text())
    assert out["voices"]["embeddings"]["lines"] == 3
    assert out["assignments"]["1"]["character"] == "leia"


# --- task 0023: seed names from certain lines, nearest seeded voice ------------------------------

class TestSeedLines:
    def test_one_fitting_candidate_that_stage4_also_picked_is_a_seed(self):
        vecs = {0: A, 1: A2, 2: B, 3: B}
        cands = {0: ["luke"], 1: ["luke", "leia"], 2: ["han"], 3: ["luke", "han"]}
        text = {0: "luke", 1: "luke", 2: "luke", 3: "han"}
        voices = {0: voice("male"), 1: voice("male"), 2: voice("male"), 3: voice("male")}
        seeds = sv.seed_lines(vecs, text, cands, voices, TRAITS)
        # 1: Leia drops out on a male voice, so Luke is alone; 2: text disagrees; 3: two men left
        assert seeds == {0: "luke", 1: "luke"}

    def test_silent_designs_and_lines_without_a_vector_are_not_seeds(self):
        cands = {0: ["droid", "luke"], 1: ["luke"]}
        text = {0: "luke", 1: "luke"}
        seeds = sv.seed_lines({0: A}, text, cands, {}, TRAITS, silent=frozenset({"droid"}))
        assert seeds == {0: "luke"}      # line 1 has no vector
        assert sv.seed_lines({0: A}, text, cands, {}, TRAITS) == {}   # a speaking design stays in the pool


class TestVoiceCentroids:
    def test_unit_mean_bias_and_min_seeds(self):
        vecs = {0: A, 1: A2, 2: B, 3: C}
        cents = sv.voice_centroids(vecs, {0: "luke", 1: "luke", 2: "han"})
        assert set(cents) == {"luke"}                       # han has one seed
        c = cents["luke"]
        assert np.linalg.norm(c.vec) == pytest.approx(1.0)
        assert c.seeds == 2
        assert c.bias == pytest.approx(np.mean([v @ c.vec for v in vecs.values()]))

    def test_no_seeds_no_voices(self):
        assert sv.voice_centroids({0: A}, {}) == {}


class TestPickSeeded:
    FALLBACK = sv.Pick("han", "text, voice fits")

    def cents(self, luke_bias=0.0, han_bias=0.0):
        return {"luke": sv.VoiceCentroid(A, luke_bias, 3), "han": sv.VoiceCentroid(B, han_bias, 3)}

    def test_seed_keeps_its_name(self):
        p = sv.pick_seeded(0, B, "han", ["luke", "han"], {0: "luke"}, self.cents(), self.FALLBACK)
        assert p == sv.Pick("luke", "seed: certain line")

    def test_nearest_seeded_voice_overrides_the_text_pick(self):
        p = sv.pick_seeded(5, A2, "han", ["luke", "han"], {}, self.cents(), self.FALLBACK)
        assert p == sv.Pick("luke", "voice: nearest seeded voice")

    def test_bias_stops_an_average_voice_winning(self):
        # v is a little nearer luke; with luke's voice close to everyone (a role of many people), han wins
        v = unit(0.6, 0.55, 0)
        assert sv.pick_seeded(5, v, "han", ["luke", "han"], {}, self.cents(), self.FALLBACK).character == "luke"
        assert sv.pick_seeded(5, v, "han", ["luke", "han"], {}, self.cents(luke_bias=0.2),
                              self.FALLBACK).character == "han"

    def test_conflicts_keep_the_fallback(self):
        cents = self.cents()
        # text pick has no voice: cannot be compared, not forced onto a seeded name
        assert sv.pick_seeded(5, A, "ben", ["ben", "luke", "han"], {}, cents, self.FALLBACK) == self.FALLBACK
        # text pick is not a candidate (narrator)
        assert sv.pick_seeded(5, A, "narrator", ["luke", "han"], {}, cents, self.FALLBACK) == self.FALLBACK
        # only one scored candidate, or no vector
        assert sv.pick_seeded(5, A, "han", ["han", "ben"], {}, cents, self.FALLBACK) == self.FALLBACK
        assert sv.pick_seeded(5, None, "han", ["luke", "han"], {}, cents, self.FALLBACK) == self.FALLBACK


def test_run_voices_seeded_names_lines_from_certain_lines(tmp_path, monkeypatch):
    shots = [{"index": k, "start_s": 5.0 * k, "end_s": 5.0 * (k + 1), "duration_s": 5.0} for k in range(6)]
    dialog = [{"text": f"l{k}", "start_s": 5.0 * k + 1, "end_s": 5.0 * k + 2} for k in range(6)]
    manifest.save_shots(str(tmp_path), shots, dialog)
    # shots 0,1: Luke alone; 2,3: Han alone; 4,5: both. Leia in 5 gives calibration a female voice.
    luke, han = {**LUKE, "shots": [0, 1, 4, 5]}, {**HAN, "shots": [2, 3, 4, 5]}
    (tmp_path / "characters.json").write_text(json.dumps({"characters": [luke, han, {**LEIA, "shots": [5]}]}))
    text = {0: "luke", 1: "luke", 2: "han", 3: "han", 4: "han", 5: "leia"}
    (tmp_path / "speakers.json").write_text(json.dumps({"format": "v1", "model": "m", "assignments": {
        str(k): {"character": n, "confidence": 0.5} for k, n in text.items()}}))
    traits = {"model": "m", "pad_s": sv.PAD_S, "lines": {
        str(k): {"sex": "female" if k == 5 else "male", "age_band": None, "accent": "", "same_as_previous": None}
        for k in range(6)}}
    (tmp_path / sv.TRAITS_FILE).write_text(json.dumps(traits))
    sv.save_embeddings(str(tmp_path), "m", {0: A, 1: A2, 2: B, 3: B, 4: unit(0.9, 0.1, 0.1), 5: C}, [(A, A2)])
    monkeypatch.setattr("encode_stages._client", lambda: pytest.fail("no model call with --no-ask"))
    args = argparse.Namespace(output_dir=str(tmp_path), video="unused.mp4", candidate_pad=0, workers=1,
                              no_ask=True, seeded=True)
    sv.run_voices(args)
    out = json.loads((tmp_path / "speakers.json").read_text())
    a = out["assignments"]
    assert a["4"]["character"] == "luke" and a["4"]["basis"] == "voice: nearest seeded voice"
    assert a["0"]["basis"] == "seed: certain line"
    assert out["voices"]["embeddings"]["seeded"]["voices"] == {"han": 2, "luke": 2}
