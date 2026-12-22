"""Research 0058: Claude Opus 5.6 as the cast step's model, against stored Gemini answers.

    uv run python docs/research/0058-opus-cast-backend-trial/trial.py ask ARM --workers 6 [--shots 0-39]
    uv run python docs/research/0058-opus-cast-backend-trial/trial.py score GEMINI_FILM_CHARACTERS_JSON

`ask` replays encode.py's cast request (its prompt, registry text, keyframes and batching) through
`claude -p` ($0, subscription) and writes answers/ARM.json; it resumes. Raw replies go to
../evidence/raw (outside git). `score` makes no call. The README's pre-registration holds the rules.
"""
import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from math import comb

HERE = os.path.dirname(os.path.abspath(__file__))
RESEARCH = os.path.dirname(HERE)
ROOT = os.path.join(RESEARCH, "..", "..")
sys.path[:0] = [ROOT, os.path.join(RESEARCH, "0056-opus-visual-cast-check")]
import encode  # noqa: E402
import manifest  # noqa: E402
from calibrate import PILOTS, labels, read  # noqa: E402
from decode import build_character_shot_map  # noqa: E402
from tools import cast_check  # noqa: E402

ENC = os.path.expanduser("~/projects/lossy/output/star_wars_iv_v2")
RAW = os.path.join(ROOT, "..", "evidence", "raw")
# arm -> (prompt version, shots per call)
ARMS = {"v2_b40": (2, 40), "v2_b40_repeat": (2, 40), "v2_b6": (2, 6), "v1_b1": (1, 1), "v1_window": (1, 38)}
WINDOW = range(1284, 1322)
FILM = 2070
ALL_PILOTS = PILOTS | {"red_two", "red_two_wedge_antilles", "gold_leader", "gold_two", "gold_five"}
# Shots a character can be in at all, from the plot (first arrival, death, place), with slack.
PLOT = {"luke_skywalker": [(268, FILM)], "uncle_owen": [(268, 430)], "aunt_beru": [(268, 430)],
        "obi_wan_ben_kenobi": [(456, 1456)], "han_solo": [(668, FILM)], "chewbacca": [(668, FILM)],
        "chief_jawa": [(158, 820)], "darth_vader": [(0, 157), (576, FILM)],
        **{n: [(576, FILM)] for n in ("grand_moff_tarkin", "general_motti", "general_taggi")},
        **{n: [(1578, FILM)] for n in ALL_PILOTS | {"general_dodonna"}}}


def registry() -> dict:
    return read(ENC, "characters.json")


def eval_sets():
    _, entries, owen, truth = labels()
    known = {c["name"] for c in registry()["characters"]}
    entries = {e: w for e, w in entries.items() if e[1] in known}  # general_willard is not in this registry
    fresh = {int(s): v for s, v in read(HERE, "fresh_labels.json")["shots"].items()}
    old = {s: {"cast": sorted(c), "unsure": ["han_solo"] if s == 1311 else []} for s, c in truth.items()}
    return entries, owen, old, fresh


def plan(arm: str) -> list[list[int]]:
    size = ARMS[arm][1]
    if arm == "v1_window":
        return [list(WINDOW)]
    entries, owen, old, fresh = eval_sets()
    need = {s for s, _ in entries} | set(owen) | set(old) | set(fresh)
    return [list(range(b, min(b + size, FILM))) for b in range(0, FILM, size) if need & set(range(b, b + size))]


# -- asking -------------------------------------------------------------------------------------

def ask(batch, chars, scenes, tries=3):
    """One batch as the cast step asks it -> (cast, strangers, calls). A refused batch is halved."""
    frames = {s: encode.shot_keyframes(ENC, scenes, s, encode.CAST_FRAMES_PER_SHOT) for s in batch}
    message = cast_check.build_message(chars["characters"], False, frames)
    calls = []
    for _ in range(tries):
        t0 = time.time()
        text, usage = cast_check.call_claude(message)
        body = text[text.find("{"):text.rfind("}") + 1]
        calls.append({"shots": [batch[0], batch[-1]], "n": len(batch), "seconds": round(time.time() - t0, 1),
                      "usage": usage[cast_check.MODEL], "raw": text})
        if not body:
            break
        try:
            return (encode.parse_cast_response(body, encode.cast_registry_ids(chars), batch),
                    encode.cast_strangers(body), calls)
        except (ValueError, AttributeError) as err:
            calls[-1]["error"] = str(err)
    if len(batch) == 1:
        return {}, {}, calls
    cast, strangers, half = {}, {}, len(batch) // 2
    for part in (batch[:half], batch[half:]):
        c, s, more = ask(part, chars, scenes)
        cast, strangers, calls = cast | c, strangers | s, calls + more
    return cast, strangers, calls


def run_ask(arm: str, workers: int, only: str | None):
    version = ARMS[arm][0]
    if version == encode.CAST_PROMPT_VERSION:
        cast_check.SYSTEM_PROMPT = encode.CAST_SYSTEM_PROMPT
    else:
        with open(os.path.join(HERE, "cast_prompt_v1.txt")) as f:
            cast_check.SYSTEM_PROMPT = f.read()
    chars = registry()
    scenes = {s["index"]: s for s in read(ENC, "manifest.json")["scenes"]}
    batches = plan(arm)
    out = os.path.join(HERE, "answers", f"{arm}.json")
    if only:
        a, b = map(int, only.split("-"))
        batches, out = [list(range(a, b + 1))], os.path.join(RAW, f"smoke_{arm}_{only}.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    os.makedirs(RAW, exist_ok=True)
    log = {"arm": arm, "model": cast_check.MODEL, "effort": cast_check.EFFORT, "prompt": version,
           "batch": ARMS[arm][1], "registry": encode.cast_registry_key(chars), "calls": [], "unanswered": [],
           "cast": {}, "strangers": {}}
    if os.path.exists(out):
        log = read(out)
    done = {int(s) for s in log["cast"]} | set(log["unanswered"])
    todo = [b for b in batches if not set(b) <= done]
    pool = ThreadPoolExecutor(workers)
    futures = {pool.submit(ask, b, chars, scenes): b for b in todo}
    try:
        for n, f in enumerate(as_completed(futures), 1):
            cast, strangers, calls = f.result()
            b = futures[f]
            with open(os.path.join(RAW, f"{arm}.jsonl"), "a") as raw:
                raw.writelines(json.dumps(c) + "\n" for c in calls)
            log["calls"] += [{k: v for k, v in c.items() if k != "raw"} for c in calls]
            log["cast"].update({str(s): v for s, v in cast.items()})
            log["strangers"].update({str(s): len(v) for s, v in strangers.items()})
            log["unanswered"] += [s for s in b if s not in cast]
            manifest.write_json_atomic(out, log)
            if n % 10 == 0 or n == len(todo):
                print(f"{arm}: {n}/{len(todo)} batches", flush=True)
    except cast_check.CallFailed as err:
        raise SystemExit(f"stopped: {err}; run again to resume") from err
    finally:
        pool.shutdown(wait=True, cancel_futures=True)


# -- scoring ------------------------------------------------------------------------------------

def exact(cast: dict, truth: dict) -> dict[int, bool]:
    return {s: set(cast.get(s, ())) - set(t["unsure"]) == set(t["cast"]) for s, t in truth.items()}


def impossible(cast: dict, shots) -> list:
    return sorted((s, n) for s in shots for n in cast.get(s, ())
                  if n in PLOT and not any(a <= s <= b for a, b in PLOT[n]))


def names(cast, truth):
    """Missing and extra names over fully labelled shots."""
    miss = sum(len(set(t["cast"]) - set(cast.get(s, ()))) for s, t in truth.items())
    extra = sum(len(set(cast.get(s, ())) - set(t["cast"]) - set(t["unsure"])) for s, t in truth.items())
    return {"missing": miss, "extra": extra, "true_names": sum(len(t["cast"]) for t in truth.values())}


def score(cast: dict, shots) -> dict:
    """Everything the pre-registration names, over the sets this answer covers."""
    entries, owen, old, fresh = eval_sets()
    labelled = {s for s, _ in entries} | set(owen) | set(old)
    has = {e: e[1] in cast.get(e[0], ()) for e in entries}
    wrong = [e for e, w in entries.items() if w]
    ok = [e for e, w in entries.items() if not w and e[1] not in PILOTS]
    out = {}
    for key, truth in (("fresh60", fresh), ("window0045", old), ("full_truth", old | fresh)):
        if set(truth) <= set(shots):
            hits = exact(cast, truth)
            out[key] = {"exact": sum(hits.values()), "n": len(hits), **names(cast, truth),
                        "not_exact": [{"shot": s, "said": sorted(cast.get(s, ())), "truth": truth[s]["cast"]}
                                      for s, h in hits.items() if not h]}
    if set(owen) <= set(shots):
        out["wrong_names_said"] = [sum(has[e] for e in wrong), len(wrong)]
        out["possible_nonpilot_kept"] = [sum(has[e] for e in ok), len(ok)]
        out["possible_lost"] = sorted(e for e in ok if not has[e])
        out["owen"] = [sum("uncle_owen" in cast.get(s, ()) for s in owen), len(owen)]
    bad = impossible(cast, shots)
    new = [x for x in bad if x[0] not in labelled]
    out["plot_impossible"] = {"shots": len(shots), "names": len(bad), "unlabelled_shots": len(set(shots) - labelled),
                              "names_on_unlabelled": len(new), "which_on_unlabelled": new}
    return out


def mcnemar(a: dict, b: dict) -> dict:
    """Exact two-sided test on shots only one of the two got right."""
    x = sum(a[s] and not b[s] for s in a)
    y = sum(b[s] and not a[s] for s in a)
    n = x + y
    p = min(1.0, 2 * sum(comb(n, k) for k in range(min(x, y) + 1)) / 2 ** n) if n else 1.0
    return {"only_first_right": x, "only_second_right": y, "p": round(p, 5)}


def run_score(gemini_film: str):
    _, _, old, fresh = eval_sets()
    full = old | fresh
    arms = {}
    for arm in ARMS:
        path = os.path.join(HERE, "answers", f"{arm}.json")
        if os.path.exists(path):
            arms[arm] = {int(s): v for s, v in read(path)["cast"].items()}
    film = build_character_shot_map(read(gemini_film))
    window = {int(s): v for s, v in read(RESEARCH, "0045-per-shot-cast-list", "cast_run1.json")["cast"].items()}
    result = {"opus": {}, "gemini_same_shots": {}, "tests": {}}
    for arm, cast in arms.items():
        asked = [s for b in plan(arm) for s in b]
        gemini, truth = (window, old) if arm == "v1_window" else (film, full)
        result["opus"][arm] = score(cast, asked) | {"unanswered": len(set(asked) - set(cast))}
        result["gemini_same_shots"][arm] = score(gemini, asked)
        result["tests"][f"{arm} vs gemini, exact"] = mcnemar(exact(cast, truth), exact(gemini, truth))
    for a, b in (("v2_b40", "v2_b40_repeat"), ("v2_b40", "v2_b6")):
        if a in arms and b in arms:
            shared = sorted(set(arms[a]) & set(arms[b]))
            differ = [s for s in shared if set(arms[a][s]) != set(arms[b][s])]
            result["tests"][f"{a} vs {b}"] = mcnemar(exact(arms[a], full), exact(arms[b], full)) | {
                "same_cast": [len(shared) - len(differ), len(shared)], "differ": differ}
    with open(os.path.join(HERE, "scores.json"), "w") as f:
        json.dump(result, f, indent=1)
        f.write("\n")
    for side in ("opus", "gemini_same_shots"):
        for arm, r in result[side].items():
            short = {k: (f"{v['exact']}/{v['n']} -{v['missing']} +{v['extra']}"
                         if isinstance(v, dict) and "exact" in v else v)
                     for k, v in r.items() if k not in ("possible_lost", "plot_impossible")}
            p = r["plot_impossible"]
            print(side, arm, short, "impossible", p["names"], "/", p["shots"], "unlabelled",
                  p["names_on_unlabelled"], "/", p["unlabelled_shots"])
    print(json.dumps({k: {x: y for x, y in v.items() if x != "differ"} for k, v in result["tests"].items()}, indent=1))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["ask", "score", "plan"])
    ap.add_argument("target", nargs="?")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--shots", help="smoke test on this range; written outside the answers")
    a = ap.parse_args()
    if a.step == "plan":
        for arm in ARMS:
            b = plan(arm)
            print(arm, len(b), "calls", sum(map(len, b)), "shots")
    elif a.step == "ask":
        run_ask(a.target, a.workers, a.shots)
    else:
        run_score(a.target)


if __name__ == "__main__":
    main()
