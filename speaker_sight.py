"""Who on screen moves their lips during a dialog line: visual active-speaker detection (task 0025).

``encode.py sight OUT --video FILM`` follows every face through each dialog line (YuNet boxes
linked frame to frame, cut at shot boundaries), scores each track against the line's audio with
Light-ASD (Liao et al., CVPR 2023; MIT; about 1 M parameters, CPU) and embeds it with SFace. The
result, one ``FaceTrack`` per face per line, goes to ``visual_tracks.npz``. Local, $0.

Naming a face is derived, never stored: a track alone in a shot whose cast list holds exactly one
person (not a design) seeds that name (``face_seeds``); a name with at least two seeds gets a face
(``face_centroids``); any track is then the candidate whose face it is nearest, if it clears
SFace's same-person line (``name_tracks``). Designs (masks, helmets, droids) are never named by
face: there are no lips to read. ``pick_sighted`` fuses the result with the voice pick.

Needs ``uv run --extra speakers`` (torch, python_speech_features) and the Light-ASD weights
(``pretrain_AVA_CVPR.model`` from github.com/Junhua-Liao/Light-ASD) at ``LOSSY_ASD_MODEL``; face
models from ``LOSSY_FACE_MODELS`` as in ``faces``.
"""
from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from typing import TYPE_CHECKING, Iterable, Mapping, Sequence

import numpy as np

import manifest

if TYPE_CHECKING:
    from speaker_voices import Pick

SIGHT_FILE = "visual_tracks.npz"
FPS = 25                  # Light-ASD's frame rate
MIN_FACE_H = 24           # px at the source size; smaller faces carry no readable mouth
MIN_TRACK_FRAMES = 10     # 0.4 s: shorter tracks are not scored
IOU_LINK = 0.3            # a box continues a track if it overlaps the track's last box this much
MAX_GAP = 3               # frames a track may go undetected and still continue
CROP_SCALE = 0.40         # Light-ASD's crop padding around the box
SFACE_SAME = 0.363        # SFace's published cosine line for "same person"
MIN_FACE_SEEDS = 2        # a name gets a face only from at least this many seed tracks


# --------------------------------------------------------------------------- tracks (pure)

@dataclass(frozen=True, eq=False)
class FaceTrack:
    """One face followed through one shot during one dialog line."""

    line: int            # dialog line index
    shot: int            # shots.json index of the shot it sits in
    frames: int          # 25 fps frames it spans
    height: float        # median box height, px at the source size
    score: float         # mean Light-ASD score over its frames; > 0 reads as speaking
    emb: np.ndarray      # unit SFace embedding (mean of its frames)


def iou(a: Sequence[float], b: Sequence[float]) -> float:
    """Intersection over union of two (x, y, w, h) boxes."""
    ax2, ay2, bx2, by2 = a[0] + a[2], a[1] + a[3], b[0] + b[2], b[1] + b[3]
    iw = max(0.0, min(ax2, bx2) - max(a[0], b[0]))
    ih = max(0.0, min(ay2, by2) - max(a[1], b[1]))
    inter = iw * ih
    union = a[2] * a[3] + b[2] * b[3] - inter
    return inter / union if union > 0 else 0.0


def link_boxes(per_frame: Sequence[Sequence[tuple]], segment: Sequence[int],
               iou_link: float = IOU_LINK, max_gap: int = MAX_GAP) -> list[list[tuple[int, int]]]:
    """Greedy frame-to-frame tracking. ``per_frame[k]`` lists frame k's boxes (x, y, w, h, ...);
    ``segment[k]`` is the shot frame k sits in: a track never crosses a change of segment.
    Returns tracks as lists of (frame, box index), each box in at most one track."""
    live: list[list[tuple[int, int]]] = []
    done: list[list[tuple[int, int]]] = []
    for k, boxes in enumerate(per_frame):
        still = []
        for t in live:
            f = t[-1][0]
            if segment[f] != segment[k] or k - f > max_gap + 1:
                done.append(t)
            else:
                still.append(t)
        live = still
        pairs = sorted(((iou(per_frame[t[-1][0]][t[-1][1]], box), ti, bi)
                        for ti, t in enumerate(live) for bi, box in enumerate(boxes)), reverse=True)
        used_t, used_b = set(), set()
        for o, ti, bi in pairs:
            if o < iou_link or ti in used_t or bi in used_b:
                continue
            live[ti].append((k, bi))
            used_t.add(ti)
            used_b.add(bi)
        live += [[(k, bi)] for bi in range(len(boxes)) if bi not in used_b]
    return done + live


def save_tracks(out_dir: str, tracks: Sequence[FaceTrack], model: str, lines_done: Iterable[int]) -> str:
    path = os.path.join(out_dir, SIGHT_FILE)
    emb = np.array([t.emb for t in tracks], dtype=np.float32).reshape(len(tracks), -1)
    np.savez_compressed(path + ".tmp.npz", model=model, fps=FPS,
                        line=np.array([t.line for t in tracks], dtype=np.int32),
                        shot=np.array([t.shot for t in tracks], dtype=np.int32),
                        frames=np.array([t.frames for t in tracks], dtype=np.int32),
                        height=np.array([t.height for t in tracks], dtype=np.float32),
                        score=np.array([t.score for t in tracks], dtype=np.float32),
                        emb=emb, lines_done=np.array(sorted(set(lines_done)), dtype=np.int32))
    os.replace(path + ".tmp.npz", path)
    return path


def load_tracks(out_dir: str) -> tuple[list[FaceTrack], set[int]]:
    """(tracks, lines processed). A processed line with no track had no scorable face."""
    z = np.load(os.path.join(out_dir, SIGHT_FILE))
    tracks = [
        FaceTrack(int(line_id), int(s), int(f), float(h), float(sc), e)
        for line_id, s, f, h, sc, e in zip(
            z["line"], z["shot"], z["frames"], z["height"], z["score"], z["emb"]
        )
    ]
    return tracks, {int(i) for i in z["lines_done"]}


# --------------------------------------------------------------------------- names (pure)

def face_seeds(tracks: Sequence[FaceTrack], cast: Mapping[int, list[str]], designs: frozenset[str]) -> dict[int, str]:
    """Track id -> name, for tracks that are the only face of their line in their shot, in a shot
    whose cast list names exactly one person (designs do not count and are never seeded)."""
    per: dict[tuple[int, int], list[int]] = {}
    for i, t in enumerate(tracks):
        per.setdefault((t.line, t.shot), []).append(i)
    seeds = {}
    for (_, shot), ids in per.items():
        people = [n for n in cast.get(shot, []) if n not in designs]
        if len(ids) == 1 and len(people) == 1:
            seeds[ids[0]] = people[0]
    return seeds


def face_centroids(tracks: Sequence[FaceTrack], seeds: Mapping[int, str],
                   min_seeds: int = MIN_FACE_SEEDS) -> dict[str, np.ndarray]:
    """One unit face per seeded name with at least ``min_seeds`` seed tracks."""
    by: dict[str, list[np.ndarray]] = {}
    for i, name in seeds.items():
        by.setdefault(name, []).append(tracks[i].emb)
    out = {}
    for name, es in by.items():
        if len(es) >= min_seeds:
            c = np.mean(es, axis=0)
            out[name] = c / np.linalg.norm(c)
    return out


def name_tracks(tracks: Sequence[FaceTrack], candidates: Mapping[int, list[str]],
                faces: Mapping[str, np.ndarray], same: float = SFACE_SAME) -> dict[int, str]:
    """Track id -> the line's candidate whose face it is nearest, if at least ``same``."""
    out = {}
    for i, t in enumerate(tracks):
        sims = [(float(t.emb @ faces[c]), c) for c in candidates.get(t.line, []) if c in faces]
        if sims:
            s, c = max(sims)
            if s >= same:
                out[i] = c
    return out


def line_sight(tracks: Sequence[FaceTrack], names: Mapping[int, str]) -> dict[int, dict[str, float]]:
    """Line -> {name: its most-speaking track's score}, over named tracks only."""
    out: dict[int, dict[str, float]] = {}
    for i, name in names.items():
        t = tracks[i]
        seen = out.setdefault(t.line, {})
        seen[name] = max(seen.get(name, -np.inf), t.score)
    return out


# --------------------------------------------------------------------------- fusion (pure)

SEEN_SPEAKING = "sight: seen speaking"
SEEN_SILENT = "sight: pick seen silent, next voice"


@dataclass(frozen=True)
class FusionRule:
    """How a line's sight changes its voice pick.

    ``speak_at``: a named candidate whose track scores above this replaces the pick (None: off).
    ``protect_seeds``: a seed (a certain line) is never replaced.
    ``silent_at``: a pick whose own track scores below ``-silent_at`` moves to the next candidate
    in the voice's order that is not also seen silent (None: off)."""

    speak_at: float | None = 0.0
    protect_seeds: bool = True
    silent_at: float | None = None

    @property
    def label(self) -> str:
        return (f"speak>{self.speak_at}" if self.speak_at is not None else "speak off") + \
            (", seeds kept" if self.protect_seeds else ", seeds too") + \
            (f", silent<-{self.silent_at}" if self.silent_at is not None else "")


def pick_sighted(character: str | None, is_seed: bool, sight: Mapping[str, float], cands: Sequence[str],
                 voice_order: Sequence[str], rule: FusionRule) -> tuple[str | None, str | None]:
    """(name, basis) for one line; basis None means the pick stands. Only candidates move it."""
    if is_seed and rule.protect_seeds:
        return character, None
    seen = {n: s for n, s in sight.items() if n in cands}
    if rule.speak_at is not None:
        speaking = [(s, n) for n, s in seen.items() if s > rule.speak_at]
        if speaking:
            best = max(speaking)[1]
            return (best, SEEN_SPEAKING) if best != character else (character, None)
    if rule.silent_at is not None and character in seen and seen[character] < -rule.silent_at:
        for n in voice_order:
            if n != character and n in cands and not (n in seen and seen[n] < -rule.silent_at):
                return n, SEEN_SILENT
    return character, None


def line_sights(tracks: Sequence[FaceTrack], characters: Sequence[dict],
                candidates: Mapping[int, list[str]]) -> tuple[dict[int, dict[str, float]], dict]:
    """Every line's {name: score} from its tracks, names seeded from the cast lists. Also returns
    counts for speakers.json."""
    cast: dict[int, list[str]] = {}
    for c in characters:
        for s in c.get("shots", []):
            cast.setdefault(s, []).append(c["name"])
    designs = frozenset(c["name"] for c in characters if manifest.is_design(c))
    seeds = face_seeds(tracks, cast, designs)
    faces = face_centroids(tracks, seeds)
    names = name_tracks(tracks, candidates, faces)
    sight = line_sight(tracks, names)
    info = {"tracks": len(tracks), "face_seeds": len(seeds), "named_tracks": len(names),
            "faces": {n: sum(1 for v in seeds.values() if v == n) for n in sorted(faces)},
            "lines_seen": len(sight)}
    return sight, info


def fuse(picks: Mapping[int, "Pick"], sight: Mapping[int, Mapping[str, float]],
         candidates: Mapping[int, list[str]], voice_order: Mapping[int, list[str]],
         rule: FusionRule) -> dict[int, "Pick"]:
    """``pick_sighted`` over every line; a seed is the pick whose basis is ``speaker_voices.SEED``."""
    from speaker_voices import SEED, Pick

    out = {}
    for i, p in picks.items():
        name, basis = pick_sighted(p.character, p.basis == SEED, sight.get(i, {}), candidates.get(i, []),
                                   voice_order.get(i, []), rule)
        out[i] = p if basis is None else Pick(name, basis)
    return out


def voice_orders(vecs: Mapping[int, np.ndarray], candidates: Mapping[int, list[str]],
                 cents: Mapping, silent: frozenset[str] = frozenset()) -> dict[int, list[str]]:
    """Each line's candidates a pick may move to, nearest seeded voice first
    (``speaker_voices.seeded_scores``), then the ones with no voice in candidate order. Silent
    designs (droids, creatures: ``voice_casting.silent_designs``) are left out, as everywhere in
    ``speaker_voices``: a pick never moves onto a character that never speaks."""
    from speaker_voices import seeded_scores

    out = {}
    for i, cands in candidates.items():
        ok = [c for c in cands if c not in silent]
        ranked = [c for _, c in seeded_scores(vecs[i], ok, cents)] if i in vecs else []
        out[i] = ranked + [c for c in ok if c not in ranked]
    return out


# the rule `voices --sight` applies: the best on window 1 (task 0025, sight_check.py), chosen
# without the 35 reliable labels. On those 35 it scores 21 right / 10 swaps against 26 / 5 without
# sight (research 0050, task 0025 addendum): --sight is off by default and not recommended.
DEFAULT_RULE = FusionRule(speak_at=None, protect_seeds=True, silent_at=0.5)


# --------------------------------------------------------------------------- Light-ASD (torch)

def _light_asd():
    """Light-ASD's network (Junhua-Liao/Light-ASD, MIT License, Copyright (c) 2023 Liao Junhua),
    rewritten from its model/*.py and loss.py with the same parameter names so its weights load."""
    import torch
    import torch.nn as nn

    def bn2(c):
        return nn.BatchNorm2d(c, momentum=0.01, eps=0.001)

    def bn3(c):
        return nn.BatchNorm3d(c, momentum=0.01, eps=0.001)

    class AudioBlock(nn.Module):
        def __init__(self, i, o):
            super().__init__()
            self.relu = nn.ReLU()
            self.m_3, self.bn_m_3 = nn.Conv2d(i, o, (3, 1), padding=(1, 0), bias=False), bn2(o)
            self.t_3, self.bn_t_3 = nn.Conv2d(o, o, (1, 3), padding=(0, 1), bias=False), bn2(o)
            self.m_5, self.bn_m_5 = nn.Conv2d(i, o, (5, 1), padding=(2, 0), bias=False), bn2(o)
            self.t_5, self.bn_t_5 = nn.Conv2d(o, o, (1, 5), padding=(0, 2), bias=False), bn2(o)
            self.last, self.bn_last = nn.Conv2d(o, o, (1, 1), bias=False), bn2(o)

        def forward(self, x):
            a = self.relu(self.bn_t_3(self.t_3(self.relu(self.bn_m_3(self.m_3(x))))))
            b = self.relu(self.bn_t_5(self.t_5(self.relu(self.bn_m_5(self.m_5(x))))))
            return self.relu(self.bn_last(self.last(a + b)))

    class VisualBlock(nn.Module):
        def __init__(self, i, o, down=False):
            super().__init__()
            st = (1, 2, 2) if down else (1, 1, 1)
            self.relu = nn.ReLU()
            self.s_3, self.bn_s_3 = nn.Conv3d(i, o, (1, 3, 3), stride=st, padding=(0, 1, 1), bias=False), bn3(o)
            self.t_3, self.bn_t_3 = nn.Conv3d(o, o, (3, 1, 1), padding=(1, 0, 0), bias=False), bn3(o)
            self.s_5, self.bn_s_5 = nn.Conv3d(i, o, (1, 5, 5), stride=st, padding=(0, 2, 2), bias=False), bn3(o)
            self.t_5, self.bn_t_5 = nn.Conv3d(o, o, (5, 1, 1), padding=(2, 0, 0), bias=False), bn3(o)
            self.last, self.bn_last = nn.Conv3d(o, o, (1, 1, 1), bias=False), bn3(o)

        def forward(self, x):
            a = self.relu(self.bn_t_3(self.t_3(self.relu(self.bn_s_3(self.s_3(x))))))
            b = self.relu(self.bn_t_5(self.t_5(self.relu(self.bn_s_5(self.s_5(x))))))
            return self.relu(self.bn_last(self.last(a + b)))

    class VisualEncoder(nn.Module):
        def __init__(self):
            super().__init__()
            self.block1 = VisualBlock(1, 32, down=True)
            self.pool1 = nn.MaxPool3d((1, 3, 3), stride=(1, 2, 2), padding=(0, 1, 1))
            self.block2 = VisualBlock(32, 64)
            self.pool2 = nn.MaxPool3d((1, 3, 3), stride=(1, 2, 2), padding=(0, 1, 1))
            self.block3 = VisualBlock(64, 128)
            self.maxpool = nn.AdaptiveMaxPool2d((1, 1))

        def forward(self, x):
            x = self.block3(self.pool2(self.block2(self.pool1(self.block1(x)))))
            x = x.transpose(1, 2)
            b, t, c, w, h = x.shape
            return self.maxpool(x.reshape(b * t, c, w, h)).view(b, t, c)

    class AudioEncoder(nn.Module):
        def __init__(self):
            super().__init__()
            self.block1 = AudioBlock(1, 32)
            self.pool1 = nn.MaxPool3d((1, 1, 3), stride=(1, 1, 2), padding=(0, 0, 1))
            self.block2 = AudioBlock(32, 64)
            self.pool2 = nn.MaxPool3d((1, 1, 3), stride=(1, 1, 2), padding=(0, 0, 1))
            self.block3 = AudioBlock(64, 128)

        def forward(self, x):
            x = self.block3(self.pool2(self.block2(self.pool1(self.block1(x)))))
            return torch.mean(x, dim=2, keepdim=True).squeeze(2).transpose(1, 2)

    class BGRU(nn.Module):
        def __init__(self, c):
            super().__init__()
            self.gru_forward = nn.GRU(c, c, num_layers=1, batch_first=True)
            self.gru_backward = nn.GRU(c, c, num_layers=1, batch_first=True)
            self.gelu = nn.GELU()

        def forward(self, x):
            x = self.gelu(self.gru_forward(x)[0])
            x = torch.flip(self.gru_backward(torch.flip(x, dims=[1]))[0], dims=[1])
            return self.gelu(x)

    class Net(nn.Module):
        def __init__(self):
            super().__init__()
            self.visualEncoder, self.audioEncoder, self.GRU = VisualEncoder(), AudioEncoder(), BGRU(128)

    class Head(nn.Module):
        def __init__(self):
            super().__init__()
            self.FC = nn.Linear(128, 2)

    class LightASD(nn.Module):
        def __init__(self):
            super().__init__()
            self.model, self.lossAV = Net(), Head()

        @torch.no_grad()
        def forward(self, mfcc, faces):
            """mfcc [1, 4T, 13], faces [1, T, 112, 112] uint8 -> speaking score per frame [T]."""
            a = self.model.audioEncoder(mfcc.unsqueeze(1).transpose(2, 3))
            v = faces.view(faces.shape[0], 1, *faces.shape[1:])
            v = self.model.visualEncoder((v / 255 - 0.4161) / 0.1688)
            x = self.model.GRU(a + v).reshape(-1, 128)
            return self.lossAV.FC(x)[:, 1]

    return LightASD


def load_asd(path: str | None = None):
    import torch

    path = path or os.environ.get("LOSSY_ASD_MODEL", "")
    if not os.path.isfile(path):
        raise SystemExit("Light-ASD weights not found: set LOSSY_ASD_MODEL to pretrain_AVA_CVPR.model "
                         "(github.com/Junhua-Liao/Light-ASD, weight/).")
    net = _light_asd()()
    state = torch.load(path, map_location="cpu", weights_only=True)
    state = {k.replace("module.", ""): v for k, v in state.items() if not k.startswith("lossV.")}
    missing, unexpected = net.load_state_dict(state, strict=False)
    if missing or unexpected:
        raise SystemExit(f"Light-ASD weights do not fit: missing {missing[:5]}, unexpected {unexpected[:5]}")
    return net.eval()


def asd_frame_scores(net, mfcc: np.ndarray, faces: np.ndarray, durations: Sequence[int] = (1, 2, 3)) -> np.ndarray:
    """Per-frame speaking scores for one track, averaged over chunkings as in Light-ASD's demo."""
    import torch

    length = min((mfcc.shape[0] - mfcc.shape[0] % 4) / 100, faces.shape[0] / FPS)
    mfcc, faces = mfcc[:int(round(length * 100))], faces[:int(round(length * FPS))]
    runs = []
    for d in durations:
        out: list[float] = []
        for i in range(int(np.ceil(length / d))):
            a = mfcc[i * d * 100:(i + 1) * d * 100]
            v = faces[i * d * FPS:(i + 1) * d * FPS]
            n = min(len(a) // 4, len(v))
            if n == 0:
                continue
            s = net(torch.FloatTensor(a[:n * 4]).unsqueeze(0), torch.FloatTensor(v[:n]).unsqueeze(0))
            out.extend(s.numpy().tolist())
        runs.append(out[:faces.shape[0]])
    n = min(len(r) for r in runs)
    return np.mean([r[:n] for r in runs], axis=0) if n else np.zeros(0)


def face_crops(frames: Sequence[np.ndarray], boxes: Sequence[Sequence[float]]) -> np.ndarray:
    """Light-ASD's crop: the box widened by CROP_SCALE (smoothed centre and size), 224 px, gray,
    centre 112 px. Returns [T, 112, 112] uint8."""
    import cv2
    from scipy.signal import medfilt

    b = np.array([bx[:4] for bx in boxes], dtype=np.float64)
    k = min(13, len(b) - (1 - len(b) % 2))
    s = np.maximum(b[:, 2], b[:, 3]) / 2
    x, y = b[:, 0] + b[:, 2] / 2, b[:, 1] + b[:, 3] / 2
    if k >= 3:
        s, x, y = medfilt(s, k), medfilt(x, k), medfilt(y, k)
    out = []
    for img, bs, mx, my in zip(frames, s, x, y):
        pad = int(bs * (1 + 2 * CROP_SCALE))
        im = np.pad(img, ((pad, pad), (pad, pad), (0, 0)), "constant", constant_values=110)
        my, mx = my + pad, mx + pad
        face = im[int(my - bs):int(my + bs * (1 + 2 * CROP_SCALE)),
                  int(mx - bs * (1 + CROP_SCALE)):int(mx + bs * (1 + CROP_SCALE))]
        g = cv2.cvtColor(cv2.resize(face, (224, 224)), cv2.COLOR_BGR2GRAY)
        out.append(g[56:168, 56:168])
    return np.array(out, dtype=np.uint8)


# --------------------------------------------------------------------------- I/O

def read_frames(video: str, a: float, b: float, size: tuple[int, int]) -> list[np.ndarray]:
    """BGR frames at 25 fps from a to b seconds."""
    w, h = size
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{a:.3f}", "-i", video, "-t", f"{b - a:.3f}",
                          "-vf", f"fps={FPS}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                         capture_output=True, check=True).stdout
    n = len(raw) // (w * h * 3)
    return [np.frombuffer(raw, np.uint8, w * h * 3, k * w * h * 3).reshape(h, w, 3) for k in range(n)]


def video_size(video: str) -> tuple[int, int]:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height", "-of", "csv=p=0", video], capture_output=True, text=True, check=True)
    w, h = out.stdout.strip().split(",")[:2]
    return int(w), int(h)


def parse_lines(spec: str | None, n: int) -> list[int]:
    """'797-824,959-986' -> line indices (None: every line)."""
    if not spec:
        return list(range(n))
    out: list[int] = []
    for part in spec.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return [i for i in out if 0 <= i < n]


def run_sight(args) -> None:
    """encode.py sight: face tracks, Light-ASD scores and SFace embeddings per dialog line."""
    import wave

    import cv2
    import python_speech_features

    import encode
    import faces as faces_mod

    out_dir = args.output_dir
    shots, dialog = manifest.load_shots(out_dir)
    lines = parse_lines(getattr(args, "lines", None), len(dialog))
    tracks: list[FaceTrack] = []
    done: set[int] = set()
    if os.path.exists(os.path.join(out_dir, SIGHT_FILE)) and not getattr(args, "fresh", False):
        tracks, done = load_tracks(out_dir)
    todo = [i for i in lines if i not in done]
    print(f"Sight: {len(done)} lines done, {len(todo)} to do", flush=True)
    if not todo:
        return
    net = load_asd()
    finder = faces_mod.FaceIdentity.from_env()
    finder.preflight()
    size = video_size(args.video)
    wav_path = encode.extract_audio(args.video, out_dir)
    crops_dir = getattr(args, "crops", None)
    if crops_dir:
        os.makedirs(crops_dir, exist_ok=True)
    starts = np.array([s["start_s"] for s in shots])
    with wave.open(wav_path, "rb") as wav:
        rate = wav.getframerate()
        for n, i in enumerate(todo):
            a, b = float(dialog[i]["start_s"]), float(dialog[i]["end_s"])
            frames = read_frames(args.video, a, b, size) if b - a >= MIN_TRACK_FRAMES / FPS else []
            found = [finder.find(f, min_h=MIN_FACE_H) for f in frames]
            seg = [int(np.searchsorted(starts, a + k / FPS, side="right")) - 1 for k in range(len(frames))]
            for t in link_boxes([[fc.box for fc in fs] for fs in found], seg):
                if len(t) < MIN_TRACK_FRAMES:
                    continue
                f0, f1 = t[0][0], t[-1][0]
                by_frame = dict(t)
                # fill gaps with the last seen box so the crop sequence stays at 25 fps
                seq, last = [], None
                for k in range(f0, f1 + 1):
                    last = found[k][by_frame[k]] if k in by_frame else last
                    seq.append((k, last))
                crops = face_crops([frames[k] for k, _ in seq], [fc.box for _, fc in seq])
                wav.setpos(int((a + f0 / FPS) * rate))
                audio = np.frombuffer(wav.readframes(int((f1 + 1 - f0) / FPS * rate)), dtype=np.int16)
                mfcc = python_speech_features.mfcc(audio, rate, numcep=13, winlen=0.025, winstep=0.010)
                sc = asd_frame_scores(net, mfcc, crops)
                if not len(sc):
                    continue
                embs = np.mean([found[k][bi].emb for k, bi in t], axis=0)
                track = FaceTrack(i, shots[seg[f0]]["index"], f1 - f0 + 1,
                                  float(np.median([found[k][bi].height for k, bi in t])),
                                  float(np.mean(sc)), embs / np.linalg.norm(embs))
                if crops_dir:
                    k, bi = t[len(t) // 2]
                    x, y, w, h = found[k][bi].box
                    m = h // 3
                    crop = frames[k][max(y - m, 0):y + h + m, max(x - m, 0):x + w + m]
                    with manifest.writing(os.path.join(crops_dir, f"{i:04d}_{len(tracks)}.png")) as part:
                        cv2.imwrite(part, cv2.resize(crop, (128, int(128 * crop.shape[0] / max(crop.shape[1], 1)))))
                tracks.append(track)
            done.add(i)
            if n % 50 == 0 or n == len(todo) - 1:
                save_tracks(out_dir, tracks, "light-asd pretrain_AVA_CVPR", done)
                print(f"  {n + 1}/{len(todo)} lines, {len(tracks)} tracks", flush=True)
    save_tracks(out_dir, tracks, "light-asd pretrain_AVA_CVPR", done)
