"""Film-wide speaker accuracy of encodes, against public transcripts that name speakers (research 0059).

    uv run python tools/speaker_score.py --sources SOURCES.json --people PEOPLE.json \\
        --transcripts DIR [--fetch] --run v7=RUN_DIR [--run v10=RUN_DIR ...] \\
        [--voice-map voice_map.json] [--exclude 797-824,959-986] [--out scores.json]

The transcripts are aligned to the run's own subtitle lines by their words, and the speaker they
name becomes an EVALUATION LABEL ONLY (ADR 0011): nothing here may feed an encode. Run dirs are
only read. No model is called; --fetch downloads the pages listed in SOURCES.json into DIR.

The output holds counts, line ids and person ids, never transcript or subtitle text.

Every run is scored on the same units: the dialog lines of the run with the most of them (a
split-dialog encode), an unsplit run's one pick standing for each turn of its subtitle. Runs whose
subtitle text differs cannot be paired; score those one at a time.

PEOPLE.json maps a film's transcript speaker names and registry names to people:
  people: {id: {kind: named|role, sex: male|female|null, transcript: [...], roster: [...]}}
  extras: [transcript names of unnamed voices: no right answer exists, so not scored]
A name in neither list stops the run: a label is never guessed or dropped silently.

Verdict of one labelled line: right, else the first of
  no_pick   the run names nobody for the line
  roster    the true speaker has no entry in the run's character registry
  narrator  the pick is "narrator"
  not_cand  the true speaker is not cast in any shot around the line (--pad)
  swap      the true speaker was a candidate and another was picked
"""
import argparse
import hashlib
import html
import json
import os
import random
import re
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass
from difflib import SequenceMatcher
from math import comb, sqrt

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import manifest  # noqa: E402
from encode import _build_shot_character_map, _candidate_characters_for_line  # noqa: E402

MIN_COVERAGE = 0.6      # share of a line's words that must be found in a transcript
MIN_PURITY = 0.75       # share of those words that one speaker must say
MIN_BLOCK = 2           # words; a single matched word on its own is noise
MOVED_BLOCK = 4         # words; a passage found out of order needs a longer match to start from
MOVED_SLACK = 30        # words either side of a moved passage searched for its short lines
BLOCK_S = 180           # bootstrap block: lines this close in time are not independent
BOOTSTRAP = 4000
MIN_CONFUSION = 5       # rarer wrong pairs are not listed
STRETCH_S = 1000        # the report's by-time breakdown
MAX_LINE_S = 10         # time weighting: a longer "line" is a subtitle end time gone wrong


# ---------------------------------------------------------------- transcripts

def parse_spans(page: str) -> list[tuple[str, str]]:
    """starwarsscripts.com: one <a> per utterance, holding a speaker span and a text span."""
    found = re.findall(r'<a title="\d+" id="\d+" href="[^"]*"><span>(.*?)</span><span>(.*?)</span></a>',
                       page, re.S)
    return [(html.unescape(who), html.unescape(text)) for who, text in found]


def parse_screenplay(page: str) -> list[tuple[str, str]]:
    """IMSDb's screenplay layout: an upper-case cue indented 30+, then dialogue indented 20-29."""
    plain = html.unescape(re.sub(r"<[^>]+>", "", page)).replace("\r", "")
    out: list[tuple[str, list[str]]] = []
    current = None
    for line in plain.split("\n"):
        text = line.strip()
        indent = len(line) - len(line.lstrip(" "))
        if text and indent >= 30 and text == text.upper() and not text.endswith(":"):
            current = (text, [])
            out.append(current)
        elif current and text and 20 <= indent < 30:
            current[1].append(text)
        else:
            current = None
    return [(who, " ".join(said)) for who, said in out if said]


PARSERS = {"spans": parse_spans, "screenplay": parse_screenplay}


def parsed_hash(utterances: list[tuple[str, str]]) -> str:
    return hashlib.sha256(json.dumps(utterances).encode()).hexdigest()


def load_source(spec: dict, directory: str, fetch: bool) -> list[tuple[str, str]]:
    path = os.path.join(directory, spec["file"])
    if not os.path.exists(path):
        if not fetch:
            raise SystemExit(f"{path} is missing; add --fetch to download {spec['url']}")
        os.makedirs(directory, exist_ok=True)
        # curl, not urllib: it verifies against the system's certificates, which Python's bundle
        # does not fully cover
        part = path + ".part"     # a cut-off download must not pass for the page next time
        done = subprocess.run(["curl", "-fsSL", "--max-time", "60", "--retry", "3", "--retry-all-errors",
                               "-A", "speaker-score", "-o", part, spec["url"]])
        if done.returncode:
            raise SystemExit(f"could not download {spec['url']} (curl exit {done.returncode}); try again")
        os.replace(part, path)
    with open(path, "rb") as f:
        raw = f.read()
    try:
        page = raw.decode("utf-8")
    except UnicodeDecodeError:
        page = raw.decode("cp1252", errors="replace")
    utterances = PARSERS[spec["format"]](page)
    if not utterances:
        raise SystemExit(f"{path}: no utterances parsed as {spec['format']!r}")
    if spec.get("sha256") and parsed_hash(utterances) != spec["sha256"]:
        raise SystemExit(f"{path}: parsed text changed since it was pinned (sha256 {parsed_hash(utterances)}); "
                         "scores would not be comparable. Check the page, then update the pin")
    return utterances


# ---------------------------------------------------------------- people

@dataclass(frozen=True)
class Person:
    id: str
    kind: str               # "named" (one individual) or "role" (e.g. any trooper)
    sex: str | None


@dataclass(frozen=True)
class People:
    said: dict[str, Person | None]      # transcript name -> person; None = an extra, not scored
    cast: dict[str, Person]             # registry name -> person

    @classmethod
    def load(cls, path: str) -> "People":
        with open(path) as f:
            data = json.load(f)
        said: dict[str, Person | None] = {name: None for name in data.get("extras", [])}
        cast: dict[str, Person] = {}
        for pid, entry in data["people"].items():
            person = Person(pid, entry["kind"], entry.get("sex"))
            for table, names in ((said, entry.get("transcript", [])), (cast, entry.get("roster", []))):
                for name in names:
                    if name in table:
                        raise SystemExit(f"{path}: {name!r} is listed twice")
                    table[name] = person
        return cls(said, cast)

    def speaker(self, name: str) -> Person | None:
        key = speaker_key(name)
        if key not in self.said:
            raise SystemExit(f"transcript speaker {key!r} is in neither people nor extras")
        return self.said[key]


def speaker_key(name: str) -> str:
    return " ".join(re.sub(r"\([^)]*\)", " ", name).split())


# ---------------------------------------------------------------- alignment

def words(text: str) -> list[str]:
    text = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", text.lower())
    return re.findall(r"[a-z0-9]+", text.replace("'", "").replace("\u2019", ""))


def align(lines: list[list[str]], transcript: list[tuple[str, str]]) -> list[list[str | None]]:
    """For each word of each subtitle line, the speaker of the transcript word it matches, or None.

    First one in-order match of the two word streams; then passages the film has in another order
    than the script: for each run of lines still unlabelled, the longest match anywhere in the
    unused transcript, and the in-order matches around it.
    """
    ours = [(i, w) for i, line in enumerate(lines) for w in line]
    theirs = [(who, w) for who, text in transcript for w in words(text)]
    match: list[int | None] = [None] * len(ours)
    used = [False] * len(theirs)

    def take(at: list[int], start: int, stop: int) -> int:
        """Match ours[at] (all unmatched) against the unused words of theirs[start:stop]."""
        a = [ours[k][1] for k in at]
        b = [None if used[j] else theirs[j][1] for j in range(start, stop)]
        taken = 0
        for x, y, n in SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
            if n < MIN_BLOCK:
                continue
            for k in range(n):
                match[at[x + k]] = start + y + k
                used[start + y + k] = True
            taken += n
        return taken

    take(list(range(len(ours))), 0, len(theirs))
    progressed = True
    while progressed:
        progressed = False
        hits = Counter(ours[k][0] for k, m in enumerate(match) if m is not None)
        loose = [i for i, line in enumerate(lines) if line and hits[i] < MIN_COVERAGE * len(line)]
        runs: list[list[int]] = []
        for i in loose:
            if runs and i == runs[-1][-1] + 1:
                runs[-1].append(i)
            else:
                runs.append([i])
        for run in runs:
            members = set(run)
            at = [k for k, (i, _) in enumerate(ours) if i in members and match[k] is None]
            if not at:
                continue
            a = [ours[k][1] for k in at]
            b = [None if used[j] else w for j, (_, w) in enumerate(theirs)]
            best = SequenceMatcher(None, a, b, autojunk=False).find_longest_match()
            if best.size < MOVED_BLOCK:
                continue
            start = max(0, best.b - best.a - MOVED_SLACK)
            stop = min(len(theirs), best.b + (len(a) - best.a) + MOVED_SLACK)
            progressed |= take(at, start, stop) > 0

    out: list[list[str | None]] = [[] for _ in lines]
    for (i, _), j in zip(ours, match):
        out[i].append(None if j is None else theirs[j][0])
    return out


# ---------------------------------------------------------------- labels

@dataclass(frozen=True)
class Label:
    status: str                     # labelled | extra | mixed | unmatched | disagree
    person: Person | None = None    # set exactly when status is "labelled"
    sources: int = 0                # transcripts that gave this label

    @property
    def who(self) -> Person:
        assert self.person is not None, f"a {self.status} line has no speaker"
        return self.person


def label_line(speakers: list[str | None], people: People) -> Label:
    """One transcript's label for one line, from the speaker of each of its matched words."""
    found = [people.speaker(s) if s is not None else None for s in speakers]
    matched = [p.id if p else "" for s, p in zip(speakers, found) if s is not None]
    if not speakers or len(matched) < MIN_COVERAGE * len(speakers):
        return Label("unmatched")
    top, count = Counter(matched).most_common(1)[0]
    if count < MIN_PURITY * len(matched):
        return Label("mixed")
    if not top:
        return Label("extra", sources=1)
    return Label("labelled", next(p for p in found if p and p.id == top), 1)


def combine(labels: list[Label]) -> Label:
    """Several transcripts' labels for one line: any two that name different speakers cancel."""
    said = [x for x in labels if x.status in ("labelled", "extra")]
    if not said:
        return Label("mixed" if any(x.status == "mixed" for x in labels) else "unmatched")
    if len({(x.status, x.person) for x in said}) > 1:
        return Label("disagree")
    return Label(said[0].status, said[0].person, len(said))


def label_dialog(dialog: list[dict], transcripts: list[list[tuple[str, str]]], people: People) -> list[Label]:
    lines = [words(d["text"]) for d in dialog]
    per_source = [[label_line(s, people) for s in align(lines, t)] for t in transcripts]
    return [combine(list(x)) for x in zip(*per_source)]


# ---------------------------------------------------------------- runs

@dataclass
class Run:
    name: str
    dialog: list[dict]
    shots: list[dict]
    characters: list[dict]
    speakers: dict[int, str | None]
    voices: dict[str, str | None] | None
    files: dict[str, str]           # file name -> sha1, so a score names exactly what it read

    @classmethod
    def load(cls, name: str, path: str, voice_map: str | None = None) -> "Run":
        files = {}
        for f in ("shots.json", "characters.json", "speakers.json"):
            full = os.path.join(path, f)
            if not os.path.exists(full):
                raise SystemExit(f"run {name}: {full} is missing")
            with open(full, "rb") as handle:
                files[f] = hashlib.sha1(handle.read()).hexdigest()
        shots, dialog = manifest.load_shots(path)
        with open(manifest.characters_path(path)) as f:
            characters = json.load(f)["characters"]
        if voice_map and not os.path.exists(voice_map):
            raise SystemExit(f"{voice_map} is missing")
        voice_map = voice_map or os.path.join(path, "voice_map.json")
        voices = None
        if os.path.exists(voice_map):
            with open(voice_map) as f:
                voices = json.load(f)
        return cls(name, dialog, shots, characters, manifest.load_speakers(path), voices, files)


def subtitles(dialog: list[dict]) -> list[list[int]]:
    out: list[list[int]] = []
    for i, s in enumerate(manifest.subtitle_of(dialog)):
        if s == len(out):
            out.append([])
        out[s].append(i)
    return out


def project(reference: Run, run: Run) -> list[int]:
    """For each reference dialog line, the run's dialog line that covers it."""
    ref, own = subtitles(reference.dialog), subtitles(run.dialog)

    def said(d, ids):
        return [w for i in ids for w in words(d[i]["text"])]

    if len(ref) != len(own) or any(said(reference.dialog, a) != said(run.dialog, b) for a, b in zip(ref, own)):
        raise SystemExit(f"run {run.name}: its subtitles differ from run {reference.name}'s; score it on its own")
    out = []
    for a, b in zip(ref, own):
        if len(b) == len(a):
            out += b
        elif len(b) == 1:
            out += b * len(a)
        else:
            raise SystemExit(f"run {run.name}: a subtitle is split differently from run {reference.name}'s")
    return out


def candidates(reference: Run, run: Run, labels: list[Label], people: People, pad: int) -> dict[int, set]:
    """For every labelled reference line, the people cast in the shots around the run's line."""
    cast = _build_shot_character_map(run.characters)
    own = project(reference, run)
    return {i: {people.cast[n].id for n in _candidate_characters_for_line(run.dialog[own[i]], run.shots, cast, pad)
                if n in people.cast}
            for i, label in enumerate(labels) if label.status == "labelled"}


def verdicts(reference: Run, run: Run, labels: list[Label], people: People,
             cand: dict[int, set]) -> dict[int, str]:
    """Verdict (module docstring) for every labelled reference line."""
    unknown = sorted({p for p in run.speakers.values() if p and p != "narrator" and p not in people.cast})
    if unknown:
        raise SystemExit(f"run {run.name} gives lines to names no person lists: {', '.join(unknown)}")
    roster = {people.cast[c["name"]].id for c in run.characters if c["name"] in people.cast}
    own = project(reference, run)
    out = {}
    for i in cand:
        true, pick = labels[i].who.id, run.speakers.get(own[i])
        if pick is None:
            out[i] = "no_pick"
        elif pick in people.cast and people.cast[pick].id == true:
            out[i] = "right"
        elif true not in roster:
            out[i] = "roster"
        elif pick == "narrator":
            out[i] = "narrator"
        elif true not in cand[i]:
            out[i] = "not_cand"
        else:
            out[i] = "swap"
    return out


# ---------------------------------------------------------------- statistics

def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if not n:
        return 0.0, 1.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def block_interval(values: dict[int, float], block_of: dict[int, int], seed: int = 0) -> tuple[float, float]:
    """95% interval of the mean of per-line values, resampling whole stretches of film."""
    blocks: dict[int, list[float]] = {}
    for i, v in values.items():
        blocks.setdefault(block_of[i], []).append(v)
    sums = [(sum(v), len(v)) for _, v in sorted(blocks.items())]
    if not sums:
        return 0.0, 1.0
    rng = random.Random(seed)
    means = []
    for _ in range(BOOTSTRAP):
        draw = rng.choices(sums, k=len(sums))
        means.append(sum(s for s, _ in draw) / sum(n for _, n in draw))
    means.sort()
    return means[int(0.025 * BOOTSTRAP)], means[int(0.975 * BOOTSTRAP) - 1]


def mcnemar_exact(gained: int, lost: int) -> float:
    n = gained + lost
    return 1.0 if not n else min(1.0, 2 * sum(comb(n, i) for i in range(min(gained, lost) + 1)) / 2**n)


def accuracy(ids: list[int], result: dict[int, str], block_of: dict[int, int]) -> dict:
    right = sum(result[i] == "right" for i in ids)
    n = len(ids)
    return {"right": right, "lines": n, "accuracy": round(right / n, 4) if n else None,
            "wilson95": [round(x, 4) for x in wilson(right, n)],
            "block95": [round(x, 4) for x in block_interval(
                {i: float(result[i] == "right") for i in ids}, block_of)]}


# ---------------------------------------------------------------- report

def voice_checks(reference: Run, run: Run, labels: list[Label], people: People) -> dict:
    """The checks a wrong speaker can break, which need no accuracy line: voices as they will sound."""
    from voice_casting import VOICE_BANK
    voices = run.voices or {}
    sex_of_voice = {v: sex for sex, bank in VOICE_BANK.items() for v in bank}
    own = project(reference, run)
    lines = Counter(p for p in run.speakers.values() if p)
    silent = sorted(n for n, v in voices.items() if v is None)
    crossed, right_voice, scored = [], 0, 0
    voices_of: dict[str, set] = {}
    for name, voice in voices.items():
        if name in people.cast and voice:
            voices_of.setdefault(people.cast[name].id, set()).add(voice)
    for i, label in enumerate(labels):
        if label.status != "labelled":
            continue
        voice = voices.get(run.speakers.get(own[i]) or "")
        if voice and label.who.sex and sex_of_voice.get(voice, label.who.sex) != label.who.sex:
            crossed.append(i)
        if label.who.id in voices_of:
            scored += 1
            right_voice += voice in voices_of[label.who.id]
    return {
        "lines_given_to_silent_characters": {n: lines[n] for n in silent},
        "characters_whose_voice_is_the_wrong_sex": sorted(
            n for n, v in voices.items()
            if v and n in people.cast and people.cast[n].sex
            and sex_of_voice.get(v, people.cast[n].sex) != people.cast[n].sex),
        "labelled_lines_read_in_the_other_sex": crossed,
        "speakers_without_a_voice": {n: c for n, c in sorted(lines.items()) if n not in voices},
        "lines_without_a_speaker": sum(run.speakers.get(i) is None for i in range(len(run.dialog))),
        "right_stock_voice": {"right": right_voice, "lines": scored},
    }


def score_run(reference: Run, run: Run, labels: list[Label], people: People, pad: int,
              excluded: set[int] | frozenset[int], block_of: dict[int, int]) -> tuple[dict, dict[int, str]]:
    cand = candidates(reference, run, labels, people, pad)
    result = verdicts(reference, run, labels, people, cand)
    ids = sorted(result)
    own = project(reference, run)
    by_person: dict[str, list[int]] = {}
    for i in ids:
        by_person.setdefault(labels[i].who.id, []).append(i)
    by_stretch: dict[int, list[int]] = {}
    for i in ids:
        by_stretch.setdefault(int(reference.dialog[i]["start_s"] // STRETCH_S), []).append(i)
    subtitle = manifest.subtitle_of(reference.dialog)
    seconds = {i: min(MAX_LINE_S, reference.dialog[i]["end_s"] - reference.dialog[i]["start_s"]) for i in ids}
    report = {
        "files": run.files,
        "all": accuracy(ids, result, block_of),
        "speaker_in_roster": accuracy([i for i in ids if result[i] != "roster"], result, block_of),
        "time_weighted_accuracy": round(sum(seconds[i] for i in ids if result[i] == "right")
                                        / (sum(seconds.values()) or 1), 4),
        # the most a pick held to the candidate list could get right
        "speaker_is_candidate": sum(labels[i].who.id in cand[i] for i in ids),
        "right_though_not_a_candidate": sum(result[i] == "right" and labels[i].who.id not in cand[i] for i in ids),
        # [true person, the name picked, lines], most frequent first
        "confusions": [[true, pick, n] for (true, pick), n in sorted(
            Counter((labels[i].who.id, run.speakers.get(own[i])) for i in ids if result[i] != "right").items(),
            key=lambda kv: (-kv[1], str(kv[0]))) if n >= MIN_CONFUSION],
        "wrong_line_ids": {c: [i for i in ids if result[i] == c]
                           for c in sorted(set(result.values()) - {"right"})},
        "by_person": {p: [sum(result[i] == "right" for i in v), len(v)]
                      for p, v in sorted(by_person.items(), key=lambda kv: -len(kv[1]))},
        "by_film_second": {str(t * STRETCH_S): [sum(result[i] == "right" for i in v), len(v)]
                           for t, v in sorted(by_stretch.items())},
    }
    if excluded:
        report["outside_excluded_lines"] = accuracy([i for i in ids if subtitle[i] not in excluded],
                                                    result, block_of)
    if run.voices is not None:
        report["voices"] = voice_checks(reference, run, labels, people)
    return report, result


def compare(a: str, b: str, ra: dict[int, str], rb: dict[int, str], block_of: dict[int, int]) -> dict:
    diff = {i: float(rb[i] == "right") - float(ra[i] == "right") for i in ra}
    gained, lost = sum(v > 0 for v in diff.values()), sum(v < 0 for v in diff.values())
    return {"from": a, "to": b, "gained": gained, "lost": lost,
            "difference": round(sum(diff.values()) / (len(diff) or 1), 4),
            "difference_block95": [round(x, 4) for x in block_interval(diff, block_of)],
            "mcnemar_p": float(f"{mcnemar_exact(gained, lost):.3g}")}


def check_labels(reference: Run, labels: list[Label], people: People, gold: dict[int, str]) -> dict:
    """Agreement of the transcript labels with labels made by watching the film, {subtitle: name}."""
    turns = subtitles(reference.dialog)
    same, differ, unlabelled = [], [], []
    for s, name in sorted(gold.items()):
        if name not in people.cast:     # narrator, or a name that is no person: nothing to compare
            continue
        # a split subtitle's one label is for whoever says most of it (research 0050, task 0024)
        i = max(turns[s], key=lambda j: (len(words(reference.dialog[j]["text"])),
                                         sum(c.isalpha() for c in reference.dialog[j]["text"])))
        if labels[i].status != "labelled":
            unlabelled.append(s)
        else:
            (same if labels[i].person == people.cast[name] else differ).append(s)
    return {"agree": len(same), "disagree_subtitle_ids": differ, "unlabelled_subtitle_ids": unlabelled}


def parse_ranges(text: str) -> set[int]:
    out: set[int] = set()
    for part in filter(None, text.split(",")):
        a, _, b = part.partition("-")
        out |= set(range(int(a), int(b or a) + 1))
    return out


def score(sources: list[dict], transcripts: list[list[tuple[str, str]]], people: People, runs: list[Run],
          pad: int = 2, excluded: set[int] | frozenset[int] = frozenset(), gold: dict[int, str] | None = None) -> dict:
    reference = max(runs, key=lambda r: len(r.dialog))
    labels = label_dialog(reference.dialog, transcripts, people)
    block_of = {i: int(d["start_s"] // BLOCK_S) for i, d in enumerate(reference.dialog)}
    status = Counter(x.status for x in labels)
    out = {
        "sources": [{"name": s["name"], "url": s["url"], "utterances": len(t), "sha256": parsed_hash(t)}
                    for s, t in zip(sources, transcripts)],
        "pad": pad,
        "reference_run": reference.name,
        "lines": len(labels),
        "label_status": dict(sorted(status.items())),
        "labelled_by_two_or_more": sum(x.status == "labelled" and x.sources > 1 for x in labels),
        "scored_line_ids": [i for i, x in enumerate(labels) if x.status == "labelled"],
        "runs": {},
        "comparisons": [],
    }
    results = {}
    for run in runs:
        out["runs"][run.name], results[run.name] = score_run(reference, run, labels, people, pad,
                                                             excluded, block_of)
    names = [r.name for r in runs]
    for k, a in enumerate(names):
        for b in names[k + 1:]:
            out["comparisons"].append(compare(a, b, results[a], results[b], block_of))
    if gold:
        out["label_check"] = check_labels(reference, labels, people, gold)
    return out


def summary(report: dict) -> str:

    def pct(pair):
        return f"{100 * pair[0]:.1f} to {100 * pair[1]:.1f}"

    rows = [f"{report['lines']} dialog lines, {len(report['scored_line_ids'])} labelled; {report['label_status']}",
            f"{'run':<10} {'right':>11} {'%':>6}  {'95% (blocks of film)':<22} {'in roster':>9}"]
    for name, r in report["runs"].items():
        a = r["all"]
        rows.append(f"{name:<10} {a['right']:>5}/{a['lines']:<5} {100 * a['accuracy']:>6.1f}  "
                    f"{pct(a['block95']):<22} {100 * r['speaker_in_roster']['accuracy']:>8.1f}%")
    for c in report["comparisons"]:
        rows.append(f"{c['from']} -> {c['to']}: +{c['gained']} -{c['lost']}, "
                    f"{100 * c['difference']:+.1f} points ({pct(c['difference_block95'])}), p={c['mcnemar_p']}")
    return "\n".join(rows)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    p.add_argument("--sources", required=True, help="JSON list of {name, url, file, format, sha256}")
    p.add_argument("--people", required=True)
    p.add_argument("--transcripts", required=True, help="directory holding the downloaded pages")
    p.add_argument("--fetch", action="store_true", help="download pages missing from --transcripts")
    p.add_argument("--run", action="append", required=True, metavar="NAME=DIR")
    p.add_argument("--voice-map", help="one voice_map.json for every run (default: each run's own)")
    p.add_argument("--pad", type=int, default=2, help="candidate pad for the not_cand/swap split")
    p.add_argument("--exclude", default="", help="subtitle ids used to tune a step, e.g. 797-824,959-986")
    p.add_argument("--gold", help="JSON {subtitle id: registry name} from watching the film")
    p.add_argument("--out")
    args = p.parse_args(argv)

    dirs = dict(spec.split("=", 1) for spec in args.run)
    if args.out:
        for d in dirs.values():
            if os.path.realpath(args.out).startswith(os.path.realpath(d) + os.sep):
                raise SystemExit("--out is inside a run dir: labels and scores never go into a run (ADR 0011)")
    with open(args.sources) as f:
        sources = json.load(f)
    transcripts = [load_source(s, args.transcripts, args.fetch) for s in sources]
    runs = [Run.load(name, path, args.voice_map) for name, path in dirs.items()]
    gold = None
    if args.gold:
        with open(args.gold) as f:
            gold = {int(k): v for k, v in json.load(f).items()}
    report = score(sources, transcripts, People.load(args.people), runs, args.pad,
                   parse_ranges(args.exclude), gold)
    print(summary(report))
    if args.out:
        manifest.write_json_atomic(args.out, report)


if __name__ == "__main__":
    main()
