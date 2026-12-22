---
id: index
type: reference
purpose: "Provide an entry point and map to the lossy documentation set."
scope: ["docs"]
non_goals: []
tags: ["index", "docs"]
related: ["front-matter.md", "front-matter-schema.json"]
---

## Purpose
Provide orientation for new collaborators and document the expected contribution flow.

- Start here: `philosophy/vision.md`, `philosophy/principles.md`
- System source: `design/architecture.md`, `design/key-files.md` (per-module detail), `design/adr/` (incl. `0010-pod-ownership-journal.md`, `0011-no-manual-tweaks.md`)
- Delivery focus: `work/roadmap.md`, `work/tasks/`, `tasks/` (latest: `0020`-`0025` automated encode and speaker passes)
- Operations: `ops/runbook.md`, `ops/running-the-pipeline.md`, `ops/quality.md`
- Research: `research/NNNN-name/` (latest: `0053-sw4-stitched-film-qc`, `qc_report.py` for the stitched film and the three stitch audio bugs its rehearsal found, fixed in `c8bf6ad`; `0052-sw4-v7-pre-render-defects`, v7 is not ready to render: the cast pass puts wrong people in 201+ shots, no voice map, fix-first list; `0051-speaker-gate-strategy-memo`, freeze SW4 speakers at v7 and retire gate B 28/35 in favour of screenplay-aligned labels; `0050-sw4-automated-name-free-encode`, ADR 0011 automated encode rebuild `star_wars_iv_v3` plus six addenda covering encode-step fixes and speaker runs v5-v9 across tasks 0021-0025; `0049-film-wide-costume-lines`, per-scene costume file; `0048-sw4-dress-rehearsal`, the one current SW4 launch page ("The run as it will be launched": v7 inputs, native 1280x704) and `check_ready.py`; `0047-review-9-dec-fixes`, G1-G6 review; `0046-review-1-8-dec-landings`; `0045-per-shot-cast-list`; `0042-sw4-end-keyframe` FAIL; `0039-multi-person-face-swap` PASS; `0038-cheap-continuity-experiments-and-bet-date`; `0031-strategic-overview-after-sw4`; `0025-video-model-refresh-nov-2026` supersedes the LTX-2/Wan defaults in 0012/0017/0022/0023`), `research/experiments/`
- Doc schema: `front-matter.md`, `front-matter-schema.json`
