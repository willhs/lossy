"""Read the shot number painted on every frame of a finished film and compare it with the shot list.

    python film_check.py FILM.mp4 SHOTS.json

Says, over the whole film: frames, seconds, how many shots show themselves from first to last frame, and
which frames show another shot.
"""
import collections
import json
import subprocess
import sys

import numpy as np

from picture import H, W, read_code

film, shots_path = sys.argv[1:3]
with open(shots_path) as f:
    shots = json.load(f)["shots"]
starts = np.array([round(s["start_s"] * 25) for s in shots])
pipe = subprocess.Popen(["ffmpeg", "-v", "error", "-i", film, "-vf", f"scale={W}:{H}", "-pix_fmt", "gray", "-f",
                         "rawvideo", "-"], stdout=subprocess.PIPE)
n, wrong, seen = 0, collections.Counter(), collections.Counter()
while len(raw := pipe.stdout.read(W * H)) == W * H:
    want = shots[int(np.searchsorted(starts, n, "right")) - 1]["index"]
    got = read_code(np.frombuffer(raw, np.uint8).reshape(H, W))
    if got == want:
        seen[want] += 1
    else:
        wrong[(want, got)] += 1
    n += 1
secs = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,duration", "-of", "json",
                                  film], capture_output=True, text=True, check=True).stdout)["streams"]
print(f"{n} frames = {n / 25:.2f} s; the shot list says {shots[-1]['end_s']:.2f} s; streams "
      f"{[(s['codec_type'], s.get('duration')) for s in secs]}")
print(f"{len(seen)} of {len(shots)} shots show themselves; {sum(wrong.values())} frames show another shot, "
      f"at {len(wrong)} places: {list(wrong.items())[:20]}")
