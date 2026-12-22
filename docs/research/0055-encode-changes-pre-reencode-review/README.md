---
id: 0055-encode-changes-pre-reencode-review
type: note
purpose: "Sceptical review of the 20 Dec encode changes (stage-3 dialogue roster, 'none of these' cast, identity cleaner, voice sex filter, name strip, stitch audio) before the paid SW4 re-encode from stage 3: what would make us pay twice, and what was fixed."
scope: ["research", "encode", "full-run", "star-wars"]
tags: ["research", "review", "preflight", "cast", "identity", "voice-casting", "no-manual-tweaks", "star-wars"]
related:
  - "research/0052-sw4-v7-pre-render-defects/README.md"
  - "research/0048-sw4-dress-rehearsal/README.md"
  - "research/0054-sw4-money-sheet/README.md"
  - "design/adr/0011-no-manual-tweaks.md"
---

# Review of the 20 Dec encode changes before the SW4 re-encode (20 Dec 2026)

Steady task `113fa923`. Spend **$0**: no Gemini, RunPod or fal call, no re-encode, no render,
nothing written to budgie. TMDB's free credits API was called to get cast lists for other films.

Vision alignment: Have an online presence (the SW4 reconstruction promised on r/StableDiffusion).

## Answer

**The re-encode can go ahead once three things are settled. Five bugs were found and fixed here.**
None of the reviewed commits has an SW4-specific rule; film names only appear in docstrings.

1. **Identity cleaner left broken text in person blocks** (fixed). On the stage-3 style blocks
   in the cached encodes, 16 of 88 came out with dangling pieces: "He has a determined.", "Her
   features suggest a kind.", "a youthful, somewhat face", "He has a stocky build, often.", "He
   has is frequently observed". One was wrong, not just broken: Luke's "blonde hair and fair
   skin, typically seen wearing simple tunics, often white" became "blonde hair, often white".
   Two lead sentences were dropped whole, taking the sex and age with them. Sex and age matter
   beyond the block: `voice_casting.speaker_sex` and stage 4's candidate text read them from the
   **first sentence** (`speaker_voices.traits_of`). After the fix: 0 leads lost and the dangling
   pieces above are gone. The review phase found that the first version of the fix still left some
   ("His brow is often set.", "She is typically depicted.", "Its age, gender, skin tone, hair.")
   and fixed those too. A few awkward joins remain, all from the older "with" rescue ("lawyer with
   colleagues", "carries a pack with a pipe", the Mole's "In various scenes with ...", "The figure
   is entirely, with no visible skin").
   On v7's 12 real identity blocks (0052's offline set) the fixed cleaner gives the same output
   as before, character for character.
2. **Stage 3 hid errors in its own supervised pass** (fixed). `run_stage3` wrapped both the
   TMDB fetch and `_run_supervised_stage3` in one `except Exception`. A Gemini error (or a bug in
   the new dialogue rule) printed "TMDB fetch failed" and wrote the **unsupervised top-5
   roster** instead. That would cost a paid `cast` pass if nobody read the warning. Now only a
   failed fetch falls back.
3. **A stage 3 re-run left stale cast state behind** (fixed). `cast` writes
   `characters.pre_cast.json` only if it is missing, and `identity` trusts it as stage 3's
   read. Re-running stage 3 in the same dir (the 0052 runbook says to stop and check Owen's
   description, so a second try is likely) kept the old copy. An unfinished `cast_pass.json`
   was also resumed against a new registry. Now stage 3 removes the old pre-cast copy, and the
   cast log stores a registry hash (`cast_registry_key`) and starts over when the hash differs.
4. **The $10 ledger cap is about 6% above the projected spend.** See [Spend](#spend). Will needs
   to choose: accept a likely stop near the end (every step resumes, nothing is paid twice
   except one unfinished `stage4` run) or allow $12.
5. **The dialogue rule is safe for SW4, risky for other films.** It is filed as Steady task
   `e8af4e94`, not fixed here. See [stage 3](#stage-3-dialogue-rule-7651fdb-1daeb8d).

## Commit by commit

Each finding is tagged [verified] (run or read in code here), [inferred] or [not checked].

### Stage 3 dialogue rule (7651fdb, 1daeb8d)

- **Works on SW4** [verified]. On v2's cached `shots.json` with live TMDB credits, the rule
  matches 15 credited names, all real people in the story (Uncle Owen 302/303/309/616/617, Gold
  Leader, Gold Five...). Not every matched shot shows them: on 84 C-3PO calls for R2-D2, and on
  535 Obi-Wan talks about Vader. The v2 roster already has all 15, so it adds nothing there (the
  rule never grows an existing entry). On v3's roster it adds Owen, Gold Leader and Gold Five (0052
  addendum). Two shots in `stormtrooper`'s spoken list, 1100 and 1100, are the same shot
  (duplicate lines). That is harmless because stub shots are `sorted(set(...))`.
- **Adds people who are only talked about** [verified, other film]. LOTR Moria: Gandalf talks
  about Bilbo on 6 shots, and the rule adds a "Bilbo" stub. Its description is written from
  those shots' subjects, which describe Frodo and Gandalf. That gives `cast` a phantom entry to
  match a real person to. ([dialogue_rule_offline.json](dialogue_rule_offline.json).) Also
  added: Hagrid (HP; on screen, fine), Neo/Morpheus and The Dude/Donny (encodes with no roster).
- **A one-word credit is not protected** [inferred]. "Whole names only" stops "Red" matching,
  but not a credit that is itself one ordinary word: Stormtrooper, Tank, Mouse, Bartender. Two
  lines with "a stormtrooper" would add a stub. This does not affect SW4: Stormtrooper is in
  the roster from the shot text.
- **Reads only per-shot `dialogue`** [verified]. `curb_s01e01` keeps its 496 subtitles only in
  the top-level `dialog` list, so the rule has no effect there. SW4 has both.
- 1daeb8d's one-shot rescue: the stub merges with the model's one-shot entry and keeps its
  description [verified by its test]. Fine.

### Trial addendum (d4070b6)

Fine. The headline numbers match `0052/trial_score.json` (wrong 38 -> 5, Owen 24 of 36), and the
eye labels only score the run, they never feed it (ADR 0011) [verified, read].

### Cast "none of these" (7651fdb)

- The N ids never reach `apply_cast` (`parse_cast_response` maps only registry ids), strangers
  are logged per shot, and v1 logs are not resumed [verified, tests]. The prompt is generic.
- A stale-registry resume risk was fixed (answer item 3).
- With `--workers 6`, `pool.map` throws away batches that finished after a failed one [inferred].
  Those batches are paid and asked again on resume, costing at most about 5 batches (~$0.25).
  Not fixed: rare, and a fix would need a reorder.
- Chief Jawa lost on crowd shots: known (0052 addendum). The $0 follow-up it suggests ("a crowd
  of one design is the design entry") was not built.

### Identity cleaner (ca094b0, 030ed28, 8d8ba53)

See answer item 1. [cleaner_offline.py](cleaner_offline.py) runs `clean_person_block` on every
description in every cached `characters.json` (88 blocks, 13 encodes) plus 8 probe sentences.
Results: [before](cleaner_offline_before.json), [after](cleaner_offline_after.json). What changed
in `encode_stages.py`:

- A bare "and" no longer splits one phrase. In "a determined and focused expression" the second
  word does not start a new noun phrase, so the two words stay together and go together.
- A comma phrase that is not a noun phrase ("often white", "often") goes with the clause before
  it when that clause is dropped.
- A clause holding only a verb or adverbs ("He is", "typically") counts as empty.
- A dropped "He has ..." main clause rescues the rest only when what is left is a thing he has,
  not a predicate ("is frequently observed").
- A degree word goes with the intensifier it grades ("somewhat angular" -> nothing).
- No split without a comma after a word that needs what follows ("is often set | in a ...").
- A ", but" clause is its own clause, so dropping it does not cut the list before it.
- Clothing hung on a lead sentence without a comma splits off ("a man in his forties in a black
  uniform", "a woman in her thirties wearing a white dress").
- More clothing nouns are covered: attire, clothing, suit, outfit, apron, blazer, sweater,
  blouse, dressed.

Still true [verified]: LOTR's elves lose "pointed ears", because "pointed" is one of the spec's
caricature words (research 0028). SW4 has no person this affects.

### Voice casting by sex (3c8c3a3)

- Bank split 12 male / 7 female. A pick outside the offered bank falls back to the least-used
  voice in it. The narrator comes from the first group asked (unknown sex, else male) [verified,
  read]. With 15 male speakers on 12 voices, some voices repeat. That cannot be avoided.
- **Depends on the first sentence** [verified, read]. `speaker_sex` takes the sex from
  `traits_of`, which reads only the description's first sentence. A design character uses the
  voice it is heard with instead. That is why cleaner fix 1 matters for voices. A fallback to
  he/she pronouns was considered and not added: the identity spec makes the first sentence
  state sex and age ("A real man, 20s."), and the fixed cleaner keeps it.
- The SW4 v7 split, voice map and pinned fingerprint `fa5351e7cfe9` are consistent with
  `manifest.encode_fingerprint` (shot list plus dialog count) [verified, read].

### Name strip (6f9b949)

Not re-measured on v7 (0052 measured 171 -> 81 shots changed, 0 names left). Run over the shot
text of 12 cached encodes it leaves no bare "'s" [verified, review phase]. `ordinary_words`
comes from the encode's own lowercase text, so it is not a word list and has no SW4 rule.
Pre-existing, not from this commit: the credit `Obi-Wan "Ben" Kenobi` splits into the part
`"Ben"` with its quotes, so a bare "Ben" is never stripped. v7's descriptions are name-free, so
this has no effect [inferred].

### Stitch audio (c8bf6ad)

Split shots play their parts back to back instead of crossfading, the video concat has `-an`,
and the mux maps streams explicitly. `--audio-strategy native` reads each clip's own sound, not
the concat, so `-an` does not touch it [verified, read]. Split-shot audio is now rebuilt on every
stitch. That costs time only. Already QC'd in research 0053.

## Resume and fingerprint for the v7 / v10 run

- The re-encode copies v7's split `shots.json`, so v10 keeps fingerprint **`fa5351e7cfe9`**
  [verified: the fingerprint is the shot boundaries plus the dialog count, and no step from
  stage 3 on changes either]. `check_ready.py` will pass v10 unchanged. The other side of
  that: the fingerprint cannot tell v7's cast from v10's. **The render must start in a fresh run
  dir** (`star_wars_iv_v10`, as the 0052 runbook says). Resuming any dir holding v7 clips would
  adopt them silently. No v7 render exists today (0048).
- The launch block in 0048 still says `RUN=$HOME/lossy-runs/star_wars_iv_v7`. After the
  re-encode it must point at v10, and v10's new `costumes.json` is the costume file.
- v10's stage 4 runs on the **split** turns for the first time (v7's turns inherited the
  unsplit pick). Turns can now seed voices, so the speaker scores move. 0052 already says to
  re-score with `speaker_errors.py`. The v8 score of 26/35 does not carry over [inferred].

## Spend

Ledger numbers include estimates for blocked calls, the way `run_encode.py` books them:

| | Ledger |
|---|---:|
| v3 pass, stage 3 to voice casting (0050) | $8.31, of which cast $6.92 ($0.00334/shot) |
| Trial cast, 157 shots, prompt v2 (0052 addendum) | $0.606 ($0.00386/shot, +16%) |
| **Projected v10** [inferred]: cast at trial rate x 2,070, rest as v3, stage 4 +9% for 1,413 lines | **~$9.4-9.6** |
| 0052 runbook cap | $10.00 |

The cap is shared by every step in the chain (one ledger). At ~$9.5 the last steps (`style`,
`voice_casting`) run with about $0.50 left, and with `--workers 6` up to six cast calls can be in
flight at once. If the cap is hit, `run_encode.py` exits. On a rerun with a higher cap, `cast`
and `costumes` resume from their logs, `identity` skips characters it already has, and `stage4`
starts over (about $1). The task note's "$4-9" is low. Recommendation: **Will approves a $12
cap**, or accepts the possible stop.

## Not done

- The fixed cleaner was not tried on fresh model output ($0 rule). The new identity prompt
  should rarely trigger it, so it remains the backstop.
- The dialogue rule's risks for other films are filed (`e8af4e94`), not fixed. They do not
  affect SW4.
- The name strip was not re-measured on v7, and nothing was read from budgie.

## Re-run

```bash
op run --env-file .env.tpl -- uv run python docs/research/0055-encode-changes-pre-reencode-review/fetch_tmdb_casts.py /tmp/tmdb_casts.json
uv run python docs/research/0055-encode-changes-pre-reencode-review/dialogue_rule_offline.py /tmp/tmdb_casts.json output /tmp/dialogue_rule_offline.json
uv run python docs/research/0055-encode-changes-pre-reencode-review/cleaner_offline.py output /tmp/cleaner_offline.json
```

`output` is the primary checkout's cached encodes (gitignored). The TMDB casts are not committed.

## Addendum (23 Dec 2026): the dialogue rule fixed (task `e8af4e94`)

$0: cached encodes, the free TMDB credits API, a fake Gemini client. No model call.

**The rule now:** a missing credit is added only if (1) its name is in the subtitles with the
last word capitalised, and (2) at least one of those lines speaks to them or has them say who
they are: the name set off by punctuation or a turn dash on both sides ("Uncle Owen, what
about that one?", "HAGRID: ..."), or after "I'm" / "I am" / "this is" / "my name is" / "call
me". The stub's shots are still every shot that names them. Encodes whose subtitles are only
in the top-level `dialog` are mapped onto the shots by time.

**Options scored** ([dialogue_rule_variants.py](dialogue_rule_variants.py)). The probe runs 21
one-word common-noun credits (Tank, Doctor, Man, Kid, Mom ...) over the subtitles of 17 cached
encodes.

| Variant | Absent "Bilbo" added | Probe stubs |
|---|---|---:|
| old (name anywhere) | yes | 25 |
| capitalised only | no | 8 |
| addressed only | no | 8 |
| **both (shipped)** | **no** | **5** |

"Capitalised only" drops Bilbo by luck: that subtitle file writes most of the names in lower
case, leaving one capitalised line. The address test drops him for the right reason.

- **SW4** [verified]: from a roster without them, Uncle Owen, Gold Leader and Gold Five are
  added with the same shot lists as before, on v2 and on the current `sw4_v10` encode. On v10
  the rule's matched names go from 15 to 13 (Stormtrooper, correctly; Chewbacca, whose one
  line is one shot, so it could not pass the two-shot filter anyway).
- **Real `run_stage3`, old code against new** [verified]: LOTR Moria's `bilbo` stub is gone;
  an encode with top-level `dialog` only now gets an add (with a first-name test credit: its
  TMDB full names are never spoken, so on its real cast nothing changes).

**Limits, not fixed:**

- One real loss in the cached encodes: a person only ever named with a title first
  ("Councilman X.") is not seen as addressed. Allowing any capitalised word before the name
  would let "Poor Bilbo." through.
- The 5 probe stubs left are words of address used as such ("Mom, Dad!", "Sir, ...", "Kid!")
  or as an exclamation ("Boy, am I glad"). They matter only if TMDB credits exactly that word.
- A mention can still look like an address: a list ("Luke, Han, and Leia"), or a bare name as
  an answer ("Who did it? - Bilbo."). The address forms are English.
- Not tried: confirming a stub from frames before `cast` sees it. It needs paid model calls
  to measure.
- Separate path, noticed here: stage 3's **shot-text** match is still case-blind, so "a tank
  top" matches the credit "Tank" (one shot in the cached Matrix clip, so the two-shot filter
  drops it).

`dialogue_rule_offline.py` and its JSON above are the 20 Dec snapshot; re-run, it now applies
the new rule (per-shot dialogue only).
