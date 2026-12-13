"""Research 0049: the film's scenes and who the run's cast puts in them."""
import json


def load_film_scenes(path: str) -> list[dict]:
    """film_scenes.json: contiguous, ordered, non-overlapping shot ranges."""
    with open(path) as f:
        scenes = json.load(f)
    for before, after in zip(scenes, scenes[1:]):
        if after["first_shot"] != before["last_shot"] + 1:
            raise ValueError(f"{path}: gap or overlap between shot {before['last_shot']} and {after['first_shot']}")
    return scenes


def film_cast(characters: list[dict]) -> dict[int, list[str]]:
    """shot index -> every registry name listing it."""
    cast: dict[int, list[str]] = {}
    for c in characters:
        for i in c.get("shots", []):
            cast.setdefault(i, []).append(c["name"])
    return cast


def people_of(indices: list[int], cast: dict[int, list[str]], by_name: dict) -> list[str]:
    """The people (never design characters) cast in any of these shots, most shots first."""
    count: dict[str, int] = {}
    for i in indices:
        for name in cast.get(i, []):
            if not by_name[name].get("keep_name"):
                count[name] = count.get(name, 0) + 1
    return sorted(count, key=lambda n: (-count[n], n))


def all_names(characters: list[dict]) -> set[str]:
    """The names the decoder strips from prompts (strategies_video._all_character_names)."""
    names = set()
    for c in characters:
        if c.get("keep_name"):
            continue
        names.add(c["name"])
        if c.get("display_name"):
            names.add(c["display_name"])
            names.update(p for p in c["display_name"].split() if len(p) > 2)
    return names
