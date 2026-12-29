"""Stage 4 with the scene in front of it (`stage4 --scene`, research 0070). No model call."""
import argparse
import json
import re
from types import SimpleNamespace

import pytest

import encode
import manifest

CHARACTERS = [
    {"name": "ann", "display_name": "Ann", "description": "A real woman, 30 years old.",
     "shots": [0, 1, 2, 3]},
    {"name": "bob", "display_name": "Bob", "description": "A real man, 50 years old.", "shots": []},   # never recognised
]


def film(path, lines=130):
    """One shot per ten lines, one line a second."""
    shots = [{"index": k, "start_s": 10.0 * k, "end_s": 10.0 * k + 10,
              "description": {"setting": f"room {k}", "subjects": ["a woman", {"name": "x"}], "action": "she waits"}}
             for k in range(lines // 10)]
    dialog = [{"text": f"words {i}", "start_s": float(i), "end_s": i + 0.9} for i in range(lines)]
    manifest.save_shots(str(path), shots, dialog)
    manifest.write_json_atomic(manifest.characters_path(str(path)), {"characters": CHARACTERS})


@pytest.fixture
def stage4(tmp_path, monkeypatch):
    def run(answer):
        asked = []

        def generate_content(*, model, contents, config):
            text = contents[0].parts[0].text
            asked.append(text)
            lines = [int(n) for n in re.findall(r"ASKED line (\d+)", text)]
            return SimpleNamespace(text=json.dumps({"assignments": answer(text, lines)}))

        client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
        monkeypatch.setattr(encode, "_require_gemini_client", lambda: client)
        encode.run_stage4(argparse.Namespace(output_dir=str(tmp_path), scene=True))
        return asked, manifest.load_speakers(str(tmp_path))
    return run


def test_every_line_is_asked_once_and_may_be_someone_cast_in_no_shot(tmp_path, stage4):
    film(tmp_path)
    asked, speakers = stage4(lambda text, lines: [{"line": i, "character": "bob"} for i in lines])

    assert sorted(int(n) for t in asked for n in re.findall(r"ASKED line (\d+)", t)) == list(range(130))
    assert speakers == dict.fromkeys(range(130), "bob")


def test_an_answer_for_a_line_shown_only_as_context_is_dropped(tmp_path, stage4):
    film(tmp_path)

    def answer(text, lines):
        context = [int(n) for n in re.findall(r"context line (\d+)", text)]
        assert context, "neighbouring lines are shown"
        return [{"line": i, "character": "ann"} for i in lines] + [{"line": i, "character": "bob"} for i in context]

    assert set(stage4(answer)[1].values()) == {"ann"}


def test_a_name_outside_the_registry_becomes_the_narrator(tmp_path, stage4):
    film(tmp_path, lines=10)
    assert stage4(lambda text, lines: [{"line": i, "character": "carl"} for i in lines])[1][0] == "narrator"


def test_a_quoted_line_number_still_counts_and_a_missing_one_is_skipped(tmp_path, stage4):
    film(tmp_path, lines=10)
    speakers = stage4(lambda text, lines: [{"character": "bob"}] + [{"line": str(i), "character": "ann"} for i in lines])[1]

    assert speakers == dict.fromkeys(range(10), "ann")


def test_a_line_stands_under_the_shot_it_starts_in(tmp_path, stage4):
    film(tmp_path, lines=30)
    text = stage4(lambda text, lines: [])[0][0]
    shot_1 = text[text.index("[shot 1]"):text.index("[shot 2]")]

    assert "room 1" in shot_1 and "recognised: ann" in shot_1
    assert re.findall(r"line (\d+)", shot_1) == [str(i) for i in range(10, 20)]


def test_turns_of_one_subtitle_are_marked(tmp_path, stage4):
    film(tmp_path, lines=10)
    shots, dialog = manifest.load_shots(str(tmp_path))
    dialog[3]["part"], dialog[4]["part"] = [0, 2], [1, 2]
    manifest.save_shots(str(tmp_path), shots, dialog)

    assert "line 4 (turn 2 of 2 of one subtitle)" in stage4(lambda text, lines: [])[0][0]
