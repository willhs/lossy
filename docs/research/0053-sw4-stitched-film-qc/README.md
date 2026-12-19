---
id: 0053-sw4-stitched-film-qc
type: note
purpose: "A $0 ffmpeg-only QC report for the stitched SW4 film, rehearsed at full length on placeholder clips with planted defects, and the three stitch audio bugs the rehearsal found."
scope: ["research", "qc", "stitch", "audio", "full-run"]
tags: ["research", "qc", "ffmpeg", "star-wars", "full-run", "stitch"]
related:
  - "research/0048-sw4-dress-rehearsal/README.md"
---

# QC report for the stitched film (20 Dec 2026)

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task `d0e4d1c2`. **$0**: no pod, no paid model, no film footage.

## Answer

> **The SW4 film, stitched as the launch page says, would have no dialogue.** Fix `stitch.py`
> (task `0ab61b64`) or run the remux step on the launch page. See "Stitch bugs" below.

`qc_report.py` reports a stitched film against its run dir, one finding per line with its shot
number. On a full-length placeholder film every planted defect is reported at its shot, and the
clean film reports none.

```bash
uv run python docs/research/0053-sw4-stitched-film-qc/qc_report.py RUN_DIR
```

It writes `RUN_DIR/qc/`: `report.md`, `findings.json` and `contact_NN.jpg` (each shot's middle
frame, 100 to a page, flagged shots labelled in red). It exits 0 whatever it finds: a static or
dark shot is listed for a person to look at, not failed.

| Finding | How it is found |
|---|---|
| `missing_clip`, `short_clip`, `unreadable_clip` | the files `stitch.py` would use, against `shots.json`; short is more than 0.3 s under |
| `black`, `frozen` | `blackdetect` (0.5 s or more), `freezedetect` (1 s or more, -60 dB) on the film |
| `silent` | `silencedetect` (1 s or more below -60 dB); gaps in the track count as silence |
| `speech_no_clip` | a dialog line with no file in `speech/` |
| `audio_gaps`, `no_audio`, `film_length` | the track holds less sound than the film lasts; no track; length off by over 0.5 s |
| loudness, true peak | `ebur128`, numbers only. The policy is task `f636eec5`'s |

Some silences are made by the stitch (it pads audio around a missing clip, a short clip, or a
split shot's joins). The report says so on the line.

## Rehearsal

`rehearse.py` makes two run dirs on one timeline the size of SW4 (2,070 shots, 7,484 s, 1,298
dialog lines): `testsrc2` clips at 1280x704 with a tone, in the lengths the LTX-2.5 strategy
would ask for. It stitches both with the real `decode.py --stitch --audio-strategy native`, runs
the report, and exits 1 unless the clean film is empty and each planted defect is at its shot.

```bash
uv run python docs/research/0053-sw4-stitched-film-qc/rehearse.py /tmp/qc-rehearsal        # full length
uv run python docs/research/0053-sw4-stitched-film-qc/rehearse.py /tmp/qc-leak --shots 40 --seconds 144 --lines 25 --leak
```

Run it on a machine with ffmpeg 6.1.1 (budgie). On 7.1.1 split shots lose sound (bug 3), so the
clean film is not clean there.

### Full length, on budgie

7,484.04 s of film, ffmpeg 6.1.1, 6 cores, `nice 15`, both films stitched at once. **[observed]**

| | Clean film | Planted film |
|---|---|---|
| Findings | **0** | 8: the 5 planted defects and the missing speech line, each at its shot, plus 2 labelled stitch silences (around the missing and the short clip) |
| Report wall time | **6 min 4 s** (clips and speech 32 s, film detectors 222 s, contact sheets 110 s) | 6 min 21 s |
| Stitch wall time | 3 h 16 min | 3 h 16 min |

The stitch is far longer than 0048's 92 min. About 1 h 45 min of it is the speech mix, one
single-threaded ffmpeg over 1,296 inputs (0048 had 920 clips). That is longer than a Bash
background task may live (2 h), so the run job must detach the stitch too.

Two limits on what "clean" means here. The made-up timeline has no shot over 9.5 s and its first
clip is trimmed, because SW4's longer shots and copied first clip trigger the bugs below, and
those are real defects the report should list.

## Stitch bugs

All three are in `stitch.py`, which this task did not change.

| # | What | Where seen | Effect on SW4 |
|---|---|---|---|
| 1 | A clip within 1/24 s of its shot is copied, sound and all. If it is the **first** clip, the concat keeps an audio stream and the final mux (no `-map`) takes it instead of the mix | ffmpeg 6.1.1 and 7.1.1 | **Shot 0 (28.779 s, six parts) is copied: no speech in the film** |
| 2 | Split-shot audio is crossfaded 0.5 s per join, the picture is not, so the sound ends early | both | up to 2.5 s of silence at the end of shot 0, unless speech covers it |
| 3 | The same `acrossfade` returns about 1 s of audio, a different length each run | 7.1.1 only (not budgie) | none on budgie |

Bug 1 was run on budgie with SW4's first two shot lengths and placeholder clips: the speech tone
is at -15.5 dB in `combined_audio_native.wav` and -64 dB in the film. After the remux below it
is at -15.4 dB in the film. **[observed]** That real LTX clips also come out within 1/24 s is
**[inferred]** from their frame counts.

0048's full-length stitch did not catch bug 1 because every placeholder clip was 0.1 s longer
than its shot, so all were trimmed. It checked length and clip count, not sound.

## Files

- [`qc_report.py`](qc_report.py): the report. Python stdlib, `manifest.py`, ffmpeg and ffprobe
  (with `drawtext` for the sheet labels).
- [`rehearse.py`](rehearse.py): the rehearsal and the `--leak` reproduction.
- `tests/test_qc_report.py`: a 10 s film with each defect.
