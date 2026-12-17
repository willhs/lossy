"""Encode stages that replace hand-made decoder inputs (ADR 0011, research 0050)."""

import argparse
import json

import pytest

import encode
import encode_stages as es
import keyframes
import manifest


def _chars():
    return [
        {"name": "luke", "display_name": "Luke Skywalker", "description": "A real man, age 20.",
         "design": False, "shots": [0, 1, 2]},
        {"name": "vader", "display_name": "Darth Vader", "description": "A tall figure in black armour.",
         "design": True, "shots": [1]},
        {"name": "leia", "display_name": "Princess Leia", "description": "A real woman, age 19.",
         "design": False, "shots": [2]},
    ]


def test_neutral_ids_mark_kind_and_carry_no_name():
    ids = es.neutral_ids(_chars())
    assert ids == {"luke": "p01", "leia": "p02", "vader": "d01"}


def test_rename_bundle_rekeys_every_file_and_drops_names():
    chars = _chars()
    ids = es.neutral_ids(chars)
    speakers = {"model": "m", "assignments": {"0": {"character": "luke", "confidence": 1},
                                               "1": {"character": "narrator", "confidence": 0.2}}}
    costumes = {"scenes": [{"first_shot": 0, "last_shot": 2, "costumes": {"luke": "He wears a tunic."}}]}
    out, spk, vm, cos = es.rename_bundle(chars, speakers, {"luke": "Liam"}, costumes, ids)
    assert [c["name"] for c in out] == ["d01", "p01", "p02"]
    assert all("display_name" not in c and "keep_name" not in c for c in out)
    assert spk["assignments"]["0"]["character"] == "p01"
    assert spk["assignments"]["1"]["character"] == "narrator"
    assert vm == {"p01": "Liam"}
    assert cos["scenes"][0]["costumes"] == {"p01": "He wears a tunic."}


def test_rename_bundle_refuses_a_speaker_outside_the_registry():
    chars = _chars()
    with pytest.raises(ValueError):
        es.rename_bundle(chars, {"assignments": {"0": {"character": "owen"}}}, None, None, es.neutral_ids(chars))


def test_residual_names_finds_whole_words_any_case():
    names = es.registry_names(_chars())
    assert "Luke" in es.residual_names("luke runs", names) or "luke" in es.residual_names("luke runs", names)
    assert es.residual_names("A lukewarm drink", names) == []
    assert "Darth Vader" in es.residual_names("Darth Vader walks", names)


def test_text_units_cover_prompt_text_but_not_dialog():
    shots = [{"index": 0, "description": {"subjects": "Luke", "action": "runs"}, "dialogue": "Hi Luke",
              "temporal_segments": [{"start_s": 0, "end_s": 1, "description": {"action": "Luke jumps"}}]}]
    costumes = {"scenes": [{"first_shot": 0, "last_shot": 0, "costumes": {"luke": "He wears a tunic."}}]}
    uids = {u.uid for u in es.text_units(shots, _chars(), costumes)}
    assert {"s0.subjects", "s0.action", "s0.t0.action", "c.luke", "k0.luke"} <= uids
    assert not any("dialog" in u for u in uids)


def test_apply_rewrites_writes_back_every_kind_of_unit():
    shots = [{"index": 0, "description": {"subjects": "Luke"},
              "temporal_segments": [{"description": {"action": "Luke jumps"}}]}]
    chars = _chars()
    costumes = {"scenes": [{"first_shot": 0, "last_shot": 0, "costumes": {"luke": "He wears X-wing gear."}}]}
    es.apply_rewrites(shots, chars, costumes, {
        "s0.subjects": "A young man", "s0.t0.action": "A young man jumps",
        "c.vader": "A tall armoured figure.", "k0.luke": "He wears a flight suit."})
    assert shots[0]["description"]["subjects"] == "A young man"
    assert shots[0]["temporal_segments"][0]["description"]["action"] == "A young man jumps"
    assert chars[1]["description"] == "A tall armoured figure."
    assert costumes["scenes"][0]["costumes"]["luke"] == "He wears a flight suit."


def test_scene_ranges_cut_at_starts_and_at_max_length():
    assert es.scene_ranges({3}, list(range(6))) == [(0, 2), (3, 5)]
    assert es.scene_ranges(set(), list(range(5)), max_len=2) == [(0, 1), (2, 3), (4, 4)]


def test_per_shot_lines_follow_outfit_ranges_and_cast():
    cast = {10: ["luke"], 11: ["luke"], 12: ["luke", "leia"], 13: ["leia"]}
    outfits = {"luke": [{"first_shot": 10, "last_shot": 11, "wears": "He wears a tunic."},
                        {"first_shot": 12, "last_shot": 13, "wears": "He wears armour."}],
               "leia": [{"first_shot": 10, "last_shot": 13, "wears": "She wears a gown."},
                        {"first_shot": 10, "last_shot": 13, "wears": "not a costume line"}]}
    out = es.per_shot_lines(10, 13, cast, outfits)
    assert out == [
        {"first_shot": 10, "last_shot": 11, "costumes": {"luke": "He wears a tunic."}},
        {"first_shot": 12, "last_shot": 12, "costumes": {"luke": "He wears armour.", "leia": "She wears a gown."}},
        {"first_shot": 13, "last_shot": 13, "costumes": {"leia": "She wears a gown."}},
    ]


def test_identity_shots_prefer_solo_close_shots():
    cast = {0: ["luke"], 1: ["luke", "leia"], 2: ["luke"], 3: ["luke"]}
    shots = {0: {"description": {"shot_type": "wide"}}, 2: {"description": {"shot_type": "close-up"}},
             3: {"description": {"shot_type": "medium"}}}
    assert es.identity_shots("luke", cast, shots, 2) == [2, 3]


def test_design_flag_routes_to_text_and_refuses_a_costume(tmp_path):
    chars = {c["name"]: c for c in _chars()}
    route = keyframes.plan_route(1, ["luke", "vader"], chars, cap=lambda n: n)
    assert route.fallback == keyframes.Fallback.DESIGN_CHARACTER
    path = tmp_path / "c.json"
    path.write_text(json.dumps({"first_shot": 0, "last_shot": 1, "costumes": {"vader": "He wears a cape."}}))
    with pytest.raises(ValueError):
        keyframes.load_costumes(str(path), chars)
    assert manifest.is_design({"keep_name": True}) and not manifest.is_design({"name": "x"})


class _Resp:
    def __init__(self, text):
        self.text = text
        self.usage_metadata = None


class _Client:
    """Refuses any request holding shot 1's frames; answers the rest."""

    def __init__(self):
        self.models = self
        self.calls = 0

    def generate_content(self, model, contents, config):
        self.calls += 1
        texts = [p.text for p in contents[0].parts if getattr(p, "text", None)]
        shots = [int(t.split()[1]) for t in texts if t.startswith("Shot ")]
        if 1 in shots:
            return _Resp("")
        return _Resp(json.dumps({"shots": [{"shot": s, "ids": ["P1"]} for s in shots]}))


def test_cast_pass_splits_a_refused_batch_and_keeps_going(tmp_path, monkeypatch):
    from google.genai import types

    kdir = tmp_path / "keyframes"
    kdir.mkdir()
    for i in range(4):
        (kdir / f"{i + 1:04d}-01.jpg").write_bytes(b"\xff\xd8\xff")
    data = {"characters": [{"name": "luke", "description": "A man.", "shots": [1]}]}
    got, _, _ = encode._cast_batch_with_retry(_Client(), types, data, str(tmp_path), {}, [0, 1, 2, 3], 1)
    assert got == {0: ["luke"], 2: ["luke"], 3: ["luke"]}


def test_namefree_refuses_to_overwrite_the_encode_dir(tmp_path):
    with pytest.raises(SystemExit):
        es.run_namefree(argparse.Namespace(output_dir=str(tmp_path), out=str(tmp_path), workers=1,
                                           keep_voice_map=False))
