"""The 0067 stills test script (docs/research/0067-where-is-the-step-change/stills.py)."""
import importlib.util
import json
import os
import threading
import urllib.request

import cv2
import numpy as np
import pytest

import manifest
from keyframes import KeyframeError

_PATH = os.path.join(os.path.dirname(__file__), "..", "docs", "research",
                     "0067-where-is-the-step-change", "stills.py")
_spec = importlib.util.spec_from_file_location("stills_0067", _PATH)
assert _spec and _spec.loader
stills = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(stills)


def test_every_34th_shot_of_the_film_is_sixty_shots():
    shots = stills.test_shots(2070)
    assert len(shots) == 60
    assert (shots[0], shots[1], shots[-1]) == (33, 67, 2039)


def test_neighbours_are_the_nine_nearest_shots_even_at_the_start():
    assert stills.neighbours(33, 2070) == [32, 34, 31, 35, 30, 36, 29, 37, 28]
    assert stills.neighbours(0, 2070) == list(range(1, 10))


def test_clean_window_starts_after_the_cut_and_stays_inside_the_shot():
    assert stills.clean_window(100, 300) == range(102, 126)
    assert list(stills.clean_window(100, 101)) == [100]
    assert stills.truth_frame(100, 300, 102) == 200
    assert stills.truth_frame(100, 110, 107) == 109


def _sharp():
    return np.random.default_rng(0).integers(40, 220, (64, 64, 3), np.uint8)


def test_clean_frame_is_neither_black_nor_soft():
    black = np.zeros((64, 64, 3), np.uint8)
    soft = cv2.GaussianBlur(_sharp(), (9, 9), 4)
    assert stills.pick_clean([black, soft, _sharp(), _sharp(), _sharp()]) == 2


def test_short_words_are_who_and_what_happens_and_nothing_else():
    description = {"subjects": ["A man", "A droid."], "action": "The man points", "lighting": "harsh",
                   "setting": "a desert", "shot_type": "wide"}
    assert stills.short_words(description) == "A man, A droid. The man points."


SHOT = {"shot": 7, "people": ["x", "y"], "today": "TODAY WORDS", "today_others": [],
        "short": "SHORT WORDS", "short_others": []}


def test_all_arms_see_the_same_sheets_and_only_the_picture_arms_are_told_of_a_picture():
    for sheets in ({"x", "y"}, {"y"}, set()):
        names = [stills.compose(SHOT, arm, sheets)[1] for arm in stills.ARMS]
        assert names[0] == names[1] == names[2] == [n for n in ["x", "y"] if n in sheets]
    a, b, c = (stills.compose(SHOT, arm, {"x"})[0] for arm in stills.ARMS)
    assert "TODAY WORDS" in a and "small, soft copy" not in a
    assert b == c and b.startswith(stills.PICTURE_PROMPT + "SHORT WORDS") and "Image 2" in b


class Klein(stills.FakeKlein):
    """Records what it was asked to draw; fails the calls it is told to."""

    def __init__(self, fail=()):
        self.fail, self.calls = set(fail), []

    def make_keyframe(self, prompt, refs, seed, size):
        self.calls.append((seed, len(refs)))
        if len(self.calls) - 1 in self.fail:
            raise KeyframeError("no image")
        return super().make_keyframe(prompt, refs, seed, size)


@pytest.fixture
def out(tmp_path):
    """A prepared folder of two tiny shots with one person."""
    out = str(tmp_path)
    shots = [{**SHOT, "shot": i, "people": ["x"], "neighbours": [j for j in (0, 1, 2) if j != i]} for i in (0, 1)]
    manifest.write_json_atomic(os.path.join(out, "plan.json"), {
        "dry_run": False, "size": [64, 32], "cast": {"x": {"description": "A man.", "shots": 2}}, "shots": shots})
    for kind, numbers in (("truth", (0, 1, 2)), ("clean", (0, 1)), ("picture_B", (0, 1)), ("picture_C", (0, 1))):
        for i in numbers:
            stills.write_png(stills.png_path(out, kind, i), np.full((32, 64, 3), 40 * i + 20, np.uint8))
    return out


def test_draw_resumes_without_redrawing_and_keeps_one_seed_a_shot(out):
    first = Klein(fail={4})
    drawn, missing = stills.draw(out, first, stills.FakeFaces())
    assert (drawn, missing) == (5, ["B_0001"])
    assert first.calls == [(0, 1), (0, 2), (0, 2), (1, 1), (1, 2), (1, 2)]
    again = Klein()
    assert stills.draw(out, again, stills.FakeFaces()) == (1, [])
    assert again.calls == [(1, 2)]


def test_draw_on_pod_rents_nothing_without_a_supervisor(out, monkeypatch):
    monkeypatch.delenv(stills.config.SUPERVISED_ENV, raising=False)
    with pytest.raises(SystemExit, match="capped_run"):
        stills.draw_on_pod(out)


def test_draw_on_pod_loads_klein_alone_and_sends_each_arm_its_pictures(out, monkeypatch):
    """The real strategy, pod setup and klein graphs; only RunPod itself is faked."""
    import faces
    from runpod_pod import RunPodSession

    loaded, graphs = [], []
    monkeypatch.setenv(stills.config.SUPERVISED_ENV, "1")
    monkeypatch.setenv("RUNPOD_API_KEY", "not-a-key")
    monkeypatch.setattr(faces.FaceIdentity, "from_env", classmethod(lambda cls: stills.FakeFaces()))
    monkeypatch.setattr(stills.FakeFaces, "preflight", lambda self: None, raising=False)
    monkeypatch.setattr("time.sleep", lambda s: None)
    for name in ("ssh_cmd", "ensure_comfyui_version", "restart_comfyui"):
        monkeypatch.setattr(RunPodSession, name, lambda self, *a, **k: None)
    monkeypatch.setattr(RunPodSession, "ensure_pod", lambda self: setattr(self, "ssh_host", "pod"))
    monkeypatch.setattr(RunPodSession, "download_pinned_models",
                        lambda self, models, timeout=0: loaded.extend(m.dest for m in models))
    monkeypatch.setattr(RunPodSession, "scp_to",
                        lambda self, *a, **k: type("Done", (), {"returncode": 0, "stderr": ""})())
    monkeypatch.setattr(RunPodSession, "submit_workflow",
                        lambda self, g, timeout=0: graphs.append(g) or {"outputs": {"12": {"images": [{}]}}})
    monkeypatch.setattr(RunPodSession, "download_output", lambda self, f: stills.FakeKlein().make_sheet(
        "p", len(graphs), (64, 32)))

    assert stills.draw_on_pod(out) == 0
    assert loaded and all("klein" in m or "qwen" in m or "flux2" in m for m in loaded)
    pictures = [sum(node["class_type"] == "LoadImage" for node in g.values()) for g in graphs]
    assert pictures == [0, 1, 2, 2, 1, 2, 2]     # the sheet, then A, B, C of each shot


def test_a_dry_run_folder_is_never_taken_for_the_real_one(out):
    with pytest.raises(SystemExit, match="another --out"):
        stills.load_plan(out, dry_run=True)


def test_score_counts_a_still_only_when_its_own_shot_is_nearest(out):
    stills.draw(out, Klein(), stills.FakeFaces())

    def embed(images):   # one-hot on brightness: truth frames are 20, 60 and 100
        rows = []
        for img in images:
            v = np.zeros(3)
            v[int(np.clip(round((img.mean() - 20) / 40), 0, 2))] = 1
            rows.append(v)
        return np.array(rows)

    result = stills.score(out, embed)
    assert result["picture B as sent"]["hits"] == 2
    assert result["a real frame (ceiling)"]["top1"] == 1.0


def test_pairs_are_each_shot_against_a_twice_shuffled_the_same_way_every_time():
    pairs = stills.make_pairs(list(range(60)))
    assert len(pairs) == 120
    assert sorted((p["shot"], p["arms"][1]) for p in pairs) == sorted((i, a) for i in range(60) for a in "BC")
    assert all({p["left"], p["right"]} == set(p["arms"]) for p in pairs)
    assert 30 < sum(p["left"] == "A" for p in pairs) < 90
    assert [p["shot"] for p in pairs] != sorted(p["shot"] for p in pairs)
    assert pairs == stills.make_pairs(list(range(60)))


def test_picker_never_names_an_arm_and_saves_each_choice(out):
    stills.draw(out, Klein(), stills.FakeFaces())
    server = stills.picker(out, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def call(path, body=None):
        data = None if body is None else json.dumps(body).encode()
        with opener.open(base + path, data=data, timeout=10) as r:
            return r.read()

    try:
        state = json.loads(call("/api/next"))
        assert state == {"pair": 0, "done": 0, "total": 4}
        choice = {"pair": 0, "pick": "left", "flags": {"right": True}}
        assert json.loads(call("/api/choice", choice))["done"] == 1
        assert json.loads(call("/api/choice", choice))["done"] == 1   # a double click counts once
        pair = stills.make_pairs([0, 1])[0]
        [saved] = stills.load_picks(out)
        assert (saved["picked"], saved["flagged"]) == (pair["left"], [pair["right"]])
        assert json.loads(call("/api/undo", {}))["done"] == 0
    finally:
        server.shutdown()
        server.server_close()


def _scores(a, b, c, n=60):
    return {arm: {"hits": hits, "n": n} for arm, hits in zip("ABC", (a, b, c))}


def _picks(b, c, flagged=0, n=60):
    """B picked in ``b`` of its pairs, C in ``c``; B flagged in the first ``flagged`` shots."""
    return [{"shot": i, "arms": ["A", arm], "picked": arm if i < won else "A",
             "flagged": ["B"] if arm == "B" and i < flagged else []}
            for arm, won in (("B", b), ("C", c)) for i in range(n)]


@pytest.mark.parametrize("scores, picks, outcome", [
    (_scores(20, 35, 40), _picks(45, 45), "B passes all"),
    (_scores(20, 29, 32), _picks(39, 39, flagged=6), "B passes all"),            # every bar met exactly
    (_scores(20, 35, 31), _picks(45, 45), "Dead with this image model"),         # C gains 18 points
    (_scores(20, 35, 40), _picks(45, 38), "Dead with this image model"),         # C picked 63%
    (_scores(20, 28, 40), _picks(45, 45), "340 bytes is too few"),               # B gains 13 points
    (_scores(20, 35, 40), _picks(38, 45), "340 bytes is too few"),
    (_scores(20, 35, 40), _picks(45, 45, flagged=7), "Dead as designed"),
])
def test_verdict_is_the_table_in_the_readme(scores, picks, outcome):
    [got] = stills.verdict(scores, picks)["outcome"]
    assert got.startswith(outcome)


def test_no_verdict_before_every_pair_is_answered():
    with pytest.raises(SystemExit, match="finish the picker"):
        stills.verdict(_scores(20, 35, 40), _picks(45, 45)[1:])
