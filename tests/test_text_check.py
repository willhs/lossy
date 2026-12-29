"""`encode.py check-text`: flags wrong shot texts, rewrites only those, and converges."""
import json
from types import SimpleNamespace

import pytest

import config
import encode
import manifest
import text_check


def _desc(action, **more):
    return {"shot_type": "wide", "camera_movement": "static", "subjects": "s", "action": action, "lighting": "l",
            "color_palette": "c", "mood": "m", "setting": "p", "sound": "hum", **more}


@pytest.fixture
def film(tmp_path):
    (tmp_path / "keyframes").mkdir()
    shots = [{"index": i, "start_s": i, "end_s": i + 1, "duration_s": 1.0, "dialogue": None,
              "description": _desc(f"right {i}")} for i in range(8)]
    shots[2]["description"] = _desc("WRONG", music="a slow waltz")
    shots[5]["temporal_segments"] = [_desc("right a"), _desc("WRONG b")]
    for i in range(8):
        for k in (1, 2):
            (tmp_path / "keyframes" / f"{i}-{k}.jpg").write_bytes(b"jpeg%d-%d" % (i, k))
    (tmp_path / "manifest.json").write_text(json.dumps(
        {"scenes": [{"index": i, "keyframes": [f"{i}-1.jpg", f"{i}-2.jpg"]} for i in range(8)]}))
    (tmp_path / "characters.json").write_text(json.dumps({"characters": [
        {"name": "ana", "display_name": "Ana", "description": "Ana is a tall woman", "shots": [2]}]}))
    (tmp_path / "shots.json").write_text(json.dumps(
        {"format": "v2", "shots": shots, "dialog": [{"text": "hi", "start_s": 0, "end_s": 1}],
         "style_prefix": "grain"}))
    return tmp_path


class Model:
    """Flags any text with WRONG in it. Rewrites as told."""

    def __init__(self, rewrite="fine now"):
        self.models, self.rewrite, self.asked, self.broken = self, rewrite, [], False

    def generate_content(self, *, model, contents, config):
        if self.broken:
            raise SystemExit("usage limit")
        texts = [p.text for p in contents[0].parts if p.text]
        if config.system_instruction == text_check.REWRITE_SYSTEM:
            self.asked.append(("rewrite", texts))
            n = sum(t.startswith("THIS shot, frames of segment") for t in texts)
            out = _desc(self.rewrite)
            return SimpleNamespace(text=json.dumps({**out, "segments": [out] * n} if n else out))
        shots, wrong = [], set()
        for t in texts:
            if t.startswith("Shot "):
                shots.append(int(t.split()[1]))
            elif "WRONG" in t:
                wrong.add(shots[-1])
        self.asked.append(("check", shots))
        fault = {"part": "action", "level": "plain", "where": "main", "says": "x", "shows": "y"}
        return SimpleNamespace(text=json.dumps({"shots": [
            {"shot": s, "see": "z", "joined": False, "faults": [fault] if s in wrong else []} for s in shots]}))


@pytest.fixture
def run(film, monkeypatch):
    def go(model, check_only=False):
        monkeypatch.setattr(config, "gemini_client", lambda timeout_ms=None: model)
        text_check.run_check_text(encode.argparse.Namespace(output_dir=str(film), workers=1, check_only=check_only))
        return json.loads((film / "shots.json").read_text()), json.loads((film / "text_pass.json").read_text())["shots"]
    return go


def test_only_wrong_texts_are_rewritten_and_the_rest_of_the_file_is_kept(film, run):
    before, fingerprint = json.loads((film / "shots.json").read_text()), manifest.encode_fingerprint(str(film))
    after, log = run(Model())
    assert {k for k, r in log.items() if r["state"] == "fixed"} == {"2", "5"}
    assert after["shots"][2]["description"]["action"] == "fine now"
    assert after["shots"][2]["description"]["music"] == "a slow waltz"
    assert [s["action"] for s in after["shots"][5]["temporal_segments"]] == ["fine now", "fine now"]
    for i in (0, 1, 3, 4, 6, 7):
        assert after["shots"][i] == before["shots"][i]
    assert (after["dialog"], after["style_prefix"]) == (before["dialog"], "grain")
    assert manifest.encode_fingerprint(str(film)) == fingerprint


def test_a_file_listed_out_of_order_keeps_its_order_and_fingerprint(film, run):
    path = film / "shots.json"
    data = json.loads(path.read_text())
    data["shots"].append(data["shots"].pop(2))
    path.write_text(json.dumps(data))
    fingerprint = manifest.encode_fingerprint(str(film))
    after, _ = run(Model())
    assert [s["index"] for s in after["shots"]] == [0, 1, 3, 4, 5, 6, 7, 2]
    assert after["shots"][-1]["description"]["action"] == "fine now"
    assert manifest.encode_fingerprint(str(film)) == fingerprint


def test_the_check_never_sees_the_cast_and_the_rewrite_gets_looks_without_names(film, run):
    model = Model()
    run(model)
    rewrite = next(" ".join(texts) for kind, texts in model.asked if kind == "rewrite")
    assert "tall woman" in rewrite and "Ana" not in rewrite and "the frames show 'y'" in rewrite
    checked = text_check.Film(str(film)).check_parts({2: {"description": _desc("WRONG")}})
    assert "tall woman" not in " ".join(p for p in checked if isinstance(p, str))


def test_a_second_run_asks_nothing_and_changes_nothing(film, run):
    first = run(Model())
    again = Model()
    assert run(again) == first
    assert again.asked == []


def test_a_stopped_run_goes_on_from_its_log(film, run):
    run(Model(), check_only=True)
    stopped = Model()
    stopped.broken = True
    with pytest.raises(SystemExit, match="usage limit"):
        run(stopped)
    rest = Model()
    run(rest)
    assert [(kind, what if kind == "check" else None) for kind, what in rest.asked] == [
        ("rewrite", None), ("rewrite", None), ("check", [2, 5])]


def test_check_only_changes_no_text(film, run):
    before = (film / "shots.json").read_bytes()
    run(Model(), check_only=True)
    assert (film / "shots.json").read_bytes() == before


def test_a_text_that_stays_wrong_stops_after_the_last_rewrite(run):
    model = Model(rewrite="still WRONG")
    after, log = run(model)
    assert log["2"]["state"] == "unresolved" and len(log["2"]["rounds"]) == 1 + text_check.MAX_REWRITES
    assert after["shots"][2]["description"]["action"] == "still WRONG"


def test_a_text_changed_by_another_step_is_checked_anew(film, run):
    data, _ = run(Model())
    data["shots"][3]["description"]["action"] = "WRONG later"
    (film / "shots.json").write_text(json.dumps(data))
    model = Model()
    run(model)
    assert model.asked[0] == ("check", [3])


def test_a_shot_the_reply_leaves_out_is_asked_alone_then_left_as_it_is(run):
    model = Model()
    answer = model.generate_content

    def deaf_to_4(**request):
        reply = json.loads(answer(**request).text)
        if "shots" in reply:
            reply["shots"] = [s for s in reply["shots"] if s["shot"] != 4]
        return SimpleNamespace(text=json.dumps(reply))

    model.generate_content = deaf_to_4
    after, log = run(model)
    assert ("check", [4]) in model.asked and log["4"]["state"] == "unread"
    assert after["shots"][4]["description"]["action"] == "right 4"


def test_an_unusable_rewrite_is_asked_for_again_with_the_reason():
    was = {"description": _desc("x")}
    with pytest.raises(ValueError, match="mood"):
        text_check.parse_rewrite(_desc("y", mood=""), was)
    with pytest.raises(ValueError, match="shot_type"):
        text_check.parse_rewrite(_desc("y", shot_type="panorama"), was)
    with pytest.raises(ValueError, match="segments"):
        text_check.parse_rewrite(_desc("y"), {**was, "temporal_segments": [_desc("a")]})
