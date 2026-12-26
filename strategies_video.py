"""Video generation strategies for the lossy decoder.

Each strategy wraps a different video generation backend (Replicate, fal.ai,
RunPod self-hosted) behind a common interface. Strategies handle prompt
formatting, duration splitting, and clip download.
"""

import os
import subprocess
import tempfile
import threading
import time

import clip_records
import faces
import manifest
from clip_types import AudioClipResult, ClipResult
from ingredients import SheetPanel, compose_sheet, format_sheet_prompt
from keyframes import (KLEIN_TEXT_ENCODER, KLEIN_UNET, KLEIN_VAE, SHEET_ATTEMPTS, Costumes, DiskCache,
                       FaceEmbedder, Fallback, FalKleinGenerator, KeyframeGenerator, KeyframeJob,
                       KeyframeSetupError, PodKleinGenerator, ShotRoute, end_keyframe_prompt, keyframe_prompt,
                       make_keyframes, make_sheets, plan_route)
from runpod_pod import PinnedModel, check_gated_access
from prompt_format import (_format_prompt_wan, _format_prompt_seedance, format_prompt, identity_and_face,
                           ordinary_words, strip_character_names, strip_frame_shape,
                           vary_prompt_for_part)


class GenerationStrategy:
    """Base class for video generation backends."""

    name: str = "base"

    def generate(
        self,
        prompt: str,
        clips_dir: str,
        shot_index: int,
        target_duration_s: float,
        seed: int | None = None,
        entry: dict | None = None,
    ) -> list[ClipResult]:
        """Generate clip(s) for a shot.

        Returns a list because long shots may be split into multiple clips.
        entry is the full prompt dict (used by RunPod for concurrent audio).
        """
        raise NotImplementedError

    def format_prompt(self, entry: dict) -> str:
        """Format a structured prompt entry for this strategy's model.

        Subclasses override to produce model-optimized prompts.
        """
        return format_prompt(entry)

    def expected_part_count(self, target_duration_s: float) -> int:
        """How many clip files a shot of this duration splits into.

        Resume needs this to tell a finished shot from one that was cut off
        partway through its parts. Strategies that split by a different rule
        override ``_target_durations`` and inherit a correct count from it.
        """
        splitter = getattr(self, "_target_durations", None)
        if splitter is None:
            return 1
        return len(splitter(target_duration_s))

    def made_from(self, entry: dict, seed: int) -> dict[str, str]:
        """What a clip of this shot is made from today, as three hashes (``clip_records``).

        Covers what an encode or a flag can change: every prompt the shot's parts are built
        from, the render settings, and who is in it. Not covered: the model files, which only a
        code change alters.
        """
        segments = entry.get("temporal_segments") or []
        if self.expected_part_count(entry["duration_s"]) == 1:
            segments = []   # only a split shot's parts read them
        return clip_records.made_from(
            prompt=[self.format_prompt(e) for e in [entry, *(dict(entry, description=s) for s in segments)]],
            settings={"duration_s": entry["duration_s"], "seed": seed, **self.render_settings(entry)},
            cast=self.cast_of(entry))

    def render_settings(self, entry: dict) -> dict:
        """The options that change how this shot renders and do not show in its prompt.

        List one only when it is on: an option added later then leaves older records matching.
        """
        return {}

    def cast_of(self, entry: dict) -> list:
        """Everyone the shot map puts in this shot, with what their pictures are drawn from."""
        return []

    def finish_audio(self) -> None:
        """Flush any pipelined audio generation. No-op unless overridden."""
        pass

    def get_audio_results(self) -> tuple[dict[int, list[AudioClipResult]], list[int]]:
        """Return accumulated pipelined audio results and failures. No-op default: none."""
        return {}, []

    def mark_clean_exit(self) -> None:
        """Signal a clean run completion, e.g. for pod-lifecycle bookkeeping. No-op default."""
        pass

    def prepare(self, entries: list[dict]) -> None:
        """Called once by the decode loop, before the first shot, with the shot entries
        that still need generating. No pod exists yet; an override may boot one (the
        keyframe strategy's pod generator does). No-op default; a strategy that must
        make inputs ahead of the video pass overrides it."""
        pass


class CharacterIdentityMixin(GenerationStrategy):
    """Shared character-identity prompt enrichment for RunPod strategies.

    Prepends canonical character descriptions ("Name: description") verbatim
    ahead of the base-formatted prompt for characters present in a shot.
    Identical tokens hold continuity, not more detail — the same string is
    prepended for a character in every shot, never reworded. Subclasses must
    call _init_character_identity() in __init__ and appear before their
    GenerationStrategy base in the MRO so super().format_prompt() reaches it.
    """

    _costumes: Costumes | None = None
    # --describe-left-out: a design character the two-block cap drops still gets the
    # first sentence of its description and the one about its face (research 0066).
    # Off until a render proves it.
    describe_left_out = False

    def _init_character_identity(
        self,
        character_shot_map: dict | None = None,
        characters_data: dict | None = None,
        style_prefix: str | None = None,
        costumes: Costumes | None = None,
    ) -> None:
        self._costumes = costumes
        self._character_shot_map = character_shot_map or {}
        self._characters_by_name = {
            c["name"]: c for c in (characters_data or {}).get("characters", [])
        }
        self.style_prefix = (style_prefix or "").strip()
        # From the shot descriptions (decode._load_characters) and the blocks.
        self._ordinary_words = set((characters_data or {}).get("ordinary_words", ())) | ordinary_words(
            c.get("description", "") for c in self._characters_by_name.values())

    def format_prompt(self, entry: dict) -> str:
        """Prepend the locked verbatim character identity blocks, then base."""
        return self._prepend_identity(entry, super().format_prompt(entry))

    def cast_of(self, entry: dict) -> list:
        known = self._characters_by_name
        return [[name, known.get(name, {}).get("description"), manifest.is_design(known.get(name, {}))]
                for name in sorted(self._character_shot_map.get(entry["index"], []))]

    def _prepend_identity(self, entry: dict, base: str) -> str:
        """Prepend identity blocks to an already-formatted prompt.

        Split out from format_prompt so a strategy whose base prompt does not
        come from its MRO parent (LTX-2 takes plain natural language, not the
        Wan-specific formatting its base class would apply) can still opt into
        identity enrichment.
        """
        identity_parts = []
        shot_idx = entry.get("index")
        if shot_idx is not None:
            cast = self._character_shot_map.get(shot_idx, [])
            names = self._cap_to_most_prominent(cast)
            for name in names:
                char = self._characters_by_name.get(name)
                if char:
                    identity_parts.append(self._identity_block(char, char["description"]))
                    # The scene's costume sentence follows the block of the person
                    # who wears it, which is all that ties it to them (no names).
                    costume = self._costumes and self._costumes.line(shot_idx, name)
                    if costume:
                        identity_parts.append(costume)
            if self.describe_left_out:
                # A creature or robot that is only named gets drawn as a man, and so
                # does its face if only its body is described. Two sentences each at
                # most, not the block: three blocks blend (research 0023).
                for name in cast:
                    char = self._characters_by_name.get(name)
                    if name in names or not char or not manifest.is_design(char):
                        continue
                    if short := identity_and_face(char.get("description") or ""):
                        identity_parts.append(self._identity_block(char, short))

        # The film's style anchor goes first, ahead of the identity blocks: a
        # block full of caricature cues ("very thin, angular, mop of hair")
        # pulled shots toward cartoon, and nothing in the prompt said
        # "live-action" (research 0028). Same string on every shot.
        parts = ([self.style_prefix] if self.style_prefix else []) + identity_parts + [base]
        composed = " ".join(parts) if len(parts) > 1 else base
        # Strip on every path, including shots with no identity block at all.
        # Returning those early leaked a name whenever the describe pass named
        # someone the shot map had not assigned to that shot -- Greedo in 757,
        # Vader in 1977.
        return strip_frame_shape(strip_character_names(composed, self._all_character_names()))

    @staticmethod
    def _identity_block(char: dict, text: str) -> str:
        """``text`` as this character's identity block.

        For a person, the description alone carries the identity. Labelling it with
        the name used to put a character name in front of 88.4% of shots, and naming
        is what lets the model reconstruct from memory rather than from the
        description (research 0021).

        For a design -- Vader, a stormtrooper, an astromech -- the name IS the
        description, and dropping it costs the look for nothing gained. Those keep
        their label.
        """
        if manifest.is_design(char) and char.get("display_name"):
            return f"{char['display_name']}: {text}"
        return text

    def _cap_to_most_prominent(self, names: list, limit: int = 2) -> list:
        """Cap identity blocks to the `limit` most prominent characters in a shot.

        Concatenating three or more verbatim identity blocks blends them --
        the dress rehearsal rendered Luke with C-3PO's gold droid body and a
        human head (research 0023). Affects 196 of 2069 shots (9.5%)
        film-wide. There is no per-shot prominence signal, so total shot
        count across the whole film stands in for it: whoever appears most
        overall is the one the identity block most needs to get right, and
        the shot description still carries whoever else is in frame.
        """
        if len(names) <= limit:
            return names

        def prominence(name: str) -> int:
            char = self._characters_by_name.get(name)
            return len(char.get("shots", [])) if char else 0

        return sorted(names, key=prominence, reverse=True)[:limit]

    def _all_character_names(self) -> set:
        """Names to strip: personal names only, not design names.

        Not every name is contamination. "Luke Skywalker" makes the model
        recall an actor's face, which is exactly what 0021 objects to. But
        "Stormtrooper" is not a person -- it is the most compact description
        that armour has, and no paragraph of prose replaces it. Stripping it
        turned a corridor of stormtroopers into generic soldiers in white,
        even though the prompt still said "Imperial soldiers clad in
        distinctive white armor". One word carried more than the paragraph.

        So a character can opt out via ``keep_name`` in characters.json. That
        is a per-film editorial judgement about which names are designs
        rather than people, so it lives in the data a human curates, not in a
        heuristic this code guesses. Star Wars keeps Vader, C-3PO, R2-D2,
        Chewbacca, Stormtrooper and the Jawas -- the same carve-out 0023 made
        for costume descriptions, for the same reason.

        Since ADR 0011 (no manual tweaks) the carve-out is no longer a hand
        judgement: ``encode.py identity`` writes ``design`` from the frames
        (masked, armoured, mechanical or creature, no bare face), read through
        ``manifest.is_design``, which still honours an old run dir's ``keep_name``.
        """
        names = set()
        for key, char in self._characters_by_name.items():
            if manifest.is_design(char):
                continue
            names.add(key)
            display = char.get("display_name")
            if display:
                names.add(display)
                # Credited names are routinely shortened in descriptions --
                # "Luke Skywalker" written as "Luke", "Han Solo" as "Han".
                # But not a part that is an ordinary word ("Red" of Red Two).
                names.update(part for part in display.split()
                             if len(part) > 2 and part.lower() not in self._ordinary_words)
        return names


class ReplicateWanStrategy(GenerationStrategy):
    """Replicate Wan 2.2 Fast -- fixed ~5.06s clips at $0.05 each."""

    name = "replicate-wan"
    CLIP_DURATION = 81 / 16  # ~5.0625s

    def format_prompt(self, entry: dict) -> str:
        return _format_prompt_wan(entry)

    def generate(
        self,
        prompt: str,
        clips_dir: str,
        shot_index: int,
        target_duration_s: float,
        seed: int | None = None,
        entry: dict | None = None,
    ) -> list[ClipResult]:
        import httpx
        import replicate

        clip_path = manifest.clip_path(clips_dir, shot_index)

        try:
            input_params = {
                "prompt": prompt,
                "num_frames": 81,
                "aspect_ratio": "16:9",
                "frames_per_second": 16,
            }
            if seed is not None:
                input_params["seed"] = seed

            output = replicate.run("wan-video/wan-2.2-t2v-fast", input=input_params)

            if hasattr(output, "url"):
                url = output.url
            elif isinstance(output, str):
                url = output
            else:
                url = str(output)

            resp = httpx.get(url, follow_redirects=True)
            resp.raise_for_status()
            with manifest.writing(clip_path) as part, open(part, "wb") as f:
                f.write(resp.content)

            return [ClipResult(path=clip_path, actual_duration_s=manifest.probe_duration(clip_path), cost=0.05)]

        except Exception as e:
            print(f"  Error generating clip: {e}")
            return []


class FalSeedanceStrategy(GenerationStrategy):
    """fal.ai Seedance 1.0 Pro Fast -- 2-12s duration control at ~$0.10/clip (480p)."""

    name = "fal-seedance"
    MODEL_ID = "fal-ai/bytedance/seedance/v1/pro/fast/text-to-video"
    MIN_DURATION = 2

    def format_prompt(self, entry: dict) -> str:
        return _format_prompt_seedance(entry)
    MAX_DURATION = 12
    COST_PER_SECOND_480P = 0.02  # Approximate: ~$0.10 for 5s at 480p

    def _target_durations(self, target_s: float) -> list[int]:
        """Split target duration into a list of integer durations within 2-12s range.

        Examples:
            3.7s  -> [4]
            11.0s -> [11]
            15.0s -> [12, 3]
            19.0s -> [12, 7]
            25.0s -> [12, 12, 2]  (remainder clamped to min 2)
        """
        rounded = max(self.MIN_DURATION, min(self.MAX_DURATION, round(target_s)))
        if target_s <= self.MAX_DURATION + 0.5:
            return [rounded]

        # Split into MAX_DURATION chunks plus remainder
        parts = []
        remaining = target_s
        while remaining > self.MAX_DURATION:
            parts.append(self.MAX_DURATION)
            remaining -= self.MAX_DURATION
        # Remainder
        remainder = max(self.MIN_DURATION, round(remaining))
        parts.append(remainder)
        return parts

    def generate(
        self,
        prompt: str,
        clips_dir: str,
        shot_index: int,
        target_duration_s: float,
        seed: int | None = None,
        entry: dict | None = None,
    ) -> list[ClipResult]:
        import fal_client
        import httpx

        durations = self._target_durations(target_duration_s)
        results = []

        for part_idx, duration in enumerate(durations):
            # Single clip: 0010.mp4, split clips: 0010-01.mp4, 0010-02.mp4
            clip_name = manifest.clip_filename(
                shot_index, None if len(durations) == 1 else part_idx + 1, ".mp4")

            clip_path = os.path.join(clips_dir, clip_name)

            # Per-part prompt: use encoded temporal segments if available, else generic cues
            temporal_segs = (entry or {}).get("temporal_segments") if len(durations) > 1 else None
            if temporal_segs:
                seg_idx = round(part_idx * (len(temporal_segs) - 1) / max(len(durations) - 1, 1))
                part_entry = dict(entry, description=temporal_segs[seg_idx])
                part_prompt = self.format_prompt(part_entry)
            else:
                part_prompt = vary_prompt_for_part(prompt, part_idx, len(durations))

            try:
                arguments = {
                    "prompt": part_prompt,
                    "aspect_ratio": "16:9",
                    "resolution": "480p",
                    "duration": str(duration),
                }
                if seed is not None:
                    # Vary seed across parts so they don't look identical
                    arguments["seed"] = seed + part_idx

                result = fal_client.subscribe(
                    self.MODEL_ID,
                    arguments=arguments,
                    with_logs=False,
                )

                video_url = result["video"]["url"]
                resp = httpx.get(video_url, follow_redirects=True)
                resp.raise_for_status()
                with manifest.writing(clip_path) as part, open(part, "wb") as f:
                    f.write(resp.content)

                cost = duration * self.COST_PER_SECOND_480P
                results.append(ClipResult(
                    path=clip_path,
                    actual_duration_s=manifest.probe_duration(clip_path),
                    cost=cost,
                ))

            except Exception as e:
                print(f"  Error generating clip {clip_name}: {e}")
                return []  # Fail the whole shot if any part fails

        return results


class FalSeedanceProStrategy(FalSeedanceStrategy):
    """fal.ai Seedance 1.0 Pro (standard) -- higher quality, ~2.5x cost of Fast."""

    name = "fal-seedance-pro"
    MODEL_ID = "fal-ai/bytedance/seedance/v1/pro/text-to-video"
    COST_PER_SECOND_480P = 0.05  # Approximate: ~$0.25 for 5s at 480p


def chaining_enabled() -> bool:
    """Whether a split shot's parts start from the last frame of the one before (LOSSY_CHAIN)."""
    return os.environ.get("LOSSY_CHAIN", "1").lower() not in ("0", "false", "no", "off")


class RunPodWanStrategy(GenerationStrategy):
    """RunPod self-hosted Wan 2.1 (1.3B fp16) via ComfyUI -- variable duration."""

    name = "runpod-wan"
    FPS = 16
    MIN_FRAMES = 33   # ~2.06s at 16fps
    MAX_FRAMES = 97    # ~6.06s at 16fps (129 times out on 1.3B GPUs)

    WAN_MODELS = [
        (
            "vae/wan_2.1_vae.safetensors",
            "https://huggingface.co/Comfy-Org/Wan_2.1_ComfyUI_repackaged/resolve/main/split_files/vae/wan_2.1_vae.safetensors",
        ),
        (
            "text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors",
            "https://huggingface.co/Comfy-Org/Wan_2.1_ComfyUI_repackaged/resolve/main/split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors",
        ),
        (
            "diffusion_models/wan2.1_t2v_1.3B_fp16.safetensors",
            "https://huggingface.co/Comfy-Org/Wan_2.1_ComfyUI_repackaged/resolve/main/split_files/diffusion_models/wan2.1_t2v_1.3B_fp16.safetensors",
        ),
    ]

    def __init__(self, output_dir: str = "", keep_pod: bool | int = False, concurrent_audio: bool = False):
        from runpod_pod import RunPodSession
        self._session = RunPodSession(output_dir, keep_pod=keep_pod)
        self._setup_done = False
        # Concurrent audio state
        self._concurrent_audio = concurrent_audio
        self._audio_capable = False
        self._audio_thread: threading.Thread | None = None
        self._audio_results: dict[int, list[AudioClipResult]] = {}
        self._audio_failures: list[int] = []
        self._audio_dir: str | None = None
        self._pending_audio: tuple | None = None
        # Long-shot chaining (I2V): seed each split part from the previous part's
        # last frame so a long shot stays continuous instead of jump-cutting.
        # Default on; set LOSSY_CHAIN=0 to disable. Only used when the strategy's
        # model supports image conditioning (see _supports_i2v).
        self._chaining = chaining_enabled()

    # Whether this strategy's model accepts a start_image (I2V). Base Wan 2.1
    # T2V can't chain; RunPodWan22Strategy (TI2V-5B) overrides this to True.
    _supports_i2v = False

    # Pod-side image name -> the local file it came from, for a replacement pod.
    _uploaded: dict[str, str] = {}

    # Frames dropped either side of an internal seam to cut the model's
    # slow-in/slow-out envelope. Zero disables trimming entirely, which is the
    # default -- only strategies measured to need it opt in.
    SEAM_TRIM_HEAD = 0
    SEAM_TRIM_TAIL = 0

    # A failed clip is retried rather than failing its whole shot. The first
    # submission after a fresh pod boot has been observed to fail (ComfyUI
    # rejecting the workflow, or a 404 with no body) even though
    # wait_for_comfyui()'s /system_stats probe already returned 200 -- that
    # probe proves the server is up, not that the model is loaded and
    # sampleable, and there is a window between the two. One retry after a
    # short delay clears it; without it generate() discards an entire shot on
    # a pod that is already paid for and about to work.
    # A third attempt, and a delay that grows with each one, because not every
    # failure is the pod's. The full run's checkpoint lost shot 56 outright to
    # `[Errno 49] Can't assign requested address` -- local socket exhaustion,
    # which two attempts 20s apart cannot outlast. Backing off 20s then 40s
    # gives that kind of transient room to clear.
    CLIP_ATTEMPTS = 3
    CLIP_RETRY_DELAY_S = 20
    # A job that times out and survives /interrupt wedges its pod (see
    # RunPodSession.cancel_job). The first wedge replaces the pod; a second on
    # the same clip abandons the clip, so one bad prompt cannot walk through
    # an unbounded number of pods at ~$0.6/h each.
    CLIP_WEDGE_STRIKES = 2

    def format_prompt(self, entry: dict) -> str:
        return _format_prompt_wan(entry)

    def _target_frames(self, target_s: float) -> int:
        """Convert duration to nearest valid Wan frame count (4n+1), clamped."""
        raw = round((target_s * self.FPS - 1) / 4) * 4 + 1
        return max(self.MIN_FRAMES, min(self.MAX_FRAMES, raw))

    def _target_durations(self, target_s: float) -> list[int]:
        """Split target duration into frame counts, splitting shots >MAX_FRAMES duration.

        Returns a list of frame counts (4n+1 integers). Single-element for
        shots that fit within MAX_FRAMES; multiple elements for longer shots.

        When SEAM_TRIM_* is set, each part loses frames to trimming, so parts
        cover less screen time and a long shot needs proportionally more of
        them -- see _usable_frames_per_part.
        """
        max_duration = self._usable_frames_per_part() / self.FPS
        min_duration = self.MIN_FRAMES / self.FPS

        if target_s <= max_duration + 0.25:  # 0.25s = half a frame-step tolerance
            return [self._target_frames(target_s)]

        parts = []
        remaining = target_s
        while remaining > max_duration:
            parts.append(self.MAX_FRAMES)
            remaining -= max_duration
        remainder_frames = self._target_frames(max(min_duration, remaining))
        parts.append(remainder_frames)
        return parts

    def _usable_frames_per_part(self) -> int:
        """Frames a split part contributes after seam trimming.

        A part is generated at MAX_FRAMES but an interior one is trimmed at
        both ends, so only the middle survives into the film.
        """
        return self.MAX_FRAMES - self.SEAM_TRIM_HEAD - self.SEAM_TRIM_TAIL

    def _trim_seam_frames(self, clip: ClipResult, part_idx: int, n_parts: int) -> None:
        """Drop the eased-in/eased-out frames at an internal seam, in place.

        The model renders each part with a slow-in/slow-out envelope: measured
        over chained parts, motion runs at ~3.9 in the first frames and ~4.6 in
        the last against ~8.2 mid-clip, and some parts end on a frozen frame.
        Chaining removes the *content* jump at a seam but not this *motion*
        one, so a long shot decelerates and re-accelerates every part boundary
        -- a rhythmic hitch through any elongated scene.

        Only interior edges are trimmed. The shot's true first and last frames
        keep their natural ease, since a real cut lands there anyway.
        """
        if n_parts <= 1:
            return
        head = 0 if part_idx == 0 else self.SEAM_TRIM_HEAD
        tail = 0 if part_idx == n_parts - 1 else self.SEAM_TRIM_TAIL
        if not head and not tail:
            return

        total = round(clip.actual_duration_s * self.FPS)
        keep_last = total - tail - 1
        if keep_last <= head:
            return  # too short to trim safely -- leave it alone

        trimmed = clip.path + ".trim.mp4"
        r = subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", clip.path,
             "-vf", f"select='between(n\\,{head}\\,{keep_last})',setpts=N/FRAME_RATE/TB",
             "-an", trimmed],
            capture_output=True,
        )
        if r.returncode != 0 or not os.path.exists(trimmed) or os.path.getsize(trimmed) == 0:
            print(f"  Seam trim failed for {os.path.basename(clip.path)}; keeping untrimmed")
            if os.path.exists(trimmed):
                os.remove(trimmed)
            return
        os.replace(trimmed, clip.path)
        clip.actual_duration_s = manifest.probe_duration(clip.path)

    def render_settings(self, entry: dict) -> dict:
        split = self.expected_part_count(entry["duration_s"]) > 1
        return {"unchained": True} if split and self._supports_i2v and not self._chaining else {}

    def _ensure_pod(self):
        """Bring a working pod up, re-provisioning if one fails to come alive.

        Inherited by every RunPod video strategy: setup is the fragile part
        (bad hosts, no capacity), and without a retry each failure stalls the
        run until a human notices.
        """
        if self._setup_done:
            return
        self._session.with_setup_retry(self._setup_pod_once)

    def _setup_pod_with(
        self,
        prepare_ssh,
        *,
        audio: bool = False,
        no_ssh_warning: str = "  Warning: No SSH access. Waiting for ComfyUI without model setup.",
    ) -> None:
        if self._setup_done:
            return
        self._session.ensure_pod()
        if self._session.ssh_host:
            self._session.ssh_cmd('pkill -f "main.py" || true', timeout=10)
            time.sleep(2)
            print("  Waiting for SSH...")
            time.sleep(10)
            prepare_ssh()
            self._session.restart_comfyui()
            if audio and self._concurrent_audio:
                self._setup_audio()
        else:
            print(no_ssh_warning)
            self._session.wait_for_comfyui()
        self._setup_done = True

    def _setup_pod_once(self):
        self._setup_pod_with(lambda: self._session.download_models(self.WAN_MODELS), audio=True)

    def mark_clean_exit(self):
        """Called by run_decode after successful completion."""
        self._session.mark_clean_exit()

    # -- Concurrent audio pipelining --

    def _setup_audio(self):
        """Upload mmaudio_standalone.py, install mmaudio, download weights, check VRAM."""
        # Check GPU VRAM
        result = self._session.ssh_cmd(
            "nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits",
            timeout=10,
        )
        vram_mb = 0
        if result.returncode == 0:
            try:
                vram_mb = int(result.stdout.strip().split("\n")[0])
            except (ValueError, IndexError):
                pass
        if vram_mb < 24000:
            print(f"  Concurrent audio disabled: GPU has {vram_mb} MB VRAM (<24 GB)")
            return

        # Upload mmaudio_standalone.py
        local_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools", "mmaudio_standalone.py")
        with open(local_path) as f:
            script_content = f.read()
        # Use base64 to safely transfer the script (avoids shell escaping issues)
        import base64
        encoded = base64.b64encode(script_content.encode()).decode()
        result = self._session.ssh_cmd(
            f"echo '{encoded}' | base64 -d > /tmp/mmaudio_standalone.py && echo OK",
            timeout=30,
        )
        if "OK" not in (result.stdout or ""):
            print("  Warning: Failed to upload mmaudio_standalone.py")
            return

        # Install mmaudio pip package
        print("  Installing mmaudio package on pod...")
        result = self._session.ssh_cmd(
            "pip install mmaudio 2>&1 | tail -3 && echo OK",
            timeout=300,
        )
        if "OK" not in (result.stdout or ""):
            print("  Warning: mmaudio pip install may have failed")
            return

        # Pre-download standard weights (~5 GB first time)
        print("  Downloading MMAudio weights...")
        result = self._session.ssh_cmd(
            'python3 -c "'
            "from mmaudio.eval_utils import all_model_cfg; "
            "all_model_cfg['large_44k_v2'].download_if_needed(); "
            "print('OK')"
            '"',
            timeout=600,
        )
        if "OK" in (result.stdout or ""):
            print("  MMAudio weights: ready")
        else:
            print("  Warning: MMAudio weight download uncertain, will retry on first use")

        self._audio_capable = True
        print(f"  Concurrent audio: enabled ({vram_mb} MB VRAM)")

    def _generate_audio_ssh(
        self, shot_index: int, sound: str, duration: float, seed: int, audio_dir: str,
    ) -> list[AudioClipResult]:
        """Generate audio for one shot via SSH to mmaudio_standalone.py. Runs in background thread."""
        from strategies_audio import _split_duration

        durations = _split_duration(duration, 5.0, 10.0)
        results = []

        for part_idx, dur in enumerate(durations):
            clip_name = manifest.audio_clip_filename(
                shot_index, None if len(durations) == 1 else part_idx + 1)

            remote_path = f"/tmp/audio_{shot_index:04d}_{part_idx:02d}.flac"
            local_path = os.path.join(audio_dir, clip_name)
            effective_seed = (seed + part_idx) % 65536

            # Escape single quotes in sound description for shell
            escaped_sound = sound.replace("'", "'\\''")
            result = self._session.ssh_cmd(
                f"python3 /tmp/mmaudio_standalone.py "
                f"--prompt '{escaped_sound}' "
                f"--duration {dur} "
                f"--seed {effective_seed} "
                f"--output {remote_path}",
                timeout=120,
            )

            if result.returncode != 0:
                print(f"  [audio] Error for shot {shot_index}: {(result.stderr or '')[:200]}")
                return []

            # Download FLAC via SSH binary transfer (ssh_cmd uses text=True, can't use it)
            dl = self._session.ssh_bytes(f"cat {remote_path}", timeout=30)
            if dl.returncode != 0 or not dl.stdout:
                print(f"  [audio] Download failed for shot {shot_index}")
                return []

            with manifest.writing(local_path) as part, open(part, "wb") as f:
                f.write(dl.stdout)

            # Clean up remote file
            self._session.ssh_cmd(f"rm -f {remote_path}", timeout=10)

            results.append(AudioClipResult(path=local_path, actual_duration_s=dur, cost=0.0))

        return results

    def _collect_audio_thread(self):
        """Wait for the current audio thread to finish, if any."""
        if self._audio_thread is not None and self._audio_thread.is_alive():
            self._audio_thread.join(timeout=180)
            if self._audio_thread.is_alive():
                print("  [audio] Warning: audio thread still running after 180s, continuing")
        self._audio_thread = None

    def _start_audio_thread(self, shot_index: int, sound: str, duration: float, seed: int, audio_dir: str):
        """Start background audio generation. Waits for any previous audio thread first."""
        self._collect_audio_thread()

        def _run():
            try:
                results = self._generate_audio_ssh(shot_index, sound, duration, seed, audio_dir)
                if results:
                    self._audio_results[shot_index] = results
                    print(f"  [audio] Shot {shot_index}: done ({len(results)} clip(s))")
                else:
                    self._audio_failures.append(shot_index)
                    print(f"  [audio] Shot {shot_index}: failed")
            except Exception as e:
                self._audio_failures.append(shot_index)
                print(f"  [audio] Shot {shot_index}: error: {e}")

        self._audio_thread = threading.Thread(target=_run, daemon=True)
        self._audio_thread.start()

    def _flush_pending_audio(self) -> None:
        if self._audio_capable and self._pending_audio is not None:
            pa = self._pending_audio
            self._pending_audio = None
            self._start_audio_thread(*pa)

    def _queue_pending_audio(
        self, shot_index: int, target_duration_s: float, effective_seed: int, clips_dir: str, entry: dict | None,
    ) -> None:
        if not (self._audio_capable and entry is not None):
            return
        sound = entry.get("description", {}).get("sound")
        if sound:
            from strategies_audio import filter_speech_from_sound
            sound = filter_speech_from_sound(sound)
        if not sound:
            return
        if self._audio_dir is None:
            self._audio_dir = manifest.audio_dir(
                os.path.dirname(os.path.dirname(clips_dir)), "runpod-mmaudio-pipelined")
            os.makedirs(self._audio_dir, exist_ok=True)
        self._pending_audio = (shot_index, sound, target_duration_s, effective_seed, self._audio_dir)

    def finish_audio(self):
        """Generate audio for the final shot and wait for completion."""
        self._flush_pending_audio()
        self._collect_audio_thread()

    def get_audio_results(self) -> tuple[dict[int, list[AudioClipResult]], list[int]]:
        """Return accumulated audio results and failures. Call after finish_audio()."""
        return self._audio_results, self._audio_failures

    def _build_workflow(self, prompt: str, seed: int, length: int = 81, start_image: str | None = None) -> dict:
        """Build ComfyUI API-format workflow JSON for Wan T2V.

        Base Wan 2.1 is T2V-only and ignores ``start_image``; the Wan 2.2
        (TI2V) subclass overrides this to wire image conditioning for chaining.
        """
        return {
            "1": {
                "class_type": "UNETLoader",
                "inputs": {
                    "unet_name": "wan2.1_t2v_1.3B_fp16.safetensors",
                    "weight_dtype": "default",
                },
            },
            "2": {
                "class_type": "CLIPLoader",
                "inputs": {
                    "clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors",
                    "type": "wan",
                    "device": "default",
                },
            },
            "3": {
                "class_type": "VAELoader",
                "inputs": {
                    "vae_name": "wan_2.1_vae.safetensors",
                },
            },
            "4": {
                "class_type": "CLIPTextEncode",
                "inputs": {
                    "text": prompt,
                    "clip": ["2", 0],
                },
            },
            "5": {
                "class_type": "CLIPTextEncode",
                "inputs": {
                    "text": "\u4f4e\u8d28\u91cf, \u6a21\u7cca, \u53d8\u5f62, \u5931\u771f, \u6c34\u5370, \u6587\u5b57, \u5b57\u5e55, \u4f4e\u5206\u8fa8\u7387, \u8fc7\u66dd, \u6b20\u66dd",
                    "clip": ["2", 0],
                },
            },
            "6": {
                "class_type": "ModelSamplingSD3",
                "inputs": {
                    "shift": 8.0,
                    "model": ["1", 0],
                },
            },
            "7": {
                "class_type": "EmptyHunyuanLatentVideo",
                "inputs": {
                    "width": 848,
                    "height": 480,
                    "length": length,
                    "batch_size": 1,
                },
            },
            "8": {
                "class_type": "KSampler",
                "inputs": {
                    "seed": seed,
                    "steps": 20,
                    "cfg": 5.0,
                    "sampler_name": "uni_pc",
                    "scheduler": "simple",
                    "denoise": 1.0,
                    "model": ["6", 0],
                    "positive": ["4", 0],
                    "negative": ["5", 0],
                    "latent_image": ["7", 0],
                },
            },
            "9": {
                "class_type": "VAEDecode",
                "inputs": {
                    "samples": ["8", 0],
                    "vae": ["3", 0],
                },
            },
            "10": {
                "class_type": "SaveWEBM",
                "inputs": {
                    "filename_prefix": "lossy",
                    "fps": 16,
                    "lossless": False,
                    "quality": 80,
                    "method": "default",
                    "crf": 20,
                    "codec": "vp9",
                    "images": ["9", 0],
                },
            },
        }

    def _extract_last_frame(self, clip_path: str, out_path: str) -> bool:
        """Write a clip's final frame to out_path (PNG). Returns success.

        `-sseof -N -frames:v 1` looks right but takes the FIRST frame in the
        trailing window, not the last -- with -0.2 that is ~5 frames early at
        25fps. Handing the model that frame as "continue from here" made every
        chained part restart 4 frames back and replay them: motion visibly
        undone at each join, measured across four joins as a best match 4
        frames before the end (diff ~2.5) against 8-19 for the true final
        frame.

        Dropping -frames:v 1 and keeping -update 1 writes every frame in the
        window, each overwriting the last, so the file ends up holding the
        clip's actual final frame.
        """
        r = subprocess.run(
            ["ffmpeg", "-y", "-sseof", "-0.5", "-i", clip_path,
             "-update", "1", out_path],
            capture_output=True,
        )
        return r.returncode == 0 and os.path.exists(out_path) and os.path.getsize(out_path) > 0

    def _upload_start_frame(self, clip_path: str, shot_index: int, part_idx: int) -> str | None:
        """Extract a clip's last frame and upload it to the pod's ComfyUI input
        dir for I2V chaining. Returns the remote filename (for LoadImage) or None."""
        if not self._session.ssh_host:
            return None
        name = f"chain_{shot_index:04d}_{part_idx:02d}.png"
        local = os.path.join(tempfile.gettempdir(), name)
        if not self._extract_last_frame(clip_path, local):
            return None
        return self._upload_image(local)

    def _upload_image(self, local: str) -> str | None:
        """Copy a local image into the pod's ComfyUI input dir for LoadImage.

        Returns the remote filename (the local basename) or None on failure.
        """
        if not self._session.ssh_host:
            return None
        from runpod_pod import COMFYUI_DIR
        name = os.path.basename(local)
        # Chaining is an enhancement, never a reason to lose a run. A stalled
        # scp used to raise TimeoutExpired straight through the generate loop
        # and abort the whole render 84 clips in; degrade to an unchained part
        # (one visible seam) instead.
        try:
            result = self._session.scp_to([local], f"{COMFYUI_DIR}/input", timeout=60)
        except subprocess.TimeoutExpired:
            print("  Chain: start-frame upload timed out; generating this part unchained")
            return None
        except Exception as e:
            print(f"  Chain: start-frame upload failed ({e}); generating this part unchained")
            return None
        if result.returncode != 0:
            print(f"  Chain: failed to upload start frame: {result.stderr.strip()[:120]}")
            return None
        self._uploaded = {**self._uploaded, name: local}
        return name

    def _restore_images(self, workflow: dict) -> bool:
        """Copy the images ``workflow`` loads to the pod again. False if one could not be.

        A replacement pod has an empty input dir, and a graph naming an image that is not
        there is rejected however often it is retried (research 0064, lead 3).
        """
        names = {node["inputs"]["image"] for node in workflow.values() if node["class_type"] == "LoadImage"}
        return all(self._upload_image(self._uploaded[name]) for name in sorted(names & self._uploaded.keys()))

    def _build_clip_workflow(self, prompt: str, seed: int, frames: int, start_image: str | None = None) -> dict:
        """Choose the ComfyUI workflow for one clip.

        Subclasses override to pick an alternate workflow (e.g. VACE
        reference-conditioned generation) while reusing _generate_one_clip.
        """
        return self._build_workflow(prompt, seed, length=frames, start_image=start_image)

    def _generate_one_clip(
        self, prompt: str, clips_dir: str, clip_name: str, frames: int, seed: int,
        start_image: str | None = None,
    ) -> ClipResult | None:
        """Generate a single clip, retrying a failed attempt (see CLIP_ATTEMPTS).

        The seed is held constant across attempts: a retry is meant to be the
        same clip generated again, not a different one, so a run that resumes
        after a failure lands on the same footage it would have had.
        """
        wedge_strikes = 0

        def clip_wedges_pods() -> bool:
            """Count a wedge; True once a fresh pod has wedged on this clip too."""
            nonlocal wedge_strikes
            wedge_strikes += self._pod_is_wedged()
            if wedge_strikes < self.CLIP_WEDGE_STRIKES:
                return False
            # A replacement hanging on the same clip means the clip is the
            # problem, not the host. Drop the pod now (nothing left billing);
            # the next shot's _ensure_pod provisions a clean one.
            print(f"  {clip_name}: wedged {wedge_strikes} pods; giving up on this clip.")
            self._session.forget_pod()
            self._setup_done = False
            return True

        for attempt in range(1, self.CLIP_ATTEMPTS + 1):
            result = self._attempt_one_clip(
                prompt, clips_dir, clip_name, frames, seed, start_image=start_image)
            if result is not None:
                return result
            if clip_wedges_pods():
                return None
            # A pod that has gone away answers every request identically, so
            # retrying the clip is pointless -- the run needs a new pod, not a
            # fourth attempt at the same dead host.
            if self._reprovision_if_pod_gone():
                if self._uploaded and not self._restore_images(
                        self._build_clip_workflow(prompt, seed, frames, start_image=start_image)):
                    print(f"  {clip_name}: its images could not be copied to the new pod; "
                          "starting the shot over.")
                    return None
                result = self._attempt_one_clip(
                    prompt, clips_dir, clip_name, frames, seed, start_image=start_image)
                if result is not None:
                    return result
                if clip_wedges_pods():
                    return None
            if attempt < self.CLIP_ATTEMPTS:
                delay = self.CLIP_RETRY_DELAY_S * attempt
                print(f"  {clip_name}: attempt {attempt} failed, "
                      f"retrying in {delay}s "
                      f"[attempt {attempt + 1}/{self.CLIP_ATTEMPTS}]...")
                time.sleep(delay)
        return None

    def _pod_is_wedged(self) -> bool:
        session = getattr(self, "_session", None)
        return getattr(session, "wedged", False) is True

    def _reprovision_if_pod_gone(self) -> bool:
        """Get a fresh pod if ours has vanished. Returns True if re-provisioned.

        with_setup_retry only covers failures during *setup*. Once generating,
        a pod that dies mid-run just makes every request 404, and the clip
        retry loop dutifully retried a host that no longer existed -- burning
        three attempts a shot and heading for "Too many errors" 20 shots
        later. That happened 16 hours into a 690-shot render when the account
        balance hit zero and RunPod reclaimed the pod.

        Out of funds is deliberately NOT handled here: a new pod cannot be
        bought either, so it propagates and stops the run with a message that
        names the real problem.
        """
        session = getattr(self, "_session", None)
        # A session with no pod id never had one (or has already been told to
        # forget it), which is not the same as a pod that died under us --
        # only the latter warrants tearing setup down and starting again.
        if session is None or getattr(session, "pod_id", None) is None:
            return False
        # A wedged pod is alive and billing but its worker is stuck on a job
        # /interrupt could not stop (see RunPodSession.cancel_job); retrying on
        # it would only queue behind that job.
        wedged = self._pod_is_wedged()
        if session.pod_alive() and not wedged:
            return False

        print(f"  Pod is {'wedged' if wedged else 'gone'} -- "
              f"provisioning a replacement and retrying...")
        session.forget_pod()
        self._setup_done = False
        self._ensure_pod()    # with_setup_retry, so a bad host is survivable
        return True

    def _attempt_one_clip(
        self, prompt: str, clips_dir: str, clip_name: str, frames: int, seed: int,
        start_image: str | None = None,
    ) -> ClipResult | None:
        """Generate a single clip with the given frame count. One attempt."""
        clip_path = os.path.join(clips_dir, clip_name)

        try:
            workflow = self._build_clip_workflow(prompt, seed, frames, start_image=start_image)
            history = self._session.submit_workflow(workflow, timeout=300)
            if not history:
                return None

            # Find output file
            outputs = history.get("outputs", {})
            output_file = None
            for node_id, node_output in outputs.items():
                if "images" in node_output:
                    for item in node_output["images"]:
                        output_file = item
                        break
                    if output_file:
                        break

            if not output_file:
                print(f"  No output file found for {clip_name}")
                return None

            data = self._session.download_output(output_file)
            if not data:
                return None

            # Save raw file, convert to MP4 via ffmpeg
            # The ".raw" infix keeps raw_path distinct from clip_path when the
            # pod already returns an .mp4 (LTX-2.5's SaveVideo does): otherwise
            # ffmpeg is asked to convert a file onto itself, fails, and the
            # fallback below deletes the only copy of the clip.
            raw_ext = os.path.splitext(output_file["filename"])[1] or ".webm"
            raw_path = clip_path[:-len(".mp4")] + ".raw" + raw_ext
            with open(raw_path, "wb") as f:
                f.write(data)

            # Written beside the clip and renamed once whole: a resume takes any file at
            # clip_path for a finished clip, and ffmpeg closes a playable short one when
            # the run is stopped mid-convert (research 0064).
            part_path = clip_path[:-len(".mp4")] + ".part.mp4"
            result = subprocess.run(
                ["ffmpeg", "-y", "-i", raw_path,
                 "-c:v", "libx264", "-pix_fmt", "yuv420p",
                 part_path],
                capture_output=True,
            )
            if result.returncode == 0 and os.path.exists(part_path) and os.path.getsize(part_path) > 0:
                os.replace(part_path, clip_path)
                os.remove(raw_path)
            else:
                if os.path.exists(part_path):
                    os.remove(part_path)
                os.replace(raw_path, clip_path)

            # Cost based on wall-clock time
            elapsed_h = (time.time() - self._session.pod_start_time) / 3600 if self._session.pod_start_time else 0
            clips_so_far = len([f for f in os.listdir(clips_dir) if f.endswith(".mp4")])
            per_clip_cost = (elapsed_h * self._session.gpu_hourly_rate) / max(clips_so_far, 1)

            self._session.free_vram()

            return ClipResult(path=clip_path, actual_duration_s=manifest.probe_duration(clip_path), cost=per_clip_cost)
        except Exception as e:
            print(f"  Error generating {clip_name}: {e}")
            return None

    def _part_prompt(self, prompt: str, entry: dict | None, part_idx: int, n_parts: int) -> str:
        """Per-part prompt: the encoded temporal segment if there is one, else generic cues."""
        temporal_segs = (entry or {}).get("temporal_segments") if n_parts > 1 else None
        if temporal_segs:
            seg_idx = round(part_idx * (len(temporal_segs) - 1) / max(n_parts - 1, 1))
            return self.format_prompt(dict(entry, description=temporal_segs[seg_idx]))
        return vary_prompt_for_part(prompt, part_idx, n_parts)

    def _first_part_start_image(self, shot_index: int) -> str | None:
        """Pod-side filename to condition a shot's first part on, or None for text-to-video.

        Later parts chain from the previous part's last frame. None here, so part 0
        is text-only unless a strategy supplies a keyframe (RunPodLtx25KeyframeStrategy).
        """
        return None

    def generate(
        self,
        prompt: str,
        clips_dir: str,
        shot_index: int,
        target_duration_s: float,
        seed: int | None = None,
        entry: dict | None = None,
    ) -> list[ClipResult]:
        self._ensure_pod()
        effective_seed = seed if seed is not None else shot_index

        # Fire audio for the PREVIOUS shot (queued last iteration)
        self._flush_pending_audio()

        frame_counts = self._target_durations(target_duration_s)
        results = []
        # Chain split parts via I2V when the model supports it (Wan 2.2 TI2V):
        # each part after the first is seeded with the previous part's last frame.
        chaining = self._supports_i2v and self._chaining and len(frame_counts) > 1
        start_image = self._first_part_start_image(shot_index)

        for part_idx, frames in enumerate(frame_counts):
            clip_name = manifest.clip_filename(
                shot_index, None if len(frame_counts) == 1 else part_idx + 1, ".mp4")

            part_prompt = self._part_prompt(prompt, entry, part_idx, len(frame_counts))

            clip_result = self._generate_one_clip(
                part_prompt, clips_dir, clip_name, frames, effective_seed + part_idx,
                start_image=start_image,
            )
            if clip_result is None:
                return []  # Fail the whole shot if any part fails

            # Trim before chaining reads the last frame: conditioning the next
            # part on a full-motion frame rather than a decelerating (sometimes
            # frozen) one is exactly what keeps the motion continuous.
            self._trim_seam_frames(clip_result, part_idx, len(frame_counts))
            results.append(clip_result)

            # Seed the next split part from this part's last frame.
            if chaining and part_idx < len(frame_counts) - 1:
                start_image = self._upload_start_frame(clip_result.path, shot_index, part_idx)

        # Queue THIS shot's audio for the NEXT iteration
        self._queue_pending_audio(shot_index, target_duration_s, effective_seed, clips_dir, entry)

        return results


class RunPodWanEnrichedStrategy(CharacterIdentityMixin, RunPodWanStrategy):
    """RunPod Wan T2V with canonical character identity injected into prompts.

    Same model and pod setup as RunPodWanStrategy. Only difference: format_prompt()
    prepends canonical character descriptions so the model has stronger identity
    signals. No reference image conditioning (that's RunPodVaceStrategy).

    Used as a middle condition in continuity A/B/C tests to isolate whether prompt
    enrichment alone reduces character drift vs. VACE reference conditioning.
    """

    name = "runpod-wan-enriched"

    def __init__(
        self,
        output_dir: str = "",
        keep_pod: bool | int = False,
        concurrent_audio: bool = False,
        character_shot_map: dict | None = None,
        characters_data: dict | None = None,
    ):
        super().__init__(output_dir, keep_pod, concurrent_audio)
        self._init_character_identity(character_shot_map, characters_data)


class RunPodWan22Strategy(CharacterIdentityMixin, RunPodWanStrategy):
    """RunPod self-hosted Wan 2.2 TI2V-5B fp16 via ComfyUI -- 720P at 24fps, variable duration.

    Unified T2V + I2V single dense model (~10 GB fp16, ~24 GB VRAM). Uses the
    new wan2.2_vae.safetensors. Fits on RTX 4090 class pods (same tier as 2.1).
    Unified T2V + I2V: split long-shot parts are chained via start_image
    conditioning (see _supports_i2v and _build_workflow) so a long shot stays
    continuous instead of jump-cutting.
    """

    name = "runpod-wan22"
    _supports_i2v = True  # accepts a start_image — enables long-shot chaining
    FPS = 24
    MIN_FRAMES = 49   # ~2.04s at 24fps (4*12+1)
    MAX_FRAMES = 97   # ~4.04s at 24fps (4*24+1); conservative for 24GB VRAM headroom

    WAN_MODELS = [
        (
            "vae/wan2.2_vae.safetensors",
            "https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/vae/wan2.2_vae.safetensors",
        ),
        (
            "text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors",
            "https://huggingface.co/Comfy-Org/Wan_2.1_ComfyUI_repackaged/resolve/main/split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors",
        ),
        (
            "diffusion_models/wan2.2_ti2v_5B_fp16.safetensors",
            "https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors",
        ),
    ]

    def __init__(
        self,
        output_dir: str = "",
        keep_pod: bool | int = False,
        concurrent_audio: bool = False,
        character_shot_map: dict | None = None,
        characters_data: dict | None = None,
    ):
        super().__init__(output_dir, keep_pod, concurrent_audio)
        self._init_character_identity(character_shot_map, characters_data)

    def _build_workflow(self, prompt: str, seed: int, length: int = 97, start_image: str | None = None) -> dict:
        """Build ComfyUI API-format workflow JSON for Wan 2.2 TI2V-5B.

        With ``start_image`` (a filename already in the pod's ComfyUI input dir),
        the first frame is conditioned on it via a LoadImage node — used to chain
        split long-shot parts so the shot stays continuous.
        """
        wf = {
            "1": {
                "class_type": "UNETLoader",
                "inputs": {
                    "unet_name": "wan2.2_ti2v_5B_fp16.safetensors",
                    "weight_dtype": "default",
                },
            },
            "2": {
                "class_type": "CLIPLoader",
                "inputs": {
                    "clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors",
                    "type": "wan",
                    "device": "default",
                },
            },
            "3": {
                "class_type": "VAELoader",
                "inputs": {
                    "vae_name": "wan2.2_vae.safetensors",
                },
            },
            "4": {
                "class_type": "CLIPTextEncode",
                "inputs": {
                    "text": prompt,
                    "clip": ["2", 0],
                },
            },
            "5": {
                "class_type": "CLIPTextEncode",
                "inputs": {
                    "text": "\u4f4e\u8d28\u91cf, \u6a21\u7cca, \u53d8\u5f62, \u5931\u771f, \u6c34\u5370, \u6587\u5b57, \u5b57\u5e55, \u4f4e\u5206\u8fa8\u7387, \u8fc7\u66dd, \u6b20\u66dd",
                    "clip": ["2", 0],
                },
            },
            "6": {
                "class_type": "ModelSamplingSD3",
                "inputs": {
                    "shift": 8.0,
                    "model": ["1", 0],
                },
            },
            "7": {
                "class_type": "Wan22ImageToVideoLatent",
                "inputs": {
                    "width": 1280,
                    "height": 704,
                    "length": length,
                    "batch_size": 1,
                    "vae": ["3", 0],
                },
            },
            "8": {
                "class_type": "KSampler",
                "inputs": {
                    "seed": seed,
                    "steps": 20,
                    "cfg": 5.0,
                    "sampler_name": "uni_pc",
                    "scheduler": "simple",
                    "denoise": 1.0,
                    "model": ["6", 0],
                    "positive": ["4", 0],
                    "negative": ["5", 0],
                    "latent_image": ["7", 0],
                },
            },
            "9": {
                "class_type": "VAEDecode",
                "inputs": {
                    "samples": ["8", 0],
                    "vae": ["3", 0],
                },
            },
            "10": {
                "class_type": "SaveWEBM",
                "inputs": {
                    "filename_prefix": "lossy",
                    "fps": 24,
                    "lossless": False,
                    "quality": 80,
                    "method": "default",
                    "crf": 20,
                    "codec": "vp9",
                    "images": ["9", 0],
                },
            },
        }
        if start_image:
            # Condition the first frame on the previous part's last frame (I2V chaining).
            wf["11"] = {"class_type": "LoadImage", "inputs": {"image": start_image}}
            wf["7"]["inputs"]["start_image"] = ["11", 0]
        return wf


class RunPodLtx2Strategy(CharacterIdentityMixin, RunPodWanStrategy):
    """RunPod self-hosted LTX-2.3 (22B, distilled FP8) via ComfyUI.

    Spike strategy for the LTX-2 vs Wan 2.2 TI2V-5B trial (docs/research
    0022-ltx2-vs-wan22-trial). Live-render verified working (all 5 shots of
    the trial's benchmark slice generated successfully).

    LTX-2's distilled-FP8 checkpoint loads as an audio-video *joint* model at
    the architecture level (comfy/ldm/lightricks/av_model.py) -- its
    text-conditioning path unconditionally expects an AV-shaped latent, so
    even this video-only strategy has to build and run the audio-latent
    scaffold (LTXVEmptyLatentAudio -> LTXVConcatAVLatent -> KSampler ->
    LTXVSeparateAVLatent) around the sampler; the audio latent is generated
    but never decoded or saved. See the trial write-up's "Native audio"
    section for what it would take to actually decode and use that audio.

    Forces an RTX A6000 (48GB) pod since LTX-2 needs 32GB+ VRAM even at FP8,
    which rules out the 24GB RTX 4090 that's normally tried first.
    """

    name = "runpod-ltx2"
    FPS = 25
    MIN_FRAMES = 25    # 1s
    MAX_FRAMES = 121   # ~4.8s -- LTX-2 native clip length before quality degrades
    _supports_i2v = True  # accepts a start_image via LTXVImgToVideo -- chains split parts

    # Matches runpod-wan22's render size. The original trial hardcoded 768x512
    # as a cautious placeholder while debugging the graph, which made the
    # speed/cost comparison unfair (~2.3x fewer pixels than Wan22). Both
    # dimensions must stay divisible by 32 for the LTX VAE.
    WIDTH = 1280
    HEIGHT = 704

    # Measured over chained parts of the dress-rehearsal segment: motion sits
    # at ~3.9 across the first frames and ~4.6 across the last, against ~8.2
    # mid-clip, with ramps running ~18 and ~13 frames. Some parts end on a
    # frozen frame (frame-to-frame delta 0.12 against ~5 typical), which is
    # the most visible half of the hitch.
    #
    # Seam trimming is DISABLED: it was tried against the residual hitch at
    # part boundaries and measured no benefit. Surveyed across every
    # multi-part shot of the rehearsal segment (seam = mean abs frame delta
    # across the boundary, against normal frame-to-frame motion):
    #
    #   unchained            seam 44.6   motion 5.24   8.5x
    #   chained              seam 10.4   motion 4.67   2.2x
    #   chained + tail-trim  seam 11.5   motion 5.12   2.2x
    #
    # Chaining does the work; trimming 12 frames off the tail left the seam
    # fractionally worse and still produced near-frozen final frames (4/34
    # vs 5/26), while costing frames and forcing extra parts per shot.
    #
    # If this is revisited: HEAD MUST STAY 0 while chaining. Continuity lives
    # in the first frames -- they are the ones conditioned on the previous
    # part's last frame -- and an 18-frame head trim measured seams of 25-43,
    # undoing chaining entirely. Any trim must also run before
    # _upload_start_frame; retrofitting one onto generated clips breaks the
    # correspondence and measured 23.1.
    SEAM_TRIM_HEAD = 0
    SEAM_TRIM_TAIL = 0

    # LTX-2 needs 32GB+ VRAM at FP8 (docs.ltx.io) -- skip the 24GB RTX 4090 in
    # the default fallback chain, it would OOM. All of these are 48GB, ordered
    # by price.
    #
    # The chain is deliberately long: a rehearsal attempt died with A6000
    # "no longer any instances available" and L40S erroring in the same
    # breath, which stalls a run outright when only two pools are tried. A40
    # costs about the same as the A6000 and draws from a different pool, so
    # widening this is nearly free insurance for a multi-hour run.
    LTX_GPU_TYPES = [
        ("NVIDIA RTX A6000", 0.33),
        ("NVIDIA A40", 0.35),
        ("NVIDIA L40", 0.69),
        ("NVIDIA RTX 6000 Ada Generation", 0.74),
        ("NVIDIA L40S", 0.79),
    ]

    CHECKPOINT_NAME = "ltx-2.3-22b-distilled-fp8.safetensors"
    # fp8-scaled quantized Gemma encoder (~12GB) rather than the 24.4GB bf16
    # full weights -- the 22B video/audio checkpoint already uses ~22GB, and
    # a 48GB A6000 needs headroom for both loaded at once.
    TEXT_ENCODER_NAME = "gemma_3_12B_it_fp8_scaled.safetensors"

    LTX_MODELS = [
        (
            f"checkpoints/{CHECKPOINT_NAME}",
            f"https://huggingface.co/Lightricks/LTX-2.3-fp8/resolve/main/{CHECKPOINT_NAME}",
        ),
        (
            f"text_encoders/{TEXT_ENCODER_NAME}",
            f"https://huggingface.co/Comfy-Org/ltx-2/resolve/main/split_files/text_encoders/{TEXT_ENCODER_NAME}",
        ),
    ]

    CUSTOM_NODE_REPO = "https://github.com/Lightricks/ComfyUI-LTXVideo.git"

    def __init__(
        self,
        output_dir: str = "",
        keep_pod: bool | int = False,
        character_shot_map: dict | None = None,
        characters_data: dict | None = None,
        style_prefix: str | None = None,
        costumes: Costumes | None = None,
    ):
        # No concurrent-audio pipelining for this spike -- LTX-2's own audio
        # path is evaluated separately (see class docstring).
        super().__init__(output_dir, keep_pod, concurrent_audio=False)
        self._init_character_identity(character_shot_map, characters_data, style_prefix, costumes)
        from runpod_pod import RunPodSession
        self._session = RunPodSession(output_dir, keep_pod=keep_pod, gpu_types=self.LTX_GPU_TYPES)

    def format_prompt(self, entry: dict) -> str:
        # LTX-2 takes plain natural-language prompts (no Wan-specific
        # formatting), so build the base directly rather than through the MRO,
        # then let the identity mixin prepend canonical character descriptions.
        # Without this the model has no idea who anyone is: an early rehearsal
        # pass rendered Han and Luke as generic modern men in a warehouse.
        return self._prepend_identity(entry, format_prompt(entry))

    def _install_custom_nodes(self):
        """Clone ComfyUI-LTXVideo into custom_nodes and install its requirements."""
        from runpod_pod import COMFYUI_DIR
        custom_nodes_dir = f"{COMFYUI_DIR}/custom_nodes"
        check = self._session.ssh_cmd(f"[ -d {custom_nodes_dir}/ComfyUI-LTXVideo ] && echo exists || echo missing")
        if check.returncode == 0 and "exists" in check.stdout:
            print("  ComfyUI-LTXVideo: already installed")
            return
        print("  Installing ComfyUI-LTXVideo custom nodes...")
        result = self._session.ssh_cmd(
            f"cd {custom_nodes_dir} && git clone --depth 1 {self.CUSTOM_NODE_REPO} 2>&1 | tail -5 "
            f"&& pip install -r ComfyUI-LTXVideo/requirements.txt 2>&1 | tail -10 && echo OK",
            timeout=300,
        )
        if "OK" not in (result.stdout or ""):
            print(f"  Warning: ComfyUI-LTXVideo install may have failed: {(result.stdout or '')[-500:]}")

    def _setup_pod_once(self):
        # The 22B FP8 checkpoint is ~22GB -- well beyond what fits in the
        # default 600s SSH timeout on a middling connection.
        self._setup_pod_with(lambda: (
            self._install_custom_nodes(),
            self._session.download_models(self.LTX_MODELS, timeout=1800),
        ))

    def _target_frames(self, target_s: float) -> int:
        raw = round(target_s * self.FPS)
        return max(self.MIN_FRAMES, min(self.MAX_FRAMES, raw))

    def _build_workflow(self, prompt: str, seed: int, length: int = 97, start_image: str | None = None) -> dict:
        """Build a minimal T2V ComfyUI API-format workflow for LTX-2.3 distilled.

        LTX-2's checkpoint is an audio-video *joint* model at the architecture
        level (comfy/ldm/lightricks/av_model.py) -- its text-conditioning path
        unconditionally expects an AV-shaped latent, so even a video-only
        render has to build the audio latent and concat/separate it around
        the sampler (LTXVEmptyLatentAudio -> LTXVConcatAVLatent -> KSampler ->
        LTXVSeparateAVLatent). The audio latent is generated but discarded --
        never decoded or saved -- since this trial doesn't use LTX-2 audio.
        The text encoder must be loaded via LTXAVTextEncoderLoader (not the
        generic CLIPLoader): it merges the standalone gemma safetensors file
        with weights that live in the main checkpoint itself.
        """
        wf = {
            "1": {
                "class_type": "CheckpointLoaderSimple",
                "inputs": {"ckpt_name": self.CHECKPOINT_NAME},
            },
            "2": {
                "class_type": "LTXAVTextEncoderLoader",
                "inputs": {"text_encoder": self.TEXT_ENCODER_NAME, "ckpt_name": self.CHECKPOINT_NAME, "device": "default"},
            },
            "3": {
                "class_type": "CLIPTextEncode",
                "inputs": {"text": prompt, "clip": ["2", 0]},
            },
            "4": {
                "class_type": "CLIPTextEncode",
                "inputs": {"text": "worst quality, blurry, distorted, low resolution, watermark, subtitles", "clip": ["2", 0]},
            },
            "5": {
                "class_type": "EmptyLTXVLatentVideo",
                "inputs": {"width": self.WIDTH, "height": self.HEIGHT, "length": length, "batch_size": 1},
            },
            "6": {
                "class_type": "LTXVConditioning",
                "inputs": {"positive": ["3", 0], "negative": ["4", 0], "frame_rate": self.FPS},
            },
            # Nodes 14/15 replace node 5 when chaining -- see the tail of this method.
            "7": {
                "class_type": "LTXVAudioVAELoader",
                "inputs": {"ckpt_name": self.CHECKPOINT_NAME},
            },
            "8": {
                "class_type": "LTXVEmptyLatentAudio",
                "inputs": {"frames_number": length, "frame_rate": self.FPS, "batch_size": 1, "audio_vae": ["7", 0]},
            },
            "9": {
                "class_type": "LTXVConcatAVLatent",
                "inputs": {"video_latent": ["5", 0], "audio_latent": ["8", 0]},
            },
            "10": {
                "class_type": "KSampler",
                "inputs": {
                    "seed": seed,
                    "steps": 8,
                    "cfg": 1.0,
                    "sampler_name": "euler_ancestral",
                    "scheduler": "simple",
                    "denoise": 1.0,
                    "model": ["1", 0],
                    "positive": ["6", 0],
                    "negative": ["6", 1],
                    "latent_image": ["9", 0],
                },
            },
            "11": {
                "class_type": "LTXVSeparateAVLatent",
                "inputs": {"av_latent": ["10", 0]},
            },
            "12": {
                "class_type": "VAEDecode",
                "inputs": {"samples": ["11", 0], "vae": ["1", 2]},
            },
            "13": {
                "class_type": "SaveWEBM",
                "inputs": {
                    "filename_prefix": "lossy",
                    "fps": self.FPS,
                    "lossless": False,
                    "quality": 80,
                    "method": "default",
                    "crf": 20,
                    "codec": "vp9",
                    "images": ["12", 0],
                },
            },
        }
        if start_image:
            # I2V chaining for split parts: condition this part's first frame on
            # the previous part's last frame, so a long shot stays continuous
            # instead of jump-cutting every ~4.8s. Without this, 52% of a
            # typical segment's runtime sits in split shots that re-roll the
            # scene at every part boundary (see research/0023).
            #
            # LTXVImgToVideo supersedes EmptyLTXVLatentVideo: it returns the
            # image-conditioned positive/negative AND the latent, so the
            # conditioning has to flow through it before LTXVConditioning
            # stamps the frame rate, and the audio concat takes its latent.
            wf["14"] = {"class_type": "LoadImage", "inputs": {"image": start_image}}
            wf["15"] = {
                "class_type": "LTXVImgToVideo",
                "inputs": {
                    "positive": ["3", 0],
                    "negative": ["4", 0],
                    "vae": ["1", 2],
                    "image": ["14", 0],
                    "width": self.WIDTH,
                    "height": self.HEIGHT,
                    "length": length,
                    "batch_size": 1,
                    "strength": 1.0,
                },
            }
            wf["6"]["inputs"]["positive"] = ["15", 0]
            wf["6"]["inputs"]["negative"] = ["15", 1]
            wf["9"]["inputs"]["video_latent"] = ["15", 2]
        return wf


def ltx25_frames(target_s: float, fps: int = 25, lo: int = 25, hi: int = 121) -> int:
    """Nearest valid LTX-2.5 frame count for a duration.

    The model needs frames % 8 == 1 (25, 33, ... 121); anything else is
    rejected or silently padded. Rounds to the nearest valid count, then clamps
    to [lo, hi] (1s .. ~4.8s, the native clip length before quality degrades).
    """
    n = round((round(target_s * fps) - 1) / 8) * 8 + 1
    return max(lo, min(hi, n))


def _wire_cropped_guides(wf: dict, pos: list, neg: list, crop_id: str, guider_id: str, one_stage: bool) -> None:
    """Cut appended guide frames out before decode (one-stage) or upsample + refine (two-stage)."""
    wf[crop_id] = {"class_type": "LTXVCropGuides",
                   "inputs": {"positive": pos, "negative": neg, "latent": ["16", 0]}}
    if one_stage:
        wf["30"]["inputs"]["samples"] = [crop_id, 2]
        return
    wf["21"]["inputs"]["samples"] = [crop_id, 2]
    wf[guider_id] = {"class_type": "LTXVDualCFGGuider",
                     "inputs": {"model": ["1", 0], "positive": [crop_id, 0], "negative": [crop_id, 1],
                                "video_cfg": 1.0, "audio_cfg": 1.0}}
    wf["25"]["inputs"]["guider"] = [guider_id, 0]


def add_anchor_guides(wf: dict, image: str, guides: list[tuple[int, float]], one_stage: bool) -> None:
    """Re-anchor an LTX-2.5 clip on its keyframe later in the clip (research 0035), in place.

    ``guides`` is ``[(frame_idx, strength), ...]``; -1 is the last frame. Each becomes an
    ``LTXVAddGuide`` of the same image on stage 1's latent, chained after the start-frame
    conditioning. The appended guide frames are cut out again (``LTXVCropGuides``) before
    the decode, or before the upsample on the two-stage graph, whose refine pass then runs
    on the cropped conditioning, as ``RunPodLtx25IngredientsStrategy`` does.
    """
    wf["60"] = {"class_type": "LoadImage", "inputs": {"image": image}}
    pos, neg, latent = ["7", 0], ["7", 1], wf["10"]["inputs"]["video_latent"]
    for n, (frame_idx, strength) in enumerate(guides):
        nid = str(61 + n)
        wf[nid] = {"class_type": "LTXVAddGuide",
                   "inputs": {"positive": pos, "negative": neg, "vae": ["3", 0], "latent": latent,
                              "image": ["60", 0], "frame_idx": frame_idx, "strength": strength}}
        pos, neg, latent = [nid, 0], [nid, 1], [nid, 2]
    wf["10"]["inputs"]["video_latent"] = latent
    wf["11"]["inputs"].update({"positive": pos, "negative": neg})
    _wire_cropped_guides(wf, pos, neg, "69", "68", one_stage)


def add_ingredients_guide(wf: dict, sheet: str, length: int) -> None:
    """Condition an LTX-2.5 graph on a reference sheet with the Ingredients IC-LoRA, in place.

    The sheet is repeated to ``length`` frames (a static video guide) and added to stage 1
    on top of whatever the graph already conditions on, including an I2V first frame. The
    guide frames are cut out before the decode (one-stage) or before the upsample
    (two-stage, whose refine pass runs the plain model on the cropped conditioning).
    """
    wf["50"] = {"class_type": "LoraLoaderModelOnly",
                "inputs": {"model": ["1", 0], "lora_name": RunPodLtx25IngredientsStrategy.IC_LORA,
                           "strength_model": RunPodLtx25IngredientsStrategy.LORA_STRENGTH}}
    wf["51"] = {"class_type": "GetICLoRAParameters", "inputs": {"iclora_model": ["50", 0]}}
    wf["52"] = {"class_type": "LoadImage", "inputs": {"image": sheet}}
    wf["53"] = {"class_type": "RepeatImageBatch", "inputs": {"image": ["52", 0], "amount": length}}
    wf["54"] = {"class_type": "LTXVAddGuide",
                "inputs": {"positive": ["7", 0], "negative": ["7", 1], "vae": ["3", 0],
                           "latent": wf["10"]["inputs"]["video_latent"], "image": ["53", 0],
                           "frame_idx": 0, "strength": 1.0, "iclora_parameters": ["51", 0]}}
    wf["10"]["inputs"]["video_latent"] = ["54", 2]
    # Stage 1 samples with the LoRA'd model and the guided conditioning ...
    wf["11"]["inputs"].update({"model": ["50", 0], "positive": ["54", 0], "negative": ["54", 1]})
    # ... then the guide frames are cut out.
    _wire_cropped_guides(wf, ["54", 0], ["54", 1], "55", "56", "21" not in wf)


class RunPodLtx25Strategy(RunPodLtx2Strategy):
    """RunPod self-hosted LTX-2.5 (22B distilled, int8-convrot) via ComfyUI.

    The configuration research 0025 recommends: two-stage (stage 1 at half
    resolution on the 8-step distilled schedule, x2 latent upsample, then a
    3-sigma refine at full resolution) with the convolutional VAE decoder.
    On 20 hard Star Wars IV shots it scored 2.7-2.8 against LTX-2.3's 2.05-2.1,
    cut letterboxing from 6/20 shots to 1/20, and costs the same per film.

    Differences from RunPodLtx2Strategy that matter:
      * frames % 8 == 1 (LTX-2.3 tolerated any count).
      * ComfyUI must be >= v0.32 for the nodes; the stock image is v0.30.0.
      * Weights come from the comfyicu/LTX-2.5 mirror, pinned by revision and
        sha256, because the official Lightricks/LTX-2.5 repo is gated behind a
        consent-to-marketing click. The mirror's transformer, VAEs and upscaler
        match the official LFS hashes byte for byte; its int8 text encoder
        differs by 2,412 bytes (header-sized), so that one is pinned to the
        mirror's own hash.
      * The clip carries LTX-2.5's own synced audio (decoded, not discarded).
      * No custom nodes: everything it uses is in core ComfyUI.
    """

    name = "runpod-ltx25"

    COMFYUI_MIN_VERSION = (0, 32, 0)
    COMFYUI_TAG = "v0.39.2"   # the version the pilot ran on

    # 40GB of weights plus the ComfyUI image: the default 50GB does not fit.
    DISK_GB = 120

    MIRROR_REV = "1026e00f808dbd9601911479b22d65b760737dc8"
    _MIRROR = f"https://huggingface.co/comfyicu/LTX-2.5/resolve/{MIRROR_REV}"

    UNET = "ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors"
    TEXT_ENCODER = "gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors"
    VIDEO_VAE = "ltx-2.5-video-vae-conv-bf16.safetensors"
    AUDIO_VAE = "ltx-2.5-audio-vae-bf16.safetensors"
    UPSCALER = "ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors"

    PINNED_MODELS = [
        PinnedModel(f"diffusion_models/{UNET}", f"{_MIRROR}/diffusion_models/{UNET}",
                    "c4279eeff115cbeaca494bd2183e7d768c38fe85a184dc6afbb7159157c44334"),
        PinnedModel(f"text_encoders/{TEXT_ENCODER}", f"{_MIRROR}/text_encoders/{TEXT_ENCODER}",
                    "09a89e084de1a149c3de60cfe9dfd3e5161967eb09eea39e806fcdeffdd568de"),
        PinnedModel(f"vae/{VIDEO_VAE}", f"{_MIRROR}/vae/{VIDEO_VAE}",
                    "685b06ee3d9b2039647698fc4ea33175112462fc374e2777312c907897dfce8d"),
        PinnedModel(f"vae/{AUDIO_VAE}", f"{_MIRROR}/vae/{AUDIO_VAE}",
                    "c52733d37f6a7fb7949c3dc0fb468c6cb2169e4d836983a73babb9f0d54837a5"),
        PinnedModel(f"latent_upscale_models/{UPSCALER}", f"{_MIRROR}/latent_upscale_models/{UPSCALER}",
                    "eb5a71fe4068ee87ccdb1c3aa635e547ca76bd2d30ae20ae889f2c325c0677e8"),
    ]

    # Sigma schedules from the official ComfyUI text_to_video_ltx_2_5 blueprint.
    STAGE1_SIGMAS = "1.0, 0.99375, 0.9875, 0.98125, 0.975, 0.909375, 0.725, 0.421875, 0.0"
    STAGE2_SIGMAS = "0.85, 0.7250, 0.4219, 0.0"
    NEGATIVE_PROMPT = "worst quality, blurry, distorted, low resolution, watermark, subtitles"

    # Re-pin the chain's start frame to the upsampled latent before the refine
    # pass. Stage 2 starts from sigma 0.85, which would otherwise re-noise the
    # conditioned first frame.
    REAPPLY_START_IMAGE_STAGE2 = True

    # Research 0025's "cheapest acceptable" config (--ltx-one-stage): stage 1 only,
    # decoded at half size (640x352), no latent upsample or refine; ~11.8 vs ~20.5
    # GPU-s per output second. Upscale at stitch (decode.py --stitch --scale).
    one_stage = False

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._session.disk_gb = self.DISK_GB

    def _setup_pod_once(self):
        self._setup_pod_with(lambda: (
            self._session.ensure_comfyui_version(self.COMFYUI_MIN_VERSION, self.COMFYUI_TAG),
            self._session.download_pinned_models(self.PINNED_MODELS, timeout=1800),
        ))

    def render_settings(self, entry: dict) -> dict:
        return {**super().render_settings(entry), **({"one_stage": True} if self.one_stage else {})}

    def _target_frames(self, target_s: float) -> int:
        return ltx25_frames(target_s, self.FPS, self.MIN_FRAMES, self.MAX_FRAMES)

    def _build_workflow(self, prompt: str, seed: int, length: int = 97, start_image: str | None = None) -> dict:
        """Two-stage T2V / I2V graph (API format) with native audio.

        Mirrors tools/model_pilot/run_ltx25.py, which the pilot measured, plus
        I2V chaining. The audio latent rides through both stages and is decoded
        at the end; the checkpoint is an audio-video joint model, so the audio
        scaffold is required regardless.
        """
        if length % 8 != 1:
            raise ValueError(f"LTX-2.5 needs frames % 8 == 1, got {length}")
        w1, h1 = self.WIDTH // 2, self.HEIGHT // 2
        wf = {
            "1": {"class_type": "UNETLoader", "inputs": {"unet_name": self.UNET, "weight_dtype": "default"}},
            "2": {"class_type": "CLIPLoader",
                  "inputs": {"clip_name": self.TEXT_ENCODER, "type": "ltxv", "device": "default"}},
            "3": {"class_type": "VAELoader", "inputs": {"vae_name": self.VIDEO_VAE}},
            "4": {"class_type": "VAELoader", "inputs": {"vae_name": self.AUDIO_VAE}},
            "5": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
            "6": {"class_type": "CLIPTextEncode", "inputs": {"text": self.NEGATIVE_PROMPT, "clip": ["2", 0]}},
            "7": {"class_type": "LTXVConditioning",
                  "inputs": {"positive": ["5", 0], "negative": ["6", 0], "frame_rate": float(self.FPS)}},
            "8": {"class_type": "EmptyLTXVLatentVideo",
                  "inputs": {"width": w1, "height": h1, "length": length, "batch_size": 1}},
            "9": {"class_type": "LTXVEmptyLatentAudio",
                  "inputs": {"audio_vae": ["4", 0], "frames_number": length,
                             "frame_rate": self.FPS, "batch_size": 1}},
            "10": {"class_type": "LTXVConcatAVLatent",
                   "inputs": {"video_latent": ["8", 0], "audio_latent": ["9", 0]}},
            "11": {"class_type": "LTXVDualCFGGuider",
                   "inputs": {"model": ["1", 0], "positive": ["7", 0], "negative": ["7", 1],
                              "video_cfg": 1.0, "audio_cfg": 1.0}},
            "12": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler_ancestral"}},
            "13": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
            "14": {"class_type": "ManualSigmas", "inputs": {"sigmas": self.STAGE1_SIGMAS}},
            "15": {"class_type": "SamplerCustomAdvanced",
                   "inputs": {"noise": ["13", 0], "guider": ["11", 0], "sampler": ["12", 0],
                              "sigmas": ["14", 0], "latent_image": ["10", 0]}},
            "16": {"class_type": "LTXVSeparateAVLatent", "inputs": {"av_latent": ["15", 0]}},
            "20": {"class_type": "LatentUpscaleModelLoader", "inputs": {"model_name": self.UPSCALER}},
            "21": {"class_type": "LTXVLatentUpsampler",
                   "inputs": {"samples": ["16", 0], "upscale_model": ["20", 0], "vae": ["3", 0]}},
            "22": {"class_type": "LTXVConcatAVLatent",
                   "inputs": {"video_latent": ["21", 0], "audio_latent": ["16", 1]}},
            # Stage 2 uses a fixed noise seed, as in the pilot's measured graph.
            "23": {"class_type": "RandomNoise", "inputs": {"noise_seed": 42}},
            "24": {"class_type": "ManualSigmas", "inputs": {"sigmas": self.STAGE2_SIGMAS}},
            "25": {"class_type": "SamplerCustomAdvanced",
                   "inputs": {"noise": ["23", 0], "guider": ["11", 0], "sampler": ["12", 0],
                              "sigmas": ["24", 0], "latent_image": ["22", 0]}},
            "26": {"class_type": "LTXVSeparateAVLatent", "inputs": {"av_latent": ["25", 0]}},
            "30": {"class_type": "VAEDecodeTiled",
                   "inputs": {"samples": ["26", 0], "vae": ["3", 0], "tile_size": 512, "overlap": 64,
                              "temporal_size": 64, "temporal_overlap": 16}},
            "31": {"class_type": "LTXVAudioVAEDecode", "inputs": {"samples": ["26", 1], "audio_vae": ["4", 0]}},
            "32": {"class_type": "CreateVideo", "inputs": {"images": ["30", 0], "audio": ["31", 0],
                                                           "fps": float(self.FPS)}},
            "33": {"class_type": "SaveVideo",
                   "inputs": {"video": ["32", 0], "filename_prefix": "lossy", "format": "mp4", "codec": "h264"}},
        }
        if start_image:
            # I2V chaining: condition this part's first frame on the previous
            # part's last frame (see RunPodLtx2Strategy._build_workflow and
            # research/0023). LTXVImgToVideo replaces EmptyLTXVLatentVideo at
            # stage 1; its conditioning must flow through LTXVConditioning.
            wf["40"] = {"class_type": "LoadImage", "inputs": {"image": start_image}}
            wf["41"] = {"class_type": "LTXVImgToVideo",
                        "inputs": {"positive": ["5", 0], "negative": ["6", 0], "vae": ["3", 0],
                                   "image": ["40", 0], "width": w1, "height": h1, "length": length,
                                   "batch_size": 1, "strength": 1.0}}
            wf["7"]["inputs"]["positive"] = ["41", 0]
            wf["7"]["inputs"]["negative"] = ["41", 1]
            wf["10"]["inputs"]["video_latent"] = ["41", 2]
            if self.REAPPLY_START_IMAGE_STAGE2 and not self.one_stage:
                wf["42"] = {"class_type": "LTXVImgToVideoInplace",
                            "inputs": {"vae": ["3", 0], "image": ["40", 0], "latent": ["21", 0],
                                       "strength": 1.0, "bypass": False}}
                wf["22"]["inputs"]["video_latent"] = ["42", 0]
        if self.one_stage:
            # tools/model_pilot/run_ltx25.py --variant onestage: decode stage 1's output.
            for node in ("20", "21", "22", "23", "24", "25", "26"):
                del wf[node]
            wf["30"]["inputs"]["samples"] = ["16", 0]
            wf["31"]["inputs"]["samples"] = ["16", 1]
        return wf


class RunPodLtx25IngredientsStrategy(RunPodLtx25Strategy):
    """LTX-2.5 conditioned on a per-shot reference sheet (research 0029, arm I).

    Lightricks' Ingredients IC-LoRA keeps characters on-model by conditioning every
    frame on one composite image of them (see ingredients.py). Same two-stage graph
    as RunPodLtx25Strategy, with the guide added at stage 1 and cut out again
    before the upsample, so the refine pass is the plain one that is already
    measured. Built from core ComfyUI nodes only (LoraLoaderModelOnly ->
    GetICLoRAParameters -> LTXVAddGuide -> LTXVCropGuides, present in the pinned
    v0.39.2), not the ComfyUI-LTXVideo custom node the vendor workflow uses.

    Only runs through ``decode.py --ab-manifest``: the sheet is per shot and the
    manifest job carries it as ``start_image`` (the same field the keyframe arm
    uses for its first frame, and the one RunPodVaceStrategy already reuses for a
    reference image). The prompt is the manifest's, already in the two-part form.

    The adapter is gated on Hugging Face. ``__init__`` checks access with
    HF_TOKEN before any pod exists, so a missing click costs nothing.
    """

    name = "runpod-ltx25-ingredients"

    IC_LORA_REPO = "Lightricks/LTX-2.5-22b-IC-LoRA-Ingredients"
    IC_LORA_GATE_URL = f"https://huggingface.co/{IC_LORA_REPO}"
    IC_LORA_REV = "5f83f6f7e5e6cd6eadfade02a57f03b9212d6434"   # repo head read 2026-11-15
    IC_LORA = "ltx-2.5-22b-ic-lora-ingredients-0.9.safetensors"

    PINNED_MODELS = RunPodLtx25Strategy.PINNED_MODELS + [
        PinnedModel(f"loras/{IC_LORA}",
                    f"https://huggingface.co/{IC_LORA_REPO}/resolve/{IC_LORA_REV}/{IC_LORA}",
                    "ff873a5beada3c579a8137c7c53343916f78bcc9a529ba910143073fe8715e95",
                    gate_url=IC_LORA_GATE_URL),
    ]

    LORA_STRENGTH = 1.0   # the card's setting (research 0029 2d); CFG 1 and 8 steps are already the base graph's

    def __init__(self, *args, **kwargs):
        check_gated_access(self.PINNED_MODELS, os.environ.get("HF_TOKEN"))
        super().__init__(*args, **kwargs)

    def generate(self, *args, **kwargs):
        raise SystemExit(f"{self.name} has no sheet source in the normal decode path yet; "
                         "run it with --ab-manifest (research 0029, arm I).")

    def _build_workflow(self, prompt: str, seed: int, length: int = 97, start_image: str | None = None) -> dict:
        """The base two-stage graph plus the reference-sheet guide.

        ``start_image`` is the sheet's filename in the pod's input dir (not an I2V
        first frame here). The sheet is repeated to ``length`` frames, a static
        video guide, as the adapter expects.
        """
        if not start_image:
            raise ValueError(f"{self.name} needs a reference sheet (start_image) for every clip")
        wf = super()._build_workflow(prompt, seed, length=length, start_image=None)
        add_ingredients_guide(wf, start_image, length)
        return wf


class _PodComfyRunner:
    """``keyframes.ComfyRunner`` over a RunPod strategy's pod: boots it the way
    ``generate`` would (with setup retry), uploads by scp, runs a graph, fetches the image."""

    IMAGE_TIMEOUT_S = 600   # the first image also loads ~12 GB of klein weights

    def __init__(self, strategy: "RunPodLtx25Strategy"):
        self.strategy = strategy

    def ensure_ready(self) -> None:
        self.strategy._ensure_pod()

    def upload(self, png: bytes) -> str | None:
        import hashlib
        local = os.path.join(tempfile.gettempdir(), f"klein_ref_{hashlib.sha256(png).hexdigest()[:16]}.png")
        with open(local, "wb") as f:
            f.write(png)
        return self.strategy._upload_image(local)

    def run(self, graph: dict) -> bytes | None:
        session = self.strategy._session
        hist = session.submit_workflow(graph, timeout=self.IMAGE_TIMEOUT_S)
        if not hist:
            return None
        for out in hist.get("outputs", {}).values():
            for img in out.get("images", []):
                return session.download_output(img)
        return None


class RunPodLtx25KeyframeStrategy(RunPodLtx25Strategy):
    """LTX-2.5 that starts each human-character shot from a drawn first frame (research 0029, arm K).

    Before the video pass, ``prepare`` draws one head-and-shoulders reference sheet
    per person (each checked against the others so no two look alike) and, for every
    shot whose characters are all sheeted people, one first frame from those sheets
    and the shot's own prompt. ``generate`` then runs the usual LTX-2.5 two-stage
    graph with that frame as part 0's start image. In the 16-shot Seinfeld trial this
    took the blind "same person" score from 3.5 to 5.0 and face cosine from 0.23 to 0.55.

    Everything the shot map or the image editor cannot cover decodes exactly as
    ``runpod-ltx25`` would: shots with no character, with a ``keep_name`` design
    character (droid, Vader, trooper), with a person who has no sheet, and any shot
    whose keyframe could not be made or uploaded. A failed keyframe never fails a shot.
    A missing prerequisite (RUNPOD_API_KEY or FAL_KEY, face models) does stop the run,
    before any pod: silently decoding a whole film from text would hide the misconfiguration.

    Where klein runs (``--keyframe-generator``): ``pod`` (default) draws on the same pod,
    after boot and before the first clip, then unloads klein so LTX gets the card; ``fal``
    draws on fal's API before any pod. Task 0017 measured both on SW4 684-710: the pod's
    keyframe face cosine to the sheet is 0.685 against fal's 0.656 on the same shots, at
    about 10 s of A40 time per image (research 0029, "Self-hosted klein on the pod").

    ``--keyframe-mixed-shots`` (research 0034) also keyframes a shot that holds people AND
    design characters: the people from their sheets, the design characters from their text.

    ``--keyframe-end-frame S`` (research 0042) also draws each keyframed single-clip shot's
    end frame (the same shot a moment later, from the first frame and the sheets) and pins
    it as the clip's last frame at strength S. Off by default and not recommended: on SW4 klein
    drew broken or near-copy end frames and 8 of 14 shots were damaged.

    Opt-in: ``--strategy runpod-ltx25-keyframe``. Nothing else changes.
    """

    name = "runpod-ltx25-keyframe"

    FAL_CAP_USD = 1.0      # estimated fal spend this run may make; RunPod has its own cap
    GENERATORS = ("fal", "pod")
    DEFAULT_GENERATOR = "pod"     # passed the task 0017 pod check (research 0029)
    POD_SECONDS_PER_IMAGE = 10.0  # measured wall time per keyframe on an A40, incl. polling (task 0017)

    # Defaults for object.__new__ dry-run probes (decode.py) which skip __init__.
    _mixed_shots = False
    _end_frame = 0.0
    _anchor_end = 0.0
    _anchor_mid = 0.0
    _ingredients = False
    _sheet = None
    _anchor = None
    _end = None
    _end_frames: dict[int, str] = {}
    _generator_kind = DEFAULT_GENERATOR
    _fal_cap_usd = FAL_CAP_USD

    # FLUX.2 klein 4B for --keyframe-generator pod: the official ComfyUI template's files,
    # pinned by revision and sha256 (HF API, 22 Nov 2026). Ungated, Apache-2.0. ~12.5 GB.
    _KLEIN_BFL = ("https://huggingface.co/black-forest-labs/FLUX.2-klein-4b-fp8/resolve/"
                  "5b4408e59397a4a37ccb46afe426d8ed86379441")
    _KLEIN_COMFY = ("https://huggingface.co/Comfy-Org/Flux-2-Klein-4B/resolve/"
                    "5b3abca5c0dc1ecd4eaf3340868d09063fc1c965/split_files")
    KLEIN_MODELS = [
        PinnedModel(f"diffusion_models/{KLEIN_UNET}", f"{_KLEIN_BFL}/{KLEIN_UNET}",
                    "97ed34fe0567e436200f2faee3939b88f2b5d99f8af2a4dc16532c4245c0ccb6"),
        PinnedModel(f"text_encoders/{KLEIN_TEXT_ENCODER}", f"{_KLEIN_COMFY}/text_encoders/{KLEIN_TEXT_ENCODER}",
                    "6c671498573ac2f7a5501502ccce8d2b08ea6ca2f661c458e708f36b36edfc5a"),
        PinnedModel(f"vae/{KLEIN_VAE}", f"{_KLEIN_COMFY}/vae/{KLEIN_VAE}",
                    "868fe7b343cc8f3a19dbcfcafbc3d5f888802be3f89bd81b65b3621a066ce8f3"),
    ]

    def __init__(self, output_dir: str = "", *args, generator: KeyframeGenerator | None = None,
                 embedder: FaceEmbedder | None = None, fal_cap_usd: float = FAL_CAP_USD,
                 keyframe_generator: str = DEFAULT_GENERATOR, mixed_shots: bool = False,
                 anchor_end: float = 0.0, anchor_mid: float = 0.0, ingredients: bool = False,
                 end_frame: float = 0.0, **kwargs):
        if end_frame and (anchor_end or anchor_mid or ingredients):
            raise ValueError("an end frame, keyframe anchors and ingredients all add guides; use one")
        if ingredients:
            if anchor_end or anchor_mid:
                raise ValueError("ingredients and keyframe anchors both add guides; use one")
            # Before the session exists, so a closed gate costs nothing.
            check_gated_access(RunPodLtx25IngredientsStrategy.PINNED_MODELS, os.environ.get("HF_TOKEN"))
        super().__init__(output_dir, *args, **kwargs)
        self._ingredients = ingredients
        self._panels_for: dict[int, tuple[str, ...]] = {}   # keyframe shot -> its characters
        self._sheet: tuple[str, list] | None = None   # (pod-side sheet, panels) of the shot being generated
        self._mixed_shots = mixed_shots
        for label, s in (("anchor_end", anchor_end), ("anchor_mid", anchor_mid), ("end_frame", end_frame)):
            if not 0.0 <= s <= 1.0:
                raise ValueError(f"{label} must be in [0, 1], got {s}")
        self._anchor_end = anchor_end
        self._anchor_mid = anchor_mid
        self._anchor: str | None = None   # pod-side keyframe of the shot being generated
        self._end_frame = end_frame
        self._end_frames: dict[int, str] = {}   # keyframe shot -> local end-frame PNG
        self._end: str | None = None      # pod-side end frame of the shot being generated
        if keyframe_generator not in self.GENERATORS:
            raise ValueError(f"keyframe_generator must be one of {self.GENERATORS}, got {keyframe_generator!r}")
        self._generator_kind = keyframe_generator
        if keyframe_generator == "pod":
            # The pod boot downloads klein beside LTX; _setup_pod_once reads self.PINNED_MODELS.
            self.PINNED_MODELS = RunPodLtx25Strategy.PINNED_MODELS + self.KLEIN_MODELS
        if ingredients:
            self.PINNED_MODELS = self.PINNED_MODELS + [
                m for m in RunPodLtx25IngredientsStrategy.PINNED_MODELS if m not in self.PINNED_MODELS]
        self._output_dir = output_dir
        self._generator = generator
        self._embedder = embedder
        self._fal_cap_usd = fal_cap_usd
        self._keyframes: dict[int, str] = {}        # shot -> local PNG, set by prepare()
        self.fallbacks: dict[int, Fallback] = {}    # shot -> why it decodes from text

    def _get_generator(self) -> KeyframeGenerator:
        if self._generator is None:
            kf_dir = manifest.keyframes_dir(self._output_dir)
            if self._generator_kind == "pod":
                self._generator = PodKleinGenerator(_PodComfyRunner(self),
                                                    timing_log=os.path.join(kf_dir, "timing.jsonl"))
            else:
                self._generator = FalKleinGenerator(self._fal_cap_usd,
                                                    cost_log=os.path.join(kf_dir, "cost.jsonl"))
        return self._generator

    def _get_embedder(self) -> FaceEmbedder:
        if self._embedder is None:
            self._embedder = faces.FaceIdentity.from_env()
        return self._embedder

    def plan(self, entries: list[dict]) -> list[ShotRoute]:
        """Which shots get a keyframe and why the rest do not. Pure: no files, no network."""
        return [plan_route(e["index"], self._character_shot_map.get(e["index"], []),
                           self._characters_by_name, self._cap_to_most_prominent, self._mixed_shots)
                for e in entries]

    def render_settings(self, entry: dict) -> dict:
        settings = super().render_settings(entry)
        route = self.plan([entry])[0]
        if not route.keyframe:   # renders as plain LTX-2.5, whatever the keyframe options are
            return settings
        options = {"designs_from_text": bool(route.designs), "ingredients": self._ingredients,
                   "anchor_end": self._anchor_end, "anchor_mid": self._anchor_mid,
                   "end_frame": self._takes_end_frame(entry) and self._end_frame}
        return {**settings, "keyframe_generator": self._generator_kind, **{k: v for k, v in options.items() if v}}

    def _editor_prompt(self, entry: dict, route: ShotRoute) -> str:
        """The editor's prompt for a shot's first frame: its part-0 video prompt, reframed."""
        n_parts = len(self._target_durations(entry["duration_s"]))
        text = self._part_prompt(self.format_prompt(entry), entry, 0, n_parts)
        # A mixed shot's design characters are drawn from words. Each is named to the
        # editor as sheet-less; the identity cap may have left its block out of the
        # video prompt, so a missing block is added in full.
        others = []
        for name in route.designs:
            char = self._characters_by_name[name]
            label = char.get("display_name") or name
            desc = (char.get("description") or "").strip()
            if desc and desc not in text:
                others.append(f"{label}: {desc}")
            else:
                others.append(f"{label}, as described in the scene.")
        return keyframe_prompt(text, len(route.characters), [strip_frame_shape(o) for o in others])

    def _sheet_order(self, routes: list[ShotRoute]) -> list[str]:
        """Most-prominent first, so the lead characters keep their first draw and any
        reseeding falls on the minor ones."""
        names = {c for r in routes if r.keyframe for c in r.characters}
        return sorted(names, key=lambda n: (-len(self._characters_by_name[n].get("shots", [])), n))

    def _takes_end_frame(self, entry: dict) -> bool:
        """Only a shot rendered as one clip, with an action to end on.

        A split shot's parts chain from one another, so one end image pinned on each
        would pull every part to the end of the shot.
        """
        action = ((entry.get("description") or {}).get("action") or "").strip()
        return bool(action) and len(self._target_durations(entry["duration_s"])) == 1

    def _end_job(self, route: ShotRoute, entry: dict, first_frame: str) -> KeyframeJob:
        desc = entry["description"]
        prompt = end_keyframe_prompt(desc["action"], desc.get("camera_movement") or "", len(route.characters))
        with open(first_frame, "rb") as f:
            first = f.read()
        prompt = strip_frame_shape(strip_character_names(prompt, self._all_character_names()))
        return KeyframeJob(route.shot, route.characters, prompt, follows=first)

    def prepare(self, entries: list[dict]) -> None:
        routes = self.plan(entries)
        self.fallbacks = {r.shot: r.fallback for r in routes if not r.keyframe}
        self._keyframes = {}
        self._end_frames = {}
        todo = [r for r in routes if r.keyframe]
        self._panels_for = {r.shot: r.characters for r in todo}
        print(f"Keyframes: {len(todo)} of {len(routes)} shots start from a drawn first frame; "
              f"{len(routes) - len(todo)} decode from text.")
        if not todo:
            return
        generator, embedder = self._get_generator(), self._get_embedder()
        generator.preflight()
        try:
            embedder.preflight()
        except faces.FaceModelsMissing as e:   # the sheet gate needs them; stop before any pod
            raise KeyframeSetupError(f"{e} The sheet distinctness gate needs them.") from e
        names = self._sheet_order(routes)
        try:
            people = {n: c["description"] for n, c in self._characters_by_name.items()
                      if c.get("description") and not manifest.is_design(c)}
            sheets = make_sheets(names, people, generator, embedder,
                                 DiskCache(manifest.character_sheets_dir(self._output_dir)))
            by_shot = {e["index"]: e for e in entries}
            jobs = [KeyframeJob(r.shot, r.characters, self._editor_prompt(by_shot[r.shot], r)) for r in todo]
            cache = DiskCache(manifest.keyframes_dir(self._output_dir))
            self._keyframes, failed = make_keyframes(
                jobs, sheets, generator, cache, (self.WIDTH, self.HEIGHT))
            if self._end_frame > 0:
                # Drawn while klein is still loaded, each from the shot's first frame.
                end_jobs = [self._end_job(r, by_shot[r.shot], self._keyframes[r.shot]) for r in todo
                            if r.shot in self._keyframes and self._takes_end_frame(by_shot[r.shot])]
                self._end_frames, _ = make_keyframes(
                    end_jobs, sheets, generator, cache, (self.WIDTH, self.HEIGHT))
                print(f"End frames: {len(self._end_frames)} of {len(self._keyframes)} keyframed shots "
                      "also pin an end frame.")
        finally:
            if getattr(generator, "used_pod", False):
                # klein shares the card with LTX-2.5, which needs most of it: unload
                # klein before the first video graph loads LTX.
                self._session.unload_models()
        self.fallbacks.update(failed)
        if failed:
            print(f"Keyframes: {len(failed)} shots fall back to text "
                  f"({', '.join(sorted({f.value for f in failed.values()}))}).")

    # How the pipeline's 2x2 character sheet is described to the Ingredients adapter.
    SHEET_VIEWS = (" Head and shoulders, shown four times from multiple angles in a 2x2 grid "
                   "on a plain grey background.")

    def _upload_reference_sheet(self, shot_index: int) -> tuple[str, list]:
        """Compose the shot's characters' sheets into one Ingredients reference and upload it.

        Raises rather than degrading: an unguided clip would pass for an Ingredients one.
        """
        import cv2
        panels = []
        for name in self._panels_for[shot_index]:
            path = os.path.join(manifest.character_sheets_dir(self._output_dir), f"{name}_sheet.png")
            image = cv2.imread(path)
            if image is None:
                raise RuntimeError(f"shot {shot_index}: no character sheet at {path}")
            panels.append(SheetPanel("Character", self._characters_by_name[name]["description"]
                                     + self.SHEET_VIEWS, image))
        out_dir = os.path.join(self._output_dir, "ingredient_sheets")
        os.makedirs(out_dir, exist_ok=True)
        local = os.path.join(out_dir, f"ing_{shot_index:04d}.png")
        with manifest.writing(local) as part:
            cv2.imwrite(part, compose_sheet(panels, self.WIDTH, self.HEIGHT))
        remote = self._upload_image(local)
        if remote is None:
            raise RuntimeError(f"shot {shot_index}: reference sheet upload failed")
        return remote, panels

    def _first_part_start_image(self, shot_index: int) -> str | None:
        self._anchor = None
        self._sheet = None
        self._end = None
        local = self._keyframes.get(shot_index)
        if local is None:
            return None
        remote = self._upload_image(local)
        if remote is None and self._reprovision_if_pod_gone():
            remote = self._upload_image(local)   # the pod died since the last clip, not the upload
        if remote is None:
            self.fallbacks[shot_index] = Fallback.UPLOAD_FAILED
            print(f"  Shot {shot_index}: keyframe upload failed; generating from text")
        self._anchor = remote
        end = self._end_frames.get(shot_index)
        if remote is not None and end is not None:
            self._end = self._upload_image(end)
            if self._end is None:
                print(f"  Shot {shot_index}: end frame upload failed; first frame only")
            else:
                print(f"  Shot {shot_index}: end frame pinned at strength {self._end_frame}")
        if self._ingredients:
            if remote is None:
                raise RuntimeError(f"shot {shot_index}: keyframe upload failed")
            self._sheet = self._upload_reference_sheet(shot_index)
        return remote

    def _build_clip_workflow(self, prompt: str, seed: int, frames: int, start_image: str | None = None) -> dict:
        sheet = self._sheet
        if sheet:
            prompt = format_sheet_prompt(sheet[1], prompt)
        wf = super()._build_clip_workflow(prompt, seed, frames, start_image=start_image)
        guides = [(-1, self._anchor_end)] if self._anchor_end > 0 else []
        if self._anchor_mid > 0:
            guides.insert(0, ((frames - 1) // 2, self._anchor_mid))
        if self._anchor and guides:
            add_anchor_guides(wf, self._anchor, guides, self.one_stage)
        if self._end:
            add_anchor_guides(wf, self._end, [(-1, self._end_frame)], self.one_stage)
        if sheet:
            add_ingredients_guide(wf, sheet[0], frames)
        return wf

    def describe_plan(self, entries: list[dict]) -> list[str]:
        """The dry-run report: one line per shot, then what a real run would make and cost."""
        routes = self.plan(entries)
        by_shot = {e["index"]: e for e in entries}
        lines = []
        for r in routes:
            if r.keyframe:
                drawn = f"  (+ text: {'+'.join(r.designs)})" if r.designs else ""
                lines.append(f"  shot {r.shot:<5} KEYFRAME  {'+'.join(r.characters)}{drawn}")
            else:
                lines.append(f"  shot {r.shot:<5} text      {r.fallback.value}")
        todo = [r for r in routes if r.keyframe]
        names = self._sheet_order(routes)
        if self._end_frame > 0:
            ends = [r.shot for r in todo if self._takes_end_frame(by_shot[r.shot])]
            lines.append(f"End frames to draw: {len(ends)} of {len(todo)} keyframe shots "
                         f"(strength {self._end_frame}; split shots get none).")
        else:
            ends = []
        w, h = self.WIDTH, self.HEIGHT
        sheet_usd = len(names) * FalKleinGenerator.price_sheet() * SHEET_ATTEMPTS
        frame_usd = sum(FalKleinGenerator.price_keyframe(len(r.characters), (w, h)) for r in todo)
        frame_usd += sum(FalKleinGenerator.price_keyframe(len(r.characters) + 1, (w, h))
                         for r in todo if r.shot in ends)
        by_reason: dict[str, int] = {}
        for r in routes:
            if r.fallback:
                by_reason[r.fallback.value] = by_reason.get(r.fallback.value, 0) + 1
        lines.append(f"{len(todo)} keyframe shots, {len(routes) - len(todo)} text shots "
                     f"({', '.join(f'{k} {v}' for k, v in sorted(by_reason.items())) or 'none'}).")
        lines.append(f"Sheets to draw ({len(names)}, head-and-shoulders, most prominent first): "
                     f"{', '.join(names) or 'none'}")
        if todo:
            lines.append(f"First keyframe prompt (shot {todo[0].shot}): "
                         f"{self._editor_prompt(by_shot[todo[0].shot], todo[0])}")
        if self._generator_kind == "pod":
            images = len(names) * SHEET_ATTEMPTS + len(todo) + len(ends)
            lines.append(f"Pod klein: <= {images} images ({SHEET_ATTEMPTS} draws per sheet) at about "
                         f"{self.POD_SECONDS_PER_IMAGE:.0f} s each (~{images * self.POD_SECONDS_PER_IMAGE / 60:.0f} "
                         "min of pod time) plus the klein download at boot; no fal spend.")
        else:
            lines.append(f"fal estimate, upper bound: sheets <= ${sheet_usd:.2f} "
                         f"({SHEET_ATTEMPTS} draws each), keyframes <= ${frame_usd:.2f}; "
                         f"capped at ${self._fal_cap_usd:.2f}. RunPod cost is the same as runpod-ltx25.")
        return lines


class RunPodVaceStrategy(CharacterIdentityMixin, RunPodWanStrategy):
    """RunPod self-hosted Wan 2.1 VACE-1.3B -- reference-conditioned video generation."""

    name = "runpod-vace"

    VACE_MODELS = [
        (
            "vae/wan_2.1_vae.safetensors",
            "https://huggingface.co/Comfy-Org/Wan_2.1_ComfyUI_repackaged/resolve/main/split_files/vae/wan_2.1_vae.safetensors",
        ),
        (
            "text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors",
            "https://huggingface.co/Comfy-Org/Wan_2.1_ComfyUI_repackaged/resolve/main/split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors",
        ),
        (
            "diffusion_models/wan2.1_vace_1.3B_fp16.safetensors",
            "https://huggingface.co/Comfy-Org/Wan_2.1_ComfyUI_repackaged/resolve/main/split_files/diffusion_models/wan2.1_vace_1.3B_fp16.safetensors",
        ),
        # T2V model needed for shots without character references (fallback workflow)
        (
            "diffusion_models/wan2.1_t2v_1.3B_fp16.safetensors",
            "https://huggingface.co/Comfy-Org/Wan_2.1_ComfyUI_repackaged/resolve/main/split_files/diffusion_models/wan2.1_t2v_1.3B_fp16.safetensors",
        ),
    ]

    def __init__(
        self,
        output_dir: str = "",
        keep_pod: bool | int = False,
        concurrent_audio: bool = False,
        portraits: dict | None = None,
        character_shot_map: dict | None = None,
        characters_data: dict | None = None,
    ):
        super().__init__(output_dir, keep_pod, concurrent_audio)
        self._portraits = portraits or {}
        self._uploaded_portraits: dict = {}  # name -> remote filename
        self._init_character_identity(character_shot_map, characters_data)

    def _setup_pod_once(self):
        self._setup_pod_with(
            lambda: (self._session.download_models(self.VACE_MODELS), self._upload_portraits()),
            audio=True,
            no_ssh_warning="  Warning: No SSH access.",
        )

    def _upload_portraits(self):
        """Upload character portrait images to the pod's ComfyUI input directory."""
        if not self._portraits:
            return
        from runpod_pod import COMFYUI_DIR
        remote_dir = f"{COMFYUI_DIR}/input"
        local_paths = list(self._portraits.values())
        result = self._session.scp_to(local_paths, remote_dir, timeout=30)
        if result.returncode == 0:
            for name in self._portraits:
                self._uploaded_portraits[name] = f"{name}.png"
            print(f"  Uploaded {len(self._portraits)} portraits")
        else:
            print(f"  Warning: Failed to upload portraits: {result.stderr.strip()}")

    def _build_vace_workflow(self, prompt: str, seed: int, length: int, reference_image: str) -> dict:
        """Build ComfyUI API-format workflow for VACE reference-to-video."""
        return {
            "1": {
                "class_type": "UNETLoader",
                "inputs": {
                    "unet_name": "wan2.1_vace_1.3B_fp16.safetensors",
                    "weight_dtype": "default",
                },
            },
            "2": {
                "class_type": "CLIPLoader",
                "inputs": {
                    "clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors",
                    "type": "wan",
                    "device": "default",
                },
            },
            "3": {
                "class_type": "VAELoader",
                "inputs": {
                    "vae_name": "wan_2.1_vae.safetensors",
                },
            },
            "4": {
                "class_type": "CLIPTextEncode",
                "inputs": {
                    "text": prompt,
                    "clip": ["2", 0],
                },
            },
            "5": {
                "class_type": "CLIPTextEncode",
                "inputs": {
                    "text": "\u4f4e\u8d28\u91cf, \u6a21\u7cca, \u53d8\u5f62, \u5931\u771f, \u6c34\u5370, \u6587\u5b57, \u5b57\u5e55, \u4f4e\u5206\u8fa8\u7387, \u8fc7\u66dd, \u6b20\u66dd",
                    "clip": ["2", 0],
                },
            },
            "6": {
                "class_type": "ModelSamplingSD3",
                "inputs": {
                    "shift": 8.0,
                    "model": ["1", 0],
                },
            },
            "7": {
                "class_type": "LoadImage",
                "inputs": {
                    "image": reference_image,
                },
            },
            "8": {
                "class_type": "WanVaceToVideo",
                "inputs": {
                    "positive": ["4", 0],
                    "negative": ["5", 0],
                    "vae": ["3", 0],
                    "width": 848,
                    "height": 480,
                    "length": length,
                    "batch_size": 1,
                    "strength": 1.0,
                    "reference_image": ["7", 0],
                },
            },
            "9": {
                "class_type": "KSampler",
                "inputs": {
                    "seed": seed,
                    "steps": 20,
                    "cfg": 6.0,
                    "sampler_name": "uni_pc",
                    "scheduler": "simple",
                    "denoise": 1.0,
                    "model": ["6", 0],
                    "positive": ["8", 0],
                    "negative": ["8", 1],
                    "latent_image": ["8", 2],
                },
            },
            "10": {
                "class_type": "TrimVideoLatent",
                "inputs": {
                    "samples": ["9", 0],
                    "trim_amount": ["8", 3],
                },
            },
            "11": {
                "class_type": "VAEDecode",
                "inputs": {
                    "samples": ["10", 0],
                    "vae": ["3", 0],
                },
            },
            "12": {
                "class_type": "SaveWEBM",
                "inputs": {
                    "filename_prefix": "lossy",
                    "fps": 16,
                    "lossless": False,
                    "quality": 80,
                    "method": "default",
                    "crf": 20,
                    "codec": "vp9",
                    "images": ["11", 0],
                },
            },
        }

    def _build_clip_workflow(self, prompt: str, seed: int, frames: int, start_image: str | None = None) -> dict:
        """Use VACE reference conditioning when a reference image is given,
        else fall back to the parent's plain T2V workflow."""
        if start_image:
            return self._build_vace_workflow(prompt, seed, length=frames, reference_image=start_image)
        return super()._build_clip_workflow(prompt, seed, frames)

    def _part_prompt(self, prompt: str, entry: dict | None, part_idx: int, n_parts: int) -> str:
        return prompt

    def _first_part_start_image(self, shot_index: int) -> str | None:
        char_names = self._character_shot_map.get(shot_index, [])
        if not char_names:
            return None
        return self._uploaded_portraits.get(char_names[0])
