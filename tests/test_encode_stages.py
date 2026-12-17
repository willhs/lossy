"""Encode stages that replace hand-made decoder inputs (ADR 0011, research 0050)."""

import json
import re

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


# --- identity: a refusal must not end in a block written without frames (research 0050) ---

def test_ask_surviving_drops_only_the_refused_frames():
    seen = []

    def call(frames):
        seen.append(list(frames))
        if "bad" in frames:
            raise es.Refused("blocked")
        return {"n": len(frames)}

    answer, used = es.ask_surviving(call, ["a", "b", "bad", "c", "d", "e", "f", "g"])
    # the halves with no bad frame answer; the half holding it is split until it is dropped
    assert "bad" not in used and answer == {"n": len(used)} and len(used) >= 4
    assert es.ask_surviving(call, ["bad"]) == (None, [])
    assert es.ask_surviving(call, []) == (None, [])   # no frames: never an answer


def _identity_dir(tmp_path, refused_shots):
    """An encode dir with two characters; frames of ``refused_shots`` are blocked."""
    kdir = tmp_path / "keyframes"
    kdir.mkdir()
    for i in range(6):
        (kdir / f"{i + 1:04d}-01.jpg").write_bytes(f"\xff\xd8 shot{i}".encode("latin-1"))
    shots = [{"index": i, "description": {"subjects": "a figure", "shot_type": "close-up"}} for i in range(6)]
    manifest.save_shots(str(tmp_path), shots, [])
    chars = [
        {"name": "luke", "description": "A real man.", "shots": [0, 1, 2, 3]},
        {"name": "ghost", "description": "A real man, stage 3 text.", "shots": [4, 5]},
    ]
    manifest.write_json_atomic(manifest.characters_path(str(tmp_path)), {"characters": chars})


class _IdentityClient:
    """Refuses a request holding a frame of a refused shot; labels every frame uncovered."""

    def __init__(self, refused_shots):
        self.models = self
        self.refused = refused_shots

    def generate_content(self, model, contents, config):
        parts = contents[0].parts
        shots = [int(re.search(r"\(shot (\d+)\)", p.text).group(1)) for p in parts
                 if getattr(p, "text", None) and p.text.startswith("Frame ")]
        if self.refused & set(shots):
            return _Resp("")
        if config.system_instruction == es.KIND_SYSTEM:
            return _Resp(json.dumps({"frames": [{"frame": k + 1, "covered": False} for k in range(len(shots))]}))
        return _Resp(json.dumps({"kind": "person", "description": f"A real man seen in {len(shots)} frames."}))


def _run_identity(tmp_path, monkeypatch, refused):
    import types as pytypes

    monkeypatch.setattr(es, "_client", lambda: _IdentityClient(refused))
    es.run_identity(pytypes.SimpleNamespace(output_dir=str(tmp_path), workers=1))
    chars = json.load(open(manifest.characters_path(str(tmp_path))))["characters"]
    log = json.load(open(tmp_path / "identity_pass.json"))["characters"]
    return {c["name"]: c for c in chars}, log


def test_identity_keeps_the_frames_a_refusal_leaves(tmp_path, monkeypatch):
    _identity_dir(tmp_path, {0})
    chars, log = _run_identity(tmp_path, monkeypatch, {0})
    assert 0 not in log["luke"]["shots"] and log["luke"]["shots"], "a refused frame is dropped, the others kept"
    assert log["luke"]["status"] == "frames" and chars["luke"]["identity_basis"] == "frames"
    assert chars["luke"]["description"].startswith("A real man seen in")


def test_identity_records_no_frames_instead_of_a_text_only_block(tmp_path, monkeypatch, capsys):
    _identity_dir(tmp_path, {4, 5})   # every frame of "ghost" is refused
    chars, log = _run_identity(tmp_path, monkeypatch, {4, 5})
    assert log["ghost"] == es.NO_FRAMES and log["ghost"]["refused"] is True
    assert chars["ghost"]["identity_basis"] == "no_frames"
    assert chars["ghost"]["description"] == "A real man, stage 3 text."   # unchanged, and labelled
    assert "ghost" in capsys.readouterr().err
    # a re-run asks it again; the character that worked is not asked twice
    first = log["luke"]
    _, log2 = _run_identity(tmp_path, monkeypatch, set())
    assert log2["luke"] == first and log2["ghost"]["status"] == "frames"


# --- costumes: scenes from where the setting changes, not from a model's marks ---

def _shots_in_places(places: list[tuple[str, int]]) -> list[dict]:
    out = []
    for setting, n in places:
        out += [{"index": len(out) + k, "description": {"setting": setting}} for k in range(n)]
    return out


def test_scenes_follow_the_settings_and_are_not_a_fixed_grid():
    shots = _shots_in_places([
        ("A sandy desert canyon with rocks and dunes under a bright sky.", 9),
        ("The cramped metal corridor of a spaceship with glowing panels.", 23),
        ("A dim cantina bar with aliens at tables and a long counter.", 31),
        ("A sandy desert canyon with rocks and dunes under a bright sky.", 14)])
    assert es.find_scenes(shots) == [(0, 8), (9, 31), (32, 62), (63, 76)]
    # no model is involved: nothing in this call takes a client
    assert es.scene_cuts(shots) == {9, 32, 63}


def test_scenes_are_bounded_when_the_setting_never_changes():
    shots = _shots_in_places([("A metal corridor.", 130)])
    assert es.find_scenes(shots) == [(0, 59), (60, 119), (120, 129)]
    assert es.find_scenes(shots[:2]) == [(0, 1)]   # too few shots to compare


def test_an_old_pass_log_entry_without_frames_is_asked_again():
    assert not es._read_from_frames({"shots": [], "refused": False, "description": "text only"})   # Luke, 17 Dec
    assert es._read_from_frames({"shots": [3, 4], "refused": False})
    assert not es._read_from_frames(None) and not es._read_from_frames(es.NO_FRAMES)


def test_a_costume_log_from_the_old_scene_grid_starts_over(tmp_path):
    path = tmp_path / "costume_pass.json"
    path.write_text(json.dumps({"model": "m", "scenes": [[0, 11]], "reads": {"0-11": {}}}))
    assert "scenes" not in es.load_costume_log(str(path))
    path.write_text(json.dumps({"model": "m", "scenes": [[0, 11]], "scenes_by": es.SCENES_BY, "reads": {}}))
    assert es.load_costume_log(str(path))["scenes"] == [[0, 11]]
    assert es.load_costume_log(str(tmp_path / "none.json")) == {"model": es.config.ENCODE_MODEL}
