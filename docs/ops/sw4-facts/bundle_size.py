"""Decoder-input bundle size of a run dir, against its source film. $0, no model calls, no network.

    uv run python docs/ops/sw4-facts/bundle_size.py RUN_DIR --source media/star_wars_iv.mp4

Method is research 0050's measure.py (a): the decoder's input files, tarred in name order with
mtime 0, then xz -9e (python lzma preset 9|EXTREME). 0050 got 458,072 B for v3 with the same file
list. The file list, shot count and style line are read from the run dir; ffprobe supplies the
source's duration and size. Prints JSON; prints a table with --table.
"""
import argparse
import io
import json
import lzma
import os
import subprocess
import tarfile

FILES = ["shots.json", "characters.json", "speakers.json", "voice_map.json", "costumes.json"]
EXTREME = 9 | lzma.PRESET_EXTREME


def xz(b: bytes) -> int:
    return len(lzma.compress(b, preset=EXTREME))


def bundle(run: str) -> dict:
    blobs = {}
    for f in FILES:
        p = os.path.join(run, f)
        if os.path.exists(p):
            with open(p, "rb") as fh:
                blobs[f] = fh.read()
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for name in sorted(blobs):
            info = tarfile.TarInfo(name)
            info.size, info.mtime = len(blobs[name]), 0
            tar.addfile(info, io.BytesIO(blobs[name]))
    return {"files": {f: {"raw": len(b), "xz": xz(b)} for f, b in sorted(blobs.items())},
            "missing": [f for f in FILES if f not in blobs],
            "raw_total": sum(len(b) for b in blobs.values()), "xz_tar_total": xz(buf.getvalue())}


def probe(path: str) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration,size",
                          "-of", "json", path], capture_output=True, text=True, check=True).stdout
    fmt = json.loads(out)["format"]
    return {"duration_s": float(fmt["duration"]), "size_bytes": int(fmt["size"])}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--source", required=True)
    ap.add_argument("--table", action="store_true")
    a = ap.parse_args()
    b, s = bundle(a.run), probe(a.source)
    with open(os.path.join(a.run, "shots.json")) as fh:
        shots = json.load(fh)["shots"]
    r = {"run": os.path.basename(os.path.abspath(a.run)), "shots": len(shots), "bundle": b, "source": s,
         "ratio_source_size_to_xz": round(s["size_bytes"] / b["xz_tar_total"], 1),
         "xz_bytes_per_source_minute": round(b["xz_tar_total"] / (s["duration_s"] / 60)),
         "xz_bytes_per_shot": round(b["xz_tar_total"] / len(shots), 1)}
    if not a.table:
        print(json.dumps(r, indent=2))
        return
    print(f"run {r['run']}: {r['shots']} shots; missing files: {b['missing'] or 'none'}")
    print("| file | raw B | xz -9e B |\n|---|---:|---:|")
    for f, v in b["files"].items():
        print(f"| {f} | {v['raw']:,} | {v['xz']:,} |")
    print(f"| **tar of all** | {b['raw_total']:,} | **{b['xz_tar_total']:,}** |")
    print(f"source: {s['duration_s']/60:.1f} min, {s['size_bytes']:,} B; ratio {r['ratio_source_size_to_xz']}:1; "
          f"{r['xz_bytes_per_source_minute']:,} B per source minute; {r['xz_bytes_per_shot']} B per shot")


if __name__ == "__main__":
    main()
