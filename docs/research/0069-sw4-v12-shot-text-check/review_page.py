"""The offline yes-or-no page for sw4_v12: v11's page (research 0048) plus every changed shot text, old beside new. $0.

    uv run python docs/research/0069-sw4-v12-shot-text-check/review_page.py

Reads ~/lossy-encode/sw4_v11 and sw4_v12 (never writes them) and results.json here. Refuses unless v12's
cast, costumes, speakers and voices are byte for byte the ones the launch run pins, so the shot text is the
only news. Writes ~/lossy-encode/v12-review/index.html, outside the repo: it holds film frames and text.
"""
import hashlib
import importlib.util
import json
import os
import random
import sys
import tempfile
from collections import defaultdict
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
RESEARCH = os.path.dirname(HERE)
sys.path.insert(0, os.path.dirname(os.path.dirname(RESEARCH)))

import manifest  # noqa: E402
import text_check as tc  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "review_page_v11", os.path.join(RESEARCH, "0048-sw4-dress-rehearsal", "review_page.py"))
assert _spec and _spec.loader
page: Any = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(page)
esc = page.esc

V11, V12 = page.RUN, page.RUN.replace("sw4_v11", "sw4_v12")
OUT = page.OUT.replace("v11-review", "v12-review")
SHOWN_OPEN = 10      # changed shots shown without a click, drawn at random
PART_TITLES = {"people": "Wrong people or creatures", "action": "Wrong action", "place": "Wrong place",
               "objects": "Wrong objects", "camera": "Wrong framing or camera move"}


def swap(text: str, old: str, new: str) -> str:
    """Replace a passage that must be there, so a change to v11's page cannot leave a stale claim on this one."""
    if text.count(old) != 1:
        sys.exit(f"v11's page no longer has this passage once: {old[:60]!r}")
    return text.replace(old, new)


def words(text: dict) -> str:
    def one(d: dict) -> str:
        subjects = d.get("subjects") or ""
        subjects = "; ".join(map(tc._subject_to_str, subjects)) if isinstance(subjects, list) else str(subjects)
        return (f"<p><b>{esc(d.get('shot_type'))}, {esc(d.get('camera_movement'))}.</b> {esc(subjects)}</p>"
                f"<p>{esc(d.get('action'))}</p><p><small>Place: {esc(d.get('setting'))}</small></p>")
    return one(text["description"]) + "".join(
        f"<p><b>Part {k}</b></p>{one(s)}" for k, s in enumerate(tc.segments_of(text), 1))


def changed_card(old: tc.Film, new: tc.Film, shot: int, record: dict) -> str:
    frames = tc.encode_stages.spread(old.frames(shot), 3)
    pictures = "".join(page.picture(p, f"Film, frame {k}", 340) for k, p in enumerate(frames, 1))
    faults = "".join(f"<li><b>{esc(f['part'])}</b>: the old text said {esc(f['says'])}; the film shows "
                     f"{esc(f['shows'])}</li>" for f in tc.plain(record["rounds"][0]["faults"]))
    left = '<p class="warn">The new text was still called wrong after two tries.</p>'
    return (f'<article id="c{shot}"><h4>Shot {shot} at {page.clock(old.by_index[shot]["start_s"])}</h4>'
            f'<div class="pics three">{pictures}</div><p><small>Why it was rewritten:</small></p><ul>{faults}</ul>'
            f'{left if record["state"] == "unresolved" else ""}'
            f'<div class="pics sides"><div class="old"><h5>Before (v11)</h5>'
            f"{words(tc.text_of(old.by_index[shot]))}</div>"
            f'<div class="new"><h5>After (v12)</h5>{words(tc.text_of(new.by_index[shot]))}</div></div></article>')


def changed_section(old: tc.Film, new: tc.Film, records: dict) -> tuple[str, list[int]]:
    changed = [i for i in old.order if tc.text_of(old.by_index[i]) != tc.text_of(new.by_index[i])]
    cards = {i: changed_card(old, new, i, records[str(i)]) for i in changed}
    first = sorted(random.Random(12).sample(changed, min(SHOWN_OPEN, len(changed))))
    groups = defaultdict(list)
    for i in changed:
        parts = {f["part"] for f in tc.plain(records[str(i)]["rounds"][0]["faults"])}
        if i not in first:
            groups[next(p for p in PART_TITLES if p in parts)].append(i)
    out = (f"<p>{len(changed)} of {len(old.order):,} shots have new text. {len(first)} drawn at random are open "
           "below; the rest are folded by what was wrong (a shot with several faults is in the first that fits)."
           "</p>" + "".join(cards[i] for i in first))
    for part, title in PART_TITLES.items():
        if groups[part]:
            out += (f"<details><summary><b>{title}</b>: {len(groups[part])} more shots</summary>"
                    + "".join(cards[i] for i in groups[part]) + "</details>")
    return out, changed


def share(result: dict) -> str:
    low, high = result["range_95"]
    return f"{result['wrong']} of {result['of']} ({result['percent']}%; likely {low}% to {high}%)"


def links(shots: list[int]) -> str:
    return " ".join(f'<a href="#c{i}">{i}</a>' for i in shots)


def top(results: dict, changed: list[int]) -> str:
    pairs = results["pairs"]
    looked = sum(pairs[k]["count"] for k in ("better", "same", "worse"))
    worse = pairs["worse"]
    text = swap(page.TOP, "<h1>Star Wars rebuild: is v11 good enough?</h1>",
                "<h1>Star Wars rebuild: is v12 good enough?</h1>")
    text = swap(text, "<p><b>Say yes or no to v11: the cast,", "<p><b>Say yes or no to v12: the cast,")
    text = swap(text, "about 1 shot text in 20 is plainly wrong and some", "and some")
    text = swap(text, "has the wrong speaker,\nand some", "has the wrong speaker\nand some")
    text = swap(text, " for cast or speakers, a small paid run for the shot text.</p>", ".</p>")
    text = swap(text, "Forecast, not measured on v11.", "Forecast for v11; v12 has the same shots and clips.")
    text = swap(text, "<b>v10, v11</b>: its\ntenth and eleventh versions.", "<b>v10, v11, v12</b>: its versions.")
    news = f"""<h2>What is new in v12</h2>
<p><b>{len(changed)} shot texts that did not match the film were written again. Nothing else changed:</b> the cast,
clothes, speakers, voices and style line are v11's.</p><ul>
<li><b>Plainly wrong texts, read by an agent on 200 random shots:</b> v11 {share(results['v11'])}, v12
{share(results['v12'])}. The earlier "1 in 20" came from 60 shots.
Another {len(results['v12']['borderline'])} v12 texts were borderline and are not counted.</li>
<li><b>Old against new, order hidden, {looked} changed shots:</b> new is better on {pairs['better']['count']}, the same
on {pairs['same']['count']}, worse on {worse['count']}{f" ({links(worse['shots'])})" if worse["shots"] else ""}.</li>
<li>The checker, the writer and the reader are all Claude, so a mistake they share would not show.</li>
<li><b>The full run still points at v11.</b> After a yes to v12, an agent switches it before you say GO.</li></ul>
<p><a href="#changed">See the changed shots, side by side</a>.</p>"""
    return text + news


def main() -> None:
    with open(f"{HERE}/results.json") as f:
        results = json.load(f)
    with open(manifest.shots_path(V12), "rb") as f:
        page.check_ready.LAUNCH_INPUTS = {**page.check_ready.LAUNCH_INPUTS,
                                          "shots.json": hashlib.sha256(f.read()).hexdigest()}
    with open(f"{V12}/{tc.LOG}") as f:
        records = json.load(f)["shots"]
    page.RUN = V12
    page.LOOK = {"sample": results["v12"]["of"], "wrong": results["v12"]["wrong_shots"], "two_views": ()}
    film, old, new = page.Film(), tc.Film(V11), tc.Film(V12)
    changes, changed = changed_section(old, new, records)
    joined = sum(bool(r["rounds"][0].get("joined")) for r in records.values())

    with tempfile.TemporaryDirectory() as scratch:
        pictured = page.test_pictures(film, scratch)
    chosen = page.choose(film, pictured)
    shots = "".join(f"<h3>{esc(title)}</h3><p><small>{count} shots in the film fit this.</small></p>"
                    + "".join(page.shot_card(film, i, pictured) for i in picked) for title, count, picked in chosen)
    page.LOOK["wrong"] = page.LOOK["wrong"] or [0]   # wrong_section divides by the count; that item is replaced
    wrong = page.wrong_section(film)
    start = wrong.index("<li><b>Shot text that is simply wrong")
    text_item = (f"<li><b>Shot text that is simply wrong: {share(results['v12'])}</b> of a random sample, down from "
                 f"{share(results['v11'])} in v11. Small slips (hair shade, a slight zoom) are common and were left "
                 f"alone. About {joined} shots are really two camera views joined, with text for one.</li>")
    wrong = wrong[:start] + text_item + wrong[wrong.index("</li>", start) + 5:]
    later = swap(page.LATER, "<li>Shot text: its step also sends sound, which Claude cannot read, so it is a paid "
                 "Gemini run (about $1.30,\nan old estimate).</li>",
                 "<li>Shot text: check it and write the wrong ones again, $0 on Claude.</li>")
    style = swap(page.HEAD, "</style>", """h5{margin:.25rem 0;font-size:.95rem}
.three{grid-template-columns:repeat(3,1fr)}.sides>div{padding:.25rem .75rem;border-left:4px solid #8886;font-size:.9rem}
.sides .old{border-color:#c2410c}.sides .new{border-color:#15803d}.sides p{margin:.4rem 0}
</style>""")
    html = (swap(style, "<title>v11: yes or no?</title>", "<title>v12: yes or no?</title>") + top(results, changed)
            + '<h2 id="changed">Changed shots, before and after</h2>' + changes
            + '<h2 id="wrong">What will look wrong, and how often</h2>' + wrong
            + '<h2 id="cast">Who is cast</h2><p>Main characters first. The same as in v11. The text under each '
              "picture is used word for word.</p>" + page.cast_section(film)
            + f'<h2 id="shots">Shots</h2><p>{sum(len(p) for _, _, p in chosen)} shots picked by rule, not for '
              "looking good: even steps through each group, those with a test picture first. A shot whose text "
              "changed shows no old test picture.</p>" + shots
            + '<h2 id="changes">What changed before v12</h2><p>v12 changed only the shot text above. From v10 to '
              "v11 the cast list was made again: shots with a confirmed main-character error fell from 369 to "
              f"{len(film.bad_cast)}, and lines with the right speaker rose from "
              f"{film.score['v10']['all']['accuracy']:.1%} to {film.score['v11']['all']['accuracy']:.1%}.</p>"
            + "<h2>What you can still change</h2>" + later + "</body></html>")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with manifest.writing(OUT) as part, open(part, "w") as f:
        f.write(html)
    print(f"{OUT}: {os.path.getsize(OUT) / 1e6:.1f} MB, {len(changed)} changed shots")


if __name__ == "__main__":
    main()
