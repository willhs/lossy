"""Research 0049: what each person wears in each film scene, read from the film's frames.

One Gemini call per scene of film_scenes.json that has a person in its cast. The model sees
frames of the shots a person is cast in, each shot's `subjects` text with names removed, and
the people as anonymous ids with their appearance description (0021: who is who comes from
what is visible, never from a name). It answers one sentence per id, or "not visible".
A request Gemini blocks (PROHIBITED_CONTENT) is split in halves and asked again.

Spend is kept in an upper-bound ledger beside the output and checked before every call.
Rerun after any stop: scenes already answered are not asked again.

    LOSSY_GEMINI_BACKEND=vertex uv run python docs/research/0049-film-wide-costume-lines/read_costumes.py \
        RUN_DIR KEYFRAME_SRC OUT_DIR --cap 2.00

RUN_DIR holds the run's shots.json and characters.json; KEYFRAME_SRC is the encode with keyframes/.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, HERE)

import manifest  # noqa: E402
from config import gemini_client, load_env  # noqa: E402
from costume_scenes import all_names, film_cast, load_film_scenes, people_of  # noqa: E402
from prompt_format import strip_character_names  # noqa: E402
from sheets import keyframe_files, spread  # noqa: E402

MODEL = "gemini-3.1-flash-lite"
# Flex PayGo, $ per token (half of $0.25 / $1.50 per M), as research 0045's run_film_cast.py.
IN_PRICE, OUT_PRICE = 0.125e-6, 0.75e-6
FLEX_HEADERS = {"X-Vertex-AI-LLM-Request-Type": "shared", "X-Vertex-AI-LLM-Shared-Request-Type": "flex"}
# Upper bounds used before a call: ~1,100 tokens per 512px frame, ~6k for text, 1.5k out.
TOKENS_PER_IMAGE, TOKENS_TEXT, TOKENS_OUT = 1100, 6000, 1500
MAX_FRAMES, MAX_SHOTS_PER_PERSON = 30, 8
MIN_SPLIT = 3   # a blocked request of this many frames or fewer is given up on

SYSTEM = (
    "You are the costume supervisor writing continuity notes for one scene of a film.\n\n"
    "You get a list of people, each with an id (P1, P2, ...) and a description of their face and "
    "build, then frames from shots of the scene. Each frame's label gives the shot number, the "
    "ids believed to be in that shot (this list can be wrong) and a short text about the shot "
    "(the text can be wrong about colours).\n\n"
    "For each id, say what that person is WEARING on screen in this scene.\n\n"
    "Rules:\n"
    "- Only what you can see in these frames. Refer to people by id only.\n"
    '- "wears" is one plain sentence starting "He wears" or "She wears": garments from top to '
    "bottom with their colours, as far down as the frames show. Include a belt, vest, hood, "
    "cloak, armour or headgear that is visibly worn. Never mention what you cannot see. No face, "
    "hair, pose, action or location.\n"
    "- Judge colour as the garment's own colour, not the tint of the light: compare it with the "
    "best-lit frame. Tell apart white, cream, tan and grey.\n"
    "- If a person's clothes change during the scene, give one entry per outfit, with the first "
    "and last shot number of each.\n"
    '- A person you cannot find in any frame gets "visible": false.\n\n'
    'Return JSON: {"people": [{"id": "P1", "visible": true, "outfits": [{"first_shot": 1, '
    '"last_shot": 2, "wears": "He wears ..."}]}]} with one entry for every id given. Output ONLY '
    "valid JSON."
)


class Ledger:
    """One JSON line per billable call; total() is the spend upper bound."""

    def __init__(self, path: str, cap: float):
        self.path, self.cap = path, cap

    def total(self) -> float:
        if not os.path.exists(self.path):
            return 0.0
        with open(self.path) as f:
            return sum(json.loads(line)["usd"] for line in f)

    def add(self, usd: float, **fields) -> None:
        with open(self.path, "a") as f:
            f.write(json.dumps({"usd": usd, **fields}) + "\n")


def scene_frames(src: str, shots: list[int], cast: dict[int, list[str]], people: list[str]) -> list[tuple[int, str]]:
    """(shot, frame path): every person gets up to MAX_SHOTS_PER_PERSON of their own shots,
    spread through the scene, the fewest-people shots first, then the whole is capped."""
    chosen: set[int] = set()
    for name in people:
        own = [i for i in shots if name in cast.get(i, [])]
        solo = [i for i in own if len(set(cast[i]) & set(people)) == 1]
        pool = solo if len(solo) >= MAX_SHOTS_PER_PERSON else own
        chosen.update(spread(pool, MAX_SHOTS_PER_PERSON))
    frames = []
    for i in spread(sorted(chosen), MAX_FRAMES):
        files = keyframe_files(src, i)
        if files:
            frames.append((i, files[len(files) // 2]))
    return frames


class Reader:
    """One scene's question, asked of as many frames as Gemini will take."""

    def __init__(self, client, ledger: Ledger, header: str, labels: dict[int, str], scene: int):
        self.client, self.ledger, self.header, self.labels, self.scene = client, ledger, header, labels, scene

    def ask(self, frames: list[tuple[int, str]]) -> tuple[list[dict], list[int]]:
        """(the model's `people` entries, the shots it never answered about)."""
        from google.genai import types

        parts = [types.Part.from_text(text=self.header)]
        for i, path in frames:
            parts.append(types.Part.from_text(text=self.labels[i]))
            with open(path, "rb") as f:
                parts.append(types.Part.from_bytes(data=f.read(), mime_type="image/jpeg"))
        estimate = (len(frames) * TOKENS_PER_IMAGE + TOKENS_TEXT) * IN_PRICE + TOKENS_OUT * OUT_PRICE
        if self.ledger.total() + estimate > self.ledger.cap:
            sys.exit(f"CAP: spent up to ${self.ledger.total():.3f}; stopped in the scene at shot {self.scene}")
        response = self.client.models.generate_content(
            model=MODEL,
            contents=[types.Content(role="user", parts=parts)],
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM, temperature=0.0, response_mime_type="application/json",
                http_options=types.HttpOptions(headers=FLEX_HEADERS, timeout=600_000)),
        )
        usage = response.usage_metadata
        in_tok = (usage and usage.prompt_token_count) or 0
        out_tok = ((usage and usage.candidates_token_count) or 0) + ((usage and usage.thoughts_token_count) or 0)
        text = response.text or ""
        # A blocked prompt reports no token count: book the estimate, so the total stays an upper bound.
        self.ledger.add((in_tok * IN_PRICE + out_tok * OUT_PRICE) if in_tok else estimate,
                        scene=self.scene, frames=len(frames), in_tokens=in_tok, out_tokens=out_tok,
                        blocked=not text)
        try:
            return json.loads(text)["people"], []
        except (ValueError, KeyError, TypeError):
            if len(frames) <= MIN_SPLIT:
                return [], [i for i, _ in frames]
        half = len(frames) // 2
        first, second = self.ask(frames[:half]), self.ask(frames[half:])
        return first[0] + second[0], first[1] + second[1]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run_dir")
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--cap", type=float, default=2.00)
    ap.add_argument("--scenes", default=os.path.join(HERE, "film_scenes.json"))
    a = ap.parse_args()
    load_env()

    shots, _ = manifest.load_shots(a.run_dir)
    subjects = {s["index"]: s["description"].get("subjects", "") for s in shots}
    with open(manifest.characters_path(a.run_dir)) as f:
        characters = json.load(f)["characters"]
    by_name = {c["name"]: c for c in characters}
    names = all_names(characters)
    cast = film_cast(characters)

    os.makedirs(a.out, exist_ok=True)
    ledger = Ledger(os.path.join(a.out, "ledger.jsonl"), a.cap)
    reads_path = os.path.join(a.out, "costume_reads.json")
    reads = {"model": MODEL, "scenes": []}
    if os.path.exists(reads_path):
        with open(reads_path) as f:
            reads = json.load(f)
    done = {s["first_shot"] for s in reads["scenes"]}
    client = gemini_client(timeout_ms=600_000)

    for scene in load_film_scenes(a.scenes):
        first, last = scene["first_shot"], scene["last_shot"]
        indices = [i for i in sorted(subjects) if first <= i <= last]
        people = people_of(indices, cast, by_name)
        if not people or first in done:
            continue
        ids = {f"P{n + 1}": name for n, name in enumerate(people)}
        back = {v: k for k, v in ids.items()}
        frames = scene_frames(a.src, indices, cast, people)
        header = "People:\n" + "\n".join(
            f"- {pid}: {strip_character_names(by_name[n]['description'], names)}" for pid, n in ids.items())
        labels = {}
        for i, _ in frames:
            here = ", ".join(back[n] for n in cast.get(i, []) if n in back) or "none"
            text = subjects[i] if isinstance(subjects[i], str) else " ".join(subjects[i])
            labels[i] = f"Shot {i} (ids: {here}): {strip_character_names(text, names)}"

        answer, unread = Reader(client, ledger, header, labels, first).ask(frames)
        record = {"first_shot": first, "last_shot": last, "label": scene["label"], "asked": people,
                  "frames": [i for i, _ in frames], "unread": unread, "people": {n: [] for n in people}}
        for p in answer:
            name = ids.get(str(p.get("id", "")).strip())
            if name and p.get("visible", True):
                record["people"][name] += p.get("outfits", [])
        reads["scenes"].append(record)
        reads["scenes"].sort(key=lambda s: s["first_shot"])
        manifest.write_json_atomic(reads_path, reads)
        seen = sum(bool(v) for v in record["people"].values())
        print(f"shots {first}-{last} {scene['label']}: {len(frames)} frames ({len(unread)} unread), "
              f"{seen}/{len(people)} people seen, ${ledger.total():.3f}", flush=True)

    print(f"Spend upper bound: ${ledger.total():.3f} of ${a.cap:.2f}")


if __name__ == "__main__":
    main()
