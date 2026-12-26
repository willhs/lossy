"""tools/claude_encode.py: encode steps on the Claude subscription, resumable and never billed."""
import json

import pytest
from google.genai import types

import config
import encode
from tools import cast_check, claude_encode

CHARS = {"characters": [{"name": "ana", "description": "a tall woman", "shots": [0, 1, 2, 3]}]}
USAGE = {cast_check.MODEL: {"inputTokens": 3, "outputTokens": 5, "costUSD": 0.1}}


@pytest.fixture
def film(tmp_path):
    (tmp_path / "keyframes").mkdir()
    scenes = [{"index": i, "keyframes": [f"{i}.jpg"]} for i in range(4)]
    for i in range(4):
        (tmp_path / "keyframes" / f"{i}.jpg").write_bytes(b"jpeg%d" % i)
    (tmp_path / "manifest.json").write_text(json.dumps({"scenes": scenes}))
    (tmp_path / "shots.json").write_text(json.dumps(
        {"format": "v2", "shots": [{"index": i, "description": {}} for i in range(4)], "dialog": []}))
    (tmp_path / "characters.json").write_text(json.dumps(CHARS))
    return tmp_path


@pytest.fixture
def cast(film, monkeypatch):
    """Run the real cast step, two shots a batch, as the tool does."""
    monkeypatch.setattr(config, "gemini_client", config.gemini_client)
    monkeypatch.setattr(encode, "ENCODE_MODEL", cast_check.MODEL)
    monkeypatch.setenv("GEMINI_API_KEY", "not-a-key")

    def run():
        client = claude_encode.ClaudeClient(str(film / "claude_replies"), "encode.py cast")
        monkeypatch.setattr(config, "gemini_client", lambda timeout_ms=None: client)
        encode.run_cast(encode.argparse.Namespace(
            output_dir=str(film), out=None, start_index=None, limit=None, frames_per_shot=4, batch=2, workers=1))
    return run


def _reply(message, ids=("P1",)):
    shots = [int(c["text"].split()[1]) for c in message["message"]["content"]
             if c["type"] == "text" and c["text"].startswith("Shot ")]
    return shots, json.dumps({"people": [], "shots": [{"shot": s, "ids": list(ids)} for s in shots]})


def test_a_stopped_cast_resumes_without_asking_answered_batches_again(film, cast, monkeypatch):
    asked, broken = [], {2}

    def fake(message, system):
        shots, text = _reply(message)
        asked.append(shots)
        if broken & set(shots):
            raise cast_check.CallFailed("usage limit reached")
        return "Here it is: " + text, USAGE, {}

    monkeypatch.setattr(cast_check, "call_claude_limits", fake)
    with pytest.raises(SystemExit, match="usage limit"):
        cast()
    (film / "cast_pass.json").unlink()   # the worst case: the step's own log is lost too
    broken.clear()
    cast()
    assert asked == [[0, 1], [2, 3], [2, 3]]
    assert json.loads((film / "cast_pass.json").read_text())["complete"]


def test_a_reply_that_is_not_json_is_not_kept(film, monkeypatch):
    replies = iter(['{"shots": [}', '{"shots": []}'])
    monkeypatch.setattr(cast_check, "call_claude_limits", lambda m, s: (next(replies), USAGE, {}))
    client = claude_encode.ClaudeClient(str(film / "claude_replies"), "x")
    request = dict(model=cast_check.MODEL, config=types.GenerateContentConfig(system_instruction="s"),
                   contents=[types.Content(role="user", parts=[types.Part.from_text(text="hi")])])
    client.generate_content(**request)
    client.generate_content(**request)
    assert client.generate_content(**request).text == '{"shots": []}'


def test_audio_is_refused_before_any_call(monkeypatch, tmp_path):
    client = claude_encode.ClaudeClient(str(tmp_path), "x")
    with pytest.raises(SystemExit, match="needs a paid model"):
        client.generate_content(model=cast_check.MODEL, config=types.GenerateContentConfig(system_instruction="s"),
                                contents=[types.Content(role="user", parts=[
                                    types.Part.from_bytes(data=b"x", mime_type="audio/wav")])])


@pytest.mark.parametrize("events", [
    [{"type": "system", "apiKeySource": "ANTHROPIC_API_KEY"}],
    [],
    [{"type": "system", "apiKeySource": "none"}, {"rate_limit_info": {"isUsingOverage": True}}],
])
def test_a_call_that_could_be_billed_stops_the_run(events):
    with pytest.raises(cast_check.CallFailed):
        cast_check.refuse_paid(events)


def test_a_plan_call_passes():
    cast_check.refuse_paid([{"type": "system", "apiKeySource": "none"},
                            {"rate_limit_info": {"isUsingOverage": False}}])


def test_the_encode_script_it_runs_asks_for_the_claude_model(film, monkeypatch):
    for name in ("ENCODE_MODEL", "GEMINI_BACKEND", "gemini_client"):
        monkeypatch.setattr(config, name, getattr(config, name))
    monkeypatch.setenv("GEMINI_API_KEY", "real-key-that-must-not-be-used")
    monkeypatch.setattr("sys.argv", [])
    monkeypatch.setattr(cast_check, "call_claude_limits", lambda m, s: (_reply(m)[1], USAGE, {}))
    claude_encode.main(["encode.py", "cast", str(film)])
    log = json.loads((film / "cast_pass.json").read_text())
    assert (log["model"], log["complete"]) == (cast_check.MODEL, True)
    assert claude_encode.usage_report(str(film))["encode.py cast"]["calls"] == 1
