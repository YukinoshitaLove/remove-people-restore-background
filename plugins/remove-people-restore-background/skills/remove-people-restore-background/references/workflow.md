# Workflow and route selection

## Inputs and mask roles

- `original`: immutable authoritative RGB/RGBA image.
- `target`: authorized occluder pixels that must be replaced.
- `protect`: subject, identity, hands, clothing, reflections, shadows, text, and any other pixels that must remain byte-identical.
- `support`: maximum authorized working envelope; include only intentional overlap needed for validated structure continuity.
- `donor`: real source pixels allowed to contribute high-frequency content; keep disjoint from target and protect.
- `risk`: target-adjacent or perceptually sensitive areas requiring 100–400% inspection.
- `commit`: final pixels allowed to differ from the original. Make it no larger than necessary and always contained in support.

## Route order

1. Lock authority, masks, metadata, and output paths.
2. Analyze connected target components and local scale/perspective.
3. Test real donor capacity at compatible depth, direction, color, and texture frequency.
4. Prefer direct transport, clone/heal, or overlap quilting with explicit source coordinates.
5. Use adaptive variable regions when scale or perspective changes; avoid uniform grids.
6. Consider authorized generation only when deterministic donors are inadequate and model provenance can be recorded.
7. Hard-compose the accepted candidate and verify locks mechanically.
8. Run quantitative and high-magnification visual QA separately.

## Three representative cases

### Large background crowd

Protect the foreground subject and contact shadow; split the crowd mask into connected, perspective-scaled regions; use multiple donor zones; reject low source occupancy or obvious reuse.

### Small person next to the subject

Expand protect around identity, silhouette, hands, clothing, reflection, and contact boundaries. Favor a tighter target and conservative refusal over contaminating the subject edge.

### Perspective change or donor shortage

Use smaller regions where scale changes quickly, preserve low-frequency structure across levels, and require authentic high-frequency donors per depth band. If donor capacity or continuity remains inadequate, stop and describe what additional reference or authorization is required.

## Deliverable contract

Deliver a new image, masks, adaptive-region manifest, route/model provenance, source map for donor-based edits, locked-composition report, QA report, risk crops, explicit visual review, and limitations. Never label plausible reconstruction as recovered truth.
