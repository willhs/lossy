---
id: 0068-full-run-rehearsal-with-stops
type: note
purpose: "The whole SW4 run rehearsed at full length with fakes, stopped in every way and resumed by the launch page: go or no-go for Will, what broke, what was paid for twice, and whether the numbers add up."
scope: ["research", "encode", "decode", "stitch", "capped-run", "full-run", "ops"]
tags: ["research", "rehearsal", "full-run", "resume", "spend-cap", "runbook"]
related:
  - "research/0048-sw4-dress-rehearsal/README.md"
  - "research/0064-decode-stitch-resume-bug-hunt/README.md"
  - "design/adr/0010-ephemeral-pod-ownership-leases.md"
  - "ops/runbook.md"
---

# The full run, rehearsed again with stops

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task `9e623634`, 26 Dec 2026. **$0**: no pod, no model or speech call, no key read. Everything below ran for
real except the outside world, which was made up. Marks: **[observed]** seen in this rehearsal, **[source]** read in
the code, **[not tested]**.

## Go or no-go

**The code and the launch page: GO, once this is landed. The run: waiting on Will only.**

**Ready** [observed]

- Every step of the launch page works at full length: 2,070 shots, 2,687 clips, 1,413 lines. The blocks were run word
  for word; two things around them were not, and are corrected on the page (below).
- The way back from a stop is to **paste the part that stopped again**: A for speech and video, with the same `CAP`
  as last time, B for the stitch, C for the face swap. Two stops of part A need Will: the **cap**, and a **changed
  encode file** (see below).
- The money adds up: `capped_run` said $42.0415, the made-up world's own bill said $42.0415. The cap stopped the run
  at its line, and stayed stopped when relaunched.
- Being stopped is cheap: eight stops cost six clips drawn twice (cents each) and a fresh pod each time (about
  $0.15). No keyframe, sheet or speech line that had been saved was bought again.

**A changed run file stops the run** [observed: `check_ready`'s own file check, one `shots.json` changed]. It pins
`shots.json`, `characters.json`, `costumes.json`, `speakers.json` and `voice_map.json` by checksum, so any change to
one FAILs "cast, prompts and speakers are the launch run's inputs". The rehearsal recovered its changed-shot stop only
because its script re-pinned `check_ready` in the scratch copy first, which a real run may not do.

**A relaunch keeps the first `CAP`** [observed: the real `capped_run` with a made-up balance]. The page's rule, the
smaller of the approved cap and the balance less $2, was written for a first launch. Worked out again with $30 of $52
spent, it gives $20, and `capped_run` stops before launching although $50 is approved. The rehearsal did not catch this:
its script set `CAP=50` again each time ($30 once, to reach the cap on purpose). That is what the page now says to do.

**Not ready until this lands.** Before today, three of these stops could not be got out of by the page, and one took
the spend cap off without a word. Part A pulls main, so landing is enough.

**Not proven here** [not tested]

- Real pods, real pictures and real waiting. The $42 is made-up prices; the forecast is still the money sheet's
  $37-45.
- The stitch and face swap at full picture size (320x176 here). 0048 measured 92 minutes for a full-size stitch.
- Part C on a Mac: it ran here on Linux that said it was one.
- The three encode steps that need local voice and face models (`voices`, `sight`, `voice-embed`). v11 is already
  encoded, so the run does not use them.

**Only Will can do** (unchanged, details on the [launch page](../0048-sw4-dress-rehearsal/README.md#waiting-on-will-26-dec-2026))

1. Say yes to v11 as the encode.
2. Put a 1Password token for lossy on budgie.
3. Approve the $50 RunPod cap. If the run ever ends with exit 3, only Will can raise it.
4. Top up RunPod to $52 and fal to $3, auto-reload off, no other paid RunPod job.
5. Say GO and move job `08db840b`.

And if it happens: decide what to do when a run file has changed and part A refuses it.

## What broke, and is fixed

Each has a test that fails on the old code (`tests/test_full_run_rehearsal_0068.py` unless named).

| # | What happened | What it would have cost | Fix |
|---|---|---|---|
| 1 | The disk was full for 2.5 seconds. The thread that watches the spend died trying to write its log line, and **the render went on with no cap** | Up to the whole balance | `capped_run` carries on when it cannot write a line. The clip loop's own "my supervisor is gone" check had the same fault, fixed too |
| 2 | After a reboot part A always stopped at "pod journal claims left". The page pointed at `pod_journal list`, which clears nothing. The command that clears, `forget`, leaves the pod running | $0.59 an hour until someone looks at the console | New `pod_journal end`, now the first line of part A: it ends the dead run's pod and clears its files |
| 3 | The encode changed under a finished shot. `check_ready` stopped with `rc 1` and no reason, and part A had no place for the choice | A dead end. Outside part A, `capped_run` tried the same refusal seven times | `LOSSY_CHANGED_SHOTS=render` or `keep` reaches both; exit 8 is not relaunched; rows on the page. In part A this helps only when the five pinned files are unchanged and code or flags differ, as after `git pull` [source]. A changed encode file is still a stop for Will |
| 4 | A full disk left half-written files in the pod journal that nothing removed | After `forget`, part A would stop for ever, with `list` saying "no claims" [source] | `pod_journal end` removes them |
| 5 | Encode stage 2 saved every tenth paid description | Up to 9 descriptions bought twice | Saves each one (`tests/test_mutation_guards.py`) |
| 6 | Refused speech lines were answered with "reword via speech_overrides.json", a file `check_ready` refuses and ADR 0011 forbids | A tired person makes the file, and part A stops | The message says the lines stay silent (`tests/test_decode.py`) |

**Wrong in a pinned file, so only reported.** `check_ready.py`: its check for another `capped_run` matches any process
whose command line has that name in it. It stopped this rehearsal because a shell beside it was writing a script that
named it. And when its dry run fails it does not print why. The page covers both. Its file checksums also mean a
changed encode cannot be resumed by part A at all; that is what they are for, so the page says to stop.

## Each stop

The part that stopped was pasted again after each (A with the first `CAP`), with nothing else done unless the last
column says so.

| Stop | What it printed | Paid twice | What a tired person would do |
|---|---|---|---|
| Encode stage 2 killed after 914 calls (old code) | nothing | 12 answers, under a cent (5 above) | Run it again: right |
| Speech killed half way (line 700) | `Killed`, part A exit 1 | 1 line, $0.002 | Paste A: right |
| 3 pods in a row cannot fetch their models | `Retrying on a fresh pod` | 3 boots, $0.44 | Nothing: it recovers |
| 3 images in a row fail | `KeyframePodLost`, `resuming` | 3 images, 1 boot | Nothing: it recovers |
| Pod vanishes in a clip | one error line, then the same clip again on a new pod | part of 1 clip, 1 boot | Nothing |
| `decode` killed in a shot | `command exited 137 ... resuming` | 1 clip, 1 boot | Nothing |
| Everything killed (reboot), 3 times | no `FINAL` line; the pod still up | 0 or 1 clip, 1 boot | Before: `list`, then `forget`, and the pod bills on. Now: paste A |
| Only `capped_run` killed | `The supervisor ... is gone ... stopping` | 0 or 1 clip, 1 boot | Paste A: right |
| Disk full for 3 seconds | nothing useful | 0 or 1 clip | Before: nothing, and no cap (1 above). Now: nothing, and the cap holds |
| Disk full and staying full | `No space left on device`; no `FINAL` line; pod ended | 1 clip, 1 boot | Free space, paste A: right |
| Cap reached | `STOP: spend $29.50 reached the $29.50 stop line`, exit 3 | 1 clip, 1 boot | Paste A: it stops again and rents nothing. The page now says the cap is a total |
| 3 finished shots changed in `shots.json` | `keyframe dry-run ... rc 8` (with the pins re-made) | only those shots, on request | **With the real pins: the file check FAILs, stop for Will.** Recovered here only after re-pinning `check_ready` |
| Stitch killed, then disk full in the stitch | part B exit 137, then exit 1 with `Conversion failed!`; no half-made film left | $0. Retimed clips are kept | Paste B: right |
| Face swap killed | part C exit 137 | $0. 3 of 120 pieces were kept, 117 made | Paste C: right |

A stop inside a long shot draws that shot's finished parts again, because the parts follow one another. The most this
can cost is about $0.05 a stop. Left as it is.

## The numbers

| | Asked for | Got | |
|---|---|---|---|
| Shots | 2,070 | 2,070 | the encoder found every cut of the made-up film |
| Clips | 2,687 | 2,687 different, 2,697 drawn | 6 repeated by stops, 4 by the changed shots |
| Keyframes | 618 | 618 different, 621 drawn | 3 were the images made to fail |
| Speech lines | 1,413 | 1,411 | 2 the made-up provider refused; 1,412 paid (one was being saved when it was killed) |
| RunPod spend | world's bill $42.0415 | `capped_run` $42.0415 | 14 pods, across 8 launches of part A |
| Film length | 7,483.96 s | 7,483.96 s, 187,099 frames | |
| Right shot on screen | 2,070 | 2,070 | read from a number painted on every frame. 765 cuts fall one frame early or late, none more |
| QC report | - | 2 findings | the 2 refused lines |
| Face swap | 995 shots with a person | 995 | same length, same shots |

(The task says 2,069 shots; the encode and `check_ready` say 2,070.)

## How it was done

The real command-line programs ran unchanged, in a sealed home folder with a copy of this repo, against a made-up
world on one local port ([`rehearsal/`](rehearsal/)). A connection to any other machine was refused. The launch blocks
were cut out of the launch page by a script and run as printed.

- **Film:** 2 h 5 min of flat colours with the real run's shape, put through the real encoder with a fake Gemini.
- **World:** RunPod account, pods, ComfyUI and fal in one process that keeps its own bill. A clip is a small grey
  picture with its shot number painted on it.
- **Time:** waits ran a hundred times faster. Pod time was charged, not waited for.
- **Pins:** `check_ready`'s pins can only match the real encode, so they were re-made in the scratch copy. The pinned
  files here are untouched. For the changed-shot stop they were re-made a second time, after `shots.json` was edited, so
  that stop shows the `LOSSY_CHANGED_SHOTS` route through the dry run and not a way past the real pins. The case that
  route serves, unchanged files and changed code, was not tried at full length.
- **Open files:** the last stitch ran under Linux's usual limit of 1,024, which 0064 found it would have failed on.
- **Full disk:** writes under the run folder failed with "no space left" while a flag was set. The real disk was fine.
- **Host:** the job ran on budgie itself. It opened nothing in the real run folders or the real checkout.
- Every stop was tried first on a six-shot film (seconds each), fixed, then tried again at full length. One stop at
  full length (`decode` killed at shot 500) was a harness mistake that killed everything, so it counts as a reboot.

The temp folder went over the task's 5 GB for some minutes (8.7 GB at the peak: three full-length sound tracks of 1.3 GB
each in the stitch). It was cleared then, and deleted at the end.

To run it again (about two hours, 9 GB at the peak): `rehearsal/setup.sh ROOT`, `film.py ROOT/film`, stage 1, `encode.sh`,
then `rehearse.py ROOT world | publish | block 0`, `acts.sh ROOT EVIDENCE`, and `rehearse.py ROOT block B`.

The trail of decisions is in [`decisions.tsv`](decisions.tsv).
