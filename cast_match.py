"""Describe first, match second: the cast step's two-call shape (task 0028, research 0061/0063).

The one-call cast prompt shows the registry and the frames together. In research 0061 the step then
wrote a registry entry's own words as its description of somebody else, so it could not notice the
mistake. Here the first call never sees the registry, and the second never sees the frames.

No model call is made in this module: `encode.py cast --describe-first` sends the prompts. `join`
returns the one-call reply shape, so everything after it (parser, stranger log, cast_pass.json) is
the same for both.

Invariant: a described person (N1, N2, ...) gets a registry id only when the match names a real
entry and none of CHECKS is "disagree". Otherwise the N id stays, and an N id is never cast.
"""
import json

# Bumped when a prompt or answer schema here changes: a cast log from another version is not resumed.
VERSION = "describe-first-1"
CHECKS = ("age", "hair", "beard", "face")

DESCRIBE_PROMPT = """You are describing who is visibly on screen in consecutive shots of one stretch of a film.

You get the shots in order, each as a few frames sampled through the shot. Nobody tells you who is in the film: describe only what the frames show, and never name a character or an actor.

First list every distinct person, creature or droid you can see anywhere in these shots, each with an id N1, N2, ... For each give:
- "face": "visible" if any of their own face can be seen in at least one frame; "covered" if a closed helmet, mask or hood hides it whenever they are on screen; "not seen" if they are only seen from behind, or too small or dark.
- "sex", "age" (a range in years, such as "30-40"), "hair" (colour and length), "beard" (beard, moustache, stubble or clean-shaven), "build": only what you can see. Write "cannot tell" for anything you cannot see, and "none" where it does not apply (a droid has no age).
- "looks": one sentence on the face, or on the design of a creature, droid, helmet or mask.
- "costume": what they wear in this stretch.
Then, for every shot, list the ids of everyone visibly on screen in at least one of its frames.

Rules:
- Only what is visible in that shot's frames. Never add someone because the story or a nearby shot suggests they are around.
- Keep one id per person across the stretch. Someone seen from behind or small in frame can be identified by a costume that only one person wears.
- When several people wear the same uniform or armour, the costume does not tell you who is who. Anyone in it whose face is visible gets their own id, for the shots where the face shows. The closed helmets of one design share one other id.
- Two people who look different are two ids, even when they are dressed alike.
- Someone too small or blurred to describe gets no id.

Return JSON: {"people": [{"id": "N1", "face": "...", "sex": "...", "age": "...", "hair": "...", "beard": "...", "build": "...", "looks": "...", "costume": "..."}], "shots": [{"shot": <shot number>, "ids": ["N1", ...]}]} with one entry in "shots" for every shot given, in order. Output ONLY valid JSON."""  # noqa: E501

MATCH_PROMPT = """You are matching descriptions of people to a registry of a film's characters.

You get a registry of some of the people, creatures and droids in the film, each with an id (P1, P2, ...) and a description of how they look. Then you get descriptions (N1, N2, ...) written by someone who watched one stretch of the film and has never seen the registry. You cannot see the film.

For each N, find the registry entry that describes the same person, creature or droid, if there is one. The registry is NOT everyone in the film: extras, crew, officers and minor characters are often in none of its entries, so "no match" (null) is a normal answer.

For the entry you consider best, compare it with the description point by point, and only then decide:
- "age": "disagree" if the two are more than about 15 years apart.
- "hair": "disagree" if the colour or length is plainly different (dark against white, cropped against shoulder-length). Neighbouring shades agree: light changes them.
- "beard": "disagree" if one has a beard or moustache and the other does not. An entry for a man that mentions neither has neither. Stubble agrees with both.
- "face": "disagree" if the entry is somebody whose closed helmet, mask or armour hides the whole face and the description says the face is visible. An armour entry is only for a closed helmet: a visible face above the same armour is a person, so compare that face with the other entries. Otherwise "agree".
Use "unknown" where the description cannot tell or the point does not apply, as with droids and creatures.

Rules:
- If any point is "disagree", that entry is not this person. Try the next best entry, or answer null.
- The same sex and roughly the same age is NOT enough: the hair, face and build must fit as well. Answer null when nothing specific matches.
- Registry entries mostly say nothing about clothes. Clothes alone never make a match, except for an entry that is itself a design: armour, a droid, a creature.
- Two descriptions may get the same entry only if they could be one person seen at different times.

Return JSON: {"matches": [{"id": "N1", "age": "agree", "hair": "agree", "beard": "unknown", "face": "agree", "why": "<what fits or does not>", "match": "P3"}, {"id": "N2", "age": "disagree", "hair": "agree", "beard": "disagree", "face": "agree", "why": "...", "match": null}]} with one entry for every N given, in order. Output ONLY valid JSON."""  # noqa: E501


def _object(text: str, *lists: str) -> dict:
    """The reply as an object holding `lists`; ValueError when it is not (the caller asks again)."""
    data = json.loads(text.strip())
    for key in lists:
        rows = data.get(key) if isinstance(data, dict) else None
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise ValueError(f"reply has no usable {key!r} list")
    return data


def parse_described(text: str) -> dict:
    """The describe call's reply: {"people": [...], "shots": [...]}."""
    return _object(text, "people", "shots")


def match_request(registry_text: str, described: dict) -> str:
    """The match call's only input: the registry and the descriptions, without shot numbers."""
    people = "\n".join(json.dumps(p, ensure_ascii=False) for p in described["people"])
    return f"Registry:\n{registry_text}\n\nDescriptions:\n{people}"


def _registry_id(match: dict, registry_ids) -> str | None:
    """The entry this match may stand for, or None. One disagreement overrules the model's pick."""
    if any(str(match.get(c)).strip().lower() == "disagree" for c in CHECKS):
        return None
    pick = str(match.get("match")).strip()
    return pick if pick in registry_ids else None


def join(described: dict, matches_text: str | None, registry_ids) -> dict:
    """Both replies as one one-call reply: matched N ids replaced by their P id, the rest kept.

    `matches_text` is None when nobody was described, so nothing was asked.
    """
    rows = _object(matches_text, "matches")["matches"] if matches_text is not None else []
    matches = {str(m.get("id")).strip(): m for m in rows}
    ids = {n: _registry_id(m, registry_ids) or n for n, m in matches.items()}

    def final(i):
        return ids.get(str(i).strip(), str(i).strip())

    return {"people": [{**p, "id": final(p.get("id")), "described_as": p.get("id"),
                        "match": matches.get(str(p.get("id")).strip())} for p in described["people"]],
            "shots": [{**s, "ids": [final(i) for i in s.get("ids") or []]} for s in described["shots"]]}
