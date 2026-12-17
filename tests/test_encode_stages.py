"""Encode stages that replace hand-made decoder inputs (ADR 0011, research 0050)."""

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


def test_scene_ranges_cut_at_starts_and_at_max_length():
    assert es.scene_ranges({3}, list(range(6))) == [(0, 2), (3, 5)]
    assert es.scene_ranges(set(), list(range(5)), max_len=2) == [(0, 1), (2, 3), (4, 4)]
    assert es.scene_ranges({1, 2, 3, 6}, list(range(8)), min_len=3) == [(0, 2), (3, 5), (6, 7)]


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


def test_identity_shots_trust_shots_both_reads_agree_on():
    cast = {0: ["trooper"], 1: ["trooper"], 2: ["trooper"], 3: ["trooper"]}
    text = {2: ["trooper"], 3: ["trooper"]}
    assert es.identity_shots("trooper", cast, {}, 2, text) == [2, 3]
