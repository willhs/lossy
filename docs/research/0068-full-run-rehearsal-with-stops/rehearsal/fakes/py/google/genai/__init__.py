"""A fake Gemini. Answers each encode step from the made-up film's truth, and writes its own bill."""
import hashlib
import json
import os
import re
import time
from types import SimpleNamespace

from . import types  # noqa: F401

_WORLD = os.environ["REHEARSE_DIR"]
with open(os.path.join(_WORLD, "film", "film.json")) as _f:
    FILM = json.load(_f)
BY_MARK = {c["mark"]: c for c in FILM["characters"]}
BY_DISPLAY = {c["display"]: c for c in FILM["characters"]}
USD_IN, USD_OUT = 0.075e-6, 0.30e-6


def block(c):
    if c["design"]:
        return (f"A mechanical figure with grey plating and a round lens {c['mark']} mm wide. "
                f"Its shell is dull metal with rivets. Its head is a smooth dome.")
    who = "woman" if c["woman"] else "man"
    he, his = ("She", "Her") if c["woman"] else ("He", "His")
    return (f"A real {who} in {his.lower()} {20 + c['mark'] % 4 * 10}s with a scar {c['mark']} mm long on the chin. "
            f"{he} has a medium build. {his} hair is dark brown. {his} nose is broad and straight.")


def describe(shot):
    cast = shot["cast"]
    return {"shot_type": "medium close-up" if len(cast) == 1 else "wide", "camera_movement": "static",
            "subjects": " and ".join(cast) + " in a corridor" if cast else "an empty corridor",
            "action": f"A lamp swings in corridor {shot['index']}", "lighting": "low key", "mood": "tense",
            "color_palette": "grey and amber", "setting": f"A metal corridor, {shot['place']}, deck {shot['index'] // 45}",
            "sound": "a low engine hum"}


def _ids(text):
    """{P id: character} from a registry listing."""
    return {m[1]: BY_MARK[int(m[2])] for m in re.finditer(r"- (P\d+): .*?(\d+) mm", text)}


def answer(system, text):
    if "single shot of a film" in system:
        return describe(FILM["shots"][int(re.search(r"Shot (\d+) of", text)[1]) - 1])
    if "specific temporal portion" in system:
        full = json.loads(re.search(r"for context: (\{.*\})", text)[1])
        seg = re.search(r"segment (\d+) of", text)[1]
        return {**full, "action": f"{full['action']}, moment {seg}"}
    if "following confirmed cast" in system:
        return {"characters": []}
    if "unassigned shots" in system:
        return {"assignments": []}
    if "who is visibly on screen" in system:
        ids = {c["display"]: pid for pid, c in _ids(text).items()}
        shots = [int(n) for n in re.findall(r"^Shot (\d+) \(", text, re.M)]
        return {"people": [{"id": p, "looks": "", "costume": "", "fits": "yes"} for p in ids.values()],
                "shots": [{"shot": n, "ids": [ids[d] for d in FILM["shots"][n]["cast"] if d in ids]} for n in shots]}
    if "whether its face is covered" in system:
        c = BY_MARK[int(re.search(r"(\d+) mm", text)[1])]
        return {"frames": [{"frame": int(n), "covered": c["design"]} for n in re.findall(r"^Frame (\d+) ", text, re.M)]}
    if "canonical look of one character" in system:
        c = BY_MARK[int(re.search(r"(\d+) mm", text)[1])]
        return {"kind": "design" if c["design"] else "person", "description": block(c)}
    if "costume supervisor" in system:
        shots = [int(n) for n in re.findall(r"^Shot (\d+) \(", text, re.M)]
        return {"people": [{"id": pid, "visible": True, "outfits": [{
            "first_shot": min(shots), "last_shot": max(shots),
            "wears": f"{'She' if c['woman'] else 'He'} wears a grey coat with {c['mark'] % 9 + 2} buttons."}]}
            for pid, c in _ids(text).items()]}
    if "film dialogue editor" in system:
        out = []
        for m in re.finditer(r"^Line (\d+): .*\n  Candidates: (.*)$", text, re.M):
            first = m[2].split(" (")[0].strip()
            out.append({"line": int(m[1]), "character": "narrator" if m[2].startswith("(none") else first,
                        "confidence": 0.9})
        return {"assignments": out}
    if "frames sampled evenly across one film" in system:
        return {"style": "Live-action 1970s film footage of real actors on physical sets, 35mm film with fine grain."}
    if "casting director" in system:
        bank, registry = text.split("Character registry:")
        voices = re.findall(r"^- (\w+):", bank, re.M)
        names = re.findall(r"^- (\w+):", registry, re.M)
        return {"casting": {n: {"voice": voices[i % len(voices)], "reasoning": "fits"} for i, n in enumerate(names)},
                "narrator": {"voice": "Roger", "reasoning": "calm"}}
    raise RuntimeError(f"fake Gemini was asked something new: {system[:200]!r}")


class _Models:
    def generate_content(self, *, model, contents, config):
        parts = contents[0].parts
        text = "\n".join(p.text for p in parts if p.text)
        images = sum(p.inline_data is not None for p in parts)
        system = getattr(config, "system_instruction", None)
        if system is None:   # stage 3's description of one character
            reply = block(BY_DISPLAY[re.search(r"^Character: (.*)$", text, re.M)[1]])
        else:
            reply = json.dumps(answer(system, text))
        tokens = (len(text) + len(system or "")) // 4 + 258 * images, len(reply) // 4
        with open(os.path.join(_WORLD, "ledger.jsonl"), "a") as f:
            f.write(json.dumps({"t": time.time(), "kind": "gemini", "step": (system or "stage 3 description")[:60],
                                "key": hashlib.sha1(((system or "") + text).encode()).hexdigest()[:16],
                                "usd": tokens[0] * USD_IN + tokens[1] * USD_OUT}) + "\n")
        return SimpleNamespace(text=reply, usage_metadata=SimpleNamespace(
            prompt_token_count=tokens[0], candidates_token_count=tokens[1]))


class Client:
    def __init__(self, **_):
        self.models = _Models()
