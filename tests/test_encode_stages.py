"""Encode stages that replace hand-made decoder inputs (ADR 0011, research 0050)."""

import json
import re
import sys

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


def test_identity_shots_skip_shots_the_text_read_gives_to_someone_else():
    # The cast pass puts the general on 8 shots; stage 3 agrees on 2, reads 4 as the
    # governor's (contested) and names nobody on 2. The governor's shots must not be shown.
    cast = {i: ["general"] for i in range(8)}
    text = {0: ["general"], 1: ["general"], 2: ["governor"], 3: ["governor"],
            4: ["governor", "droid"], 5: ["governor"]}
    got = es.identity_shots("general", cast, {}, 4, text)
    assert got == [0, 1, 6, 7]


def test_identity_shots_take_every_agreed_shot_before_filling():
    # Agreed shots are fewer than the limit and not solo; solo unagreed shots must not crowd them out.
    cast = {0: ["a", "b"], 1: ["a", "b"], 2: ["a"], 3: ["a"], 4: ["a"], 5: ["a"]}
    text = {0: ["a", "b"], 1: ["a", "b"]}
    got = es.identity_shots("a", cast, {}, 4, text)
    assert {0, 1} <= set(got) and len(got) == 4


def test_identity_shots_fall_back_to_contested_only_when_nothing_else():
    cast = {0: ["a"], 1: ["a"]}
    text = {0: ["b"], 1: ["c"]}
    assert es.identity_shots("a", cast, {}, 4, text) == [0, 1]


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
        block = f"A real man drawn from {len(shots)} frames. He has a neutral expression and short hair."
        return _Resp(json.dumps({"kind": "person", "description": block}))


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
    assert chars["luke"]["description"].startswith("A real man drawn from")
    # the person block is cleaned of its fixed expression; the log keeps the model's answer
    assert "expression" not in chars["luke"]["description"] and "expression" in log["luke"]["description"]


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


# --- identity: what a person block must not hold (research 0052, task 0027) ---

@pytest.mark.parametrize("block, cleaned", [
    # a fixed expression, as its own sentence, as a trailing clause, and as the main clause
    ("A real man, 60s. His expression is typically calm and observant.", "A real man, 60s."),
    ("A real woman. She has a natural skin texture and a composed, alert expression.",
     "A real woman. She has a natural skin texture."),
    ("A real man. He has a neutral, focused expression with a firm mouth and a natural skin texture.",
     "A real man. He has a firm mouth and a natural skin texture."),
    ("A real woman. She has a calm, steady gaze and a neutral, gentle expression.", "A real woman."),
    # headgear and clothing go, the hair stays
    ("A real man. His hair is dark and short, visible beneath the rim of a helmet.",
     "A real man. His hair is dark and short."),
    ("A real man. His hair is short and dark, visible beneath a military cap.",
     "A real man. His hair is short and dark."),
    # clothing hung on the lead sentence goes without taking the sex and age with it
    ("A real man, 50s, wearing a uniform.", "A real man, 50s."),
    ("A real man, 50s, in a dark tunic.", "A real man, 50s."),
    ("A real man with a serious expression and a broad nose.", "A real man with a broad nose."),
    ("A real man. He is often seen with a slight frown.", "A real man."),
    ("A real man. He is frequently captured with his mouth open.", "A real man."),
    ("He has collar-length brown hair and a broad nose.", "He has collar-length brown hair and a broad nose."),
    # talk about the frames, not the person
    ("A real man. He is seen with a neutral expression, often in profile.", "A real man."),
    ("A real man. He is captured with natural skin texture and ordinary facial asymmetries.", "A real man."),
    ("A real man. He has natural skin texture and appears with a serious, focused expression.",
     "A real man. He has natural skin texture."),
    # caricature intensifiers
    ("A real man with very pale skin, high, sharp cheekbones and a sharp, angular jaw.",
     "A real man with pale skin, high cheekbones and a jaw."),
    # a predicate or paired intensifier must not leave a broken sentence
    ("His face is angular and thin.", "His face is thin."),
    ("He has sharp and alert features.", "He has alert features."),
    ("He is thin and angular.", "He is thin."),
    ("His jaw is pointed, and his nose is broad.", "His jaw is pointed, and his nose is broad."),
    ("He has high and sharp cheekbones.", "He has high and sharp cheekbones."),
    # geometry that only looks like a rule word is kept
    ("A real man with fine expression lines and heavy, hooded lids.",
     "A real man with fine expression lines and heavy, hooded lids."),
    # research 0055: no dangling fragment is left in the block
    ("A real man. He has a determined and focused expression.", "A real man."),
    ("A real woman. Her features suggest a kind and nurturing demeanor.", "A real woman."),
    ("He has a youthful, somewhat angular face with a prominent brow.",
     "He has a youthful face with a prominent brow."),
    ("A real man. He has a stocky build and typically wears a uniform, often with a white vest.",
     "A real man. He has a stocky build."),
    ("A real man. He has a somewhat anxious facial expression and is frequently observed in offices.",
     "A real man."),
    ("A young man with blonde hair and fair skin, typically seen wearing simple tunics, often white.",
     "A young man with blonde hair and fair skin."),
    ("A white male astronaut with short brown hair and green eyes, typically seen wearing a spacesuit.",
     "A white male astronaut with short brown hair and green eyes."),
    ("A real man. He is typically dressed in dark clothing.", "A real man."),
    ("A real man with light brown hair, often wearing a white collared shirt.", "A real man with light brown hair."),
    # clothing on a lead sentence with no comma keeps the sex and age (voice casting and
    # stage 4 read them from the first sentence)
    ("A tall man in his forties in a black uniform with short dark hair.",
     "A tall man in his forties with short dark hair."),
    ("A woman in her thirties wearing a white dress, with long dark hair in two side buns.",
     "A woman in her thirties, with long dark hair in two side buns."),
    # the no-comma clothing split leaves no verb without its complement
    ("A real man. His brow is often set in a neutral or slightly concerned expression.", "A real man."),
    ("A real woman. She is typically depicted wearing her white hooded robe.", "A real woman."),
    ("A tall, imposing figure encased in a black, life-support suit and helmet.", "A tall, imposing figure."),
    ("A man with curly dark hair, typically dressed in a professional manner.", "A man with curly dark hair."),
    ("A tall man clad in a black uniform with short hair.", "A tall man with short hair."),
    ("The figure is entirely encased, with no visible skin.", "The figure is entirely encased, with no visible skin."),
    # dropping a "but" clause does not cut the list before it in half
    ("Its age, hair, and eye color are not specified, but its attire indicates a chef.",
     "Its age, hair, and eye color are not specified."),
])
def test_clean_person_block(block, cleaned):
    assert es.clean_person_block(block) == cleaned


def test_twin_blocks_flag_a_shared_sentence_and_not_distinct_people():
    hair = "His hair is thin, grey, and slicked back from a high, prominent forehead."
    chars = [
        {"name": "governor", "description": f"A real man, 60. {hair} Pale eyes."},
        {"name": "general", "description": f"A real man, 50. {hair} A white beard."},
        {"name": "farmer", "description": "A real man, 40s, with a weathered face and a broad nose."},
        {"name": "droid", "design": True, "description": f"A golden robot. {hair}"},
    ]
    twins = es.twin_blocks(chars)
    assert [t["characters"] for t in twins] == [["governor", "general"]]
    assert twins[0]["shared_sentences"] == [hair]


# --- reuse: redo only what changed since the answer was made (architecture review, probes P1 P2 P11) ---

class _NoCalls:
    """A client that must not be asked."""

    def __init__(self):
        self.models = self

    def generate_content(self, **kwargs):
        raise AssertionError("a model call was made")


class _LookClient:
    """identity: names the shots it was shown; keeps the text it was sent."""

    def __init__(self):
        self.models = self
        self.calls, self.texts = 0, []

    def generate_content(self, model, contents, config):
        self.calls += 1
        texts = [p.text for p in contents[0].parts if getattr(p, "text", None)]
        self.texts += texts
        shots = [int(m.group(1)) for t in texts if (m := re.match(r"Frame \d+ \(shot (\d+)\)", t))]
        if config.system_instruction == es.KIND_SYSTEM:
            return _Resp(json.dumps({"frames": [{"frame": k + 1, "covered": False} for k in range(len(shots))]}))
        return _Resp(json.dumps({"kind": "person", "description": f"A real man seen in {sorted(set(shots))}."}))


class _WardrobeClient:
    """costumes: one outfit for every id it is given."""

    def __init__(self):
        self.models = self
        self.calls = 0

    def generate_content(self, model, contents, config):
        self.calls += 1
        ids = re.findall(r"^- (P\d+):", contents[0].parts[0].text, re.M)
        return _Resp(json.dumps({"people": [
            {"id": i, "outfits": [{"first_shot": 0, "last_shot": 7, "wears": "He wears a red coat."}]}
            for i in ids]}))


def _film(tmp_path, chars):
    kdir = tmp_path / "keyframes"
    kdir.mkdir()
    for i in range(8):
        (kdir / f"{i + 1:04d}-01.jpg").write_bytes(f"\xff\xd8 shot{i}".encode("latin-1"))
    shots = [{"index": i, "start_s": float(i), "end_s": i + 1.0,
              "description": {"subjects": "a figure", "shot_type": "close-up", "setting": "a room"}}
             for i in range(8)]
    manifest.save_shots(str(tmp_path), shots, [{"text": "Hello", "start_s": 0.0, "end_s": 1.0}])
    manifest.write_json_atomic(manifest.characters_path(str(tmp_path)), {"characters": chars})


def _stage(monkeypatch, stage, tmp_path, client):
    import types as pytypes

    monkeypatch.setattr(es, "_client", lambda: client)
    stage(pytypes.SimpleNamespace(output_dir=str(tmp_path), workers=1))
    return client


def _recast(tmp_path, **shots_by_name):
    path = manifest.characters_path(str(tmp_path))
    data = json.load(open(path))
    for c in data["characters"]:
        if c["name"] in shots_by_name:
            c["shots"] = shots_by_name[c["name"]]
    manifest.write_json_atomic(path, data)


def _strip_keys(log_path, section):
    """Turn a pass log into one written before answers recorded their inputs (v7, v10)."""
    log = json.load(open(log_path))
    for entry in log[section].values():
        entry.pop("key", None)
        entry.pop("earlier", None)
    manifest.write_json_atomic(str(log_path), log)


def _written(tmp_path, *names):
    return [(tmp_path / n).read_bytes() for n in names]


def _luke():
    return [{"name": "luke", "description": "Stage 3 text.", "shots": [0, 1, 2, 3]}]


def test_identity_asks_again_after_a_recast(tmp_path, monkeypatch):
    _film(tmp_path, _luke())
    _stage(monkeypatch, es.run_identity, tmp_path, _LookClient())
    _recast(tmp_path, luke=[4, 5, 6, 7])
    client = _stage(monkeypatch, es.run_identity, tmp_path, _LookClient())
    assert client.calls == 2
    chars = json.load(open(manifest.characters_path(str(tmp_path))))["characters"]
    assert chars[0]["description"] == "A real man seen in [4, 5, 6, 7]."
    # the redo starts from the text the first answer started from, not from the stale block
    assert not any("seen in [0, 1, 2, 3]" in t for t in client.texts)
    assert any("Stage 3 text." in t for t in client.texts)


def test_identity_and_costumes_make_no_call_when_nothing_changed(tmp_path, monkeypatch):
    _film(tmp_path, _luke())
    _stage(monkeypatch, es.run_identity, tmp_path, _LookClient())
    _stage(monkeypatch, es.run_costumes, tmp_path, _WardrobeClient())
    before = _written(tmp_path, "characters.json", "costumes.json")
    _stage(monkeypatch, es.run_identity, tmp_path, _NoCalls())
    _stage(monkeypatch, es.run_costumes, tmp_path, _NoCalls())
    assert _written(tmp_path, "characters.json", "costumes.json") == before


@pytest.mark.parametrize("change", ["model", "prompt", "frame"])
def test_identity_asks_again_when_an_input_changes(tmp_path, monkeypatch, change):
    _film(tmp_path, _luke())
    _stage(monkeypatch, es.run_identity, tmp_path, _LookClient())
    if change == "model":
        monkeypatch.setattr(es.config, "ENCODE_MODEL", "another-model")
    elif change == "prompt":
        monkeypatch.setattr(es, "KIND_SYSTEM", es.KIND_SYSTEM + " Be careful.")
    else:
        (tmp_path / "keyframes" / "0001-01.jpg").write_bytes(b"\xff\xd8 re-extracted")
    assert _stage(monkeypatch, es.run_identity, tmp_path, _LookClient()).calls == 2


def test_logs_with_no_record_of_inputs_are_kept_and_reported(tmp_path, monkeypatch, capsys):
    _film(tmp_path, _luke())
    _stage(monkeypatch, es.run_identity, tmp_path, _LookClient())
    _stage(monkeypatch, es.run_costumes, tmp_path, _WardrobeClient())
    _strip_keys(tmp_path / "identity_pass.json", "characters")
    _strip_keys(tmp_path / "costume_pass.json", "reads")
    before = _written(tmp_path, "characters.json", "costumes.json")
    capsys.readouterr()
    _stage(monkeypatch, es.run_identity, tmp_path, _NoCalls())
    _stage(monkeypatch, es.run_costumes, tmp_path, _NoCalls())
    assert _written(tmp_path, "characters.json", "costumes.json") == before
    err = capsys.readouterr().err
    assert "identity_pass.json: 1 answer(s) with no record" in err
    assert "costume_pass.json: 1 answer(s) with no record" in err
    assert "no longer match" not in err

    _recast(tmp_path, luke=[4, 5, 6, 7])   # still kept, but the report now says it is stale
    _stage(monkeypatch, es.run_identity, tmp_path, _NoCalls())
    _stage(monkeypatch, es.run_costumes, tmp_path, _NoCalls())
    err = capsys.readouterr().err
    assert "no longer match the cast: luke" in err
    assert "no longer match the cast: shots 0-7" in err


def test_identity_will_not_judge_inputs_without_keyframes(tmp_path, monkeypatch):
    _film(tmp_path, _luke())
    _stage(monkeypatch, es.run_identity, tmp_path, _LookClient())
    before = _written(tmp_path, "identity_pass.json")
    (tmp_path / "keyframes").rename(tmp_path / "elsewhere")
    with pytest.raises(SystemExit):
        _stage(monkeypatch, es.run_identity, tmp_path, _NoCalls())
    assert _written(tmp_path, "identity_pass.json") == before


def test_costumes_dress_the_new_cast_after_a_recast(tmp_path, monkeypatch):
    _film(tmp_path, [{"name": "luke", "description": "A real man.", "design": False, "shots": list(range(8))},
                     {"name": "leia", "description": "A real woman.", "design": False, "shots": []}])
    _stage(monkeypatch, es.run_costumes, tmp_path, _WardrobeClient())
    _recast(tmp_path, luke=[], leia=list(range(8)))
    assert _stage(monkeypatch, es.run_costumes, tmp_path, _WardrobeClient()).calls == 1
    scenes = json.load(open(tmp_path / "costumes.json"))["scenes"]
    assert [list(s["costumes"]) for s in scenes] == [["leia"]]


def test_costumes_does_not_save_a_file_it_rejects(tmp_path, monkeypatch):
    _film(tmp_path, [{"name": "luke", "description": "A real man.", "design": False, "shots": []}])
    with pytest.raises(ValueError):
        _stage(monkeypatch, es.run_costumes, tmp_path, _NoCalls())
    assert not list(tmp_path.glob("costumes.json*"))


class _Speakers:
    """Gemini stand-in for stage 4; counts how many clients were built."""

    built = 0

    def __init__(self):
        type(self).built += 1
        self.models = self

    def generate_content(self, model, contents, config):
        return _Resp(json.dumps({"assignments": [{"line": 0, "character": "luke"}]}))


def _stage4_cli(tmp_path, monkeypatch, *flags):
    """`encode.py stage4 DIR`, through the real argument parser. Returns clients built."""
    monkeypatch.setattr(_Speakers, "built", 0)
    monkeypatch.setattr(encode, "_require_gemini_client", _Speakers)
    monkeypatch.setattr(encode, "load_env", lambda: None)
    monkeypatch.setattr(sys, "argv", ["encode.py", "stage4", str(tmp_path), *flags])
    encode.main()
    return _Speakers.built


@pytest.mark.parametrize("costumes", [None, {"scenes": []}])
def test_stage4_refuses_to_run_before_costumes_and_spends_nothing(tmp_path, monkeypatch, costumes):
    _film(tmp_path, _luke())
    if costumes is not None:
        manifest.write_json_atomic(str(tmp_path / "costumes.json"), costumes)

    with pytest.raises(SystemExit, match="Run `encode.py costumes"):
        _stage4_cli(tmp_path, monkeypatch)

    assert _Speakers.built == 0
    assert not (tmp_path / "speakers.json").exists()


def test_stage4_runs_after_costumes(tmp_path, monkeypatch, capsys):
    _film(tmp_path, _luke())
    manifest.write_json_atomic(str(tmp_path / "costumes.json"), {"scenes": [
        {"first_shot": 0, "last_shot": 7, "costumes": {"luke": "He wears a red coat."}}]})

    _stage4_cli(tmp_path, monkeypatch)

    assert manifest.load_speakers(str(tmp_path))[0] == "luke"
    assert "costume lines" not in capsys.readouterr().err


def test_stage4_without_costumes_runs_only_when_asked_and_warns(tmp_path, monkeypatch, capsys):
    _film(tmp_path, _luke())

    _stage4_cli(tmp_path, monkeypatch, "--without-costumes")

    assert manifest.load_speakers(str(tmp_path))[0] == "luke"
    assert "WARNING: stage 4 has no costume lines" in capsys.readouterr().err
