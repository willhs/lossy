"""Research 0059: does the result depend on the label thresholds or on either transcript?

    uv run python docs/research/0059-sw4-filmwide-speaker-accuracy/sensitivity.py TRANSCRIPTS_DIR NAME=RUN_DIR ...

Re-scores the runs under stricter and looser matching. Prints counts only.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "tools"))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".."))
import speaker_score as s  # noqa: E402

with open(os.path.join(HERE, "sw4_sources.json")) as f:
    specs = json.load(f)
transcripts = [s.load_source(spec, sys.argv[1], False) for spec in specs]
people = s.People.load(os.path.join(HERE, "sw4_people.json"))
runs = [s.Run.load(*arg.split("=", 1)) for arg in sys.argv[2:]]

VARIANTS = [
    ("as reported (coverage 0.6, purity 0.75)", {}, transcripts),
    ("coverage 0.4", {"MIN_COVERAGE": 0.4}, transcripts),
    ("coverage 0.9", {"MIN_COVERAGE": 0.9}, transcripts),
    ("coverage 1.0, purity 1.0", {"MIN_COVERAGE": 1.0, "MIN_PURITY": 1.0}, transcripts),
    ("no moved-passage pass", {"MOVED_BLOCK": 10**6}, transcripts),
    ("transcript only", {}, transcripts[:1]),
    ("screenplay only", {}, transcripts[1:]),
]
defaults = {k: getattr(s, k) for k in ("MIN_COVERAGE", "MIN_PURITY", "MOVED_BLOCK")}
print(f"{'labels':<42}{'lines':>6}" + "".join(f"{r.name:>8}" for r in runs))
for name, overrides, used in VARIANTS:
    for key, value in {**defaults, **overrides}.items():
        setattr(s, key, value)
    report = s.score(specs[:len(used)], used, people, runs)
    print(f"{name:<42}{len(report['scored_line_ids']):>6}"
          + "".join(f"{100 * report['runs'][r.name]['all']['accuracy']:>7.1f}%" for r in runs))
