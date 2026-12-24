"""One spending gate for every Gemini call (architecture review 2026-12, candidate 2).

Fake clients only: no network, no key, no spend.
"""

import ast
import importlib.util
import json
import sys
import threading
from pathlib import Path

import pytest

import config
import encode
import manifest

REPO = Path(__file__).resolve().parent.parent
RUN_ENCODE = REPO / "docs/research/0050-sw4-automated-name-free-encode/run_encode.py"


@pytest.fixture
def run_encode(monkeypatch):
    """A fresh copy of the capped runner; whatever it sets on import or in main() is undone."""
    monkeypatch.setenv("LOSSY_GEMINI_BACKEND", "aistudio")
    monkeypatch.setenv("LOSSY_ENCODE_MODEL", config.ENCODE_MODEL)
    spec = importlib.util.spec_from_file_location("run_encode_gate", RUN_ENCODE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Reply:
    def __init__(self, text, usage=None):
        self.text = text
        self.usage_metadata = usage


class _Fake:
    """A genai.Client whose replies come from ``answer(user_text)``."""

    def __init__(self, answer):
        self.models = self
        self.answer = answer
        self.asked = []

    def generate_content(self, *, model, contents, config=None):
        item = contents[0]
        text = item if isinstance(item, str) else item.parts[0].text
        self.asked.append(text)
        return _Reply(self.answer(text))


def _narrate(user_text):
    """Stage 4's reply: every line in the batch is the narrator's."""
    lines = [int(row.split(":")[0][5:]) for row in user_text.splitlines() if row.startswith("Line ")]
    return json.dumps({"assignments": [{"line": i, "character": "narrator", "confidence": 1.0} for i in lines]})


def _film(tmp_path, lines=2):
    manifest.save_shots(
        str(tmp_path),
        [{"index": 0, "start_s": 0.0, "end_s": 1000.0, "description": {"subjects": "a man"}}],
        [{"text": f"Line number {i}.", "start_s": float(i), "end_s": i + 0.5} for i in range(lines)],
    )
    manifest.write_json_atomic(manifest.characters_path(str(tmp_path)),
                               {"characters": [{"name": "luke", "description": "A real man.", "shots": [0]}]})
    # stage 4 refuses to run before the costumes step
    manifest.write_json_atomic(str(tmp_path / "costumes.json"), {"scenes": [
        {"first_shot": 0, "last_shot": 0, "costumes": {"luke": "He wears a red coat."}}]})


def _ledger(path):
    return [json.loads(row) for row in Path(path).read_text().splitlines()]


# --- every client comes from config.gemini_client ------------------------------------------

@pytest.mark.parametrize("backend", ["aistudio", "vertex"])
def test_the_cap_reaches_encode_calls_on_either_backend(tmp_path, monkeypatch, run_encode, backend):
    """P4: on aistudio, encode.py built its own client and the ledger never saw the call."""
    _film(tmp_path)
    fake = _Fake(_narrate)
    monkeypatch.setattr(config, "GEMINI_BACKEND", backend)
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setattr("google.genai.Client", lambda **kwargs: fake)
    creds = type("Creds", (), {"with_quota_project": lambda self, project: self})()
    monkeypatch.setattr("google.auth.default", lambda **kwargs: (creds, "p"))
    monkeypatch.setattr(config, "load_env", lambda: None)
    monkeypatch.setattr(config, "gemini_client", config.gemini_client)   # main() replaces it
    monkeypatch.setattr(sys, "argv", list(sys.argv))
    monkeypatch.chdir(tmp_path)
    ledger = tmp_path / "ledger.jsonl"
    monkeypatch.setattr(sys, "argv", ["run_encode.py", "--ledger", str(ledger), "--",
                                      str(REPO / "encode.py"), "stage4", str(tmp_path)])
    run_encode.main()

    assert len(fake.asked) == 1
    assert [row["label"] for row in _ledger(ledger)] == ["encode.py stage4"]


def test_the_cap_covers_both_calls_of_a_describe_first_cast(tmp_path, monkeypatch, run_encode):
    """Task 0028: the second call goes through the same gate, so a full ledger stops it."""
    _film(tmp_path)
    (tmp_path / "keyframes").mkdir()
    (tmp_path / "keyframes" / "0001-01.jpg").write_bytes(b"\xff\xd8jpeg")

    def answer(text):
        if text.startswith("Registry:"):
            return json.dumps({"matches": [{"id": "N1", "match": "P1"}]})
        return json.dumps({"people": [{"id": "N1"}], "shots": [{"shot": 0, "ids": ["N1"]}]})

    def cast(name, cap):
        fake = _Fake(answer)
        ledger = run_encode.Ledger(str(tmp_path / name), cap=cap)
        monkeypatch.setattr(config, "gemini_client", lambda timeout_ms=None: _capped(run_encode, ledger, fake))
        monkeypatch.setattr(sys, "argv", ["encode.py", "cast", str(tmp_path), "--describe-first",
                                          "--out", str(tmp_path / f"out_{name}")])
        monkeypatch.setattr(encode, "load_env", lambda: None)
        monkeypatch.setenv("GEMINI_API_KEY", "k")
        encode.main()
        return fake, ledger

    fake, ledger = cast("roomy", 1.0)
    assert len(fake.asked) == len(_ledger(ledger.path)) == 2
    first_only = _ledger(ledger.path)[0]["usd"] + run_encode.OUT_ESTIMATE * run_encode.OUT_PRICE + 1e-6

    with pytest.raises(SystemExit, match="CAP:"):
        cast("tight", first_only)
    assert len(_ledger(tmp_path / "tight")) == 1


@pytest.mark.parametrize("backend", ["aistudio", "vertex"])
def test_encode_client_has_the_same_settings_on_either_backend(monkeypatch, backend):
    built = []
    monkeypatch.setattr(config, "GEMINI_BACKEND", backend)
    monkeypatch.setattr(encode, "GEMINI_BACKEND", backend)
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setattr("google.genai.Client", lambda **kwargs: built.append(kwargs))
    creds = type("Creds", (), {"with_quota_project": lambda self, project: self})()
    monkeypatch.setattr("google.auth.default", lambda **kwargs: (creds, "p"))

    encode._require_gemini_client()

    (kwargs,) = built
    assert kwargs.pop("http_options").timeout == 180_000
    assert kwargs == ({"api_key": "k"} if backend == "aistudio" else
                      {"vertexai": True, "project": config.VERTEX_PROJECT,
                       "location": config.VERTEX_LOCATION, "credentials": creds})


def test_only_config_builds_a_gemini_client():
    """A client built anywhere else is a call no cap can see."""
    builders = []
    for path in REPO.rglob("*.py"):
        parts = path.relative_to(REPO).parts
        if parts[0] in ("tests", "docs") or any(p.startswith(".") for p in parts):
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            attr = (isinstance(node, ast.Attribute) and node.attr == "Client"
                    and ast.unparse(node.value) in ("genai", "google.genai"))
            imported = (isinstance(node, ast.ImportFrom) and node.module == "google.genai"
                        and any(a.name == "Client" for a in node.names))
            if attr or imported:
                builders.append("/".join(parts))
    assert sorted(set(builders)) == ["config.py"]


# --- the cap holds money for calls in flight -----------------------------------------------

PROMPT = ["one line"]


def _capped(run_encode, ledger, inner):
    return run_encode.CappedClient(inner, ledger, "test")


def test_parallel_calls_cannot_all_pass_on_the_same_dollars(tmp_path, run_encode):
    """P5: six calls with room for two all passed, because a check booked nothing."""
    est = run_encode.estimate(PROMPT)
    ledger = run_encode.Ledger(str(tmp_path / "ledger.jsonl"), cap=2.5 * est)
    release, settled = threading.Event(), threading.Semaphore(0)
    sent, refused = [], []

    class _Held:
        def __init__(self):
            self.models = self

        def generate_content(self, *, model, contents, config=None):
            sent.append(1)
            settled.release()
            release.wait(10)
            return _Reply("{}")

    client = _capped(run_encode, ledger, _Held())

    def call():
        try:
            client.models.generate_content(model="m", contents=PROMPT)
        except SystemExit as e:
            refused.append(str(e))
            settled.release()

    threads = [threading.Thread(target=call) for _ in range(6)]
    for t in threads:
        t.start()
    for _ in threads:
        assert settled.acquire(timeout=10)   # each call has been sent or refused
    release.set()
    for t in threads:
        t.join()

    assert (len(sent), len(refused)) == (2, 4)
    assert refused[0].startswith("CAP:")
    assert ledger.total() <= ledger.cap


def test_a_settled_call_frees_what_it_did_not_use(tmp_path, run_encode):
    est = run_encode.estimate(PROMPT)
    ledger = run_encode.Ledger(str(tmp_path / "ledger.jsonl"), cap=1.5 * est)
    usage = type("U", (), {"prompt_token_count": 10, "candidates_token_count": 10,
                           "thoughts_token_count": 0})()

    class _Cheap:
        def __init__(self):
            self.models = self

        def generate_content(self, **kwargs):
            return _Reply("{}", usage)

    client = _capped(run_encode, ledger, _Cheap())
    for _ in range(3):   # three holds of 1 estimate each would not fit under 1.5
        client.models.generate_content(model="m", contents=PROMPT)

    assert ledger.total() == pytest.approx(3 * round(run_encode.cost(10, 10), 6))
    assert [sorted(row) for row in _ledger(ledger.path)] == [
        ["audio_tokens", "blocked", "in_tokens", "label", "out_tokens", "usd"]] * 3


@pytest.mark.parametrize("error", [RuntimeError, KeyboardInterrupt])
def test_a_call_that_never_answers_still_counts(tmp_path, run_encode, error):
    """An error is booked at the estimate; a killed call's hold stays, since it may be billed."""
    est = run_encode.estimate(PROMPT)
    ledger = run_encode.Ledger(str(tmp_path / "ledger.jsonl"), cap=1.0)

    class _Dies:
        def __init__(self):
            self.models = self

        def generate_content(self, **kwargs):
            raise error()

    with pytest.raises(error):
        _capped(run_encode, ledger, _Dies()).models.generate_content(model="m", contents=PROMPT)

    assert ledger.total() == pytest.approx(est, abs=1e-6)


# --- stage 4 saves as it goes --------------------------------------------------------------

def _stage4(monkeypatch, tmp_path, answer):
    fake = _Fake(answer)
    monkeypatch.setattr(encode, "_require_gemini_client", lambda: fake)
    encode.run_stage4(type("A", (), {"output_dir": str(tmp_path), "candidate_pad": 0})())
    return fake


def _fail_on(first_line, error):
    def answer(user_text):
        if f"Line {first_line}:" in user_text:
            raise error
        return _narrate(user_text)
    return answer


@pytest.mark.parametrize("error", [RuntimeError("503"), SystemExit("CAP: reached")])
def test_stage4_rerun_asks_only_what_it_has_not_paid_for(tmp_path, monkeypatch, error):
    clean = tmp_path / "clean"
    clean.mkdir()
    _film(clean, lines=120)   # three batches of 50
    _stage4(monkeypatch, clean, _narrate)

    _film(tmp_path, lines=120)
    with pytest.raises(type(error)):
        _stage4(monkeypatch, tmp_path, _fail_on(100, error))
    assert not (tmp_path / "speakers.json").exists()   # no half-filled file for the decoder to read
    again = _stage4(monkeypatch, tmp_path, _narrate)

    assert len(again.asked) == 1 and "Line 100:" in again.asked[0]
    assert (tmp_path / "speakers.json").read_bytes() == (clean / "speakers.json").read_bytes()
    assert not (tmp_path / "speakers_pass.json").exists()


def test_stage4_rerun_after_a_finished_run_asks_everything_again(tmp_path, monkeypatch):
    _film(tmp_path, lines=60)
    _stage4(monkeypatch, tmp_path, _narrate)
    assert len(_stage4(monkeypatch, tmp_path, _narrate).asked) == 2


def test_stage4_asks_a_saved_batch_again_when_its_request_changed(tmp_path, monkeypatch):
    _film(tmp_path, lines=60)
    with pytest.raises(RuntimeError):
        _stage4(monkeypatch, tmp_path, _fail_on(50, RuntimeError("503")))
    manifest.write_json_atomic(manifest.characters_path(str(tmp_path)),
                               {"characters": [{"name": "leia", "description": "A real woman.", "shots": [0]}]})

    assert len(_stage4(monkeypatch, tmp_path, _narrate).asked) == 2


def test_stage4_keeps_its_answers_when_one_batch_is_unreadable(tmp_path, monkeypatch, capsys):
    _film(tmp_path, lines=60)
    _stage4(monkeypatch, tmp_path, lambda t: "not json" if "Line 50:" in t else _narrate(t))
    assert len(manifest.load_speakers(str(tmp_path))) == 50
    assert "speakers_pass.json" in capsys.readouterr().out

    again = _stage4(monkeypatch, tmp_path, _narrate)

    assert len(again.asked) == 1 and "Line 50:" in again.asked[0]
    assert len(manifest.load_speakers(str(tmp_path))) == 60
    assert not (tmp_path / "speakers_pass.json").exists()
