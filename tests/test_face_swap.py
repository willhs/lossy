"""tools/face_swap.py: a shot is swapped on every frame or on none (research 0035's flicker), and in
a shot naming two or three people each face goes to at most one of them (research 0039).

The swap engine is faked: a test frame names its own faces (left edge and similarity to each
sheet), and "swapping" a face records it on the frame. No models, no video files.
"""

import json
import os
import sys
from dataclasses import dataclass

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import face_swap  # noqa: E402

PEOPLE = ("han", "leia", "luke")
SHEETS = {name: np.eye(3)[i] for i, name in enumerate(PEOPLE)}


@dataclass
class _Face:
    box: tuple
    landmarks: float   # the fake's stand-in: the face's left edge
    sims: tuple        # to each of PEOPLE, in order; unlisted ones are 0


class _Engine:
    def detect(self, frame):
        return [_Face((x, 100, x + 80, 200), x, tuple(sims)) for x, *sims in frame["faces"]]

    def embed(self, frame, face):
        return np.array([*face.sims, 0.0, 0.0][:3])

    def swap_aligned(self, frame, landmarks, identity):
        who = PEOPLE[int(np.argmax(identity))]
        return {**frame, "swapped": {**frame.get("swapped", {}), who: landmarks}}, None


def _run(people, *frames):
    return face_swap.swap_shot([{"faces": f} for f in frames], _Engine(), {n: SHEETS[n] for n in people})


def _swap(*frames):
    """A one-person shot. Each frame is a list of (left edge, sim) faces; returns the left edge
    swapped per frame, or None."""
    out, _, _ = _run(["han"], *frames)
    return [f.get("swapped", {}).get("han") for f in out]


def _swap_people(people, *frames):
    """Each frame is a list of (left edge, sim to han, leia, luke) faces; returns {who: left edge} per frame."""
    out, _, _ = _run(people, *frames)
    return [f.get("swapped", {}) for f in out]


def test_face_hovering_around_the_line_is_swapped_on_every_frame():
    got = _swap([(100, 0.05)], [(102, 0.12)], [(104, 0.08)], [(106, 0.11)], [(108, 0.02)])
    assert got == [100, 102, 104, 106, 108]


def test_face_that_never_clears_the_line_is_left_alone():
    got = _swap([(100, 0.05)], [(102, 0.09)], [(104, 0.01)])
    assert got == [None, None, None]


def test_shot_where_the_face_is_lost_partway_is_left_alone():
    got = _swap([(100, 0.5)], [(102, 0.5)], [], [(106, 0.5)])
    assert got == [None, None, None, None]


def test_the_same_person_is_swapped_when_another_face_outscores_them_for_a_frame():
    got = _swap([(100, 0.3), (600, 0.0)], [(102, 0.1), (602, 0.2)], [(104, 0.3), (604, 0.0)])
    assert got == [100, 102, 104]


def test_one_person_report_entry_is_flat():
    _, decided, _ = _run(["han"], [(100, 0.3)], [(102, 0.1)])
    assert decided == {"frames": 2, "swapped": 2, "reason": "swapped", "median_sim": 0.2, "max_sim": 0.3}


def test_two_people_each_get_their_own_face_on_every_frame():
    got = _swap_people(["han", "leia"],
                       [(100, 0.3, 0.0), (600, 0.0, 0.2)],
                       [(102, 0.05, 0.0), (602, 0.0, 0.05)])
    assert got == [{"han": 100, "leia": 600}, {"han": 102, "leia": 602}]


def test_character_below_the_line_is_left_alone_while_the_other_is_swapped():
    got = _swap_people(["han", "leia"], [(100, 0.3, 0.0), (600, 0.0, 0.09)])
    assert got == [{"han": 100}]


def test_face_that_loses_its_character_is_not_offered_a_second_choice():
    # The woman drawn without Leia's sheet: most like Han, but Han's own face is more like him.
    got = _swap_people(["han", "leia"], [(100, 0.5, 0.0), (600, 0.2, 0.15)])
    assert got == [{"han": 100}]


def test_face_that_is_over_the_line_for_two_characters_alike_claims_nobody():
    # Research 0039's woman in 1320: 0.08 to Luke, 0.07 to Han, with Luke's own face absent.
    got = _swap_people(["han", "luke"], [(100, 0.07, 0.0, 0.08)], [(102, 0.07, 0.0, 0.15)])
    assert got == [{}, {}]


def test_ambiguous_face_does_not_stop_the_real_face_taking_its_character():
    got = _swap_people(["han", "luke"], [(100, 0.07, 0.0, 0.08), (600, 0.0, 0.0, 0.5)])
    assert got == [{"luke": 600}]


def test_ambiguous_shot_says_why():
    _, decided, _ = _run(["han", "luke"], [(100, 0.07, 0.0, 0.08)])
    assert decided["swapped"] == 0 and decided["reason"] == "no face tells its characters apart"


def test_face_goes_to_the_character_it_is_most_like_over_the_shot_not_on_one_frame():
    got = _swap_people(["han", "leia"], [(100, 0.1, 0.4)], [(102, 0.3, 0.1)], [(104, 0.3, 0.1)])
    assert got == [{"han": 100}, {"han": 102}, {"han": 104}]


def test_face_the_shot_does_not_name_gets_no_sheet_of_its_own():
    got = _swap_people(["han", "leia"], [(100, 0.0, 0.0, 0.9)])
    assert got == [{}]


def test_two_tracks_that_merge_into_one_face_are_swapped_once():
    got = _swap_people(["han", "leia"], [(100, 0.5, 0.0), (140, 0.0, 0.3)], [(120, 0.4, 0.3)])
    assert got == [{"han": 100}, {"han": 120}]


def test_one_person_shot_leaves_two_faces_alike_alone():
    got = _swap([(100, 0.3), (600, 0.28)], [(102, 0.3), (602, 0.28)])
    assert got == [None, None]


def test_two_tracks_that_merge_into_one_face_do_not_block_each_other_in_a_one_person_shot():
    got = _swap([(100, 0.5), (140, 0.45)], [(120, 0.4)])
    assert got == [100, 120]


def test_report_says_who_was_swapped_in_a_two_person_shot():
    _, decided, cast = _run(["han", "leia"], [(100, 0.3, 0.0), (600, 0.0, 0.05)])
    assert list(cast) == ["han"]
    assert decided == {"frames": 1, "swapped": 1, "reason": "swapped", "people": {
        "han": {"swapped": True, "median_sim": 0.3, "max_sim": 0.3},
        "leia": {"swapped": False, "median_sim": 0.05, "max_sim": 0.05}}}


def test_shots_naming_one_to_three_people_are_considered(tmp_path):
    def char(name, shots, **extra):
        return {"name": name, "shots": shots, **extra}

    chars = [char("han", [1, 2, 3, 4]), char("leia", [2, 3, 4]), char("luke", [3, 4]), char("ben", [4]),
             char("chewbacca", [1, 5], keep_name=True)]
    (tmp_path / "characters.json").write_text(json.dumps({"characters": chars}))
    assert face_swap.person_shots(str(tmp_path), 1, 5) == {
        1: ["han"], 2: ["han", "leia"], 3: ["han", "leia", "luke"]}


def test_cut_is_the_biggest_change_near_each_expected_boundary():
    # Shot times say frames 10 and 20; the stitched video really cuts at 13 and 19.
    diffs = [1.0] * 30
    diffs[13], diffs[19] = 60.0, 40.0
    assert face_swap.find_cuts(diffs, [10, 20]) == [13, 19]
