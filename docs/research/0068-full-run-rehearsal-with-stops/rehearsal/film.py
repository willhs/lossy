"""A made-up film the size of the real run: 2,070 shots, 2,687 clips, 1,413 lines, 7,483.96 s.

    python film.py OUT_DIR

Writes film.json (the truth every fake answers from) and film.mkv (flat colours, a moving block, a
tone, subtitles). No footage, no real names. Same output every time.
"""
import json
import os
import random
import subprocess
import sys

import numpy as np

FPS, W, H = 25, 160, 88
FRAMES = 187_099
# shots by how many LTX clips they need (4.84 s each): 2,070 shots, 2,687 clips
SPLIT = ((1558, 1.0, 5.0), (422, 5.2, 9.6), (75, 9.8, 14.4), (15, 14.6, 19.2))
LINES, TWO_SPEAKER = 1413, 60
PEOPLE = ("Marla Quill", "Tobin Ferrow", "Osric Dane", "Petra Holm", "Lucan Brill", "Wenna Croft",
          "Harlan Voss", "Idris Pell", "Greta Lunn", "Corwin Tate", "Selby Marsh", "Rufus Kane",
          "Nadia Wray", "Edmund Flax", "Bryn Sorrel", "Casper Lyle", "Dunstan Rook", "Orla Finch")
WOMEN = {"Marla Quill", "Petra Holm", "Wenna Croft", "Greta Lunn", "Nadia Wray", "Orla Finch"}
DESIGNS = ("Unit Bolt", "Unit Cog", "Grey Sentinel", "Black Warden", "Moss Giant", "Sand Imp",
           "Unit Ratchet", "Iron Herald")
WORDS = ("open the lower gate before dawn", "we never had the map", "tell them the bridge is gone",
         "hold that lamp still", "the engine will not last", "you said there were three of them",
         "nobody leaves this room", "count the crates again", "it was colder last winter")


def name_key(display):
    return display.lower().replace(" ", "_")


def make_truth():
    rng = random.Random(68)
    frames = []
    for count, lo, hi in SPLIT:
        frames += [round(rng.uniform(lo, min(hi, 3.2)) * FPS) if count == 1558 else round(rng.uniform(lo, hi) * FPS)
                   for _ in range(count)]
    rng.shuffle(frames)
    short = [i for i, f in enumerate(frames) if f <= 80]
    while (diff := FRAMES - sum(frames)):   # spread the rest over the one-clip shots
        for i in short:
            step = (diff > 0) - (diff < 0)
            if diff and 25 <= frames[i] + step <= 118:
                frames[i] += step
                diff -= step
    people, designs = list(PEOPLE), list(DESIGNS)
    weight = [1 / (k + 1) for k in range(len(people))]
    shots, at = [], 0
    for i, n in enumerate(frames):
        roll = rng.random()
        if roll < 0.30:                     # keyframe shots: people only
            cast = [people[0]] if rng.random() < .1 else list(dict.fromkeys(
                rng.choices(people, weight, k=rng.choice((1, 1, 2)))))
        elif roll < 0.65:                   # a design character, alone or with a person
            cast = [rng.choice(designs)] + (rng.choices(people, weight) if rng.random() < .5 else [])
        else:
            cast = []
        shots.append({"index": i, "first_frame": at, "frames": n, "start_s": at / FPS, "end_s": (at + n) / FPS,
                      "cast": cast, "place": f"place {i // 45}"})
        at += n
    subs, step = [], at / FPS / (LINES - TWO_SPEAKER)
    for k in range(LINES - TWO_SPEAKER):
        text = f"Line {k}, {rng.choice(WORDS)}."
        if k % 22 == 7 and sum("\n" in s["text"] for s in subs) < TWO_SPEAKER:
            text = f"- {text}\n- Answer {k}, {rng.choice(WORDS)}."
        subs.append({"start_s": round(k * step + .1, 3), "end_s": round(k * step + .1 + step * .8, 3), "text": text})
    characters = [{"display": d, "name": name_key(d), "design": d in DESIGNS, "woman": d in WOMEN, "mark": 11 + i}
                  for i, d in enumerate(PEOPLE + DESIGNS)]
    return {"shots": shots, "subtitles": subs, "characters": characters}


def _clock(s):
    ms = round(s * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def make_video(truth, out):
    srt = os.path.join(out, "film.srt")
    with open(srt, "w") as f:
        for k, s in enumerate(truth["subtitles"], 1):
            f.write(f"{k}\n{_clock(s['start_s'])} --> {_clock(s['end_s'])}\n{s['text']}\n\n")
    enc = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
         "-i", "-", "-f", "lavfi", "-i", f"sine=f=220:r=16000:d={FRAMES / FPS}", "-i", srt,
         "-map", "0:v", "-map", "1:a", "-map", "2:s", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20",
         "-g", "25", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "32k", "-c:s", "srt",
         os.path.join(out, "film.mkv")], stdin=subprocess.PIPE)
    colours = np.array([(220, 40, 40), (40, 200, 60), (50, 60, 220), (230, 210, 40), (200, 50, 200), (40, 210, 210)],
                       np.uint8)
    for s in truth["shots"]:
        base = np.empty((H, W, 3), np.uint8)
        base[:] = colours[s["index"] % 6]
        for n in range(s["frames"]):
            frame = base.copy()
            x = n % 140
            frame[30:50, x:x + 20] = 128
            enc.stdin.write(frame.tobytes())
    enc.stdin.close()
    if enc.wait():
        sys.exit("film encode failed")


if __name__ == "__main__":
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    truth = make_truth()
    with open(os.path.join(out, "film.json"), "w") as f:
        json.dump(truth, f)
    make_video(truth, out)
    print(f"{len(truth['shots'])} shots, {len(truth['subtitles'])} subtitles, {truth['shots'][-1]['end_s']} s")
