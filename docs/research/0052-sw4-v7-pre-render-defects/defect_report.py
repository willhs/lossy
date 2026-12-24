"""Research 0052: what a render of the SW4 v7 inputs would get wrong. No model, no network, $0.

    uv run python docs/research/0052-sw4-v7-pre-render-defects/defect_report.py RUN_DIR \\
        [--cast-log cast_pass.json] [--stage3 characters.pre_cast.json] \\
        [--voice-map OTHER_voice_map.json] [--old-speakers V2_DIR] --out report.json

RUN_DIR is a copy of ``star_wars_iv_v7`` (shots, characters, speakers, costumes). Every prompt is
built by the decoder's own code (the keyframe strategy without a pod), so the counts are of what
would be sent. Nothing is written but --out, and --out holds counts, shot numbers, character ids
and identity-block words: no shot text and no dialogue.

``cast_labels.json`` beside this script holds by-eye labels of cast entries (evaluation only,
ADR 0011). The optional inputs add their own sections and are skipped when absent.
"""
import argparse
import json
import os
import re
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, REPO)

import decode  # noqa: E402
import dialog_turns  # noqa: E402
import encode  # noqa: E402
import manifest  # noqa: E402
import strategies_video  # noqa: E402
import voice_casting  # noqa: E402

PERSON_WORDS = re.compile(
    r"\b(man|men|woman|women|person|people|figures?|soldiers?|officers?|pilots?|troopers?|"
    r"stormtroopers?|droids?|robots?|creatures?|aliens?)\b", re.IGNORECASE)
GARMENT_WORDS = re.compile(
    r"\b(tunic|robe|shirt|vest|jacket|dress|gown|uniform|suit|jumpsuit|helmet|armou?r|cloak|"
    r"coat|trousers|pants|hood|cap)\b", re.IGNORECASE)
HEADGEAR_OR_CLOTHING = re.compile(r"\b(helmet|cap|hood|uniform|robe|tunic|dress|shirt|jacket)\b", re.IGNORECASE)
EXPRESSION = re.compile(r"\b(expression|gaze)\b", re.IGNORECASE)
META = re.compile(r"\b(is seen|seen with|is captured|captured with|often in|in profile|consistent with|"
                  r"the frames?|this character)\b", re.IGNORECASE)
# Public credits of the film's principal cast, and its title.
REAL_WORLD = re.compile(r"\b(star wars|mark hamill|harrison ford|carrie fisher|alec guinness|peter cushing|"
                        r"george lucas|lucasfilm|20th century)\b", re.IGNORECASE)
# Words of the registry's display names that are also ordinary English (colour, number, rank).
ORDINARY = ("Red", "Two", "Three", "Four", "Six", "Leader", "General", "Grand")
ORPHAN_POSSESSIVE = re.compile(r"(?<![A-Za-z0-9)\"'])'s\b")


def load(path):
    if not path or not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)


def banned_words() -> list[str]:
    """0030's banned intensifiers, read out of the encoder's own identity spec."""
    spec = encode.IDENTITY_DESCRIPTION_SPEC
    listed = spec.split("Do NOT use caricature intensifiers -- ")[1].split("because")[0]
    return re.findall(r"'([a-z]+(?: up)?)'", listed)


def clip_prompts(probe, entries) -> dict[int, list[str]]:
    """shot index -> the prompt of each clip the run would render (as decode's dry run builds it)."""
    out = {}
    for e in entries:
        n = len(probe._target_durations(e["duration_s"]))
        text = probe.format_prompt(e)
        out[e["index"]] = [probe._part_prompt(text, e, i, n) for i in range(n)]
    return out


def build(run: str):
    args = argparse.Namespace(output_dir=run, start_index=None, limit=None, ltx_one_stage=False,
                              costume_file=os.path.join(run, "costumes.json"), style_prefix=None)
    entries, characters_data, style = decode._dry_run_inputs(args)
    probe = decode._dry_run_probe(args, strategies_video.RunPodLtx25KeyframeStrategy, characters_data, style)
    probe._mixed_shots = False
    prompts = clip_prompts(probe, entries)
    routes = {r.shot: r for r in probe.plan(entries)}
    editor = {i: probe._editor_prompt(e, routes[i]) for e in entries
              if routes[(i := e["index"])].keyframe}
    # The same prompts with the decoder's name strip switched off, to see what it removes.
    strip = strategies_video.strip_character_names
    strategies_video.strip_character_names = lambda text, _names: text
    try:
        unstripped = clip_prompts(probe, entries)
    finally:
        strategies_video.strip_character_names = strip
    return probe, entries, characters_data["characters"], routes, prompts, editor, unstripped, style


def words(text: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9'-]+", text)


def spread_of(values: list[int]) -> dict:
    v = sorted(values)
    return {"median": v[len(v) // 2], "p95": v[int(len(v) * 0.95)], "max": v[-1],
            "over_200": sum(x > 200 for x in v), "over_300": sum(x > 300 for x in v)}


def cast_section(probe, entries, chars, routes) -> dict:
    cast = probe._character_shot_map
    by_name = {c["name"]: c for c in chars}
    empty = [e for e in entries if not cast.get(e["index"])]
    mention = [e for e in empty if PERSON_WORDS.search(json.dumps(
        [e["description"].get("subjects"), e["description"].get("action")]))]
    reasons = Counter("keyframe" if r.keyframe else r.fallback.value for r in routes.values())
    mixed = [i for i, r in routes.items() if not r.keyframe and r.fallback.value == "design_character"
             and any(not manifest.is_design(by_name[n]) for n in cast[i])]
    over = [i for i, names in cast.items() if len(names) > 2]
    return {
        "shots": len(entries),
        "routes": dict(reasons),
        "design_shots_with_a_person_(no_sheet_for_them)": len(mixed),
        "no_cast_shots": len(empty),
        "no_cast_shots_whose_text_mentions_a_person_or_droid": len(mention),
        "no_cast_shots_whose_text_mentions_one_and_prompt_drops_subjects": sum(
            len(str(e["description"].get("action", ""))) >= 50 for e in mention),
        "shots_whose_prompt_drops_subjects_(action_50_chars_or_more)": sum(
            len(str(e["description"].get("action", ""))) >= 50 for e in entries),
        "shots_with_3_or_more_cast_(blocks_capped_at_2)": len(over),
    }


def labelled_section(probe, routes, labels, fixed_ok=False) -> dict:
    """Wrong cast entries from the eye labels, and what each reaches in the render.

    A labelled wrong entry the run no longer casts stops the script (the labels belong to
    another run), unless fixed_ok: then it is counted as fixed (task 0026's trial)."""
    cast = probe._character_shot_map
    per, wrong = {}, set()
    for name, checked in labels["checked"].items():
        bad = labels["wrong"][name]
        per[name] = {"cast_shots": sum(name in names for names in cast.values()),
                     "checked": len(checked), "wrong": len(bad)}
        wrong |= {(shot, name) for shot in bad}
    stale = sorted((s, n) for s, n in wrong if n not in cast.get(s, []))
    if stale and fixed_ok:
        wrong -= set(stale)
    elif stale:
        sys.exit(f"cast_labels.json does not match this run: {len(stale)} labelled entries not cast, e.g. {stale[:3]}")
    in_prompt = {s for s, n in wrong if n in probe._cap_to_most_prominent(cast[s])}
    drawn = {s for s, n in wrong if routes[s].keyframe and n in routes[s].characters}
    owen = labels["stand_ins"]["uncle_owen"]
    for name in per:
        per[name]["wrong_still_cast"] = sum(n == name for _, n in wrong)
    return {"per_character": per, "labelled_wrong_entries_no_longer_cast": len(stale) if fixed_ok else 0,
            "wrong_entries": len(wrong), "wrong_shots": len({s for s, _ in wrong}),
            "checked_entries": sum(len(c) for c in labels["checked"].values()),
            "shots_with_a_wrong_block_in_the_prompt": len(in_prompt),
            "shots_whose_drawn_first_frame_uses_a_wrong_sheet": len(drawn),
            "uncle_owen_shots_drawn_as_another_character": sum(
                any((s, n) in wrong for n in cast.get(s, [])) for s in owen),
            "uncle_owen_shots_cast_as_uncle_owen": sum("uncle_owen" in cast.get(s, []) for s in owen),
            "uncle_owen_stand_in_shots_by_block": dict(Counter(
                n for s in owen for n in cast.get(s, []) if (s, n) in wrong))}


def refusal_section(cast_log, probe, routes, labels) -> dict:
    refused = sorted({s for b in cast_log["batches"] for s in b["asked"]} - {int(k) for k in cast_log["cast"]})
    cast = probe._character_shot_map
    bad = {s for n, shots in labels["wrong"].items() for s in shots}
    return {"refused_shots": len(refused),
            "with_no_cast": sum(not cast.get(s) for s in refused),
            "keyframed": sum(routes[s].keyframe for s in refused),
            "with_a_labelled_wrong_entry": sum(s in bad for s in refused),
            "shot_numbers": refused}


def filter_section(stage3, probe, labels, windows=(0, 25)) -> dict:
    """A $0 candidate fix, scored on the labels: keep a cast entry only if stage 3's text list
    has that character within N shots. In-sample: chosen after seeing the labels."""
    lists = {c["name"]: c.get("shots", []) for c in stage3["characters"]}
    out = {}
    for n in windows:
        tally = Counter()
        for name, checked in labels["checked"].items():
            bad = set(labels["wrong"][name])
            for shot in checked:
                kept = any(abs(shot - p) <= n for p in lists.get(name, []))
                kind = "wrong" if shot in bad else "possible"
                tally[kind] += 1
                tally[f"{kind}_kept"] += kept
        out[f"within_{n}_shots"] = dict(tally)
    return out


def identity_section(probe, chars) -> dict:
    cast = probe._character_shot_map
    reach: dict[str, set[int]] = {}
    for shot, names in cast.items():
        for n in probe._cap_to_most_prominent(names):
            reach.setdefault(n, set()).add(shot)

    def touched(names) -> int:
        return len(set().union(*(reach.get(n, set()) for n in names))) if names else 0

    sentences: dict[str, list[str]] = {}
    grams: dict[str, set] = {}
    for c in chars:
        for s in re.split(r"(?<=\.)\s+", c["description"]):
            if len(s) > 25:
                sentences.setdefault(s.strip(), []).append(c["name"])
        w = [x.lower() for x in words(c["description"])]
        grams[c["name"]] = {tuple(w[i:i + 4]) for i in range(len(w) - 3)}
    twins = sorted(((len(grams[a] & grams[b]), a, b) for i, a in enumerate(grams) for b in list(grams)[i + 1:]
                    if len(grams[a] & grams[b]) >= 8), reverse=True)
    banned = {c["name"]: hit for c in chars if (hit := [
        w for w in banned_words() if re.search(rf"\b{w}\b", c["description"], re.IGNORECASE)])}
    people = [c for c in chars if not manifest.is_design(c)]

    def flagged(pattern) -> dict:
        hit = {c["name"]: sorted({m.group(0).lower() for m in pattern.finditer(c["description"])})
               for c in people}
        return {k: v for k, v in hit.items() if v}

    out = {
        "blocks_without_frames": [c["name"] for c in chars if c.get("identity_basis") != "frames"],
        "shared_sentences": [{"sentence": s, "characters": n, "shots": touched(n)}
                             for s, n in sentences.items() if len(n) > 1],
        "near_twin_blocks_(shared_4_word_runs)": [
            {"characters": [a, b], "shared": k, "shots": touched([a, b])} for k, a, b in twins],
        "banned_words": {n: {"words": w, "shots": touched([n])} for n, w in banned.items()},
        # Task 0027: the ban is for humans; a creature's 'sharp teeth' is literal.
        "banned_words_in_person_blocks": {n: {"words": w, "shots": touched([n])} for n, w in banned.items()
                                          if n in {c["name"] for c in people}},
    }
    for label, pattern in (("clothing_or_headgear_in_a_person_block", HEADGEAR_OR_CLOTHING),
                           ("fixed_expression_in_a_person_block", EXPRESSION),
                           ("describes_the_frames_not_the_person", META)):
        hit = flagged(pattern)
        out[label] = {"characters": hit, "shots": touched(list(hit))}
    return out


def costume_section(probe, chars, entries) -> dict:
    cast, costumes = probe._character_shot_map, probe._costumes
    by_name = {c["name"]: c for c in chars}
    pairs = [(s, n) for s, names in cast.items() for n in probe._cap_to_most_prominent(names)
             if not manifest.is_design(by_name[n])]
    bare = [(s, n) for s, n in pairs if not costumes.line(s, n)]
    desc = {e["index"]: json.dumps(e["description"]) for e in entries}
    changes, distinct = Counter(), {}
    due = set(pairs)
    for s, n in pairs:
        line = costumes.line(s, n)
        if line:
            distinct.setdefault(n, Counter())[line] += 1
        before = costumes.line(s - 1, n) if (s - 1, n) in due else None
        if line and before and line != before:
            changes[n] += 1
    consecutive = sum((s - 1, n) in due for s, n in pairs)
    return {
        "person_shot_pairs_in_prompts": len(pairs),
        "pairs_without_a_costume_line": len(bare),
        "shots_without_one": len({s for s, _ in bare}),
        "of_those_shots_with_no_garment_in_the_shot_text_either":
            len({s for s, _ in bare if not GARMENT_WORDS.search(desc[s])}),
        "without_a_line_by_character": dict(Counter(n for _, n in bare).most_common()),
        "consecutive_shot_pairs": consecutive,
        "outfit_sentence_changes_between_them": sum(changes.values()),
        "distinct_outfit_sentences_by_character": {n: len(c) for n, c in sorted(distinct.items())},
    }


def prompt_section(prompts, editor, unstripped, style) -> dict:
    orphan, ordinary, other = set(), set(), set()
    removed_words = Counter()
    full = re.compile(r"\b(Red (Two|Three|Four|Six|Leader)|General [A-Z]\w+|Grand Moff( Tarkin)?)\b")
    for shot, clips in prompts.items():
        for before, after in zip(unstripped[shot], clips):
            if before == after:
                continue
            gone = Counter(words(full.sub("", before))) - Counter(words(after))
            hit = [w for w in ORDINARY if gone[w]]
            if ORPHAN_POSSESSIVE.search(after):
                orphan.add(shot)
            if hit:
                ordinary.add(shot)
                removed_words.update({w: gone[w] for w in hit})
            other.add(shot)
    real = {s for s, clips in prompts.items() if any(REAL_WORLD.search(c.replace(style, "")) for c in clips)}
    clips = [c for v in prompts.values() for c in v]
    return {
        "video_clip_prompts": len(clips),
        "video_prompt_words": spread_of([len(c.split()) for c in clips]),
        "keyframe_editor_prompts": len(editor),
        "keyframe_editor_prompt_words": spread_of([len(c.split()) for c in editor.values()]),
        "name_strip": {
            "shots_changed": len(other),
            "shots_left_with_an_orphan_'s": len(orphan),
            "shots_that_lost_an_ordinary_word": len(ordinary),
            "shots_with_either": len(orphan | ordinary),
            "ordinary_words_removed": dict(removed_words.most_common()),
        },
        "shots_naming_the_film_or_a_real_person": len(real),
    }


def speech_section(run, chars, other_voice_map, old_speakers) -> dict:
    _, dialog = manifest.load_shots(run)
    speakers = manifest.load_speakers(run)
    voice_map = manifest.load_voice_map(run)
    by_speaker = Counter(speakers.get(i) for i in range(len(dialog)))
    silent = voice_casting.silent_designs(chars, speakers)
    two = [i for i, line in enumerate(dialog) if len(dialog_turns.split_turns([line])) > 1]
    out = {
        "dialog_lines": len(dialog),
        "voice_map_in_run": bool(voice_map),
        "lines_that_get_the_single_fallback_voice": sum(
            n for name, n in by_speaker.items() if not (name and voice_map.get(name))),
        "designs_the_casting_step_would_silence": sorted(silent),
        "lines_on_those_designs": sum(by_speaker[name] for name in silent),
        "subtitle_lines_holding_two_speakers": len(two),
    }
    if other_voice_map:
        sex = {c["name"]: ("female" if c["description"].startswith("A real woman") else "male")
               for c in chars if c["description"].startswith("A real ")}
        wrong = {n: v for n, v in other_voice_map.items() if v and n in sex
                 and sex[n] not in voice_casting.CURATED_VOICE_BANK[v].split(",")[0].split()}
        shared = Counter(v for v in other_voice_map.values() if v)
        out["older_voice_map_preview"] = {
            "people_given_the_other_sex": wrong,
            "their_lines_now": sum(by_speaker[name] for name in wrong),
            "voices_used_by_more_than_one": {v: k for v, k in shared.items() if k > 1},
        }
    if old_speakers:
        old = manifest.load_speakers(old_speakers)
        owen = [i for i, n in old.items() if n == "uncle_owen"]
        out["uncle_owen_lines_(old_file_as_label)"] = {
            "lines": len(owen), "now_given_to": dict(Counter(speakers.get(i) for i in owen).most_common())}
        refused = load(os.path.join(old_speakers, "speech_overrides.json")) or {}
        out["lines_the_speech_filter_refused_last_time"] = len(refused)
    return out


def main():
    ap = argparse.ArgumentParser(description="Research 0052: SW4 v7 pre-render defect report.")
    ap.add_argument("run_dir")
    ap.add_argument("--cast-log")
    ap.add_argument("--stage3")
    ap.add_argument("--voice-map")
    ap.add_argument("--old-speakers")
    ap.add_argument("--fixed-ok", action="store_true",
                    help="count labelled wrong entries the run no longer casts as fixed, instead of stopping")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    labels = load(os.path.join(HERE, "cast_labels.json"))

    probe, entries, chars, routes, prompts, editor, unstripped, style = build(a.run_dir)
    report = {
        "fingerprint": manifest.encode_fingerprint(a.run_dir),
        "cast_and_routing": cast_section(probe, entries, chars, routes),
        "cast_errors_by_eye": labelled_section(probe, routes, labels, a.fixed_ok),
        "identity_blocks": identity_section(probe, chars),
        "costumes": costume_section(probe, chars, entries),
        "prompts": prompt_section(prompts, editor, unstripped, style),
        "speech": speech_section(a.run_dir, chars, load(a.voice_map), a.old_speakers),
    }
    if log := load(a.cast_log):
        report["refused_cast_requests"] = refusal_section(log, probe, routes, labels)
    if stage3 := load(a.stage3):
        report["agreement_filter_(candidate_fix)"] = filter_section(stage3, probe, labels)
    with open(a.out, "w") as f:
        json.dump(report, f, indent=1)
        f.write("\n")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
