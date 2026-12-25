"""Research 0063: the cast step's one-call prompt against its two-call shape, both on Claude ($0).

    T=docs/research/0063-describe-first-cast-trial/trial.py
    uv run python $T plan  ENCODE_DIR                          # the shots, no call
    uv run python $T ask   ENCODE_DIR ARM RUN [--batch 1240]   # ARM one_call | two_call; resumes
    uv run python $T score ENCODE_DIR                          # answers/ -> scores.json, no call
    ... run_encode.py ... -- $T ask ENCODE_DIR ARM RUN --model gemini-3.5-flash-lite [--first N]   # PAID
    uv run python $T score ENCODE_DIR --model M [--first N] [--ledger LEDGER]   # N: batches of plan's `order`
    uv run python $T report ENCODE_DIR [--ledger LEDGER]       # every answer file against the bars

`ask` runs encode.py's own cast code with a stand-in Gemini client that passes each request to
`claude -p` on the subscription, so what is tested is the code that would run. ENCODE_DIR is only
read. Raw replies go to ../evidence/raw, outside git. The README holds the rules.
"""
import argparse
import base64
import json
import os
import random
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
RESEARCH = os.path.dirname(HERE)
ROOT = os.path.realpath(os.path.join(RESEARCH, "..", ".."))
R61 = os.path.join(RESEARCH, "0061-sw4-v10-full-cast-check")
sys.path[:0] = [ROOT, R61]
import analyse  # noqa: E402
import cast_match  # noqa: E402
import config  # noqa: E402
import encode  # noqa: E402
import manifest  # noqa: E402
from tools import cast_check  # noqa: E402

RAW = os.path.join(ROOT, "..", "evidence", "raw")
ARMS = {"one_call": encode._cast_batch, "two_call": encode._cast_batch_describe_first}
RUNS = ("run1", "run2")
WORST_SHOTS, CLEAN_BATCHES, SEED = 100, 3, 63
MAIN = analyse.MAIN
V10_ERROR_SHARE = 369 / 2070   # 0061: v10's shots with a confirmed main-character error
BAR_MIN_CASTS = 20
PRICE_DOUBLES = ("gemini-3.8-flash",)   # on 1 January 2027
read = analyse.read


# -- the shots ----------------------------------------------------------------------------------

def reference(answers: dict, verdicts: dict, pilots: set) -> dict:
    """0061's blind answers, less what its frame check did not uphold: a name whose flag was judged
    false or unclear becomes `unsure`, and so does every pilot. `unsure` names are never counted."""
    out = {}
    for s, a in answers.items():
        doubt = {k.split()[2] for k in (f"{s} {kind} {n}" for kind in ("wrong", "missing") for n in MAIN)
                 if verdicts.get(k) in ("false", "unclear")}
        unsure = set(a.unsure) | doubt | pilots
        out[s] = cast_check.Answer(tuple(n for n in a.seen if n not in unsure), tuple(sorted(unsure)), a.strangers)
    return out


def setup(enc):
    """Everything the plan and the score read, from committed 0061 files and the encode."""
    v10, answers = analyse.load(enc)
    chars = read(os.path.join(enc, "characters.pre_cast.json"))   # what v10's cast step was given
    pilots = {c["name"] for c in chars["characters"] if analyse.group(c["name"]) == "pilots"}
    log = read(os.path.join(enc, "cast_pass.json"))
    assert encode.cast_registry_key(chars) == log["registry"], "not the registry v10's cast step used"
    verdicts = read(os.path.join(R61, "verdicts.json"))["verdicts"]
    return SimpleNamespace(v10=v10, answers=answers, verdicts=verdicts, chars=chars, log=log,
                           ref=reference(answers, verdicts, pilots), batches=[b["asked"] for b in log["batches"]])


def plan(d) -> dict:
    """The README's selection rule: v10's own batches, the worst ones and some with no flag at all."""
    flags = [f for f in analyse.flag_list(d.v10, d.answers) if analyse.group(f[2]) != "pilots"]
    flagged = {f[0] for f in flags}
    error = {s for s, k, n in flags if n in MAIN and d.verdicts.get(f"{s} {k} {n}") == "real"}
    worst, got = [], 0
    for b in sorted(d.batches, key=lambda b: (-sum(s in error for s in b), b[0])):
        if got >= WORST_SHOTS:
            break
        worst.append(b)
        got += sum(s in error for s in b)
    spotless = [b for b in d.batches if len(b) == 20 and not flagged & set(b)]
    clean = random.Random(SEED).sample(spotless, CLEAN_BATCHES)
    # The paid arms ask in this order, so a run the money cuts short still has both kinds of shot:
    # worst batches by rank, a clean one after every third.
    order = [b for i in range(CLEAN_BATCHES) for b in
             worst[i * len(worst) // CLEAN_BATCHES:(i + 1) * len(worst) // CLEAN_BATCHES] + [clean[i]]]
    return {"batches": sorted(worst + clean), "order": order,
            "worst": sorted(s for b in worst for s in b if s in error),
            "neighbours": sorted(s for b in worst for s in b if s not in flagged),
            "clean": sorted(s for b in clean for s in b)}


# -- asking -------------------------------------------------------------------------------------

class ClaudeClient:
    """`client.models.generate_content` as encode.py calls it, answered by `claude -p`."""

    def __init__(self):
        self.models, self.calls, self.lock = self, [], threading.Lock()

    def generate_content(self, *, model, contents, config):
        content = []
        for p in contents[0].parts:
            blob = p.inline_data
            content.append({"type": "text", "text": p.text} if blob is None else
                           {"type": "image", "source": {"type": "base64", "media_type": blob.mime_type,
                                                        "data": base64.b64encode(blob.data).decode()}})
        t0 = time.time()
        try:
            text, usage = cast_check.call_claude(
                {"type": "user", "message": {"role": "user", "content": content}}, config.system_instruction)
        except cast_check.CallFailed as err:   # a usage limit is not the model's answer: stop, do not retry
            raise SystemExit(f"stopped: {err}; run the same command to resume") from err
        with self.lock:
            self.calls.append({"images": sum(c["type"] == "image" for c in content), "raw": text,
                               "seconds": round(time.time() - t0, 1), "usage": usage[cast_check.MODEL]})
        return SimpleNamespace(text=text[text.find("{"):text.rfind("}") + 1], usage_metadata=None)


def answers_path(model, arm, run):
    return os.path.join(HERE, "answers", f"{'' if model == 'claude' else model + '_'}{arm}_{run}.json")


def ask(enc, d, model, arm, run, workers, only, first=None):
    """Every trial batch (or the first `first` of plan's order) through encode.py's cast code. A
    Gemini `model` spends money: run it only under 0050's run_encode.py, whose capped client
    replaces config.gemini_client."""
    from google.genai import types
    gemini = None
    if model != "claude":
        encode.ENCODE_MODEL = model   # what encode.py sends, and so what the ledger prices
        gemini = config.gemini_client()
        if not hasattr(gemini.models, "ledger"):
            raise SystemExit(f"--model {model} runs only under run_encode.py, which holds the spend cap")
    out = answers_path(model, arm, run)
    batches = plan(d)["order"][:first]
    if only is not None:
        batches = [b for b in d.batches if b[0] == only]
        assert not set(batches[0]) & {s for b in plan(d)["batches"] for s in b}, "a smoke test must be off the trial"
        out = os.path.join(RAW, f"smoke_{model}_{arm}_{only}.json")
    os.makedirs(RAW, exist_ok=True)
    scenes = {s["index"]: s for s in read(os.path.join(enc, "manifest.json"))["scenes"]}
    log = {"arm": arm, "run": run,
           **({"model": encode.ENCODE_MODEL} if gemini else {"model": cast_check.MODEL, "effort": cast_check.EFFORT}),
           "prompt": cast_match.VERSION if arm == "two_call" else encode.CAST_PROMPT_VERSION,
           "registry": encode.cast_registry_key(d.chars), "calls": [], "batches": [], "cast": {}}
    if os.path.exists(out) and only is None:
        log = read(out)
    done = {b["asked"][0] for b in log["batches"]}

    def one(batch):
        client = gemini or ClaudeClient()
        got, text, _ = encode._cast_batch_with_retry(
            client, types, d.chars, enc, scenes, batch, encode.CAST_FRAMES_PER_SHOT, ask=ARMS[arm])
        return got, text, getattr(client, "calls", [])   # the ledger holds gemini's

    pool = ThreadPoolExecutor(workers)
    futures = {pool.submit(one, b): b for b in batches if b[0] not in done}
    try:
        for f in as_completed(futures):
            batch = futures[f]
            got, text, calls = f.result()
            prefix = "" if model == "claude" else model + "_"
            with open(os.path.join(RAW, f"{prefix}{arm}_{run}.jsonl"), "a") as raw:
                raw.writelines(json.dumps({"batch": batch[0], **c}) + "\n"
                               for c in calls or [{"raw": text}])   # Gemini: the joined reply
            log["calls"] += [{k: v for k, v in c.items() if k != "raw"} | {"batch": batch[0]} for c in calls]
            log["batches"].append({"asked": batch, "unanswered": [s for s in batch if s not in got],
                                   "people": [p for r in analyse.replies(text) for p in r.get("people", [])],
                                   "strangers": {str(s): n for s, n in encode.cast_strangers(text).items()}})
            log["cast"].update({str(s): sorted(n) for s, n in got.items()})
            manifest.write_json_atomic(out, log)
            print(f"{arm} {run}: batch {batch[0]}, {len(got)}/{len(batch)} shots, {len(calls)} calls", flush=True)
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
    if not gemini:
        print(f"list price of the calls: ${sum(c['usage'].get('costUSD', 0) for c in log['calls']):.2f}")


# -- scoring ------------------------------------------------------------------------------------

def errors(cast, ref, shots, keep) -> dict[int, tuple[int, int]]:
    """shot -> (wrong, missing) names among `keep`, by tools/cast_check.py's flag_shot."""
    out = {}
    for s in shots:
        f = cast_check.flag_shot(set(cast.get(s, ())), ref[s])
        out[s] = (sum(map(keep, f.wrong)), sum(map(keep, f.missing)))
    return out


def by_batch(per_shot, batches, reps=10000):
    """95% interval of the mean of per_shot, resampling whole batches."""
    blocks = [[per_shot[s] for s in b if s in per_shot] for b in batches]
    blocks, rng, got = [b for b in blocks if b], random.Random(SEED), []
    for _ in range(reps):
        pick = [x for b in rng.choices(blocks, k=len(blocks)) for x in b]
        got.append(sum(pick) / len(pick))
    got.sort()
    return [round(got[int(reps * 0.025)], 3), round(got[int(reps * 0.975)], 3)]


def sign_test(a, b):
    """Exact two-sided McNemar over shots only one arm got wrong."""
    from math import comb
    x, y = sum(a[s] and not b[s] for s in a), sum(b[s] and not a[s] for s in a)
    n = x + y
    p = min(1.0, 2 * sum(comb(n, k) for k in range(min(x, y) + 1)) / 2 ** n) if n else 1.0
    return {"only_one_call_wrong": x, "only_two_call_wrong": y, "p": round(p, 4)}


def copied(batches, chars):
    """Of the people given a registry id: the share whose every "looks" word is in that entry's text."""
    text = {f"P{i}": analyse.words(c["description"]) for i, c in enumerate(chars["characters"], 1)}
    people = [p for b in batches for p in b["people"] if p.get("id") in text and analyse.words(p.get("looks") or "")]
    return [sum(analyse.words(p["looks"]) <= text[p["id"]] for p in people), len(people)]


def spent(ledger):
    """Per run_encode.py --label: what the ledger holds for it, and the tokens behind that."""
    out = {}
    with open(ledger) as f:
        for row in map(json.loads, f):
            t = out.setdefault(row["label"], Counter())
            t.update({k: row.get(k) or 0 for k in ("usd", "in_tokens", "out_tokens", "thought_tokens")})
            t.update({"calls": 1, "blocked": bool(row.get("blocked")), "errors": "error" in row,
                      "outside_flex": bool(row.get("traffic")) and "FLEX" not in row["traffic"]})
    return {k: {n: round(v, 4) for n, v in t.items()} for k, t in out.items()}


def score(enc, d, model, first=None, ledger=None):
    sets = plan(d)
    batches, order = sets.pop("batches"), sets.pop("order")
    if first:
        batches = sorted(order[:first])
        kept = {s for b in batches for s in b}
        sets = {k: [s for s in v if s in kept] for k, v in sets.items()}
    sets["all_right_in_v10"] = sets["neighbours"] + sets["clean"]
    asked = {s for b in batches for s in b}
    keeps = {"main": lambda n: n in MAIN, "all_but_pilots": lambda n: analyse.group(n) != "pilots"}
    people = read(os.path.join(R61, "answers.json"))["people"]
    cause = {}
    for f in analyse.flag_list(d.v10, d.answers):
        if f[2] in MAIN and d.verdicts.get("{} {} {}".format(*f)) == "real":
            cause.setdefault(f[0], analyse.cause(f, d.v10, d.answers, d.log, people))
    # A refused shot keeps stage 3's cast, as in the step.
    stage3 = cast_check.film_cast(enc, d.chars["characters"])
    casts, logs = {("v10", "as_shipped"): d.v10}, {}
    for arm in ARMS:
        for run in RUNS:
            path = answers_path(model, arm, run)
            if os.path.exists(path):
                log = read(path)
                done = {s for b in log["batches"] for s in b["asked"]}
                if not asked <= done:   # an unasked shot would score as stage 3's cast
                    print(f"{arm} {run}: {len(asked - done)} of the {len(asked)} shots not asked, left out")
                    continue
                log["batches"] = [b for b in log["batches"] if set(b["asked"]) <= asked]
                logs[arm, run] = log
                casts[arm, run] = stage3 | {int(s): n for s, n in log["cast"].items()}
    out = {"sets": {k: len(v) for k, v in sets.items()}, "batches": [[b[0], len(b)] for b in batches],
           "arms": {}, "paired": {}, "same_arm_twice": {}}
    v10_people = [{"asked": b["asked"], "people": [p for r in analyse.replies(b["raw"]) for p in r.get("people", [])]}
                  for b in d.log["batches"]]
    out["v10_looks_copied_from_the_entry"] = {   # not in the rules: added after the arms were scored
        "these_batches": copied([b for b in v10_people if b["asked"] in batches], d.chars),
        "film": copied(v10_people, d.chars)}
    bad = {}
    for (arm, run), cast in casts.items():
        row = out["arms"][f"{arm}_{run}"] = {}
        for sname, shots in sets.items():
            for kname, keep in keeps.items():
                e = errors(cast, d.ref, shots, keep)
                wrong_shot = bad[arm, run, sname, kname] = {s: int(w + m > 0) for s, (w, m) in e.items()}
                k = sum(wrong_shot.values())
                row[f"{sname}/{kname}"] = {
                    "shots_with_an_error": k, "of": len(shots), "wilson_95": analyse.wilson(k, len(shots)),
                    "by_batch_95": by_batch(wrong_shot, batches),
                    "wrong_names": sum(w for w, _ in e.values()), "missing_names": sum(m for _, m in e.values()),
                    "error_shots": sorted(s for s, x in wrong_shot.items() if x)}
        worst = sets["worst"]
        flags = {s: cast_check.flag_shot(set(cast.get(s, ())), d.ref[s]) for b in batches for s in b}
        row["han_missing"] = [sum("han_solo" in flags[s].missing for s in flags),
                              sum("han_solo" in d.ref[s].seen for s in flags)]
        row["wrong_by_name"] = Counter(n for f in flags.values() for n in f.wrong).most_common()
        row["cast_by_name"] = Counter(n for s in flags for n in set(cast.get(s, ()))).most_common()
        row["missing_by_name"] = Counter(n for f in flags.values() for n in f.missing).most_common()
        row["worst_by_v10_cause"] = {c: [sum(bad[arm, run, "worst", "main"][s] for s in worst if cause[s] == c),
                                         sum(cause[s] == c for s in worst)] for c in sorted(set(cause.values()))}
        if (arm, run) in logs:
            log = logs[arm, run]
            row["unanswered"] = sum(len(b["unanswered"]) for b in log["batches"])
            row["looks_copied_from_the_entry"] = copied(log["batches"], d.chars)
            row["calls"] = len(log["calls"])
            row["list_price_usd"] = round(sum(c["usage"].get("costUSD", 0) for c in log["calls"]), 2)
            row["matches_overruled_by_the_code"] = sum(
                str(p["match"].get("match")).startswith("P") and str(p["id"]).startswith("N")
                for b in log["batches"] for p in b["people"] if p.get("match"))
    runs = [r for r in RUNS if all((a, r) in casts for a in ARMS)]
    for sname in sets:
        for kname in keeps:
            one, two = ([bad[a, r, sname, kname] for r in runs] for a in ARMS)
            diff = {s: sum(t[s] - o[s] for o, t in zip(one, two)) / len(runs) for s in sets[sname]}
            out["paired"][f"{sname}/{kname}"] = {
                "two_minus_one": round(sum(diff.values()) / len(diff), 3), "by_batch_95": by_batch(diff, batches),
                "per_run": {r: sign_test(o, t) for r, o, t in zip(runs, one, two)}}
    for arm in ARMS:
        if all((arm, r) in casts for r in RUNS):
            a, b = (casts[arm, r] for r in RUNS)
            shots = [s for x in batches for s in x]
            out["same_arm_twice"][arm] = [sum(set(a.get(s, ())) == set(b.get(s, ())) for s in shots), len(shots)]
    if ledger:
        out["ledger"] = spent(ledger)
    name = "scores" + ("" if model == "claude" else f"_{model}") + (f"_first{first}" if first else "")
    manifest.write_json_atomic(os.path.join(HERE, name + ".json"), out)
    print(json.dumps(out, indent=1))


def bars(cast, ref, sets, shots):
    """One cast over `shots` against the paid trial's ready bars (README, "Judging")."""
    keep = MAIN.__contains__
    share = {}
    for name in ("worst", "all_right_in_v10"):
        e = errors(cast, ref, sets[name], keep)
        share[name] = [sum(w + m > 0 for w, m in e.values()), len(e)]
    flags = {s: cast_check.flag_shot(set(cast.get(s, ())), ref[s]) for s in shots}
    han = [sum("han_solo" in f.missing for f in flags.values()), sum("han_solo" in ref[s].seen for s in shots)]
    cast_n = Counter(n for s in shots for n in set(cast.get(s, ())) if keep(n))
    wrong_n = Counter(n for f in flags.values() for n in f.wrong if keep(n))
    names = {n: [wrong_n[n], k] for n, k in cast_n.items() if k >= BAR_MIN_CASTS}
    projected = sum(k / of * w for (k, of), w in zip(share.values(), (V10_ERROR_SHARE, 1 - V10_ERROR_SHARE)))
    over = sorted(n for n, (w, k) in names.items() if w / k > 0.10)
    return {**share, "projected_film_share": round(projected, 4), "han_missing": han,
            "main_wrong_of_cast": names, "names_over_10pct": over,
            "clears": {"share_under_5pct": projected < 0.05, "han_under_10pct": han[0] / han[1] < 0.10,
                       "no_name_over_10pct": not over}}


def report(enc, d, ledger):
    """Every committed cast, v10's included, on the shots it was asked about, with its cost."""
    sets = plan(d)
    batches = sets.pop("batches")
    sets.pop("order")
    sets["all_right_in_v10"] = sets["neighbours"] + sets["clean"]
    shots = [s for b in batches for s in b]
    stage3 = cast_check.film_cast(enc, d.chars["characters"])
    costs = spent(ledger) if ledger else {}
    film = len(read(os.path.join(enc, "shots.json"))["shots"])
    rows = {"v10 (gemini-3.1-flash-lite, one_call)": bars(d.v10, d.ref, sets, shots)}
    for f in sorted(os.listdir(os.path.join(HERE, "answers"))):
        stem = f.removesuffix(".json")
        log = read(os.path.join(HERE, "answers", f))
        arm, run = log["arm"], log["run"]
        model = stem.removesuffix(f"{arm}_{run}").rstrip("_") or "claude"
        if not set(shots) <= {s for b in log["batches"] for s in b["asked"]}:
            print(f"{stem}: not every trial shot asked, left out")
            continue
        row = rows[stem if model != "claude" else f"claude_{stem}"] = bars(
            stage3 | {int(s): n for s, n in log["cast"].items()}, d.ref, sets, shots)
        row["unanswered"] = sum(len(b["unanswered"]) for b in log["batches"] if set(b["asked"]) <= set(shots))
        cost = costs.get(f"{model} {arm}")
        if cost:
            row["cost"] = cost | {"film_usd": round(cost["usd"] / len(shots) * film, 2)}
            if model in PRICE_DOUBLES:
                row["cost"]["film_usd_from_2027"] = round(2 * row["cost"]["film_usd"], 2)
    out = {"shots": len(shots), "film_shots": film, "ledger_total_usd": round(sum(c["usd"] for c in costs.values()), 4),
           "rows": rows}
    manifest.write_json_atomic(os.path.join(HERE, "report.json"), out)
    print(json.dumps(out, indent=1))


def main():
    ap =argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["plan", "ask", "score", "report"])
    ap.add_argument("encode_dir")
    ap.add_argument("arm", nargs="?", choices=sorted(ARMS))
    ap.add_argument("run", nargs="?", choices=RUNS)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--batch", type=int, help="format test on v10's batch starting here (not a trial batch)")
    ap.add_argument("--model", default="claude", help="claude, or a Gemini model id (ask: PAID)")
    ap.add_argument("--first", type=int, help="only the first N batches of plan's order")
    ap.add_argument("--ledger", help="score: add what this ledger holds per label")
    a = ap.parse_args()
    d = setup(a.encode_dir)
    if a.step == "plan":
        print(json.dumps(plan(d)))
    elif a.step == "ask":
        ask(a.encode_dir, d, a.model, a.arm, a.run, a.workers, a.batch, a.first)
    elif a.step == "report":
        report(a.encode_dir, d, a.ledger)
    else:
        score(a.encode_dir, d, a.model, a.first, a.ledger)


if __name__ == "__main__":
    main()
