"""How few words can a scene lose? The experiment in research 0062 (see README.md, protocol.md).

    python3 docs/research/0062-how-few-words/squeeze.py STAGE --scratch DIR

STAGE, in order: segment, select, key, texts, squeeze, read, match, grade, survive, recheck.
DIR/in/<title>.json are copies of finished encodes' shots.json. Every model call is a fresh
`claude -p` session on the subscription ($0): no tools, no settings, an empty working directory.
Replies are cached in DIR/replies, so a stage can be re-run; DIR/calls.jsonl counts every attempt
and the script stops at CALL_CAP.

A Text is (scene, condition); a condition is (arm, method, budget). Every text of a scene comes
straight from its full text, never from another squeezed one.
"""
import argparse
import hashlib
import json
import os
import random
import re
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = "claude-opus-5-6"
CALL_CAP, WORKERS, TIMEOUT_S, SEED = 300, 6, 580, 62
TITLES = {
    "star_wars_iv_v2": ("Star Wars IV (film)", r"star wars"),
    "seinfeld_s01e03": ("Seinfeld S01E03 (TV episode)", r"seinfeld"),
    "better_call_saul_s01e01": ("Better Call Saul S01E01 (TV episode, first ten minutes)", r"better call saul"),
    "curb_s01e01": ("Curb Your Enthusiasm S01E01 (TV episode)", r"curb your"),
}
SCENES_PER_TITLE, MIN_SHOTS, MAX_SHOTS = 6, 8, 12
LEVELS = {"50": .5, "25": .25, "10": .1, "5": .05, "line": None}
LINE_BYTES = 80
FIELDS = {"people": ["subjects"], "action": ["action"], "place": ["setting"], "sound": ["sound", "music"],
          "look": ["shot_type", "camera_movement", "lighting", "color_palette", "mood"]}
FULL_ORDER = ["shot_type", "camera_movement", "subjects", "action", "setting", "lighting", "color_palette",
              "mood", "sound", "music"]
CUT_ORDER = ["music", "sound", "color_palette", "lighting", "mood", "camera_movement", "shot_type"]

ANON = [("anon", "full", "100")] + [("anon", m, b) for m in ("cut", "rewrite", "unusual") for b in LEVELS]
FIELD = [("field", f, "10") for f in FIELDS]
NAMED = [("named", "full", "100")] + [("named", "rewrite", b) for b in ("25", "5", "line")]
TOLD = [("told", "rewrite", b) for b in ("5", "line")]
CONDITIONS = ANON + FIELD + NAMED + TOLD


def cond(c):
    return "-".join(c)


# -- taking the names out -----------------------------------------------------------------------
# Order matters: longer first. People, places, ships, brands, and words only that story uses.
NAME_WORDS = [
    (r"darth vader|vader", "the masked man"), (r"princess leia( organa)?|leia", "the woman"),
    (r"luke skywalker|skywalker|luke", "the young man"), (r"obi-wan kenobi|obi-wan|kenobi", "the old man"),
    (r"han solo|(?-i:Solo|Han)", "the man"), (r"(grand )?(moff )?tarkin", "the officer"),
    (r"r2-d2|r5-d4|r2-series|r2", "the small robot"), (r"c-3po|c3po", "the tall robot"),
    (r"chewbacca|chewie", "the furry creature"), (r"wookiees?(-like)?|ewok", "furry creature"),
    (r"jabba( the hutt)?|hutt", "the large creature"), (r"greedo|rodian", "creature"),
    (r"jawas", "small hooded creatures"), (r"jawa", "small hooded creature"), (r"banthas?", "beast"),
    (r"tusken( raiders?)?|sand people", "masked figure"),
    (r"(imperial )?(snow|storm)trooper", "soldier"), (r"(imperial )?(snow|storm)troopers", "soldiers"),
    (r"(?-i:TIE)[ -](starfighters|fighters)", "spacecraft"), (r"(?-i:TIE)[ -](starfighter|fighter)", "spacecraft"),
    (r"(?-i:TIE)", "spacecraft"), (r"[xy]-wing( starfighter| fighter)?", "spacecraft"),
    (r"[xy]-wings", "spacecraft"), (r"starfighters?", "spacecraft"),
    (r"(imperial )?star destroyers?(-class)?|destroyers?", "large spaceship"),
    (r"millennium falcon|falcon", "spaceship"), (r"death star", "space station"), (r"tantive( iv)?", "spaceship"),
    (r"light ?sabers", "glowing swords"), (r"light ?saber", "glowing sword"), (r"blasters", "guns"),
    (r"blaster", "gun"), (r"astromech droids?|protocol droids?|droid", "robot"), (r"droids", "robots"),
    (r"landspeeder", "vehicle"), (r"sandcrawler", "vehicle"), (r"tatooine(-like)?", "desert"),
    (r"imperial(-style)?", "military"), (r"rebel( alliance)?|alliance|rebellion", "military"),
    (r"rebels", "fighters"), (r"jedi", "robed"), (r"star wars|a new hope", "the film"), (r"hyperspace", "space"),
    (r"cantina", "bar"),
    (r"jerry seinfeld|jerry|seinfeld", "the man"), (r"george costanza|george|costanza", "the short man"),
    (r"julia louis-dreyfus|elaine( benes)?", "the woman"), (r"kramer", "the tall man"),
    (r"cody'?s( coffee( shop)?)?|coffee shop's?", "coffee shop"),
    (r"cinnabon", "bakery"), (r"(saul|jimmy|gene)( goodman| mcgill)?|goodman|mcgill", "the man"),
    (r"mike( ehrmantraut)?", "the man"), (r"new mexico|albuquerque|omaha|nebraska", "the state"),
    (r"better call saul", "the show"),
    (r"larry david|larry|david", "the man"), (r"cheryl( hines| david)?", "the woman"),
    (r"jeff( greene| garlin)?", "the man"), (r"richard lewis", "the man"), (r"hbo", "the channel"),
]
NAME_RE = [(re.compile(rf"(?<![\w-])(?:{p})(?![\w-])", re.IGNORECASE), r) for p, r in NAME_WORDS]
QUOTED = re.compile(r"(?<!\w)(['\"‘“])[^'\"’”\n]{2,80}(['\"’”])(?!\w)")


def strip_names(text):
    text = QUOTED.sub("some writing", text)
    for rx, repl in NAME_RE:
        text = rx.sub(repl, text)
    return re.sub(r"\b(the|a|an) (the|a|an) ", r"\2 ", text, flags=re.IGNORECASE)


class UsageLimit(Exception):
    """The subscription's usage limit refused the call: stop, and resume later from the cache."""


# -- one model call -----------------------------------------------------------------------------
class Caller:
    def __init__(self, scratch):
        self.dir, self.log, self.lock = f"{scratch}/replies", f"{scratch}/calls.jsonl", threading.Lock()
        os.makedirs(self.dir, exist_ok=True)

    def spent(self):
        """Attempts that reached the model: one the usage limit turned away is logged but not counted."""
        rows = []
        if os.path.exists(self.log):
            with open(self.log) as f:
                rows = [json.loads(line) for line in f]
        return len(rows) - 2 * sum("refused" in r for r in rows)

    def ask(self, key, system, prompt, check, effort="low"):
        """Parsed JSON reply for `key`; cached by the prompt's hash; one retry on a bad reply."""
        sha = hashlib.sha256(f"{system}\n{prompt}".encode()).hexdigest()[:12]
        path = f"{self.dir}/{key}.json"
        if os.path.exists(path):
            old = load(path)
            if old["sha"] == sha:
                return old["data"]
        for attempt in (1, 2):
            with self.lock:
                if self.spent() >= CALL_CAP:
                    raise SystemExit(f"call cap {CALL_CAP} reached")
                with open(self.log, "a") as f:
                    f.write(json.dumps({"key": key, "attempt": attempt, "t": round(time.time())}) + "\n")
            try:
                text = self.run(system, prompt, effort)
                data = json.loads(text[text.index("{"):text.rindex("}") + 1])
                check(data)
            except UsageLimit as err:
                with self.lock, open(self.log, "a") as f:
                    f.write(json.dumps({"key": key, "refused": str(err)}) + "\n")
                raise SystemExit(f"stopped, run again after the reset: {err}") from err
            except (ValueError, KeyError, TypeError, AssertionError, RuntimeError, subprocess.TimeoutExpired) as err:
                print(f"{key} attempt {attempt}: {type(err).__name__} {str(err)[:200]}", flush=True)
                continue
            with open(path, "w") as f:
                json.dump({"sha": sha, "data": data}, f, indent=1)
            return data
        return None

    @staticmethod
    def run(system, prompt, effort):
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(("ANTHROPIC_", "CLAUDE", "OP_"))
               or k in ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN")}
        cmd = ["claude", "-p", "--model", MODEL, "--effort", effort, "--tools", "", "--setting-sources", "",
               "--strict-mcp-config", "--no-session-persistence", "--system-prompt", system,
               "--output-format", "json"]
        with tempfile.TemporaryDirectory(prefix="squeeze_") as cwd:
            done = subprocess.run(cmd, input=prompt, capture_output=True, text=True, cwd=cwd, env=env,
                                  timeout=TIMEOUT_S, check=False)
        out = json.loads(done.stdout)
        result = next(m for m in out if m.get("type") == "result") if isinstance(out, list) else out
        if result.get("is_error") and "limit" in str(result.get("result")):
            raise UsageLimit(str(result["result"])[:200])
        if result.get("is_error"):
            raise RuntimeError(str(result.get("result"))[:300])
        if MODEL not in (result.get("modelUsage") or {}):
            raise RuntimeError(f"wrong model: {sorted(result.get('modelUsage') or {})}")
        return result["result"]

    def many(self, jobs):
        """jobs: (key, system, prompt, check, effort) -> {key: data}; a job that failed twice is None."""
        pool = ThreadPoolExecutor(WORKERS)
        try:
            replies = dict(zip([j[0] for j in jobs], pool.map(lambda j: self.ask(*j), jobs)))
        finally:
            pool.shutdown(cancel_futures=True)
        print(f"{len(jobs)} jobs, {sum(v is None for v in replies.values())} failed, calls so far {self.spent()}")
        return replies


def rng(*parts):
    return random.Random(f"{SEED}|" + "|".join(map(str, parts)))


def load(path):
    with open(path) as f:
        return json.load(f)


def save(path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=1, ensure_ascii=True)


def shots_of(scratch, title):
    shots = sorted(load(f"{scratch}/in/{title}.json")["shots"], key=lambda s: s["start_s"])
    for s in shots:
        s["description"] = {f: " ".join(v) if isinstance(v, list) else v for f, v in s["description"].items()}
    return shots


def said(shot):
    return " ".join(d["text"].strip() for d in shot.get("dialogue") or [])


# -- stages -------------------------------------------------------------------------------------
SEGMENT = """You split a film or TV episode into scenes from its shot list. A scene is one continuous
stretch in one place and time; when the film cuts back and forth, each stretch is its own scene.
Reply with JSON only: {"scenes": [{"first": n, "last": n, "label": "under 15 words, naming who and what",
"titles": true if it is logos, credits or text on screen rather than story, "same_as": index in this list
(from 0) of an earlier scene that this one carries on, or null}]}. Cover every shot once, in order."""


def segment(args, caller):
    jobs = []
    for t, (name, _) in TITLES.items():
        lines = [f"{i} | {s['description']['setting'][:70]} | {s['description']['subjects'][:70]} | {said(s)}"
                 for i, s in enumerate(shots_of(args.scratch, t))]

        total = len(lines)

        def check(data, n=total):
            assert data["scenes"][0]["first"] == 0 and data["scenes"][-1]["last"] == n - 1, "does not cover"
            assert all(b["first"] == a["last"] + 1 for a, b in zip(data["scenes"], data["scenes"][1:])), "gap"
        jobs.append((f"segment_{t}", SEGMENT, f"{name}\nshot | place | people | dialogue\n" + "\n".join(lines),
                     check, "medium"))
    save(f"{args.scratch}/segments.json", {k[8:]: v["scenes"] for k, v in caller.many(jobs).items()})


def spread(items, n):
    return items if len(items) <= n else [items[int((i + .5) * len(items) / n)] for i in range(n)]


def select(args, _):
    """Up to six scenes a title, one drawn from each sixth of its long-enough scenes; three neighbours each."""
    out = {}
    for t, scenes in load(f"{args.scratch}/segments.json").items():
        def chain(i, scenes=scenes):
            while scenes[i].get("same_as") is not None and scenes[i]["same_as"] < i:
                i = scenes[i]["same_as"]
            return i
        size = [s["last"] - s["first"] + 1 for s in scenes]
        story = [i for i, s in enumerate(scenes) if not s["titles"]]
        fit = [i for i in story if size[i] >= MIN_SHOTS]
        count = min(SCENES_PER_TITLE, len(fit))
        held = {}
        for i in story:
            ids = list(range(scenes[i]["first"], scenes[i]["last"] + 1))
            held[i] = [ids[len(ids) // 3], ids[2 * len(ids) // 3]] if len(ids) >= 3 else ids
        for k in range(count):
            part = fit[k * len(fit) // count:(k + 1) * len(fit) // count]
            i = rng("select", t, k).choice(part)
            near = sorted((j for j in story if chain(j) != chain(i)), key=lambda j: (abs(j - i), j))
            ids = [n for n in range(scenes[i]["first"], scenes[i]["last"] + 1) if n not in held[i]]
            out[f"{t}_{k}"] = {"title": t, "label": scenes[i]["label"], "first": scenes[i]["first"],
                               "last": scenes[i]["last"], "shots": spread(ids, MAX_SHOTS), "held_out": held[i],
                               "others": [{"label": scenes[j]["label"], "shots": held[j]} for j in near[:3]]}
        print(t, len(scenes), "scenes,", len(fit), f"with {MIN_SHOTS}+ shots, {count} drawn")
    save(f"{HERE}/data/scenes.json", out)
    for k, s in out.items():
        print(k, s["first"], s["last"], s["label"], "| near:", [o["label"] for o in s["others"]])


KEY = """You write the answer key for a test about scenes from a film or TV episode you are told the name of.
You get each scene's shot descriptions (written by a vision model, which makes mistakes, for example in
names) and its dialogue. Use your own knowledge of the title to correct them. Reply with JSON only:
{"<scene id>": {"scene": "one or two sentences that place this moment in the story", "people": [{"name": "",
"role": "how someone who did not know the name would describe them"}] (the 1 to 4 who matter most, including
robots and creatures; not extras), "seen": [exactly 3 short statements of the main things that can be SEEN
happening, in these shots], "plot": "the one thing the story needs from this scene, usually from the
dialogue"}}"""


def key(args, caller):
    scenes, jobs = load(f"{HERE}/data/scenes.json"), []
    for t, (name, _) in TITLES.items():
        shots, ids = shots_of(args.scratch, t), [k for k in scenes if scenes[k]["title"] == t]
        for part in filter(None, (ids[:3], ids[3:])):
            text = [f"Title: {name}"]
            for k in part:
                text.append(f"\n## {k} ({scenes[k]['label']})")
                text += [f"- {shots[i]['description']['subjects']} {shots[i]['description']['action']} "
                         f"[{shots[i]['description']['setting']}] SAID: {said(shots[i]) or '-'}"
                         for i in scenes[k]["shots"]]

            def check(data, part=part):
                for k in part:
                    assert len(data[k]["seen"]) == 3 and data[k]["plot"] and 1 <= len(data[k]["people"]) <= 4, k
            jobs.append((f"key_{part[0]}", KEY, "\n".join(text), check, "medium"))
    save(f"{HERE}/data/key.json", {k: v for r in caller.many(jobs).values() for k, v in r.items()})


def sentence(value):
    value = " ".join(str(value).split())
    return value if value.endswith((".", "!", "?")) else value + "."


def render(shots, fields):
    """One line a shot; a field that repeats the line above it is not said twice."""
    lines, last = [], {}
    for d in shots:
        parts = [sentence(d[f]) for f in fields if d.get(f) and d[f] != last.get(f)]
        last = d
        if parts:
            lines.append("- " + " ".join(parts))
    return "\n".join(lines)


def trim(text, limit):
    """At most `limit` bytes, ending on a sentence if that keeps 70% of them, else on a word."""
    raw = text.strip().encode("ascii", "replace")
    if len(raw) <= limit:
        return raw.decode()
    cut = raw[:limit + 1].decode()
    stop = max(cut[:limit].rfind(". "), cut[:limit].rfind(".\n")) + 1
    return cut[:stop] if stop >= .7 * limit else cut[:cut.rfind(" ")].rstrip(" ,;-\n")


def cut_to(shots, fields, droppable, limit):
    """The mechanical squeeze: drop whole fields, then whole shots, then words off the end."""
    fields = list(fields)
    for f in droppable:
        if len(render(shots, fields)) <= limit:
            break
        fields.remove(f)
    n = len(shots)
    while n > 1 and len(render(spread(shots, n), fields)) > limit:
        n -= 1
    return trim(render(spread(shots, n), fields), limit)


def plain(text):
    return (text.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
            .replace("\u2014", "-").replace("\u2013", "-").replace("\u00e9", "e").replace("\u2026", "..."))


def budgets(full):
    return {b: LINE_BYTES if p is None else round(len(full) * p) for b, p in LEVELS.items()}


def texts(args, _):
    """The full texts and every text made without a model."""
    scenes, out, named = load(f"{HERE}/data/scenes.json"), {}, {}
    for k, s in scenes.items():
        shots = shots_of(args.scratch, s["title"])
        bare = [{f: strip_names(plain(v)) for f, v in shots[i]["description"].items() if v} for i in s["shots"]]
        full = render(bare, FULL_ORDER)
        limit = budgets(full)
        out[k] = {"anon-full-100": full}
        for b in LEVELS:
            out[k][f"anon-cut-{b}"] = cut_to(bare, FULL_ORDER, CUT_ORDER, limit[b])
        for f, names in FIELDS.items():
            out[k][f"field-{f}-10"] = cut_to(bare, names, [], limit["10"])
        named[k] = "\n".join(
            render([{f: plain(v) for f, v in shots[i]["description"].items() if v}], FULL_ORDER)
            + (f' Said: "{plain(said(shots[i]))}"' if said(shots[i]) else "") for i in s["shots"])
        for o in [s] + s["others"]:
            o["option"] = "\n".join(render([{f: strip_names(plain(shots[i]["description"][f]))
                                             for f in ("subjects", "action", "setting")}],
                                           ("subjects", "action", "setting"))
                                    for i in o.get("held_out") or o["shots"])
    save(f"{args.scratch}/options.json", {k: [s["option"]] + [o["option"] for o in s["others"]]
                                          for k, s in scenes.items()})
    save(f"{HERE}/data/texts.json", out)
    save(f"{args.scratch}/named.json", {k: {"named-full-100": v} for k, v in named.items()})
    sizes = [len(v["anon-full-100"]) for v in out.values()]
    print("full text bytes: min", min(sizes), "mean", sum(sizes) // len(sizes), "max", max(sizes))


SQUEEZE = {
    "rewrite": """You shorten descriptions of film scenes. For each scene and each byte budget, write the
best shorter version you can: as much as possible of what is in the text, in plain dense English.""",
    "unusual": """You shorten descriptions of film scenes by keeping only what is UNUSUAL. For each scene and
each byte budget, keep the details that would be surprising in any other film and that set this scene apart, and
throw away whatever most scenes have (ordinary lighting, framing, people talking). Terse notes are fine.""",
}
SQUEEZE_RULES = """ Write each version from the full text, not from a longer version. Use only what the text says:
never name a film, show, actor or character the text does not name, even if you recognise it, and add nothing.
Stay under each budget but use at least 80% of it (count about 6 bytes a word). ASCII only.
Reply with JSON only: {"<scene id>": {"<budget name>": "text", ...}, ...}"""


def squeeze(args, caller):
    out, named = load(f"{HERE}/data/texts.json"), load(f"{args.scratch}/named.json")
    ids = sorted(out, key=lambda k: (k[-1], k))
    plans = [("anon", "rewrite", list(LEVELS)), ("anon", "unusual", list(LEVELS)), ("named", "rewrite", ["25", "5", "line"])]
    jobs = []
    for arm, method, levels in plans:
        for n in range(0, len(ids), 3):
            part = ids[n:n + 3]
            text = []
            for k in part:
                limit = budgets(out[k]["anon-full-100"])
                src = out[k]["anon-full-100"] if arm == "anon" else named[k]["named-full-100"]
                want = ", ".join(f'"{b}": {limit[b]} bytes (about {round(limit[b] / 6.3)} words)' for b in levels)
                text.append(f"## {k}\nBudgets: {want}\n{src}\n")

            def check(data, part=part, levels=levels):
                assert all(data[k][b].strip() for k in part for b in levels)
            jobs.append((f"squeeze_{arm}_{method}_{n // 3}", SQUEEZE[method] + SQUEEZE_RULES, "\n".join(text), check, "low"))
    over = 0
    for name, reply in caller.many(jobs).items():
        _, arm, method, _ = name.split("_")
        for k, versions in reply.items():
            limit = budgets(out[k]["anon-full-100"])
            for b, text in versions.items():
                text = plain(text)
                text = strip_names(text) if arm == "anon" else text
                over += len(text) > limit[b]
                (out if arm == "anon" else named)[k][f"{arm}-{method}-{b}"] = trim(text, limit[b])
    print("over budget and trimmed:", over)
    save(f"{HERE}/data/texts.json", out)
    save(f"{args.scratch}/named.json", named)


def text_for(c, k, out, named):
    if c[0] == "told":
        c = ("anon",) + c[1:]
    return (named if c[0] == "named" else out)[k][cond(c)]


READ = """You get passages. Each describes one scene of a film or TV episode, made from a machine's description
of its shots; many were then shortened very hard, and in many the names were replaced with plain words. Judge each
passage alone: they may or may not share a title. Work out what it is from the text and anything you know, and always
give your best guess. Reply with JSON only: {"<passage id>": {"title": "film or show, and episode if you can",
"scene": "one sentence: which moment of that story this is", "who": ["each main person, by character name if
you can, else by role"], "what": "up to three short sentences on what happens in the scene",
"clue": "the few words of the passage that helped most", "sure": 0-100 that the title is right}}"""


def read(args, caller):
    out, named = load(f"{HERE}/data/texts.json"), load(f"{args.scratch}/named.json")
    jobs, sheets = [], {}
    for c in CONDITIONS:
        # one scene from each title per session, so no session sees two scenes of one title
        order = {t: rng("read", cond(c), t).sample(range(SCENES_PER_TITLE), SCENES_PER_TITLE) for t in TITLES}
        for n in range(SCENES_PER_TITLE):
            part = [k for k in (f"{t}_{order[t][n]}" for t in TITLES) if k in out]
            rng("mix", cond(c), n).shuffle(part)
            sheet = {f"P{i + 1}": k for i, k in enumerate(part)}
            text = "\n\n".join(f"## {p}" + (f" (from {TITLES[k[:-2]][0]})" if c[0] == "told" else "")
                               + "\n" + text_for(c, k, out, named) for p, k in sheet.items())

            def check(data, sheet=sheet):
                assert all({"title", "scene", "who", "what"} <= set(data[p]) for p in sheet)
            name = f"read_{cond(c)}_{n}"
            sheets[name] = (cond(c), sheet)
            jobs.append((name, READ, text, check, "low"))
    answers = {}
    for name, reply in caller.many(jobs).items():
        c, sheet = sheets[name]
        for p, k in sheet.items():
            answers[f"{k}|{c}"] = reply[p] if reply else None
    save(f"{HERE}/data/answers.json", answers)


MATCH = """Each item has a NOTE about one film scene, usually shortened very hard, and four descriptions A to D of
pairs of shots. Exactly one pair was taken from the same scene as the note (different shots of it); the others come
from nearby scenes of the same film. Judge each item alone, always choose one. Reply with JSON only:
{"<item number>": "A", ...}"""


def match(args, caller):
    out, options = load(f"{HERE}/data/texts.json"), load(f"{args.scratch}/options.json")
    jobs, sheets = [], {}
    for c in ANON + FIELD + [("blank", "none", "0")]:
        items = sorted(options)
        rng("match", cond(c)).shuffle(items)
        text, right = [], {}
        for n, k in enumerate(items, 1):
            order = rng("options", cond(c), k).sample(range(4), 4)
            right[str(n)] = (k, "ABCD"[order.index(0)])
            note = "(blank)" if c[0] == "blank" else out[k][cond(c)]
            text.append(f"# Item {n}\nNOTE:\n{note}\n" + "\n".join(
                f"{'ABCD'[i]}:\n{options[k][o]}" for i, o in enumerate(order)))

        def check(data, right=right):
            assert all(data[n] in list("ABCD") for n in right)
        sheets[f"match_{cond(c)}"] = (cond(c), right)
        jobs.append((f"match_{cond(c)}", MATCH, "\n\n".join(text), check, "low"))
    got = {}
    for name, reply in caller.many(jobs).items():
        c, right = sheets[name]
        for n, (k, letter) in right.items():
            got[f"{k}|{c}"] = None if reply is None else int(reply[n] == letter)
    save(f"{HERE}/data/matches.json", got)


def recheck(args, caller):
    """Added after the results: matching again with at most one scene a title per session, so that no option
    can be ruled out by seeing it belong to another item."""
    out, options, jobs, sheets, got = load(f"{HERE}/data/texts.json"), load(f"{args.scratch}/options.json"), [], {}, {}
    for c in [("anon", "cut", "line"), ("field", "place", "10"), ("field", "sound", "10"), ("field", "look", "10")]:
        for n in range(SCENES_PER_TITLE):
            text, right = [], {}
            for i, k in enumerate([k for k in (f"{t}_{n}" for t in TITLES) if k in out], 1):
                order = rng("recheck", cond(c), k).sample(range(4), 4)
                right[str(i)] = (k, "ABCD"[order.index(0)])
                text.append(f"# Item {i}\nNOTE:\n{out[k][cond(c)]}\n" + "\n".join(
                    f"{'ABCD'[j]}:\n{options[k][o]}" for j, o in enumerate(order)))

            def check(data, right=right):
                assert all(data[i] in list("ABCD") for i in right)
            sheets[f"recheck_{cond(c)}_{n}"] = (cond(c), right)
            jobs.append((f"recheck_{cond(c)}_{n}", MATCH, "\n\n".join(text), check, "low"))
    for name, reply in caller.many(jobs).items():
        c, right = sheets[name]
        got |= {f"{k}|{c}": None if reply is None else int(reply[i] == letter) for i, (k, letter) in right.items()}
    save(f"{HERE}/data/matches_recheck.json", got)
    for c in sorted({kc.split("|")[1] for kc in got}):
        marks = [v for kc, v in got.items() if kc.endswith("|" + c) and v is not None]
        print(c, f"{sum(marks)} of {len(marks)}")


def key_text(k, gold):
    people = "\n".join(f"  p{i + 1}: {p['name']} ({p['role']})" for i, p in enumerate(gold["people"]))
    events = "\n".join(f"  e{i + 1}: {e}" for i, e in enumerate(gold["seen"] + [gold["plot"]]))
    return f"Title: {TITLES[k[:-2]][0]}\nScene: {gold['scene']}\nPeople:\n{people}\nEvents:\n{events}\n"


GRADE = """You mark answers to a quiz about one scene. You get the answer key, then many answers. Mark each alone.
"scene": 1 if the answer places the scene at the right moment of the right title, so that someone who knows
the title would go to this scene (small errors are fine), else 0. A wrong title, a different moment, or a
description so general that it fits several scenes of the title is 0.
"named": ids of key people the answer gives by the right character name.
"picked": ids of key people the answer picks out at all, by name or by a role that fits only them here.
"events": ids of key events the answer states (same meaning; a vague hint does not count).
Reply with JSON only: {"<answer id>": {"scene": 0, "named": [], "picked": [], "events": []}, ...}"""


def ids_ok(row, fields, gold):
    allowed = {f"p{i + 1}" for i in range(len(gold["people"]))} | {"e1", "e2", "e3", "e4"}
    return all(set(row[f]) <= allowed for f in fields)


def mark(args, caller, stage, system, items_of, fields, path):
    """Mark all of a scene's items in one call, in a shuffled order that hides their condition."""
    golds, jobs, sheets = load(f"{HERE}/data/key.json"), [], {}
    for k, gold in golds.items():
        items = items_of(k)
        order = rng(stage, k).sample(sorted(items), len(items))
        sheet = {f"A{i + 1}": c for i, c in enumerate(order)}

        def check(data, sheet=sheet, gold=gold):
            assert all(ids_ok(data[a], fields, gold) for a in sheet)
        sheets[f"{stage}_{k}"] = (k, sheet)
        jobs.append((f"{stage}_{k}", system, key_text(k, gold) + "\n" + "\n\n".join(
            f"## {a}\n{items[c]}" for a, c in sheet.items()), check, "medium"))
    marks = {}
    for name, reply in caller.many(jobs).items():
        k, sheet = sheets[name]
        marks.update({f"{k}|{c}": reply[a] if reply else None for a, c in sheet.items()})
    save(path, marks)


def grade(args, caller):
    answers = load(f"{HERE}/data/answers.json")

    def items_of(k):
        return {c: json.dumps({f: a[f] for f in ("title", "scene", "who", "what")})
                for c, a in ((cond(c), answers[f"{k}|{cond(c)}"]) for c in CONDITIONS) if a}
    mark(args, caller, "grade", GRADE, items_of, ("named", "picked", "events"), f"{HERE}/data/grades.json")


SURVIVE = """You check what is left in shortened descriptions of one scene. You get the scene's key, then many texts.
For each text alone, using ONLY its words and not what you know about the story, list:
"picked": ids of key people the text itself describes, by name or by a role that fits;
"events": ids of key events the text itself states (same meaning; a vague hint does not count).
Reply with JSON only: {"<text id>": {"picked": [], "events": []}, ...}"""


def survive(args, caller):
    out, named = load(f"{HERE}/data/texts.json"), load(f"{args.scratch}/named.json")
    mark(args, caller, "survive", SURVIVE,
         lambda k: {cond(c): text_for(c, k, out, named) for c in ANON + FIELD + NAMED},
         ("picked", "events"), f"{HERE}/data/survived.json")


if __name__ == "__main__":
    stages = {f.__name__: f for f in (segment, select, key, texts, squeeze, read, match, grade, survive, recheck)}
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("stage", choices=stages)
    ap.add_argument("--scratch", required=True)
    parsed = ap.parse_args()
    stages[parsed.stage](parsed, Caller(parsed.scratch))
