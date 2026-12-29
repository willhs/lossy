"""Research 0069: what `encode.py check-text` misses, and the blind before/after sample. $0.

    M=docs/research/0069-sw4-v12-shot-text-check/measure.py
    uv run python $M plant                 # ~/lossy-encode/0069/{dev,held}: known wrong texts among untouched ones
    uv run python tools/claude_encode.py encode.py check-text ~/lossy-encode/0069/dev --check-only --workers 6
    uv run python $M caught dev            # what the check caught
    uv run python $M cards                 # ~/lossy-encode/0069/cards: blind sheets of the final sample
    uv run python $M pairs                 # old and new text side by side, order hidden
    uv run python $M score                 # my verdicts against the hidden keys -> results.json

Everything with film text or frames goes under ~/lossy-encode/0069. Only numbers and shot ids come back here.
"""
import json
import os
import random
import sys
import textwrap
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "..")))

import config  # noqa: E402
import encode_stages  # noqa: E402
import manifest  # noqa: E402
import text_check as tc  # noqa: E402
from tools import cast_check, claude_encode  # noqa: E402

HOME = os.path.expanduser("~/lossy-encode")
V11, V12, WORK = f"{HOME}/sw4_v11", f"{HOME}/sw4_v12", f"{HOME}/0069"
KNOWN = (407, 1427, 1937)
SETS = {"dev": {"seed": 1, "per_part": 8, "swaps": 20, "clean": 57},
        "held": {"seed": 2, "per_part": 12, "swaps": 30, "clean": 90}}
SPOIL_SYSTEM = """You make test material for a checker of film shot descriptions. You get numbered descriptions, each with the one kind of thing to change. Change exactly one main fact of that kind, so that a video made from the new words would be plainly wrong at a glance to someone who has seen the shot. Keep everything else, the style and the length. Make every field agree with the change, so the text alone gives no sign of it. Do not make it absurd: it must be something this film could show.

Kinds: "action": another main event. "people": another kind of figure, or a clearly different number of main figures. "place": another kind of place. "objects": a main object swapped for another. "camera": the shot size changed by three steps or more on the scale extreme wide, wide, medium wide, medium, medium close-up, close-up, extreme close-up (words such as "face fills the frame" must agree).

Return ONLY JSON: {"items": [{"id": <number>, "changed": "<old> -> <new>", "description": {<the same fields>}}]}"""  # noqa: E501


def read(path):
    with open(path) as f:
        return json.load(f)


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    manifest.write_json_atomic(path, data)


def old_sample(film) -> set[int]:
    """0067's sample, read for v11's review page: every 34th shot."""
    return {i for i in film.order if i % 34 == 33}


def plant() -> None:
    film = tc.Film(V11)
    config.ENCODE_MODEL = cast_check.MODEL
    client = claude_encode.ClaudeClient(f"{WORK}/spoil_replies", "spoil")
    used = old_sample(film)
    for name, plan in SETS.items():
        rng = random.Random(plan["seed"])
        pool = [i for i in film.order if i not in used and not film.by_index[i].get("temporal_segments")]
        n_facts = plan["per_part"] * len(tc.PARTS)
        picked = rng.sample(pool, n_facts + plan["swaps"] + plan["clean"])
        used |= set(picked)
        truth = {}
        shots = {i: json.loads(json.dumps(film.by_index[i])) for i in picked}
        kinds = {i: tc.PARTS[k % len(tc.PARTS)] for k, i in enumerate(picked[:n_facts])}

        def spoil(batch: list[int], shots=shots, kinds=kinds) -> list[dict]:
            ask = "\n\n".join(f"id {i}, change: {kinds[i]}\n" + json.dumps(
                {f: shots[i]["description"].get(f) for f in tc.SEEN_FIELDS}) for i in batch)
            return encode_stages._ask(client, [ask], SPOIL_SYSTEM)["items"]

        with ThreadPoolExecutor(6) as calls:
            answers = list(calls.map(spoil, [picked[k:min(k + 10, n_facts)] for k in range(0, n_facts, 10)]))
        for got in (g for answer in answers for g in answer):
            i = int(got["id"])
            shots[i]["description"].update({f: got["description"][f] for f in tc.SEEN_FIELDS})
            truth[i] = {"kind": kinds[i], "changed": got["changed"]}
        for i in picked[n_facts:n_facts + plan["swaps"]]:
            at = film.order.index(i)
            near = [film.order[at + d] for d in (*range(-10, -1), *range(2, 11)) if 0 <= at + d < len(film.order)]
            donor = rng.choice(near)
            shots[i]["description"] = film.by_index[donor]["description"]
            truth[i] = {"kind": "swap", "changed": f"text of shot {donor}"}
        if name == "dev":
            for i in KNOWN:
                shots[i], truth[i] = film.by_index[i], {"kind": "known", "changed": ""}
        out = f"{WORK}/{name}"
        os.makedirs(out, exist_ok=True)
        if not os.path.islink(f"{out}/keyframes"):
            os.symlink(os.path.realpath(f"{V11}/keyframes"), f"{out}/keyframes")
        write(f"{out}/manifest.json", read(f"{V11}/manifest.json"))
        manifest.save_shots(out, [shots[i] for i in sorted(shots)], [])
        write(f"{WORK}/{name}_truth.json", {"planted": truth, "clean": sorted(set(shots) - set(truth))})
        print(name, len(shots), Counter(t["kind"] for t in truth.values()))


def caught(name: str) -> None:
    truth, log = read(f"{WORK}/{name}_truth.json"), read(f"{WORK}/{name}/{tc.LOG}")["shots"]
    tally, slight = Counter(), Counter()
    for i, t in truth["planted"].items():
        faults = log[i]["rounds"][0]["faults"] or []
        tally[t["kind"], bool(tc.plain(faults))] += 1
        if not tc.plain(faults):
            print(f"  missed {i} {t['kind']}: {t['changed'][:150]} | see: {log[i]['rounds'][0].get('see', '')[:160]}")
            slight[t["kind"]] += bool(faults)
    out = {k: f"{tally[k, True]}/{tally[k, True] + tally[k, False]}" for k in dict.fromkeys(k for k, _ in tally)}
    flagged = [i for i in truth["clean"] if tc.plain(log[str(i)]["rounds"][0]["faults"] or [])]
    print(json.dumps({"caught": out, "missed_but_called_slight": dict(slight),
                      "untouched_flagged": f"{len(flagged)}/{len(truth['clean'])}"}, indent=1))
    for i in flagged:
        print(f"  untouched {i}:", "; ".join(f"{f['part']}: {f['says'][:90]} / {f['shows'][:110]}"
                                              for f in tc.plain(log[str(i)]["rounds"][0]["faults"])))


# -- sheets I read ------------------------------------------------------------------------------------

def sheet(path: str, cards: list[tuple[str, list[str], str]]) -> None:
    """Cards one under the other: a title, up to eight frames in two rows of four, and the text."""
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 15)
    blocks = []
    for title, frames, text in cards:
        lines = [title] + [w for line in text.split("\n") for w in textwrap.wrap(line, 175) or [""]]
        rows = (len(frames) + 3) // 4
        block = Image.new("RGB", (1300, rows * 140 + 19 * len(lines) + 14), "white")
        for k, frame in enumerate(frames):
            block.paste(Image.open(frame).convert("RGB").resize((322, 137)), (k % 4 * 325, k // 4 * 140))
        draw = ImageDraw.Draw(block)
        for k, line in enumerate(lines):
            draw.text((4, rows * 140 + 4 + 19 * k), line, "black" if k else "red", font=font)
        blocks.append(block)
    whole = Image.new("RGB", (1300, sum(b.height for b in blocks)), "white")
    y = 0
    for block in blocks:
        whole.paste(block, (0, y))
        y += block.height
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with manifest.writing(path) as part:
        whole.save(part, "PNG")


def show(text: dict) -> str:
    fields = ("shot_type", "camera_movement", "subjects", "action", "setting")
    def one(d):
        return f"[{d.get('shot_type')} | {d.get('camera_movement')}] " + " || ".join(
            tc._subject_to_str(d.get(f)) if not isinstance(d.get(f), list) else "; ".join(map(tc._subject_to_str, d[f]))
            for f in fields[2:])
    return "\n".join([one(text["description"])] + [f"SEG {k}: {one(s)}" for k, s in enumerate(tc.segments_of(text), 1)])


def final_sample(film) -> list[int]:
    dev = set(map(int, read(f"{WORK}/dev_truth.json")["planted"])) | set(read(f"{WORK}/dev_truth.json")["clean"])
    pool = [i for i in film.order if i not in old_sample(film) and i not in dev]
    return sorted(random.Random(69).sample(pool, 200))


def changed_shots(old, new) -> list[int]:
    return [i for i in old.order if tc.text_of(old.by_index[i]) != tc.text_of(new.by_index[i])]


def cards() -> None:
    old, new = tc.Film(V11), tc.Film(V12)
    changed, sample = set(changed_shots(old, new)), final_sample(old)
    deck = [(i, "v11") for i in sample] + [(i, "v12") for i in sample if i in changed]
    random.Random(690).shuffle(deck)
    write(f"{WORK}/cards_key.json", [{"card": n, "shot": i, "text": v} for n, (i, v) in enumerate(deck)])
    for k in range(0, len(deck), 5):
        sheet(f"{WORK}/cards/{k // 5:02d}.png", [
            (f"CARD {n}", old.frames(i), show(tc.text_of((old if v == "v11" else new).by_index[i])))
            for n, (i, v) in list(enumerate(deck))[k:k + 5]])
    print(len(deck), "cards")


def pairs() -> None:
    old, new = tc.Film(V11), tc.Film(V12)
    changed = changed_shots(old, new)
    sample = [i for i in final_sample(old) if i in changed]
    dev = read(f"{WORK}/dev_truth.json")
    left = [i for i in changed if i not in sample and i not in dev["clean"] and str(i) not in dev["planted"]]
    picked = sample + sorted(random.Random(70).sample(left, min(40, len(left))))
    rng = random.Random(700)
    key = []
    for n, i in enumerate(picked):
        first = rng.choice(("v11", "v12"))
        key.append({"pair": n, "shot": i, "A": first, "from_sample": i in sample})
    write(f"{WORK}/pairs_key.json", key)
    for k in range(0, len(key), 4):
        deck = []
        for p in key[k:k + 4]:
            sides = {"A": old, "B": new} if p["A"] == "v11" else {"A": new, "B": old}
            words = "\n".join(f"{s}: {show(tc.text_of(f.by_index[p['shot']]))}" for s, f in sides.items())
            deck.append((f"PAIR {p['pair']}", old.frames(p["shot"]), words))
        sheet(f"{WORK}/pairs/{k // 4:02d}.png", deck)
    print(len(key), "pairs,", len(sample), "of them in the final sample")


def wilson(k: int, n: int) -> list[float]:
    z, p = 1.96, k / n
    mid, half = p + z * z / (2 * n), z * (p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5
    return [round(100 * (mid + s * half) / (1 + z * z / n), 1) for s in (-1, 1)]


def score() -> None:
    """verdicts.json: {"cards": {card: [verdict, note]}, "pairs": {pair: ["A"|"B"|"same", note]}}.
    A card verdict is "wrong", "unclear" or "borderline" (counts as right); a card not listed was right."""
    verdicts = read(f"{HERE}/verdicts.json")
    by = {(c["shot"], c["text"]): verdicts["cards"].get(str(c["card"]), ["right", ""])[0]
          for c in read(f"{WORK}/cards_key.json")}
    shots = sorted({i for i, _ in by})
    v11 = {i: by[i, "v11"] for i in shots}
    v12 = {i: by.get((i, "v12"), v11[i]) for i in shots}
    out = {}
    for name, got in (("v11", v11), ("v12", v12)):
        wrong = [i for i in shots if got[i] == "wrong"]
        out[name] = {"wrong": len(wrong), "of": len(shots), "percent": round(100 * len(wrong) / len(shots), 1),
                     "range_95": wilson(len(wrong), len(shots)), "wrong_shots": wrong,
                     "unclear": [i for i in shots if got[i] == "unclear"],
                     "borderline": [i for i in shots if got[i] == "borderline"]}
    out["changed_in_sample"] = sorted(i for i, v in by if v == "v12")
    result = {"better": [], "same": [], "worse": []}
    for p in read(f"{WORK}/pairs_key.json"):
        pick = verdicts["pairs"][str(p["pair"])][0]
        side = "same" if pick == "same" else p["A"] if pick == "A" else {"v11": "v12", "v12": "v11"}[p["A"]]
        result[{"same": "same", "v12": "better", "v11": "worse"}[side]].append(p["shot"])
    out["pairs"] = {k: {"count": len(v), "shots": v} for k, v in result.items()}
    total = sum(map(len, result.values()))
    out["pairs"]["worse"]["range_95"] = wilson(len(result["worse"]), total)
    write(f"{HERE}/results.json", out)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    command = {"plant": plant, "caught": caught, "cards": cards, "pairs": pairs, "score": score}[sys.argv[1]]
    command(*sys.argv[2:])
