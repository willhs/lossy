---
id: findings-0030
type: note
purpose: "Ranked mutation-testing results across decode.py, encode.py, encode_stages.py, and strategies_video.py (192 deliberate breaks, 74 baseline survivors, 68 newly killed, 1 real bug)."
tags: ["testing", "mutation-testing", "decode", "encode", "reliability"]
related: ["./task.md", "./plan.md"]
created: "2026-12-27"
updated: "2026-12-27"
---

# 0030: Encode and Decode Mutation-Testing Findings

## Summary

- **Deliberate single-change breaks tried:** 192 (0 errors; target source files never modified on disk)
- **Baseline (existing test suite):** 118 killed (61.5%), **74 survived** (38.5%)
- **After adding `tests/test_mutation_guards.py`:** **186 / 192 killed (96.9%)** — 68 of 74 survivors now fail their guard test, including **100% of `wasted_money` (17/17)**, **100% of `resume_bug` (4/4)**, and **100% of `lost_shot` (13/13)** survivors.
- **Real bugs found:** 1 (documented below with suggested fix and `@pytest.mark.xfail(strict=True)` test).

| File | Breaks Tried | Baseline Killed | Baseline Survived | Killed After New Tests |
|---|---:|---:|---:|---:|
| `decode.py` | 44 | 32 | 12 | 44/44 |
| `encode.py` | 44 | 33 | 11 | 44/44 |
| `encode_stages.py` | 38 | 18 | 20 | 34/38 |
| `strategies_video.py` | 66 | 35 | 31 | 64/66 |

## Real Bugs Found

### 1. `decode.py:508-512` (`run_ab_manifest`): adopting an on-disk clip leaves its key in `progress["failed"]`

- **Behaviour:** When an A/B manifest job previously failed (so its key is in `progress["failed"]`) and a subsequent run finds its clip file already on disk at `decode.py:508`, `run_ab_manifest` appends the key to `progress["completed"]` and `continue`s without removing it from `progress["failed"]` (unlike the fresh-generation path at `decode.py:522`). At the end of the run (`decode.py:531`), `if progress["failed"]: sys.exit(1)` still exits non-zero even though every job completed.
- **Failing test:** `tests/test_mutation_guards.py::TestDecodeMutationGuards::test_run_ab_manifest_adopting_on_disk_clip_clears_failed` (`@pytest.mark.xfail(strict=True)`).
- **Suggested fix:** Add `progress["failed"] = [k for k in progress["failed"] if k != key]` inside the `if os.path.exists(os.path.join(clips_dir, clip_name)):` branch at `decode.py:508-512`.

## Ranked Survivors (74 Baseline Survivors)

### Tier 1: Wasted Money (unbounded retries, pod churn, missing spend/preflight guards) (17)

| ID | Location | Function | Break / Long-Run Impact | Status After New Tests |
|---|---|---|---|---|
| `DEC-18` | `decode.py:391` | `run_decode` | Skips strategy.mark_clean_exit(), breaking --keep-pod lifecycle bookkeeping. | KILLED (`test_run_decode_calls_finish_audio_and_mark_clean_exit`) |
| `DEC-28` | `decode.py:634` | `run_audio` | Does not break on MAX_CONSECUTIVE_FAILURES in run_audio. | KILLED (`test_run_audio_retries_once_on_empty_result_and_stops_on_consecutive_failures`) |
| `DEC-36` | `decode.py:846` | `_alive` | Treats a dead supervisor PID (ProcessLookupError) as alive, so pod keeps billing uncapped. | KILLED (`test_alive_returns_false_on_process_lookup_error`) |
| `DEC-37` | `decode.py:888` | `_finished_shots` | Counts lost clips as finished when computing remaining clips for supervisor gate and dry run. | KILLED (`test_finished_shots_excludes_lost_clips`) |
| `ENC-19` | `encode.py:1018` | `generate_prompts` | Never stops after >50 errors in generate_prompts. | KILLED (`test_generate_prompts_retries_429_saves_every_10_and_aborts_after_50_errors`) |
| `ENC-36` | `encode.py:1992` | `_cast_retrying` | Retries GeminiRefused 3 times with 30s/60s sleeps instead of immediately splitting the batch. | KILLED (`test_cast_retrying_raises_refused_immediately_without_retrying`) |
| `STG-01` | `encode_stages.py:73` | `_ask` | Retries Refused 3 times with 20s/40s backoff instead of raising immediately for halving. | KILLED (`test_ask_raises_refused_immediately_and_retries_transient_errors`) |
| `STG-31` | `encode_stages.py:676` | `people_of` | Includes design characters (droids, troopers) in costume reads. | KILLED (`test_people_of_excludes_design_characters`) |
| `STG-34` | `encode_stages.py:725` | `run_costumes` | Runs paid costumes stage even when identity stage has not written design flags. | KILLED (`test_run_costumes_requires_design_flags_and_ignores_invisible_people`) |
| `STR-20` | `strategies_video.py:574` | `RunPodWanStrategy._ensure_pod` | Ignores _setup_done and re-runs pod setup before every single clip. | KILLED (`test_ensure_pod_is_noop_when_setup_already_done`) |
| `STR-21` | `strategies_video.py:624` | `RunPodWanStrategy._setup_audio` | Enables concurrent audio on <24GB GPUs, causing OOM crashes mid-render. | KILLED (`test_setup_audio_disables_below_24gb_vram`) |
| `STR-50` | `strategies_video.py:760` | `RunPodWanStrategy._queue_pending_audio` | Skips filter_speech_from_sound for pipelined audio, generating garbled speech-as-ambience. | KILLED (`test_queue_pending_audio_filters_speech_only_descriptions`) |
| `STR-24` | `strategies_video.py:957` | `RunPodWanStrategy._generate_one_clip` | Drops CLIP_WEDGE_STRIKES limit, allowing one bad prompt to churn through unlimited pods. | KILLED (`test_generate_one_clip_caps_wedge_strikes_forgets_pod_and_reprovisions`) |
| `STR-25` | `strategies_video.py:963` | `RunPodWanStrategy._generate_one_clip` | Does not forget wedged pod when giving up on a clip, leaving it billing. | KILLED (`test_generate_one_clip_caps_wedge_strikes_forgets_pod_and_reprovisions`) |
| `STR-31` | `strategies_video.py:1095` | `RunPodWanStrategy._attempt_one_clip` | Skips free_vram() after clip generation, risking VRAM fragmentation/OOM over 2069 shots. | KILLED (`test_attempt_one_clip_frees_vram_and_falls_back_to_raw_on_ffmpeg_failure`) |
| `STR-56` | `strategies_video.py:1465` | `RunPodLtx2Strategy._install_custom_nodes` | Re-clones and pip-installs ComfyUI-LTXVideo even when already installed on the pod. | KILLED (`test_ltx2_install_custom_nodes_skips_when_already_installed`) |
| `STR-40` | `strategies_video.py:2010` | `RunPodLtx25KeyframeStrategy.__init__` | Allows conflicting end_frame + anchor_end flags to pass init and break on pod. | KILLED (`test_keyframe_strategy_guards_conflicting_flags_split_end_frame_and_upload_errors`) |

### Tier 2: Wrong Shot Kept as Good (corrupted prompts, costumes, identity, partial clips) (36)

| ID | Location | Function | Break / Long-Run Impact | Status After New Tests |
|---|---|---|---|---|
| `DEC-02` | `decode.py:130` | `generate_portraits` | Saves HTTP error page bytes as portrait PNG instead of raising. | KILLED (`test_generate_portraits_does_not_save_on_http_error`) |
| `DEC-25` | `decode.py:585` | `run_audio` | Reads 'sound' instead of 'music' for music strategies. | KILLED (`test_run_audio_uses_music_field_for_music_strategy`) |
| `DEC-44` | `decode.py:1070` | `main` | Passes ElevenLabs voice 'Roger' to Kokoro instead of Kokoro's default 'af_heart'. | KILLED (`test_main_kokoro_uses_af_heart_default_when_voice_is_roger`) |
| `ENC-11` | `encode.py:773` | `generate_temporal_segments` | Returns partial segments instead of [] when one segment call fails. | KILLED (`test_generate_temporal_segments_stops_immediately_on_error`) |
| `ENC-33` | `encode.py:1893` | `run_cast` | Fails open when >50% of shots have no keyframes, wiping their cast to empty. | KILLED (`test_run_cast_refuses_when_most_shots_lack_keyframes`) |
| `ENC-34` | `encode.py:1929` | `run_cast` | Overwrites characters.pre_cast.json on every cast re-run, corrupting identity's stage-3 baseline. | KILLED (`test_run_cast_does_not_overwrite_existing_pre_cast_baseline`) |
| `STG-07` | `encode_stages.py:163` | `registry_names` | Adds 1-2 letter words (like 'of', 'in') to strip set when splitting display names. | Open (lower priority) |
| `STG-08` | `encode_stages.py:222` | `identity_shots` | Includes contested shots in normal tiers, letting another character's frames corrupt identity. | KILLED (`test_identity_shots_excludes_contested_when_free_exists_and_prefers_solo`) |
| `STG-09` | `encode_stages.py:232` | `identity_shots` | Ignores solo-shot preference when selecting identity frames. | KILLED (`test_identity_shots_excludes_contested_when_free_exists_and_prefers_solo`) |
| `STG-13` | `encode_stages.py:337` | `_drop_caricature` | Leaves 'an' before consonant after stripping caricature word ('an nose'). | Open (lower priority) |
| `STG-16` | `encode_stages.py:371` | `twin_blocks` | Requires > TWIN_RUNS instead of >= TWIN_RUNS, missing exact-threshold twin blocks. | Open (lower priority) |
| `STG-18` | `encode_stages.py:391` | `identity_block` | Runs clean_person_block on design characters, stripping armour/helmets from droids and troopers. | KILLED (`test_identity_block_preserves_design_costume_words`) |
| `STG-22` | `encode_stages.py:479` | `run_identity` | Treats exact 50/50 covered votes as design instead of requiring strict majority (>). | KILLED (`test_run_identity_tie_vote_is_person_and_cleans_flags`) |
| `STG-24` | `encode_stages.py:525` | `run_identity` | Keeps stale design flag on characters whose frames were all refused (no_frames). | KILLED (`test_run_identity_tie_vote_is_person_and_cleans_flags`) |
| `STG-25` | `encode_stages.py:533` | `run_identity` | Leaves legacy keep_name on characters after identity sets design, overriding design=False. | KILLED (`test_run_identity_tie_vote_is_person_and_cleans_flags`) |
| `STG-32` | `encode_stages.py:689` | `per_shot_lines` | Accepts malformed costume lines that do not start with 'He wears'/'She wears'. | KILLED (`test_per_shot_lines_rejects_bad_prefix_and_does_not_merge_across_gap`) |
| `STG-33` | `encode_stages.py:711` | `per_shot_lines` | Merges non-adjacent shots with identical costumes across a gap, dressing intermediate shots wrongly. | KILLED (`test_per_shot_lines_rejects_bad_prefix_and_does_not_merge_across_gap`) |
| `STG-35` | `encode_stages.py:800` | `run_costumes` | Records outfits for characters the model marked visible=False. | KILLED (`test_run_costumes_requires_design_flags_and_ignores_invisible_people`) |
| `STG-38` | `encode_stages.py:867` | `run_style` | Does not skip opening titles and closing credits when sampling frames for style_prefix. | KILLED (`test_run_style_skips_opening_and_closing_margin`) |
| `STR-11` | `strategies_video.py:277` | `ReplicateWanStrategy.generate` | Drops seed parameter on Replicate calls, making renders non-reproducible. | Open (lower priority) |
| `STR-13` | `strategies_video.py:378` | `FalSeedanceStrategy.generate` | Uses identical seed for every split part instead of seed + part_idx. | KILLED (`test_fal_seedance_varies_seed_and_returns_empty_on_partial_failure`) |
| `STR-14` | `strategies_video.py:399` | `FalSeedanceStrategy.generate` | Returns partial results instead of [] when a split part fails, marking a truncated shot complete. | KILLED (`test_fal_seedance_varies_seed_and_returns_empty_on_partial_failure`) |
| `STR-17` | `strategies_video.py:542` | `RunPodWanStrategy._trim_seam_frames` | Trims head of part 0 (shot's true start) when SEAM_TRIM_HEAD > 0. | Open (lower priority) |
| `STR-47` | `strategies_video.py:699` | `RunPodWanStrategy._generate_audio_ssh` | Downloads stale/missing remote audio even when mmaudio_standalone.py exited non-zero. | KILLED (`test_generate_audio_ssh_handles_errors_and_escapes_quotes`) |
| `STR-48` | `strategies_video.py:705` | `RunPodWanStrategy._generate_audio_ssh` | Writes empty FLAC file when SSH binary download fails. | KILLED (`test_generate_audio_ssh_handles_errors_and_escapes_quotes`) |
| `STR-32` | `strategies_video.py:1106` | `RunPodWanStrategy._part_prompt` | Always uses segment 0 for every split part instead of advancing through temporal_segments. | KILLED (`test_part_prompt_advances_temporal_segments_and_generate_fails_whole_shot_on_part_error`) |
| `STR-33` | `strategies_video.py:1150` | `RunPodWanStrategy.generate` | Returns partial clips instead of [] when a split part fails, marking a truncated shot complete. | KILLED (`test_part_prompt_advances_temporal_segments_and_generate_fails_whole_shot_on_part_error`) |
| `STR-35` | `strategies_video.py:1332` | `RunPodWan22Strategy._build_workflow` | Drops start_image LoadImage wiring in Wan 2.2 TI2V workflow. | KILLED (`test_wan22_workflow_wires_start_image_for_chaining`) |
| `STR-66` | `strategies_video.py:2085` | `RunPodLtx25KeyframeStrategy._editor_prompt` | Drops strip_frame_shape on design-character text passed to keyframe editor. | KILLED (`test_keyframe_strategy_guards_conflicting_flags_split_end_frame_and_upload_errors`) |
| `STR-42` | `strategies_video.py:2100` | `RunPodLtx25KeyframeStrategy._takes_end_frame` | Pins a single end frame onto every part of a multi-part split shot. | KILLED (`test_keyframe_strategy_guards_conflicting_flags_split_end_frame_and_upload_errors`) |
| `STR-59` | `strategies_video.py:2107` | `RunPodLtx25KeyframeStrategy._end_job` | Skips strip_character_names on end-frame editor prompt, leaking personal names. | KILLED (`test_keyframe_strategy_guards_conflicting_flags_split_end_frame_and_upload_errors`) |
| `STR-61` | `strategies_video.py:2178` | `RunPodLtx25KeyframeStrategy._upload_reference_sheet` | Silently returns None instead of raising when reference sheet upload fails. | KILLED (`test_keyframe_strategy_guards_conflicting_flags_split_end_frame_and_upload_errors`) |
| `STR-44` | `strategies_video.py:2201` | `RunPodLtx25KeyframeStrategy._first_part_start_image` | Silently degrades to unguided clip when ingredients=True and keyframe upload fails. | KILLED (`test_keyframe_strategy_guards_conflicting_flags_split_end_frame_and_upload_errors`) |
| `STR-62` | `strategies_video.py:2324` | `RunPodVaceStrategy._upload_portraits` | Records portraits as uploaded even when scp_to failed, causing VACE LoadImage errors. | KILLED (`test_vace_portrait_upload_failure_lookup_and_workflow_routing`) |
| `STR-64` | `strategies_video.py:2443` | `RunPodVaceStrategy._build_clip_workflow` | Always uses plain T2V workflow even when VACE reference_image is provided. | KILLED (`test_vace_portrait_upload_failure_lookup_and_workflow_routing`) |
| `STR-63` | `strategies_video.py:2454` | `RunPodVaceStrategy._first_part_start_image` | Always returns None for VACE portrait lookup, silently disabling reference conditioning. | KILLED (`test_vace_portrait_upload_failure_lookup_and_workflow_routing`) |

### Tier 3: Resume Redoes or Skips Work (4)

| ID | Location | Function | Break / Long-Run Impact | Status After New Tests |
|---|---|---|---|---|
| `DEC-22` | `decode.py:496` | `run_ab_manifest` | Ignores completed A/B jobs in progress file and re-renders paid clips. | KILLED (`test_run_ab_manifest_skips_already_completed_jobs`) |
| `DEC-24` | `decode.py:581` | `run_audio` | Ignores skipped_set on resume, re-processing skipped shots. | KILLED (`test_run_audio_skips_previously_skipped_shots_on_resume`) |
| `ENC-20` | `encode.py:992` | `generate_prompts` | Drops incremental save_shots every 10 shots, losing all progress on crash. | KILLED (`test_generate_prompts_retries_429_saves_every_10_and_aborts_after_50_errors`) |
| `STG-03` | `encode_stages.py:100` | `input_key` | Drops length framing in input_key, allowing concatenation collisions ('ab','c' == 'a','bc'). | KILLED (`test_input_key_length_framing_prevents_boundary_collisions`) |

### Tier 4: Lost Shot (dropped retries, missing files not re-queued, truncated splits) (13)

| ID | Location | Function | Break / Long-Run Impact | Status After New Tests |
|---|---|---|---|---|
| `DEC-17` | `decode.py:365` | `run_decode` | Skips strategy.finish_audio(), dropping the final shot's pipelined audio. | KILLED (`test_run_decode_calls_finish_audio_and_mark_clean_exit`) |
| `DEC-27` | `decode.py:622` | `run_audio` | Drops the 10s retry when audio generation returns empty. | KILLED (`test_run_audio_retries_once_on_empty_result_and_stops_on_consecutive_failures`) |
| `DEC-32` | `decode.py:740` | `run_speech` | Does not forget speech lines whose audio file disappeared from disk. | KILLED (`test_run_speech_regenerates_completed_line_whose_file_is_missing`) |
| `ENC-13` | `encode.py:814` | `_retry_without_poisoned_frame` | Refuses to retry when a shot has 2 keyframes (requires >=3). | KILLED (`test_retry_without_poisoned_frame_works_with_two_images`) |
| `ENC-15` | `encode.py:853` | `_describe_shot` | Drops _retry_without_poisoned_frame fallback on empty Gemini response, losing blocked shots. | KILLED (`test_describe_shot_uses_poisoned_frame_fallback_and_generates_segments`) |
| `ENC-18` | `encode.py:999` | `generate_prompts` | Drops 429/RESOURCE_EXHAUSTED rate-limit retry, permanently losing rate-limited shots. | KILLED (`test_generate_prompts_retries_429_saves_every_10_and_aborts_after_50_errors`) |
| `STG-02` | `encode_stages.py:63` | `_ask` | Drops retry on transient API/JSON errors in _ask. | KILLED (`test_ask_raises_refused_immediately_and_retries_transient_errors`) |
| `STR-01` | `strategies_video.py:66` | `GenerationStrategy.expected_part_count` | Always reports 1 expected part, causing resume to adopt truncated multi-part shots. | KILLED (`test_expected_part_count_uses_target_durations_for_long_shots`) |
| `STR-49` | `strategies_video.py:689` | `RunPodWanStrategy._generate_audio_ssh` | Drops single-quote escaping on sound prompt passed to SSH shell, breaking quotes in sound descriptions. | KILLED (`test_generate_audio_ssh_handles_errors_and_escapes_quotes`) |
| `STR-53` | `strategies_video.py:903` | `RunPodWanStrategy._upload_start_frame` | Uploads even when _extract_last_frame returned False. | KILLED (`test_upload_image_and_start_frame_return_none_on_failure`) |
| `STR-22` | `strategies_video.py:928` | `RunPodWanStrategy._upload_image` | Returns remote filename even when scp_to failed with non-zero returncode, causing ComfyUI LoadImage crash. | KILLED (`test_upload_image_and_start_frame_return_none_on_failure`) |
| `STR-27` | `strategies_video.py:977` | `RunPodWanStrategy._generate_one_clip` | Skips _reprovision_if_pod_gone, retrying a dead pod until failure. | KILLED (`test_generate_one_clip_caps_wedge_strikes_forgets_pod_and_reprovisions`) |
| `STR-54` | `strategies_video.py:1085` | `RunPodWanStrategy._attempt_one_clip` | Does not fall back to raw_path when ffmpeg re-encode fails, losing a valid generated clip. | KILLED (`test_attempt_one_clip_frees_vram_and_falls_back_to_raw_on_ffmpeg_failure`) |

### Tier 5: Encode Data Corruption / Edge Cases (4)

| ID | Location | Function | Break / Long-Run Impact | Status After New Tests |
|---|---|---|---|---|
| `ENC-10` | `encode.py:414` | `aggregate_shot_audio` | Includes zero-score noise labels by dropping > 0.01 threshold. | KILLED (`test_aggregate_shot_audio_filters_near_zero_labels`) |
| `ENC-16` | `encode.py:884` | `_describe_shot` | Skips temporal_segments for long shots. | KILLED (`test_describe_shot_uses_poisoned_frame_fallback_and_generates_segments`) |
| `STG-06` | `encode_stages.py:131` | `spread` | Picks from start of each bin instead of center, biasing samples early. | Open (lower priority) |
| `STG-29` | `encode_stages.py:612` | `_cosine` | Divides by zero on shots with empty setting text. | KILLED (`test_cosine_handles_empty_vectors_without_zero_division`) |
