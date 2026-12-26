---
id: 0064-decode-stitch-resume-bug-hunt
type: note
purpose: "What could waste the full run's money or put wrong content in the film: 14 bugs fixed, 3 suspected leads proven and fixed, 5 still suspected, and what to do before the run."
scope: ["research", "decode", "stitch", "speech", "resume", "capped-run", "full-run"]
tags: ["research", "bugs", "decode", "stitch", "resume", "spend-cap", "full-run"]
related:
  - "tasks/0029-decode-stitch-resume-bug-hunt/plan.md"
  - "tasks/0031-close-three-resume-bugs/plan.md"
  - "research/0048-sw4-dress-rehearsal/README.md"
  - "research/0047-pipeline-review-long-run/README.md"
  - "research/architecture-review-2026-12/research.md"
  - "design/adr/0010-ephemeral-pod-ownership-leases.md"
---

# Bug hunt before the full run: decode, stitching and resume

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task `7e00581c`. **$0**: no pod, no paid call, no key read. The run dir, its schedule and the launch
page were not touched. All media in the tests is made up (grey frames, sine tones).

## Answer

**On a machine with Linux's usual limit of 1,024 open files, the full run could not have been stitched: mixing the
film's 1,413 speech lines opens them all at once.** It would have failed after the picture was encoded, hours in.
The 0048 rehearsal had only 920 lines, so it could not show this. That is fixed, along with ten other bugs. Three more
were proven here and left open; they were fixed on 26 Dec, with three of the suspected leads (see below).

Budgie's own open-file limit was not checked (its files were off limits).

## Before the full run, do these

1. **Land this and pull main on budgie.** Part A of the launch page (0048) already runs `git pull --ff-only`.
2. **Start from a run dir with nothing rendered in it**: no `clips/`, `speech/`, `audio/`, `adjusted/`,
   `keyframes/` or `*_progress*.json` from an earlier encode. Decode now sets such
   clips aside instead of using them, but a clean dir leaves nothing to check.
3. **Point the launch page at the encode you will really use.** It and `check_ready.py` still pin v7: the run
   dir, `FINGERPRINT`, the shot, clip and line counts.
4. **Once rendering starts, leave the encode files alone**: `shots.json`, `characters.json`, `costumes.json`.
   A relaunch now stops and lists every finished shot they change. `voice_map.json` is safe to change: rerun `--speech`.
5. **Relaunch with the same command**, `--costume-file` included, for the same reason.
6. **Read the `Keyframes: N shots fall back to text` line** in the log, printed before the first clip. If the
   reasons include `keyframe_failed`, some shots lost their character's face to a draw that failed twice. The line
   gives a count, not the shot numbers. If the count is high, stop and relaunch: drawn frames are kept, and
   shots with no clip yet are tried again.
7. **If a relaunch says another process is already running this pass, wait.** The old decode is stopping its pod.
8. **If the stitch says shots have no clip, run decode again.** `--allow-missing` makes the film with holes, and is
   only for shots that can never be made (decode's exit 7).

## Fixed

Worst first. Each test is in `tests/test_bug_hunt_0029.py` and failed on main (`ec3e203`) before the fix.

| # | What went wrong on main | Now | Test |
|---|---|---|---|
| 1 | The speech mix opened every line at once. 1,413 lines fail at 1,024 open files: "Too many open files" | Mixed in batches of 100. 1,413 lines over 7,484 s: 63 s, right length | `test_more_speech_lines_than_the_open_file_limit_still_mix` |
| 2 | `capped_run` killed outright (out of memory, `kill -9`): decode kept renting with no cap | Decode sees its supervisor is gone within 10 s and stops itself and its pod | `test_a_decode_does_not_outlive_the_supervisor_that_caps_it` |
| 3 | Two decodes of one run dir both paid for the same shots and overwrote each other's progress | The second is refused. The lock clears itself if its holder dies | `test_a_second_decode_of_the_same_run_dir_is_refused` |
| 4 | A shot with no clip, or a split shot missing a part, was stitched over: the next shot was slowed to cover it, exit 0 | The stitch stops before any encoding and names the shots (`--allow-missing` overrides) | `test_a_shot_with_no_clip_stops_the_stitch_unless_allowed`, `test_a_split_shot_missing_one_part_stops_the_stitch` |
| 5 | **P10**: finished lines kept the old voice after a recast, a new speaker or changed words. If the new one failed, the old voice stayed in | Each line records its voice and words, and is made again when either changes | `test_a_recast_voice_replaces_the_finished_lines_it_changes_and_no_others`, `test_a_line_given_to_another_speaker_is_spoken_in_that_ones_voice`, `test_a_finished_line_whose_words_changed_is_spoken_again`, `test_an_old_voice_is_not_left_marked_done_when_the_new_one_cannot_be_made`, `test_a_speech_file_nothing_vouches_for_is_not_adopted` |
| 6 | A clip cut off while being written was taken as finished on resume | Written beside its final name, then renamed | `test_a_clip_cut_off_while_it_was_being_written_is_not_adopted` |
| 7 | A finished shot whose clip was gone was skipped for good, exit 0 | Rendered again | `test_a_finished_shot_whose_clip_is_gone_is_rendered_again` |
| 8 | The stitch used clips or speech recorded for another encode | Refused | `test_clips_or_speech_of_another_encode_are_not_put_in_the_film` |
| 9 | A pass's first run never recorded which encode it was for, so the check that stops a mix-up had nothing to compare | Recorded from the first save | `test_a_first_runs_progress_is_refused_for_another_encode` |
| 10 | A stitch stopped half way left cut-off files. The next stitch crashed on them, or used half a shot's sound | Written beside, then renamed | `test_a_stitch_stopped_half_way_can_be_run_again`, `test_half_extracted_sound_is_not_taken_for_the_whole_of_it` |
| 11 | If the last step (adding sound) failed, the result was a silent film with exit 0 | An error. The silent picture is kept | `test_a_film_that_could_not_be_given_its_sound_is_not_a_success` |

Side effects of these fixes:

- `pipeline.py --start-index/--limit` now passes the same range to the stitch. Without that, fix 4 would refuse
  every partial run (`tests/test_pipeline.py::...::test_the_stitch_covers_the_shots_decode_was_asked_for`).
- Speech made before this change has no recorded voice. It is kept, with a warning that says how many lines and what
  to delete if the voices have changed since.
- `test_lines_mixed_in_batches_land_where_one_mix_puts_them` compares the batched mix with one big mix. It
  guards fix 1, so it passes on main too.

## Fixed on 26 Dec 2026 (task 0031, Steady `e99ca29d`)

The three bugs first left open here, and three of the leads below. $0, fakes only. Tests: the three named here in
`tests/test_bug_hunt_0029.py`, no longer marked as failing, and `tests/test_resume_0031.py`.

| # | What went wrong | Now | Test |
|---|---|---|---|
| 12 | A finished clip was kept when its description, prompt, costume or cast changed | Each finished shot records three hashes: prompt, settings, cast. A resume lists the shots that differ and stops until `--changed-shots render` or `keep` | `test_a_finished_clip_is_rendered_again_when_its_shot_description_changed` |
| 13 | Clips on disk with no progress file were taken for this encode's | `NNNN.made_from.json` beside each clip holds the encode fingerprint and the hashes. No match: moved to `set_aside/` and rendered. A clip finished just before a crash matches and is kept. Generated sound gets the fingerprint check too | `test_clips_left_by_an_earlier_encode_are_not_adopted` |
| 14 | One failed keyframe draw sent the shot to text for the rest of the launch | Tried once more after all the other draws | `test_one_failed_keyframe_draw_does_not_lose_the_characters_face` |
| Lead 2 | **Held.** A look-alike sheet rejected on the first launch passed on a relaunch | A new sheet is compared with every sheet on disk of the film's characters, not only those in the shots left | `test_a_look_alike_sheet_stays_rejected_when_only_its_shots_are_left` |
| Lead 3 | **Held.** The pod that replaced a dead one never got the start image, so every retry on it failed. Worse: if the pod had died between two clips, the next shot lost its face and was rendered from text | The images a clip needs are copied to the new pod before the retry | `test_a_pod_replaced_mid_clip_gets_the_start_image_again`, `test_a_pod_that_died_between_clips_does_not_cost_the_shot_its_face` |
| Lead 6 | **Held.** `--dry-run` counted another encode's shots as done | The dry run and the real run share one resume check, so it refuses, lists and counts the same | `test_a_dry_run_refuses_what_the_real_run_refuses` |

Choices worth knowing:

- **The bug 12 test changed.** It asked for changed shots to be rendered at once. That pays twice without asking, so it
  now checks that the run stops, and renders with the flag.
- **The record beside a clip is written before the render, not after.** A crash then leaves either no clip or one whose
  record is true.
- **The second draw stays inside both limits.** It uses the same generator, so the same spend cap, and counts towards
  "3 pod failures in a row". One exception: it cannot end a launch that drew nothing. Otherwise two shots that can
  never be drawn would stop every relaunch.
- **More than 20 changed shots on RunPod need `capped_run`**, like any long render.
- **The hashes do not cover the model files.** Only a code change alters those.

### What a resumed run now prints

From the real CLI over a made-up 2,070-shot film with a fake pod. The check takes under a second.

Three descriptions changed. The run stops with exit 1 before anything is rented, and so does `--dry-run`:

```
3 finished shot(s) were made from something else than this run would use:
    prompt: 3 shot(s) [7, 8, 900]
Error: nothing was rendered. Add --changed-shots render to render them again (paid), or --changed-shots keep to leave them as they are and render only the rest.
```

Under `capped_run` it is relaunched until `--retries` runs out, at $0, and then gives up with exit 4. Add the flag to the
decode command. It is safe to repeat: with `render`, a shot already made again is not made a third time.

Shots finished before this change:

```
Warning: 2070 finished shot(s) do not record what they were made from and are kept as they are: [0, 1, 2, ...] .... If the encode files or the flags changed since, delete a shot's clip to have it rendered again.
```

Clips that nothing says are this encode's:

```
12 unfinished shot(s) had clips that nothing says are this encode's; moved to <run dir>/clips/<strategy>/set_aside: [...]
```

A clip that finished just before a crash is counted in `already done`, with no message.

**Pinned, so not changed:** `manifest.encode_fingerprint`, `check_ready.py` with its constants, and every file in the
run dir. Changing the fingerprint's recipe would make every existing progress file look like another encode's.
New keys in progress files are safe: no reader rejects them and the fingerprint does not cover them.

## Suspected

From reading only. No test, so treat these as leads.

1. **`check_ready.py` misses two hazards**: leftover clips (now set aside by decode), and a decode running without `capped_run`
   (it only looks for `capped_run`). Pinned, so not changed. Item 2 above covers the first, fix 3 the second.
2. A look-alike character sheet may pass on a relaunch. **Proven and fixed**, above.
3. A pod replaced in the middle of a clip loses the uploaded start image. **Proven and fixed**, above.
4. **Speech longer than its subtitle slot runs over the next line.** Nothing shortens or moves it.
5. **`--speech` has no spend cap.** One full pass costs about $2.70, so the most a mistake wastes is small.
6. `--dry-run` does not check the progress file's encode. **Proven and fixed**, above.
7. **Two runs on one machine share temp file names** for start images. Only matters with different films at once.
8. **The A/B runner takes no lock**, unlike the other passes since fix 3.
9. **One failed copy of a keyframe to a live pod still sends that shot to text.** Only a dead pod is handled. Seen
   while fixing lead 3.
10. **Three or more shots that can never be drawn stop every launch** ("3 pod failures in a row"), as before this fix.

## Checked and fine

**Sound does not drift from the picture.** 60 made-up clips whose sound outlasted their picture, some split in parts:
the worst cut was 0.104 s off, the last 0.013 s off, and the film 0.08 s longer than its 181 s source.
A 60-clip test cannot rule out slow drift over 2,070, but 0048's full-length stitch also ended within 0.02 s.

## Limits

- No real render, pod or fal call was made. The pod and supervisor behaviour was tested with fakes and real local processes.
- Timings are from a busy Mac (load about 50 on 18 cores), not budgie.
