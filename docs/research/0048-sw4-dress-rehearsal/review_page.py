"""One offline page on which Will says yes or no to sw4_v11. $0: no model, pod or network call.

    uv run python docs/research/0048-sw4-dress-rehearsal/review_page.py

Reads ~/lossy-encode/sw4_v11 (never writes it; refuses unless its five run files are the ones
check_ready.py pins), the v10 copy, and test pictures from research 0066 and 0067 under
~/lossy-test. Writes ~/lossy-encode/v11-review/index.html. The page holds film frames and film
text, so it stays outside the repo.

Every count comes from those files or from the 0065 result files. Prices, forecasts and what the
paid tests showed are prose, from research 0048, 0054, 0066, 0067 and 0068.
"""
import base64
import collections
import glob
import hashlib
import html
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
RESEARCH = os.path.dirname(HERE)
sys.path[:0] = [os.path.dirname(os.path.dirname(RESEARCH)), os.path.join(RESEARCH, "0066-sw4-prompt-length"), HERE]

from PIL import Image  # noqa: E402

import check_ready  # noqa: E402
import encode  # noqa: E402
import manifest  # noqa: E402
import measure  # noqa: E402

HOME = os.path.expanduser("~")
RUN, V10 = f"{HOME}/lossy-encode/sw4_v11", f"{HOME}/lossy-encode/sw4_v10"
TESTS = f"{HOME}/lossy-test"
OUT = f"{HOME}/lossy-encode/v11-review/index.html"
R65 = os.path.join(RESEARCH, "0065-sw4-v11-claude-cast")
MAIN = ("luke_skywalker", "han_solo", "c_3po", "r2_d2", "princess_leia_organa",
        "obi_wan_ben_kenobi", "chewbacca", "darth_vader")   # 0061's main characters
# Shot text against film frames, the 60 shots of 0067's sample (every 34th), 27 Dec 2026. "wrong": a video
# drawn faithfully from the words would show a plainly different subject, place, action or number of figures.
# One agent reader, not blind. For this page only: nothing the render reads is changed (ADR 0011).
LOOK = {"sample": 60, "wrong": (407, 1427, 1937), "two_views": (1529, 1733)}


def read(path):
    with open(path) as f:
        return json.load(f)


def load_as(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def esc(text):
    return html.escape(str(text))


def clock(seconds):
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


def picture(path, caption, width=640):
    image = Image.open(path).convert("RGB")
    image.thumbnail((width, width))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=80)
    data = base64.b64encode(out.getvalue()).decode()
    return (f'<figure><img alt="{esc(caption)}" src="data:image/jpeg;base64,{data}">'
            f"<figcaption>{esc(caption)}</figcaption></figure>")


class Film:
    """The encode as the render will read it, plus what was measured about it."""

    def __init__(self):
        for name, want in check_ready.LAUNCH_INPUTS.items():
            with open(f"{RUN}/{name}", "rb") as f:
                if hashlib.sha256(f.read()).hexdigest() != want:
                    sys.exit(f"{name} is not the launch run's: this page would describe another encode")
        self.probe, entries, self.routes = measure.build(RUN)
        self.shots = {e["index"]: e for e in entries}
        self.characters = {c["name"]: c for c in read(f"{RUN}/characters.json")["characters"]}
        self.cast = {i: self.probe._character_shot_map.get(i, []) for i in self.shots}
        self.described = {i: self.probe._cap_to_most_prominent(c) for i, c in self.cast.items()}
        self.prompts = {i: [p for p, _ in measure.clip_prompts(self.probe, e)] for i, e in self.shots.items()}
        self.lines = read(f"{RUN}/shots.json")["dialog"]
        self.speaker = {int(i): a["character"] for i, a in read(f"{RUN}/speakers.json")["assignments"].items()}
        self.voices = read(f"{RUN}/voice_map.json")
        scenes = {s["index"]: s for s in read(f"{RUN}/manifest.json")["scenes"]}
        self.frames = {i: encode.shot_keyframes(RUN, scenes, i, 99) for i in self.shots}

        score = read(f"{R65}/speaker_scores.json")
        self.scored = set(score["scored_line_ids"])
        self.wrong = {i for ids in score["runs"]["v11"]["wrong_line_ids"].values() for i in ids}
        self.score = {v: score["runs"][v] for v in ("v10", "v11")}
        self.compare = read(f"{R65}/compare.json")
        verdicts = read(f"{R65}/verdicts.json")["flags"]
        self.verdicts = collections.Counter()
        by_shot = collections.defaultdict(set)
        for key, verdict in verdicts.items():
            by_shot[int(key.split()[0])].add(verdict)
        self.bad_cast = sorted(s for s, v in by_shot.items() if "real" in v)
        self.verdicts.update("real" if "real" in v else "unclear" if "unclear" in v else "false"
                             for v in by_shot.values())
        a65 = load_as("analyse_0065", f"{R65}/analyse.py")
        unnamed = list(a65.unnamed(RUN).values())
        self.dodonna, self.pilots = (set(u["shots"]) for u in unnamed)

    def name(self, key):
        return self.characters[key]["display_name"] if key in self.characters else "Narrator voice"

    def lines_in(self, shot):
        start, end = self.shots[shot]["start_s"], self.shots[shot]["start_s"] + self.shots[shot]["duration_s"]
        return [i for i, line in enumerate(self.lines)
                if min(end, line["end_s"]) - max(start, line["start_s"]) >= 0.25]

    def design(self, key):
        return self.characters[key].get("design")

    def left_out(self, shot):
        return [c for c in self.cast[shot] if c not in self.described[shot]]

    def shot_text(self, prompt):
        """The prompt after the style line and the character blocks: what is particular to the shot."""
        at = prompt.find("Cinematic ")
        return prompt[at:] if at >= 0 else prompt


def test_pictures(film, scratch):
    """{shot: [html]} for earlier test pictures made from exactly today's words."""
    found = collections.defaultdict(list)
    for path in sorted(glob.glob(f"{TESTS}/0067/stills/A_*.json")):
        still = read(path)
        shot = still["shot"]
        if film.shot_text(film.prompts[shot][0]).strip() in still["prompt"]:
            found[shot].append(picture(path[:-4] + "png", "Test still from these words (image model, not the video)"))
    jobs = [(j, f"{TESTS}/0066/clips/runpod-ltx25-ab/full") for j in read(f"{TESTS}/0066/ab_manifest.json")["jobs"]
            if j["arm"] == "full"]
    later = read(f"{RESEARCH}/0066-sw4-prompt-length/left_out_manifest.json")["jobs"]
    jobs += [(j, f"{TESTS}/0066-left-out/clips/runpod-ltx25-ab/current") for j in later if j["arm"] == "current"]
    for job, folder in jobs:
        shot, clip = job["shot"], f"{folder}/{job['shot']:04d}.mp4"
        if job["prompt"] == film.prompts[shot][0] and os.path.exists(clip):
            frame = f"{scratch}/{shot}.png"
            middle = job["frames"] // 2
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", clip, "-vf", f"select=eq(n\\,{middle})",
                            "-frames:v", "1", frame], check=True)
            found[shot].append(picture(frame, "Test clip from this prompt (the video model), middle frame"))
    return found


def groups(film):
    """(title, how many, test for a shot), in the order shots are handed out."""
    speakers = {i: {film.speaker[n] for n in film.lines_in(i)} - {"narrator", None} for i in film.shots}
    opening = re.compile(r"crawl|logo", re.I)
    return [
        ("Easy: one person in the cast", 3,
         lambda i: len(film.cast[i]) == 1 and not film.design(film.cast[i][0]) and len(film.prompts[i]) == 1),
        ("Crowded: three or more of the cast", 3, lambda i: len(film.cast[i]) >= 3),
        ("Two speakers", 3, lambda i: len(speakers[i]) >= 2),
        ("Creatures, robots and masks", 4, lambda i: any(film.design(c) for c in film.cast[i])),
        ("Weak spot: a creature or robot named in the cast but never described", 2,
         lambda i: any(film.design(c) for c in film.left_out(i))),
        ("Weak spot: General Dodonna, who has no cast entry", 1, lambda i: i in film.dodonna),
        ("Weak spot: a rebel pilot with no name", 1, lambda i: i in film.pilots),
        ("Weak spot: wrong or missing main character (checked on the film frames)", 2, lambda i: i in film.bad_cast),
        ("Weak spot: wrong speaker in the end battle", 1,
         lambda i: 6000 <= film.shots[i]["start_s"] < 7000 and any(n in film.wrong for n in film.lines_in(i))),
        ("Weak spot: opening logos and lettering", 1,
         lambda i: film.shots[i]["start_s"] < 120 and bool(opening.search(json.dumps(film.shots[i]["description"])))),
    ]


def even(items, n):
    return [items[int((k + 0.5) * len(items) / n)] for k in range(min(n, len(items)))]


def choose(film, pictured):
    """[(title, matching count, shots)]: even steps through each group, shots with a test picture first."""
    used, out = set(), []
    for title, n, fits in groups(film):
        match = [i for i in sorted(film.shots) if fits(i)]
        free = [i for i in match if i not in used]
        first = [i for i in free if i in pictured]
        picked = even(first, n)
        picked += even([i for i in free if i not in first], n - len(picked))
        used.update(picked)
        out.append((title, len(match), sorted(picked)))
    return out


def shot_card(film, i, pictured):
    entry, frames = film.shots[i], film.frames[i]
    early_late = [(frames[len(frames) // 4], "Film, early in the shot"),
                  (frames[len(frames) * 3 // 4], "Film, later in the shot")]
    pictures = "".join(picture(p, c) for p, c in early_late)
    pictures += "".join(pictured.get(i, []))
    note = "" if i in pictured else '<p class="none">No test picture of this shot.</p>'
    cast = ", ".join(film.name(c) for c in film.cast[i]) or "nobody"
    left = ", ".join(film.name(c) for c in film.left_out(i))
    left = f'<p class="warn">Not described to the model: {esc(left)}</p>' if left else ""
    lines = ""
    for n in film.lines_in(i):
        verdict = ("not checked" if n not in film.scored else
                   "wrong speaker by public transcripts" if n in film.wrong else "matches public transcripts")
        mark = ' class="warn"' if n in film.scored and n in film.wrong else ""
        lines += (f"<li><b>{esc(film.name(film.speaker[n]))}</b>: {esc(film.lines[n]['text'].strip())} "
                  f"<small{mark}>({verdict})</small></li>")
    lines = f"<ul>{lines}</ul>" if lines else "<p>No speech.</p>"
    wrong = '<p class="warn">The text below does not match the film here.</p>' if i in LOOK["wrong"] else ""
    texts = list(dict.fromkeys(film.shot_text(p) for p in film.prompts[i]))
    words = "".join(f"<blockquote>{esc(t)}</blockquote>" for t in texts)
    if len(film.prompts[i]) > 1:
        words = f"<p><small>Made as {len(film.prompts[i])} clips, one after another.</small></p>" + words
    full = "".join(f"<blockquote>{esc(p)}</blockquote>" for p in dict.fromkeys(film.prompts[i]))
    drawn = ("a first picture is drawn from the words, then animated" if film.routes[i].fallback is None
             else "video straight from the words")
    return (f'<article id="s{i}"><h4>Shot {i} at {clock(entry["start_s"])}, {entry["duration_s"]:.1f} s</h4>'
            f'<div class="pics">{pictures}</div>{note}'
            f"<p><b>Cast in shot:</b> {esc(cast)}</p>{left}<p><b>Speech:</b></p>{lines}"
            f"<p><b>What the model is told about this shot</b> ({drawn}):</p>{wrong}{words}"
            f"<details><summary>Whole prompt, with style and character blocks</summary>{full}</details></article>")


def cast_section(film):
    counts = {k: sum(k in c for c in film.cast.values()) for k in film.characters}
    spoken = collections.Counter(film.speaker.values())
    costumes = collections.defaultdict(collections.Counter)
    for scene in read(f"{RUN}/costumes.json")["scenes"]:
        for who, text in scene["costumes"].items():
            costumes[who][text] += scene["last_shot"] - scene["first_shot"] + 1
    order = sorted((k for k in film.characters if counts[k]), key=lambda k: (k not in MAIN, -counts[k]))
    out = ""
    for key in order:
        if key not in MAIN and not out.count("<h3>Smaller parts"):
            out += "<h3>Smaller parts</h3>"
        alone = [i for i in sorted(film.shots) if film.cast[i] == [key]]
        pictures = ""
        if alone:
            i = alone[len(alone) // 2]
            pictures += picture(film.frames[i][len(film.frames[i]) // 2], f"Film, shot {i}", 480)
        sheet = f"{TESTS}/0067/characters/{key}_sheet.png"
        plan = read(f"{TESTS}/0067/plan.json")["cast"].get(key, {})
        if os.path.exists(sheet) and plan.get("description") == film.characters[key]["description"]:
            pictures += picture(sheet, "Test portrait drawn from this description", 480)
        else:
            pictures += '<p class="none">No test portrait.</p>'
        voice = film.voices.get(key)
        voice = f"voice {voice}, {spoken[key]} lines" if spoken[key] else "no lines"
        worn = [t for t, _ in costumes[key].most_common()]
        clothes = ""
        if worn:
            rest = "".join(f"<li>{esc(t)}</li>" for t in worn[1:])
            clothes = f"<p><b>Clothes, most used:</b> {esc(worn[0])}</p>"
            if rest:
                clothes += f"<details><summary>{len(worn) - 1} other clothes lines</summary><ul>{rest}</ul></details>"
        out += (f"<article><h4>{esc(film.name(key))}</h4><p><small>{counts[key]} shots; {esc(voice)}</small></p>"
                f'<div class="pics pair">{pictures}</div>'
                f'<p>{esc(film.characters[key]["description"])}</p>{clothes}</article>')
    never = [film.name(k) for k in film.characters if not counts[k]]
    narrator = f"Narrator voice ({film.voices['narrator']}): {spoken['narrator']} lines with no identified speaker."
    return (out + f"<p><b>Listed but in no shot, so never drawn:</b> {esc(', '.join(never))}.</p>"
            f"<p>{esc(narrator)}</p>")


def wrong_section(film):
    n = len(film.shots)
    crowded = sum(len(c) >= 3 for c in film.cast.values())
    designs = sum(any(film.design(c) for c in film.left_out(i)) for i in film.shots)
    missing = collections.Counter(c for i in film.shots for c in film.left_out(i))
    present = collections.Counter(c for cast in film.cast.values() for c in cast)
    def left(*keys):
        return ", ".join(f"{film.name(k)} {missing[k]} of {present[k]}" for k in keys)
    total, right = len(film.scored), len(film.scored - film.wrong)
    battle = [i for i in film.scored if 6000 <= film.lines[i]["start_s"] < 7000]
    mixed = "; ".join(f"{a.replace('_', ' ').title()}'s lines given to {film.name(b)}: {c}"
                      for a, b, c in film.score["v11"]["confusions"][:4])
    links = " ".join(f'<a href="#s{i}">{i}</a>' for i in film.shots if i in film.bad_cast)
    bad, seen = LOOK["wrong"], LOOK["sample"]
    return f"""<ul>
<li><b>Shot text that is simply wrong: {len(bad)} of {seen} sampled shots, about 1 in {round(seen / len(bad))}.</b>
Shots {", ".join(map(str, bad))}: for example a control room read as a man smoking behind a fence. On a sample
this small the true rate could be 1 in 50 or 1 in 7. {len(LOOK["two_views"])} more of the {seen} are really two
camera views joined, with text for one. The sample is every 34th shot, read against film frames by one agent
while building this page. v11's checks were of the cast and speakers, not of this text.</li>
<li><b>Creatures and robots drawn as people, or left out: up to {designs} of {n:,} shots at risk.</b>
A shot's prompt describes at most two characters: the two seen most in the film. {crowded} shots have three or
more, and in {designs} of them a creature, robot or masked character gets no description. Left out, of the
shots they are in: {esc(left("chewbacca", "r2_d2", "stormtrooper"))}. In test clips a left-out Chewbacca came
out as a man or not at all. How often this happens across the film was not measured. The fix that was tried
broke other characters, so it is off. People are left out the same way:
{esc(left("obi_wan_ben_kenobi", "princess_leia_organa"))}.</li>
<li><b>Unnamed rebel pilots: about {len(film.pilots)} shots.</b> <b>General Dodonna: about {len(film.dodonna)} shots</b>
(a few may be another bearded officer). Neither is in the cast, so the same man may look different from shot to
shot. These counts come from matching words in the encoder's notes, so they are approximate.</li>
<li><b>Wrong speaker: {total - right} of {total:,} checked lines ({(total - right) / total:.0%}).</b> A wrong speaker
means the wrong voice. {len(film.lines) - total} more lines could not be checked. The end battle is worst:
{sum(i not in film.wrong for i in battle)} of {len(battle)} right between 100 and 117 minutes.
Biggest mix-ups: {esc(mixed)}.</li>
<li><b>Wrong or missing main character: {len(film.bad_cast)} of {n:,} shots</b> confirmed on the frames.
The checker raised {sum(film.verdicts.values())} shots; {film.verdicts['false']} were false alarms and
{film.verdicts['unclear']} could not be judged. Confirmed: {links}. The cast, the checker and the eye
were all Claude, so a shared mistake would not show; a second model agreed on 253 of 260 shots.</li>
<li><b>Lettering:</b> the opening logos and scrolling text are asked for in words. Expect garbled writing.
(A guess: not tested.) The launch page's early stop rule says to stop on written text and does not excuse
these shots, so the run may stop on them.</li>
<li><b>Look:</b> layout, light and colour will often differ from the film. In test stills the film's dark shots
came out bright. A program matched a still drawn from v11's words to the right shot 26 times in 60; a real
frame from the same shot scored 47 in 60.</li>
<li><b>Long prompts:</b> half the video prompts are over 308 words; the model's maker advises about 200.
Nothing is cut off. In six test shots an agent judged the long text no worse than a short one (slight black
bars on one).</li>
</ul>"""


def changes_section(film):
    old = {s["index"]: s for s in read(f"{V10}/shots.json")["shots"]}
    for i, shot in film.shots.items():
        if any(old[i].get(k) != shot.get(k) for k in ("description", "temporal_segments")):
            sys.exit(f"shot {i}'s text differs from v10's: 'what changed from v10' would be wrong")
    v10 = {c["name"]: len(c["shots"]) for c in read(f"{V10}/characters.json")["characters"]}
    now = {c["name"]: len(c["shots"]) for c in film.characters.values()}
    bars = film.compare["bars"]
    han10 = bars["v10, fresh check"]["flags"]["missing_of_seen"]["han_solo"]
    han11 = bars["v11, fresh check"]["flags"]["missing_of_seen"]["han_solo"]
    return f"""<ol>
<li>The cast list was made again by Claude (v10 used Gemini, another model). Shots with a confirmed main-character
error fell from 369 to {len(film.bad_cast)}.</li>
<li>Han Solo was missing from {han10[0]} of the {han10[1]} shots he is seen in; now {han11[0]}.</li>
<li>Uncle Owen was cast in {v10['uncle_owen']} shots, many wrongly; now {now['uncle_owen']}.</li>
<li>Lines with the right speaker rose from {film.score['v10']['all']['accuracy']:.1%} to
{film.score['v11']['all']['accuracy']:.1%}.</li>
<li>Character, clothes and style text were rewritten and prompts got longer (typical video prompt: 228 words
before, 308 now). The shot text itself (action, camera, place) did not change at all: it dates from August.</li>
</ol>"""


HEAD = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>v11: yes or no?</title><style>
:root{color-scheme:light dark}
body{font:16px/1.5 system-ui,sans-serif;max-width:46rem;margin:0 auto;padding:1rem;overflow-wrap:anywhere}
h1{font-size:1.6rem;line-height:1.2}h2{margin-top:2.5rem;border-bottom:2px solid;font-size:1.3rem}
h3{margin-top:2rem}h4{margin:0 0 .5rem}
article{border:1px solid #8886;border-radius:8px;padding:.75rem;margin:1rem 0}
.pics{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,19rem),1fr));gap:.5rem}
.pair{grid-template-columns:1fr 1fr}figure{margin:0}img{width:100%;height:auto;display:block;border-radius:4px}
figcaption,small{font-size:.8rem;opacity:.75}
blockquote{margin:.5rem 0;padding-left:.75rem;border-left:3px solid #8886;font-size:.9rem}
.warn{color:#c2410c;opacity:1}.none{opacity:.7;font-style:italic;margin:.25rem 0}
.ask{font-size:1.15rem;border:2px solid;border-radius:8px;padding:0 1rem}
summary{cursor:pointer;padding:.25rem 0}li{margin:.3rem 0}
</style></head><body>"""

TOP = """<h1>Star Wars rebuild: is v11 good enough?</h1>
<div class="ask"><p><b>Say yes or no to v11: the cast, shot descriptions and speakers that the whole film will be
rebuilt from.</b> Its main characters are nearly always right, but about 1 line in 5 has the wrong speaker,
about 1 shot text in 20 is plainly wrong and some creatures will come out as people or not at all.</p></div>
<p><b>A yes costs $0 and starts nothing.</b> A no means a step of the encode is fixed and run again before
anything is rendered: $0 on the Claude subscription for cast or speakers, a small paid run for the shot text.</p>
<p><b>Still needed after a yes, all from you:</b></p>
<ul>
<li>a 1Password token for lossy on budgie (the home server that runs the job);</li>
<li>a <b>$50 spend cap on RunPod</b> (rented graphics cards). This is a new budget: the old $50-60 total is
too low;</li>
<li>top up RunPod to $52 and fal (the speech service) to $3, auto-reload off;</li>
<li>say GO and move job <code>08db840b</code>. Publishing the film is a separate yes.</li>
</ul>
<p>The run is then forecast at <b>$37-45 on RunPod plus about $2.66 of speech</b>, over 62-72 machine hours
(about three days). Forecast, not measured on v11.</p>
<details><summary>Words used here</summary><ul>
<li><b>Encode</b>: the step that turns the film into text: shots, descriptions, cast, speakers. <b>v10, v11</b>: its
tenth and eleventh versions.</li>
<li><b>Shot</b>: one stretch of film between two cuts. <b>Clip</b>: one piece of video the model makes; a long shot
takes several. Shots are numbered from 0.</li>
<li><b>Prompt</b>: all the text sent to the video model for a clip. <b>Style line</b>: the sentence about the film's
look that starts every prompt.</li>
<li><b>Cast</b>: who the encoder says is in a shot. The video model is never told a name, only how a person looks.</li>
<li><b>Stitch</b>: joining the clips and sound into one film. <b>Face swap</b>: a free pass afterwards that redraws
faces from the portraits the render draws of each character.</li>
</ul></details>
<p><b>Five minutes:</b> read this top part, then <a href="#wrong">what will look wrong</a>, then skim the
<a href="#cast">cast</a> and <a href="#shots">shots</a>. Last: <a href="#changes">what changed and what you can
undo</a>.</p>"""

LATER = """<p><b>Free, even after the render</b></p><ul>
<li>Join the film again, with different sound settings or picture size.</li>
<li>Run the face swap again, or undo a face put on the wrong person.</li></ul>
<p><b>Cheap after the render</b></p><ul>
<li>Change who says a line, or a character's voice: only those lines are spoken again (all lines together are about
$2.66), no video is redrawn, then join again. The launch check pins these files, so an agent has to update it.</li></ul>
<p><b>Paid again after the render</b> (about 2 cents a shot)</p><ul>
<li>A character's description or clothes, a shot's words, or who is in a shot: the shots touched are drawn again.
Luke alone is in 568 shots, about $11.</li>
<li>The style line: every shot, so the whole $37-45 again.</li></ul>
<p><b>Only before the render starts, without paying for clips</b></p><ul>
<li>Cast, character and clothes text, style line, speakers, voices: run that step again, $0 on Claude.</li>
<li>Shot text: its step also sends sound, which Claude cannot read, so it is a paid Gemini run (about $1.30,
an old estimate).</li>
<li>Either way the new files need your yes again.</li></ul>
<p><b>Never</b></p><ul>
<li>Fixing a description, name or speaker by hand. The project's rule is that only an automatic step may write
them.</li>
<li>Getting back money already spent on clips.</li></ul>"""


def main():
    film = Film()
    with tempfile.TemporaryDirectory() as scratch:
        pictured = test_pictures(film, scratch)
    chosen = choose(film, pictured)
    shots = "".join(f"<h3>{esc(title)}</h3><p><small>{count} shots in the film fit this.</small></p>"
                    + "".join(shot_card(film, i, pictured) for i in picked) for title, count, picked in chosen)
    total = sum(len(p) for _, _, p in chosen)
    tested = sum(i in pictured for _, _, p in chosen for i in p)
    rule = (f"<p><b>{total} shots, picked by rule, not for looking good.</b> In each group, every shot that fits is "
            "lined up in film order and shots are taken at even steps. Shots that already have a test picture go "
            "first (every 34th shot of the film, and 8 shots with very long prompts), so you can see what a model "
            f"made of the words; {tested} of the {total} have one. All have frames from the film. People's names are "
            "removed from the text before it is sent, so some sentences read oddly.</p>")
    page = (HEAD + TOP + '<h2 id="cast">Who is cast</h2><p>Main characters first. The text under each picture is '
            "used word for word. Film frames are from the middle shot where that character is the only one cast.</p>"
            + cast_section(film) + '<h2 id="shots">Shots</h2>' + rule + shots
            + '<h2 id="wrong">What will look wrong, and how often</h2>' + wrong_section(film)
            + '<h2 id="changes">What changed from v10</h2>' + changes_section(film)
            + "<h2>What you can still change</h2>" + LATER + "</body></html>")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with manifest.writing(OUT) as part:
        with open(part, "w") as f:
            f.write(page)
    print(f"{OUT}: {os.path.getsize(OUT) / 1e6:.1f} MB")
    for title, count, picked in chosen:
        bare = [i for i in picked if i not in pictured]
        print(f"  {title}: {picked} of {count}" + (f", no test picture: {bare}" if bare else ""))


if __name__ == "__main__":
    main()
