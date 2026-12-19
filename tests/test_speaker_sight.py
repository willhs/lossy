"""speaker_sight: face tracks, face names from cast lists, and the sight/voice fusion (task 0025).

No model runs here: tracks are built by hand, as `encode.py sight` would have saved them.
"""

import numpy as np

import speaker_sight as ss
from speaker_voices import SEED, Pick


def unit(*v):
    a = np.array(v, dtype=np.float32)
    return a / np.linalg.norm(a)


LUKE_F, HAN_F, OTHER_F = unit(1, 0, 0), unit(0, 1, 0), unit(0, 0, 1)


def track(line, shot, score, emb):
    return ss.FaceTrack(line=line, shot=shot, frames=25, height=80.0, score=score, emb=emb)


# ----------------------------------------------------------------- tracking

def test_link_boxes_follows_a_face_and_cuts_at_a_shot_change():
    a, b = (10, 10, 40, 40), (200, 10, 40, 40)
    per_frame = [[a, b], [b, (12, 11, 40, 40)], [(14, 12, 40, 40)], [(15, 12, 40, 40)]]
    tracks = ss.link_boxes(per_frame, segment=[0, 0, 0, 1])
    assert sorted(tracks) == [[(0, 0), (1, 1), (2, 0)], [(0, 1), (1, 0)], [(3, 0)]]


def test_link_boxes_bridges_a_short_gap_but_not_a_long_one():
    a = (10, 10, 40, 40)
    short = ss.link_boxes([[a], [], [a]], segment=[0, 0, 0])
    long = ss.link_boxes([[a], [], [], [], [], [a]], segment=[0] * 6)
    assert short == [[(0, 0), (2, 0)]]
    assert sorted(long) == [[(0, 0)], [(5, 0)]]


def test_parse_lines():
    assert ss.parse_lines("2-4,9", 9) == [2, 3, 4]
    assert ss.parse_lines(None, 3) == [0, 1, 2]


def test_tracks_round_trip(tmp_path):
    ts = [track(3, 7, 0.5, LUKE_F), track(4, 8, -1.0, HAN_F)]
    ss.save_tracks(str(tmp_path), ts, "m", [3, 4, 5])
    back, done = ss.load_tracks(str(tmp_path))
    assert done == {3, 4, 5}
    assert [(t.line, t.shot, t.score) for t in back] == [(3, 7, 0.5), (4, 8, -1.0)]
    assert np.allclose(back[1].emb, HAN_F)


# ----------------------------------------------------------------- names

def test_face_seeds_need_one_person_and_one_face():
    ts = [track(0, 1, 0, LUKE_F),                            # alone, Luke alone in the cast: seed
          track(1, 2, 0, HAN_F), track(1, 2, 0, LUKE_F),     # two faces: no seed
          track(2, 3, 0, HAN_F),                             # Han + a droid in the cast: seed (designs don't count)
          track(3, 4, 0, OTHER_F)]                           # only a design in the cast: no seed
    cast = {1: ["luke"], 2: ["han"], 3: ["han", "c_3po"], 4: ["c_3po"]}
    assert ss.face_seeds(ts, cast, frozenset({"c_3po"})) == {0: "luke", 3: "han"}


def test_names_need_two_seeds_and_a_close_enough_face():
    ts = [track(0, 1, 0, LUKE_F), track(1, 1, 0, unit(0.95, 0.05, 0)), track(2, 2, 0, HAN_F),
          track(5, 9, 0, unit(0.9, 0.1, 0)), track(5, 9, 0, OTHER_F)]
    faces = ss.face_centroids(ts, {0: "luke", 1: "luke", 2: "han"})
    assert list(faces) == ["luke"]                          # Han has one seed only
    names = ss.name_tracks(ts, {5: ["luke", "han"]}, faces)
    assert names == {3: "luke"}                             # the other face is nobody's


def test_name_tracks_only_names_a_candidate_of_the_line():
    ts = [track(0, 1, 0, LUKE_F)]
    assert ss.name_tracks(ts, {0: ["han"]}, {"luke": LUKE_F, "han": HAN_F}) == {}


def test_line_sight_keeps_each_names_most_speaking_track():
    ts = [track(0, 1, -1.0, LUKE_F), track(0, 1, 0.5, LUKE_F), track(0, 1, -2.0, HAN_F)]
    assert ss.line_sight(ts, {0: "luke", 1: "luke", 2: "han"}) == {0: {"luke": 0.5, "han": -2.0}}


def test_line_sights_from_characters():
    chars = [{"name": "luke", "shots": [1, 2]}, {"name": "han", "shots": [3, 4]},
             {"name": "c_3po", "design": True, "shots": [1, 3, 9]}]
    ts = [track(0, 1, 0, LUKE_F), track(1, 2, 0, LUKE_F), track(2, 3, 0, HAN_F), track(3, 4, 0, HAN_F),
          track(9, 9, 1.0, LUKE_F), track(9, 9, -1.0, OTHER_F)]
    sight, info = ss.line_sights(ts, chars, {9: ["luke", "han", "c_3po"]})
    assert sight[9] == {"luke": 1.0}
    assert info["faces"] == {"han": 2, "luke": 2}


# ----------------------------------------------------------------- fusion

CANDS = ["luke", "han", "c_3po"]


def test_seen_speaking_replaces_a_voice_pick():
    r = ss.FusionRule(speak_at=0.0)
    assert ss.pick_sighted("han", False, {"luke": 0.4, "han": -1.0}, CANDS, ["han", "luke"], r) == \
        ("luke", ss.SEEN_SPEAKING)


def test_seen_speaking_below_the_line_changes_nothing():
    r = ss.FusionRule(speak_at=0.5)
    assert ss.pick_sighted("han", False, {"luke": 0.4}, CANDS, ["han", "luke"], r) == ("han", None)


def test_a_seed_is_kept_unless_the_rule_says_otherwise():
    sight = {"luke": 2.0}
    assert ss.pick_sighted("han", True, sight, CANDS, [], ss.FusionRule(protect_seeds=True)) == ("han", None)
    assert ss.pick_sighted("han", True, sight, CANDS, [], ss.FusionRule(protect_seeds=False)) == \
        ("luke", ss.SEEN_SPEAKING)


def test_a_face_that_is_not_a_candidate_never_moves_the_pick():
    assert ss.pick_sighted("han", False, {"leia": 3.0}, CANDS, ["han"], ss.FusionRule()) == ("han", None)


def test_pick_seen_silent_moves_to_the_next_voice_not_seen_silent():
    r = ss.FusionRule(speak_at=None, silent_at=1.0)
    sight = {"han": -2.0, "luke": -1.5}
    # han and luke both seen silent: the next voice is c_3po (a mask, never seen)
    assert ss.pick_sighted("han", False, sight, CANDS, ["han", "luke", "c_3po"], r) == ("c_3po", ss.SEEN_SILENT)
    # silent but not clearly: stays
    assert ss.pick_sighted("han", False, {"han": -0.5}, CANDS, ["han", "luke"], r) == ("han", None)


def test_fuse_maps_over_picks_and_knows_seeds_by_basis():
    picks = {0: Pick("han", SEED), 1: Pick("han", "voice: nearest seeded voice"), 2: Pick("han", "text")}
    sight = {0: {"luke": 1.0}, 1: {"luke": 1.0}}
    out = ss.fuse(picks, sight, {0: CANDS, 1: CANDS, 2: CANDS}, {}, ss.FusionRule())
    assert out == {0: Pick("han", SEED), 1: Pick("luke", ss.SEEN_SPEAKING), 2: Pick("han", "text")}


def test_voice_orders_put_nearest_seeded_voice_first():
    from speaker_voices import VoiceCentroid

    cents = {"luke": VoiceCentroid(LUKE_F, 0.0, 3), "han": VoiceCentroid(HAN_F, 0.0, 3)}
    out = ss.voice_orders({0: unit(0.2, 1, 0)}, {0: ["luke", "c_3po", "han"], 1: ["luke", "han"]}, cents)
    assert out == {0: ["han", "luke", "c_3po"], 1: ["luke", "han"]}


def test_voice_orders_never_offer_a_silent_design():
    out = ss.voice_orders({}, {0: ["chewbacca", "luke", "r2_d2", "han"]}, {}, frozenset({"chewbacca", "r2_d2"}))
    assert out == {0: ["luke", "han"]}
