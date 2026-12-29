"""Research 0070: why sw4_v12's wrong speakers are wrong, and whether a new speakers.json clears the bar.

    A=docs/research/0070-sw4-v13-speakers/analyse.py
    uv run python $A causes TRANSCRIPTS V12_DIR                      # the 255 wrong lines by cause
    uv run python $A score TRANSCRIPTS V12_DIR NAME=SPEAKERS.json... [--held-out] [--out F]
    uv run python $A alone TRANSCRIPTS V12_DIR ENCODE REPLIES_DIR --out F   # recall test, lines without context ($0)
    uv run python $A disguise V12_DIR OUT_DIR                        # renamed, reworded copy of an encode ($0)

`score` shows the tuning half only, unless --held-out is given: that half is opened once, after the
step is frozen. Labels are 0059's, for scoring only (ADR 0011). Prints counts, line ids and
character ids, never script or subtitle text. Model calls go through tools/claude_encode.py's client.
"""
import argparse
import json
import os
import random
import re
import shutil
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..", "..")
R59 = os.path.join(HERE, "..", "0059-sw4-filmwide-speaker-accuracy")
sys.path[:0] = [ROOT, os.path.join(ROOT, "tools")]
import manifest  # noqa: E402
import speaker_score as s  # noqa: E402

PAD = 2
NARRATOR = "narrator"


def read(*path):
    with open(os.path.join(*path)) as f:
        return json.load(f)


class Film:
    """v12's lines, their labels, and which half each line is in: 3-minute stretches in turn."""

    def __init__(self, transcripts: str, v12: str):
        self.people = s.People.load(os.path.join(R59, "sw4_people.json"))
        sources = [s.load_source(x, transcripts, False) for x in read(R59, "sw4_sources.json")]
        self.run = s.Run.load("v12", v12)
        self.dialog = self.run.dialog
        self.labels = s.label_dialog(self.dialog, sources, self.people)
        self.true = {i: x.who.id for i, x in enumerate(self.labels) if x.status == "labelled"}
        self.unnamed = [i for i, x in enumerate(self.labels) if x.status == "extra"]
        self.block = {i: int(d["start_s"] // s.BLOCK_S) for i, d in enumerate(self.dialog)}
        self.near = s.candidates(self.run, self.run, self.labels, self.people, PAD)
        self.under = s.candidates(self.run, self.run, self.labels, self.people, 0)
        self.roster = {self.people.cast[c["name"]].id for c in self.run.characters if c["name"] in self.people.cast}
        self.no_shots = {self.people.cast[c["name"]].id for c in self.run.characters
                         if c["name"] in self.people.cast and not c["shots"]}

    def half(self, held_out: bool) -> list[int]:
        return [i for i in self.true if self.block[i] % 2 == int(held_out)]

    def right(self, picks: dict, i: int) -> bool:
        who = self.people.cast.get(picks.get(i))
        return who is not None and who.id == self.true[i]


def picks_of(path: str) -> dict[int, str | None]:
    return {int(k): v["character"] for k, v in read(path)["assignments"].items()}


def causes(film: Film, v12: str) -> dict:
    final, text = film.run.speakers, picks_of(os.path.join(v12, "speakers_text.json"))
    wrong = [i for i in film.true if not film.right(final, i)]

    def cause(i: int) -> str:
        who = film.true[i]
        if who not in film.roster:
            return "1 no registry entry"
        if who in film.no_shots:
            return "2 registered, but cast in no shot of the film"
        if who not in film.near[i]:
            return "3 cast elsewhere, not in the shots around the line"
        return "4 was a candidate, another was picked"

    by = {i: cause(i) for i in wrong}
    tuning = set(film.half(False))
    four = [i for i in wrong if by[i].startswith("4") and i in tuning]
    pilots = {"red_leader", "wedge", "biggs", "red_four", "porkins", "red_seven", "red_nine", "red_ten", "red_eleven",
              "gold_leader", "gold_two", "gold_five"}
    return {
        "wrong": len(wrong),
        "causes": {c: {"lines": n, "points": round(100 * n / len(film.true), 1),
                       "who": dict(Counter(film.true[i] for i in wrong if by[i] == c).most_common())}
                   for c, n in sorted(Counter(by.values()).items())},
        "cause 4, tuning half only": {"text pick was right, voice step changed it":
                                      sum(film.right(text, i) for i in four),
                                      "text pick was wrong too": sum(not film.right(text, i) for i in four)},
        "voice step, tuning half only": {"broke": sum(film.right(text, i) and not film.right(final, i) for i in tuning),
                                         "fixed": sum(film.right(final, i) and not film.right(text, i) for i in tuning)},
        "overlapping": {
            "speaker not cast in the line's own shot (off screen, radio, or missed)":
                sum(film.true[i] not in film.under[i] for i in wrong),
            "a fighter pilot": sum(film.true[i] in pilots for i in wrong),
            "a turn of a split subtitle": sum("part" in film.dialog[i] for i in wrong),
            "all labelled lines that are such a turn": sum("part" in film.dialog[i] for i in film.true),
            "6,000 to 7,000 s": sum(6000 <= film.dialog[i]["start_s"] < 7000 for i in wrong)},
        "wrong_line_ids": {c: [i for i in wrong if by[i] == c] for c in sorted(set(by.values()))},
    }


def score(film: Film, runs: dict[str, dict], held_out: bool) -> dict:
    ids = film.half(held_out)
    base = {i: film.right(film.run.speakers, i) for i in ids}
    silent = {n for n, v in (film.run.voices or {}).items() if v is None}
    unnamed = [i for i in film.unnamed if film.block[i] % 2 == int(held_out)]
    absent = [i for i in ids if film.true[i] not in film.roster]
    out = {"half": "held-out" if held_out else "tuning", "lines": len(ids),
           "most possible with this registry": len(ids) - len(absent)}
    for name, picks in {"v12": film.run.speakers, **runs}.items():
        now = {i: film.right(picks, i) for i in ids}
        gained, lost = [i for i in ids if now[i] and not base[i]], [i for i in ids if base[i] and not now[i]]
        low, high = s.block_interval({i: now[i] - base[i] for i in ids}, film.block)
        who = {}
        for p in sorted({film.true[i] for i in ids}):
            mine = [i for i in ids if film.true[i] == p]
            who[p] = [sum(base[i] for i in mine), sum(now[i] for i in mine), len(mine)]
        battle = [i for i in ids if 6000 <= film.dialog[i]["start_s"] < 7000]
        out[name] = {
            "right": sum(now.values()), "percent": round(100 * sum(now.values()) / len(ids), 1),
            "gained": len(gained), "lost": len(lost), "points": round(100 * (len(gained) - len(lost)) / len(ids), 1),
            "points_95": [round(100 * low, 1), round(100 * high, 1)],
            "right_6000_7000": f"{sum(now[i] for i in battle)} of {len(battle)}",
            "wrong_name_given": sum(not now[i] and picks.get(i) not in (None, NARRATOR) for i in ids),
            "no_one_lines_given_a_name": f"{sum(picks.get(i) not in (None, NARRATOR) for i in unnamed + absent)}"
                                         f" of {len(unnamed + absent)}",
            "lines_for_silent_characters": sum(p in silent for p in picks.values()),
            "by_speaker [v12, now, lines]": who, "lost_ids": lost, "gained_ids": gained}
    return out


# ---------------------------------------------------------------- how much is memory

ALONE = """You are shown single subtitle lines from one well-known film, in random order and with no context.
For each, say who speaks it. Answer from memory of the film or from the words alone. Names you may use:
{names}
Always give your best guess. Output ONLY JSON: {{"lines": [{{"line": <number>, "character": "<name>"}}]}}"""

RENAME = """Below are the subtitle lines of a film and the names in its cast list. List EVERY proper name used in
either: people, nicknames, call signs, places, ships, planets, species, organisations, and invented words of
that world (a weapon, a belief, a kind of robot). For each give an invented replacement of similar length and
kind that hints at no known film. Different forms of one name get matching replacements. Ordinary words are
not names. Output ONLY JSON: {"names": {"<as written>": "<replacement>"}}"""

REWORD = """Reword each subtitle line so it means the same but shares as few words as possible with the
original, in plain modern English of about the same length. Keep every proper name, who is spoken to, and any
rank or form of address. Each line is reworded on its own. Output ONLY JSON:
{"lines": [{"line": <number>, "text": "<reworded>"}]}"""


# Names that are only in the pictures' descriptions, which RENAME does not see.
SEEN_NAMES = {"X-wing": "dart-wing", "Y-wing": "fork-wing", "TIE": "orb", "blaster": "gun"}


def claude(replies: str):
    """ask(system, text) -> the reply's JSON, answered on the subscription and kept in `replies`."""
    from google.genai import types
    from tools import claude_encode as ce
    client = ce.ClaudeClient(replies, "research 0070")

    def ask(system: str, text: str) -> dict:
        got = client.generate_content(
            model=ce.cast_check.MODEL, contents=[types.Content(role="user", parts=[types.Part.from_text(text=text)])],
            config=types.GenerateContentConfig(system_instruction=system)).text
        return json.loads(got)
    return ask


def numbered(dialog: list[dict], ids: list[int]) -> str:
    return "\n".join(f'{i}: "{dialog[i]["text"].strip()}"' for i in ids)


def alone(film: Film, encode_dir: str, replies: str, size: int = 50) -> dict[int, str]:
    """Every labelled line's speaker, guessed from the line alone, as the encode words it (v12 or a disguise)."""
    ids = sorted(film.true)
    random.Random(70).shuffle(ids)
    ask = claude(replies)
    dialog = read(encode_dir, "shots.json")["dialog"]
    disguised = os.path.join(encode_dir, "ids.json")
    names = ", ".join(c["display_name"] if os.path.exists(disguised) else c["name"]
                      for c in read(encode_dir, "characters.json")["characters"])
    lots = [ids[k:k + size] for k in range(0, len(ids), size)]
    with ThreadPoolExecutor(4) as pool:
        # Numbered 0 to 49 in the call: a real line number says where in the film the line is.
        got = pool.map(lambda lot: ask(ALONE.format(names=names),
                                       numbered([dialog[i] for i in lot], list(range(len(lot))))), lots)
        return {lot[int(x["line"])]: x["character"] for lot, reply in zip(lots, got) for x in reply["lines"]}


def swap_names(text: str, names: dict[str, str]) -> str:
    if not names:
        return text
    pattern = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
    low = {k.lower(): v for k, v in names.items()}
    return re.sub(rf"(?<!\w)(?:{pattern})(?!\w)", lambda m: low[m.group().lower()], text, flags=re.I)


def disguise(v12: str, out: str, size: int = 50) -> None:
    """A copy of an encode with every name replaced and every line reworded; line and shot numbers, times and
    pictures' descriptions stay. Registry ids become person_NN; ids.json maps them back for scoring."""
    ask = claude(os.path.join(out, "disguise_replies"))
    shots = read(v12, "shots.json")
    characters = read(v12, "characters.json")
    dialog = shots["dialog"]
    everything = list(range(len(dialog)))
    names = SEEN_NAMES | ask(RENAME, "CAST: " + "; ".join(c["display_name"] for c in characters["characters"]) + "\nLINES:\n"
                + "\n".join(d["text"].strip() for d in dialog))["names"]
    lots = [everything[k:k + size] for k in range(0, len(everything), size)]
    renamed = [{**d, "text": swap_names(d["text"], names)} for d in dialog]
    with ThreadPoolExecutor(4) as pool:
        got = {int(x["line"]): x["text"] for reply in pool.map(lambda lot: ask(REWORD, numbered(renamed, lot)), lots)
               for x in reply["lines"]}
    missing = [i for i in everything if not got.get(i)]
    if missing:
        raise SystemExit(f"not reworded: {missing}")
    ids = {c["name"]: f"person_{k:02d}" for k, c in enumerate(characters["characters"], 1)}
    for c in characters["characters"]:
        c["display_name"] = swap_names(c["display_name"], names)
        c["description"] = swap_names(c["description"], names)
        c["name"] = ids[c["name"]]
        c.pop("named_in_dialogue", None)
    for i, d in enumerate(dialog):
        d["text"] = swap_names(got[i], names)
    for shot in shots["shots"]:
        shot["dialogue"] = []
        shot["description"] = json.loads(swap_names(json.dumps(shot["description"]), names))
    costumes = read(v12, "costumes.json")
    for scene in costumes["scenes"]:
        scene["costumes"] = {ids[n]: swap_names(t, names) for n, t in scene["costumes"].items() if n in ids}
    for name, data in (("shots", shots), ("characters", characters), ("costumes", costumes),
                       ("ids", {v: k for k, v in ids.items()}), ("names", names)):
        manifest.write_json_atomic(os.path.join(out, f"{name}.json"), data)
    shutil.copyfile(os.path.join(v12, "manifest.json"), os.path.join(out, "manifest.json"))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["causes", "score", "alone", "disguise"])
    p.add_argument("paths", nargs="+")
    p.add_argument("--held-out", action="store_true")
    p.add_argument("--out")
    a = p.parse_args()
    if a.command == "disguise":
        return disguise(*a.paths)
    transcripts, v12, *rest = a.paths
    film = Film(transcripts, v12)
    if a.command == "causes":
        report = causes(film, v12)
    elif a.command == "alone":
        got = alone(film, *rest)
        if os.path.exists(os.path.join(rest[0], "ids.json")):      # it answered in invented names
            ids = read(rest[0], "ids.json")
            real = {c["display_name"]: ids[c["name"]] for c in read(rest[0], "characters.json")["characters"]}
            got = {i: real.get(c, NARRATOR) for i, c in got.items()}
        manifest.write_json_atomic(a.out, {"assignments": {str(i): {"character": c} for i, c in got.items()}})
        return None
    else:
        runs = {}
        for spec in rest:
            name, path = spec.split("=", 1)
            runs[name] = picks_of(path)
            back = os.path.join(os.path.dirname(path), "ids.json")
            if os.path.exists(back):       # a disguised encode: its own ids back to the registry's
                ids = read(back)
                runs[name] = {i: ids.get(c, c) for i, c in runs[name].items()}
        report = score(film, runs, a.held_out)
    if a.out:
        manifest.write_json_atomic(a.out, report)
    slim = {k: ({x: y for x, y in v.items() if not x.endswith("_ids")} if isinstance(v, dict) else v)
            for k, v in report.items() if k != "wrong_line_ids"}
    print(json.dumps(slim, indent=1))
    return None


if __name__ == "__main__":
    main()
