"""Stage 4 with the scene in front of it (`encode.py stage4 --scene`, research 0070).

Without --scene, stage 4 reads bare subtitle lines and may only name people cast in the shots around each
one, so a speaker who is off screen, on a radio or missed by the cast step can never be named. Here
the lines stand in their shots' descriptions, with the lines before and after them, and anyone in the
registry may be the speaker. The same on any film (ADR 0011).
"""
import speaker_voices
from prompt_format import _subject_to_str

ASKED = 60      # lines answered per call
CONTEXT = 15    # lines shown, not answered, on each side
SHOTS_BEFORE = 3    # shots shown before the first line

SYSTEM = """You are a film dialogue editor. You are given the cast list of a film and one stretch of it: its shots in order, each with what the picture shows and who was recognised in it, and the subtitle lines under the shot in which each one starts.

For every line marked ASKED, decide who speaks it. Lines marked "context" are there to help you follow the conversation; do not answer them.

Return a JSON object with an "assignments" array. Each entry has:
- "line": the line number (integer)
- "character": the `name` of the speaker exactly as written in the cast list, or the literal string "narrator" when the speaker is nobody in the cast list
- "confidence": a float from 0.0 to 1.0

How to decide:
- The speaker is often not in the picture: behind the camera, in the next shot, on a radio or an intercom. "Recognised" lists are incomplete and sometimes wrong. Anyone in the cast list may be the speaker, whether or not they were recognised.
- Follow the conversation. People answer each other and usually take turns, but one person often speaks several lines in a row, and one sentence may run over several lines.
- Use who is spoken to and who is spoken about: a person rarely says their own name, except when reporting or announcing themselves, as on a radio, where a speaker may give their own call sign or the one they are calling.
- Use what the picture shows: who is talking, who listens, who the camera cuts to, where each conversation takes place.
- Lines marked as turns of one subtitle are spoken by different people.
- A named person whom the cast list leaves out, an unnamed officer, guard or passer-by, and an announcement are all "narrator". Do not give their lines to somebody in the cast list only because that person is near.
- A character who never speaks a human language in the film (a machine that only beeps, a creature that only growls) is never the speaker.

Answer every ASKED line once. Output ONLY valid JSON."""


def cast_list(characters: list[dict]) -> str:
    return "\n".join(f"- {c['name']} ({speaker_voices.who_is_who(speaker_voices.traits_of(c))})" for c in characters)


def shot_of_line(shots: list[dict], line: dict) -> int:
    """Position in `shots` of the shot the line starts in (the last one begun by then)."""
    return max((k for k, s in enumerate(shots) if s["start_s"] <= line["start_s"]), default=0)


def shot_text(shot: dict, cast: list[str]) -> str:
    said = shot.get("description") or {}
    fields = [said.get(k) or "" for k in ("setting", "subjects", "action")]
    seen = " / ".join(filter(None, ("; ".join(map(_subject_to_str, f)) if isinstance(f, list) else f.strip()
                                    for f in fields)))
    return f"[shot {shot['index']}] {seen or 'no description'} (recognised: {', '.join(cast) or 'nobody'})"


def line_text(i: int, dialog: list[dict], asked: bool) -> str:
    part = dialog[i].get("part")
    turn = f" (turn {part[0] + 1} of {part[1]} of one subtitle)" if part else ""
    return f"    {'ASKED' if asked else 'context'} line {i}{turn}: \"{dialog[i]['text'].strip()}\""


def batches(shots: list[dict], dialog: list[dict], characters: list[dict],
            shot_cast: dict[int, list[str]]) -> list[tuple[range, str]]:
    """(lines asked, request text), covering every line once."""
    where = [shot_of_line(shots, line) for line in dialog]
    out = []
    for start in range(0, len(dialog), ASKED):
        asked = range(start, min(start + ASKED, len(dialog)))
        shown = range(max(start - CONTEXT, 0), min(asked.stop + CONTEXT, len(dialog)))
        first, last = max(min(where[i] for i in shown) - SHOTS_BEFORE, 0), max(where[i] for i in shown)
        parts = []
        for k in range(first, last + 1):
            parts.append(shot_text(shots[k], shot_cast.get(shots[k]["index"], [])))
            parts += [line_text(i, dialog, i in asked) for i in shown if where[i] == k]
        out.append((asked, f"Cast list:\n{cast_list(characters)}\n\nThe stretch:\n\n" + "\n".join(parts)))
    return out
