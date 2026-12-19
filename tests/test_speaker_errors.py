"""Research 0050's speaker-error sorter (docs/research/0050-.../speaker_errors.py): the cause order."""

import importlib.util
import os

_path = os.path.join(
    os.path.dirname(__file__), "..", "docs/research/0050-sw4-automated-name-free-encode/speaker_errors.py"
)
_spec = importlib.util.spec_from_file_location("speaker_errors_0050", _path)
speaker_errors = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(speaker_errors)

REG = {"luke", "han", "r2"}


def test_each_wrong_line_gets_the_first_cause_that_fits():
    c = speaker_errors.classify
    assert c("luke", "luke", ["luke"], REG, set()) == "right"
    assert c("owen", "luke", ["luke"], REG, set()) == "roster"          # not in the registry at all
    assert c("luke", "han", ["han"], REG, set()) == "not_cand"          # on no candidate list
    assert c("luke", "r2", ["luke", "r2"], REG, {"r2"}) == "mute"       # picked a character that never speaks
    assert c("luke", "narrator", ["luke"], REG, set()) == "narrator"
    assert c("luke", "han", ["luke", "han"], REG, set()) == "swap"      # both there, wrong turn
    assert c("narrator", "han", ["han"], REG, set()) == "label_narrator"
