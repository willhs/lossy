"""Tests for voice_casting.py: proposed casting + sample generation."""

import json
from unittest.mock import MagicMock

import manifest
from voice_casting import (
    _sample_line_for,
    main,
    propose_casting,
)

CHARACTERS = [
    {"name": "luke", "display_name": "Luke Skywalker",
     "description": "Young man, blond hair.", "shots": [0]},
    {"name": "leia", "display_name": "Princess Leia",
     "description": "Young woman.", "shots": [1]},
]


class TestProposeCasting:
    def test_returns_parsed_json(self):
        gemini_response = {
            "casting": {
                "luke": {"voice": "Charlie", "reasoning": "young male"},
                "leia": {"voice": "Alice", "reasoning": "confident female"},
            },
            "narrator": {"voice": "Roger", "reasoning": "default"},
        }
        mock_client = MagicMock()
        mock_client.models.generate_content.return_value = MagicMock(
            text=json.dumps(gemini_response)
        )
        result = propose_casting(mock_client, CHARACTERS)
        assert result["casting"]["luke"]["voice"] == "Charlie"
        assert result["narrator"]["voice"] == "Roger"


class TestSampleLineFor:
    def test_uses_attributed_line_when_available(self, tmp_path):
        manifest.save_shots(
            str(tmp_path),
            [{"index": 0, "start_s": 0.0, "end_s": 5.0, "duration_s": 5.0}],
            [{"text": "Help me, Obi-Wan.", "start_s": 1.0, "end_s": 2.0}],
        )
        (tmp_path / "speakers.json").write_text(json.dumps({
            "format": "v1",
            "assignments": {"0": {"character": "leia", "confidence": 0.9}},
        }))
        assert _sample_line_for("leia", str(tmp_path)) == "Help me, Obi-Wan."

    def test_falls_back_to_generic_sample_when_no_speakers(self, tmp_path):
        line = _sample_line_for("luke", str(tmp_path))
        assert "luke" in line.lower()


class TestMainWritesVoiceMap:
    def test_writes_voice_map_gated_to_curated_bank(self, tmp_path, monkeypatch):
        (tmp_path / "characters.json").write_text(json.dumps({"characters": CHARACTERS}))
        gemini_response = {
            "casting": {
                "luke": {"voice": "Charlie", "reasoning": "young male"},
                "leia": {"voice": "NotInBank", "reasoning": "bad name"},
            },
            "narrator": {"voice": "Roger", "reasoning": "default"},
        }
        mock_client = MagicMock()
        mock_client.models.generate_content.return_value = MagicMock(
            text=json.dumps(gemini_response)
        )
        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        monkeypatch.setattr("google.genai.Client", lambda **kwargs: mock_client)
        monkeypatch.setattr("sys.argv", ["voice_casting.py", str(tmp_path)])

        main()

        voice_map = manifest.load_voice_map(str(tmp_path))
        assert voice_map["luke"] == "Charlie"
        # "leia" entry is dropped since its proposed voice isn't in the curated bank
        assert "leia" not in voice_map
        assert voice_map["narrator"] == "Roger"
        assert (tmp_path / "voice_casting.md").exists()

    def test_missing_characters_json_exits(self, tmp_path, monkeypatch):
        monkeypatch.setattr("sys.argv", ["voice_casting.py", str(tmp_path)])
        try:
            main()
            assert False, "expected SystemExit"
        except SystemExit:
            pass


class TestSilentDesigns:
    """A design character with next to no lines gets no voice; the rule reads only encode outputs."""

    def _chars(self):
        return [
            {"name": "droid", "design": True, "shots": list(range(100))},     # beeps: 3 stray lines
            {"name": "talker", "design": True, "shots": list(range(100))},    # masked, speaks
            {"name": "person", "design": False, "shots": list(range(100))},   # never silenced
            {"name": "cameo", "design": True, "shots": []},                   # no shots, no lines
        ]

    def test_stray_lines_do_not_buy_a_design_character_a_voice(self):
        from voice_casting import silent_designs

        speakers = {**{i: "droid" for i in range(3)}, **{10 + i: "talker" for i in range(30)},
                    **{50 + i: "person" for i in range(1)}, 99: None, 98: "narrator"}
        assert silent_designs(self._chars(), speakers) == {"droid": (3, 100)}

    def test_boundary_is_ten_percent_of_shots(self):
        from voice_casting import silent_designs

        chars = [{"name": "d", "design": True, "shots": list(range(50))}]
        assert silent_designs(chars, {i: "d" for i in range(4)}) == {"d": (4, 50)}
        assert silent_designs(chars, {i: "d" for i in range(5)}) == {}

    def test_main_maps_them_to_null_and_leaves_them_out_of_the_casting_prompt(self, tmp_path, monkeypatch):
        chars = [{"name": "droid", "description": "A small droid.", "design": True, "shots": list(range(100))},
                 {"name": "luke", "description": "A young man.", "design": False, "shots": [0]}]
        (tmp_path / "characters.json").write_text(json.dumps({"characters": chars}))
        (tmp_path / "speakers.json").write_text(json.dumps({"format": "v1", "assignments": {
            "0": {"character": "droid", "confidence": 1.0}, "1": {"character": "luke", "confidence": 1.0}}}))
        client = MagicMock()
        client.models.generate_content.return_value = MagicMock(text=json.dumps({
            "casting": {"luke": {"voice": "Charlie", "reasoning": "young"}},
            "narrator": {"voice": "Roger", "reasoning": "default"}}))
        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        monkeypatch.setattr("google.genai.Client", lambda **kw: client)
        monkeypatch.setattr("sys.argv", ["voice_casting.py", str(tmp_path)])
        main()
        assert manifest.load_voice_map(str(tmp_path)) == {"droid": None, "luke": "Charlie", "narrator": "Roger"}
        prompt = client.models.generate_content.call_args.kwargs["contents"][0].parts[0].text
        assert "droid" not in prompt and "luke" in prompt
        assert "no voice" in (tmp_path / "voice_casting.md").read_text()
