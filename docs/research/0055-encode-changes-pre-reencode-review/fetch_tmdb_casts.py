"""Research 0055: fetch TMDB cast lists (free API, no Gemini) for films with cached encodes.

    op run --env-file .env.tpl -- uv run python \
        docs/research/0055-encode-changes-pre-reencode-review/fetch_tmdb_casts.py OUT.json
"""
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..")))
from encode import fetch_tmdb_cast  # noqa: E402

# encode dir under output/ -> (tmdb id, media type)
FILMS = {
    "star_wars_iv_v2": (11, "movie"),
    "hp_wizard": (671, "movie"),
    "lotr_moria": (120, "movie"),
    "apollo13_houston": (568, "movie"),
    "the_matrix_lobby": (603, "movie"),
    "big_lebowski": (115, "movie"),
    "phantom_podrace": (1893, "movie"),
    "curb_s01e01": (4546, "tv"),
    "better_call_saul_s01e01": (60059, "tv"),
    "fmf_toast": (2105, "movie"),
}

out = {}
for d, (tid, kind) in FILMS.items():
    out[d] = fetch_tmdb_cast(tid, os.environ["TMDB_API_KEY"], kind)
    print(d, len(out[d]), [c["display_name"] for c in out[d]][:8])
with open(sys.argv[1], "w") as f:
    json.dump(out, f, indent=1)
