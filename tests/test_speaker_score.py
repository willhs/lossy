"""tools/speaker_score.py: transcript labels, verdicts and the report (research 0059). Invented dialogue."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import manifest  # noqa: E402
import speaker_score as s  # noqa: E402

PEOPLE = {
    "people": {
        "ada": {"kind": "named", "sex": "female", "transcript": ["ADA"], "roster": ["captain_ada"]},
        "bo": {"kind": "named", "sex": "male", "transcript": ["BO", "BO'S VOICE"], "roster": ["mr_bo"]},
        "cy": {"kind": "named", "sex": "male", "transcript": ["CY"], "roster": ["old_cy"]},
    },
    "extras": ["PORTER"],
}
SCRIPT = [
    ("ADA", "The lighthouse keeper never returned from the harbour."),
    ("BO", "Then somebody has to row out and look for him."),
    ("CY", "Nobody rows anywhere while this storm is blowing."),
    ("PORTER", "Your luggage is waiting downstairs beside the piano."),
    ("BO (quietly)", "I will take the little green boat myself."),
]


@pytest.fixture
def people(tmp_path):
    path = tmp_path / "people.json"
    path.write_text(json.dumps(PEOPLE))
    return s.People.load(str(path))


def dialog(*texts):
    return [{"start_s": 10.0 * i, "end_s": 10.0 * i + 2, "text": t} for i, t in enumerate(texts)]


def labels_of(lines, people, *scripts):
    return [(x.status, x.person.id if x.person else None, x.sources)
            for x in s.label_dialog(dialog(*lines), list(scripts) or [SCRIPT], people)]


def test_a_line_takes_the_speaker_of_its_words(people):
    got = labels_of(["The lighthouse keeper never returned", "from the harbour.",
                     "Somebody has to row out and look.", "Luggage is waiting downstairs.",
                     "Completely unrelated chatter about gardening."], people)
    assert got == [("labelled", "ada", 1), ("labelled", "ada", 1), ("labelled", "bo", 1),
                   ("extra", None, 1), ("unmatched", None, 0)]


def test_a_passage_moved_in_the_film_is_still_found(people):
    """The film plays the last speech first: in-order matching alone would lose one of the two."""
    got = labels_of(["I will take the little green boat myself.",
                     "The lighthouse keeper never returned from the harbour.",
                     "Then somebody has to row out and look for him.",
                     "Nobody rows anywhere while this storm is blowing."], people)
    assert [g[1] for g in got] == ["bo", "ada", "bo", "cy"]


def test_a_line_two_people_share_is_not_labelled(people):
    got = labels_of(["returned from the harbour. Then somebody has to"], people)
    assert got[0][0] == "mixed"


def test_transcripts_that_disagree_cancel_and_agreeing_ones_count(people):
    other = [("CY", SCRIPT[0][1])] + SCRIPT[1:]
    got = labels_of([SCRIPT[0][1], SCRIPT[1][1]], people, SCRIPT, other)
    assert got == [("disagree", None, 0), ("labelled", "bo", 2)]


def test_an_unlisted_transcript_name_stops_the_run(people):
    with pytest.raises(SystemExit, match="STRANGER"):
        labels_of(["Who left the cellar door wide open tonight"], people,
                  [("STRANGER", "Who left the cellar door wide open tonight")])


def test_both_page_layouts_parse():
    spans = ('<p><a title="1" id="1" href="/x/1"><span>ADA</span><span>We&#x27;re late.</span></a></p>'
             '<p><a title="2" id="2" href="/x/2"><span>BO</span><span>Again?</span></a></p>')
    assert s.parse_spans(spans) == [("ADA", "We're late."), ("BO", "Again?")]
    play = "\r\n".join([
        "<b>               INT. HARBOUR</b>",
        "               A door slams.",
        "<b>                                     ADA",
        "</b>                         We are very ",
        "                         late.",
        "",
        "               Bo shrugs.",
    ])
    assert s.parse_screenplay(play) == [("ADA", "We are very late.")]


def test_a_changed_page_is_refused(tmp_path):
    (tmp_path / "p.html").write_text('<a title="1" id="1" href="/1"><span>ADA</span><span>Hi</span></a>')
    spec = {"file": "p.html", "format": "spans", "url": "u", "sha256": "0" * 64}
    with pytest.raises(SystemExit, match="changed"):
        s.load_source(spec, str(tmp_path), fetch=False)


# ---------------------------------------------------------------- the whole command

def write_run(path, lines, speakers, shots_cast, voices=None, split=()):
    path.mkdir()
    entries = []
    for i, text in enumerate(lines):
        entry = {"start_s": 10.0 * i, "end_s": 10.0 * i + 2, "text": text}
        entries.append(entry)
    for i, part in split:
        entries[i]["part"] = part
    shots = [{"index": i, "start_s": 10.0 * i, "end_s": 10.0 * i + 9} for i in range(len(lines))]
    (path / "shots.json").write_text(json.dumps({"format": manifest.PROMPTS_FORMAT_VERSION, "shots": shots, "dialog": entries}))
    names = sorted({n for cast in shots_cast for n in cast} | {"mr_bo", "captain_ada"})
    characters = [{"name": n, "shots": [i for i, c in enumerate(shots_cast) if n in c]} for n in names]
    (path / "characters.json").write_text(json.dumps({"characters": characters}))
    (path / "speakers.json").write_text(json.dumps(
        {"assignments": {str(i): {"character": c} for i, c in enumerate(speakers) if c}}))
    if voices:
        (path / "voice_map.json").write_text(json.dumps(voices))


@pytest.fixture
def cli(tmp_path):
    (tmp_path / "people.json").write_text(json.dumps(PEOPLE))
    (tmp_path / "sources.json").write_text(json.dumps(
        [{"name": "t", "url": "u", "file": "t.html", "format": "spans"}]))
    (tmp_path / "t.html").write_text("".join(
        f'<a title="{i}" id="{i}" href="/{i}"><span>{who}</span><span>{text}</span></a>'
        for i, (who, text) in enumerate(SCRIPT)))

    def run(*extra):
        out = tmp_path / "scores.json"
        s.main(["--sources", str(tmp_path / "sources.json"), "--people", str(tmp_path / "people.json"),
                "--transcripts", str(tmp_path), "--out", str(out), *extra])
        return json.loads(out.read_text())

    return run


def test_scores_two_runs_on_the_same_lines_and_keeps_text_out(tmp_path, cli, capsys):
    lines = [SCRIPT[0][1], SCRIPT[1][1], SCRIPT[2][1], SCRIPT[4][1]]
    cast = [["captain_ada"], ["mr_bo", "captain_ada"], ["mr_bo"], ["mr_bo"]]
    # Cy is not in this registry: their line cannot be right.
    write_run(tmp_path / "a", lines, ["captain_ada", "captain_ada", "mr_bo", None], cast,
              voices={"captain_ada": "Alice", "mr_bo": "Bill"})
    write_run(tmp_path / "b", lines, ["captain_ada", "mr_bo", "mr_bo", "mr_bo"], cast)

    report = cli("--run", f"a={tmp_path / 'a'}", "--run", f"b={tmp_path / 'b'}")

    a, b = report["runs"]["a"], report["runs"]["b"]
    assert (a["all"]["right"], a["all"]["lines"]) == (1, 4)
    assert a["wrong_line_ids"] == {"no_pick": [3], "roster": [2], "swap": [1]}
    assert a["speaker_in_roster"]["lines"] == 3
    assert a["voices"]["labelled_lines_read_in_the_other_sex"] == [1]
    assert b["all"]["right"] == 3
    assert report["comparisons"][0]["gained"] == 2 and report["comparisons"][0]["lost"] == 0
    saved = (tmp_path / "scores.json").read_text() + capsys.readouterr().out
    assert "lighthouse" not in saved and "storm" not in saved


def test_an_unsplit_run_is_scored_turn_by_turn_against_a_split_one(tmp_path, cli):
    write_run(tmp_path / "whole", ["The lighthouse keeper never returned. Then somebody has to row out."],
              ["captain_ada"], [["captain_ada", "mr_bo"]])
    write_run(tmp_path / "split", ["The lighthouse keeper never returned.", "Then somebody has to row out."],
              ["captain_ada", "mr_bo"], [["captain_ada", "mr_bo"]] * 2,
              split=[(0, [0, 2]), (1, [1, 2])])

    report = cli("--run", f"whole={tmp_path / 'whole'}", "--run", f"split={tmp_path / 'split'}")

    assert report["reference_run"] == "split"
    assert report["runs"]["whole"]["all"]["right"] == 1
    assert report["runs"]["split"]["all"]["right"] == 2


def test_a_pick_outside_the_cast_of_the_line_is_told_apart_from_a_swap(tmp_path, cli):
    write_run(tmp_path / "a", [SCRIPT[1][1]], ["captain_ada"], [["captain_ada"]])
    report = cli("--run", f"a={tmp_path / 'a'}")
    assert report["runs"]["a"]["wrong_line_ids"] == {"not_cand": [0]}
    assert report["runs"]["a"]["speaker_is_candidate"] == 0


def test_a_registry_name_nobody_lists_stops_the_run(tmp_path, cli):
    write_run(tmp_path / "a", [SCRIPT[1][1]], ["newcomer"], [["newcomer"]])
    with pytest.raises(SystemExit, match="newcomer"):
        cli("--run", f"a={tmp_path / 'a'}")


def test_scores_are_never_written_into_a_run_dir(tmp_path, cli):
    write_run(tmp_path / "a", [SCRIPT[1][1]], ["mr_bo"], [["mr_bo"]])
    with pytest.raises(SystemExit, match="ADR 0011"):
        cli("--run", f"a={tmp_path / 'a'}", "--out", str(tmp_path / "a" / "scores.json"))
