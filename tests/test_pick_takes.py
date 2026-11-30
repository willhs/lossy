"""Research 0040's picking rule: which of three seeds of a shot is kept."""

import importlib.util
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "docs", "research", "0040-sw4-best-of-3-seeds", "pick_takes.py")


def _load():
    spec = importlib.util.spec_from_file_location("pick_takes_0040", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod   # dataclasses look themselves up here
    spec.loader.exec_module(mod)
    return mod


pt = _load()


def take(n, motion, *frames):
    return pt.Take(n, motion, frames)


@pytest.mark.parametrize("takes, picked", [
    # the worst frame decides, not the best or the average
    ([take(1, 4.0, 0.9, 0.9, 0.1), take(2, 4.0, 0.4, 0.4, 0.4), take(3, 4.0, 0.8, 0.8, 0.2)], 2),
    # a take that moves less than half as much as take 1 is dropped, however good its face
    ([take(1, 4.0, 0.2), take(2, 1.9, 0.9), take(3, 2.0, 0.3)], 3),
    # take 1 stays in even when it barely moves: it sets the bar
    ([take(1, 0.1, 0.5), take(2, 4.0, 0.4), take(3, 4.0, 0.4)], 1),
    # a frame with no face is skipped; a take with none at all ranks last
    ([take(1, 4.0, None, None), take(2, 4.0, None, -0.1), take(3, 4.0, None, None)], 2),
    # ties, including three faceless takes, go to the lowest take number
    ([take(1, 4.0, 0.5), take(2, 4.0, 0.5), take(3, 4.0, 0.5)], 1),
    ([take(1, 4.0, None), take(2, 4.0, None), take(3, 4.0, None)], 1),
])
def test_choose(takes, picked):
    assert pt.choose(takes).n == picked
