---
name: remove-people-restore-background
description: Remove non-subject people or other authorized occluders from RGB/RGBA photos, reconstruct plausible hidden background from auditable donor pixels or explicitly authorized generation, and verify subject, support/contact, alpha, color, and untouched-pixel locks. Use for photo cleanup, crowd removal, photobomber removal, object removal near a protected subject, background reconstruction, inpainting QA, or restoration requests that require conservative masks, source maps, high-magnification review, and an honest refusal when donors, authorization, or model provenance are insufficient. Do not use to claim recovery of the true hidden scene, alter identity or protected regions, or conceal material edits without audit artifacts.
---

# Remove people and restore background

Produce a conservative candidate and a self-explaining QA record. Treat the restored area as a plausible reconstruction, never as recovered historical truth.

## Establish authority and authorization

1. Preserve the authoritative input bytes. Work only on new output paths.
2. Confirm which people or occluders may be removed and which subject, contact shadows, supports, reflections, and background regions must stay unchanged.
3. Inspect the image with `scripts/inspect_input.py`. Preserve RGB/RGBA mode, dimensions, alpha, ICC, and EXIF unless the user authorizes a documented conversion.
4. Create binary, image-sized masks for `target`, `protect`, `support`, `donor`, and optional `risk`. Treat semantic segmentation as a proposal; make the committed masks auditable.
5. Validate masks with `scripts/validate_masks.py`. Stop on target/protect, target/donor, support/protect, or target-outside-support conflicts.

Read `references/workflow.md` before choosing a restoration route. Read `references/model-routing.md` before any generative edit.

## Plan the reconstruction

1. Estimate local scale, perspective, direction, color, and texture frequency around each connected target component.
2. Run `scripts/plan_adaptive_regions.py` to derive content-scaled variable regions. Do not reuse fixed coordinates, dimensions, or block counts from another image.
3. Prefer authentic donor pixels at compatible scale and perspective. For the mechanically verifiable `exact-donor-copy` route, track every target and changed committed donor coordinate in an `HxWx2` NPY array or an NPZ containing `source_x` and `source_y`; use `-1` outside commit.
4. Permit layered or hierarchical editing, but pass only structure, low frequency, and boundary conditions from a parent region. Do not propagate unreviewed generated high-frequency texture into children.
5. Keep contact/support zones under explicit protection or elevated risk review, especially near feet, shadows, railings, horizons, and subject edges.

## Build candidates

1. Use texture transport, quilting, clone, or heal from real donors as the default high-frequency route.
2. Generate multiple candidates in a separate working area. Keep the original, masks, parameters, source map, and route identity with each candidate.
3. Use a generative editor only with user authorization and an auditable model route. Record the exact requested and effective model identifiers, request identifier when available, prompt, input hashes, and native output. If the user requires a named model and that identity cannot be proven, stop instead of substituting another route.
4. Never blur across the outer boundary to hide repetition, coordinate jumps, scale mismatch, or seams. Fix the donor choice, region plan, or mask.
5. Commit only through `scripts/compose_locked.py` with explicit binary commit, protect, and support masks. Reject any commit pixel outside support, any nonzero change outside commit or inside protect, and any alpha change.

Read `references/failure-modes.md` when candidates show seams, repeated material, scale islands, maze/cellular texture, blur, or subject leakage.

## Validate and decide

1. Run `scripts/qa_candidate.py` with an explicit `--route`. The `exact-donor-copy` route requires original, committed candidate, target, commit, protect, support, risk, donor mask, and source map; the script verifies every claimed pixel against its authoritative donor. The `authorized-generative` route requires a separate provenance JSON, binds its hashes to the current inputs, and remains mechanically `NOT_FINAL` because a self-authored JSON cannot independently prove provider identity.
2. Review hard locks first. A hard-lock failure is an automatic rejection.
3. Review source occupancy/reuse, coordinate continuity, boundary gradients, color, local spectrum, and 100/200/400 percent risk comparisons. Calibrate thresholds for the image and report the values used; do not treat defaults as universal perceptual guarantees.
4. Read `references/qa-contract.md` for metric definitions and known false positives/negatives.
5. Mark `FINAL` only when hard locks, quantitative gates, and explicit high-magnification visual review all pass. Preserve `NOT_FINAL`, the failure reason, and the next decision otherwise.
6. Refuse or stop when donor capacity is inadequate, the mask may injure the subject or support/contact zone, untouched-pixel locks cannot be proven, only invented texture can satisfy the request, rights are unclear, or required model provenance is unavailable.

## Package the run

1. Copy `assets/run-config.example.json` and `assets/report-template.md` into the run directory and replace their placeholders with actual inputs, thresholds, decisions, and provenance.
2. Keep user images private by default. Run `scripts/package_run.py` without `--include-input` unless redistribution is explicitly authorized.
3. Deliver the candidate, masks, source map, region manifest, composition report, QA report, risk crops, visual-review decision, and remaining limitations together.

Use Python with Pillow and NumPy as listed in `scripts/requirements.txt`. Every public script provides `--help`, refuses to overwrite outputs, and returns a nonzero status for invalid inputs or failed gates.
