"""encode.py voice-embed: one speaker embedding per subtitle line, on this machine, $0 (task 0022).

An open speaker-verification model (SpeechBrain ECAPA-TDNN trained on VoxCeleb, Apache-2.0) turns
each line's audio (the line's own span, no padding, so a neighbour's voice is not mixed in) into a
unit vector. ``speaker_voices`` then reads "same speaker" from measured distances (``turn_links``,
``neighbour_votes``) instead of a model's yes/no. Lines shorter than ``MIN_LINE_S`` get no vector.
Lines of at least ``HALVES_MIN_S`` also get one vector per half: same speaker by construction,
which calibrates the "different speaker" cut without labels.

Needs the optional extra: ``uv run --extra speakers python encode.py voice-embed OUT --video FILM``.
The model weights are downloaded from Hugging Face on first use into ``LOSSY_SPEAKER_MODEL_DIR``.
"""

from __future__ import annotations

import os
import wave

import numpy as np

import manifest
import speaker_voices

MODEL_ID = "speechbrain/spkrec-ecapa-voxceleb"
MIN_LINE_S = 0.5
HALVES_MIN_S = 3.0


def line_spans(dialog: list[dict]) -> tuple[dict[int, tuple[float, float]], dict[int, tuple[float, float]]]:
    """(spans to embed per line, the halfway point's two spans for long lines): pure, testable."""
    whole, long = {}, {}
    for i, line in enumerate(dialog):
        a, b = float(line["start_s"]), float(line["end_s"])
        if b - a >= MIN_LINE_S:
            whole[i] = (a, b)
        if b - a >= HALVES_MIN_S:
            long[i] = (a, (a + b) / 2)
    return whole, long


def _read(wav: wave.Wave_read, a: float, b: float) -> np.ndarray:
    rate = wav.getframerate()
    wav.setpos(max(int(a * rate), 0))
    raw = wav.readframes(max(int((b - a) * rate), 0))
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def _unit(v: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(v))
    return v / n if n else v


def run_voice_embed(args) -> None:
    import encode
    import torch
    from speechbrain.inference.speaker import EncoderClassifier

    out_dir = args.output_dir
    _, dialog = manifest.load_shots(out_dir)
    wav_path = encode.extract_audio(args.video, out_dir)
    savedir = os.environ.get("LOSSY_SPEAKER_MODEL_DIR", os.path.expanduser("~/.cache/lossy/ecapa"))
    model = EncoderClassifier.from_hparams(MODEL_ID, savedir=savedir, run_opts={"device": "cpu"})

    def embed(x: np.ndarray) -> np.ndarray:
        with torch.no_grad():
            return _unit(model.encode_batch(torch.from_numpy(x)[None]).squeeze().cpu().numpy())

    whole, long = line_spans(dialog)
    vecs: dict[int, np.ndarray] = {}
    halves: list[tuple[np.ndarray, np.ndarray]] = []
    with wave.open(wav_path, "rb") as wav:
        if (wav.getnchannels(), wav.getsampwidth()) != (1, 2):
            raise SystemExit(f"{wav_path}: expected mono 16-bit audio (encode.extract_audio)")
        for n, (i, (a, b)) in enumerate(sorted(whole.items())):
            vecs[i] = embed(_read(wav, a, b))
            if i in long:
                mid = long[i][1]
                halves.append((embed(_read(wav, a, mid)), embed(_read(wav, mid, b))))
            if n % 200 == 0:
                print(f"  {n}/{len(whole)} lines", flush=True)
    path = speaker_voices.save_embeddings(out_dir, MODEL_ID, vecs, halves)
    print(f"{path}: {len(vecs)} of {len(dialog)} lines embedded, {len(halves)} long lines split in halves")
