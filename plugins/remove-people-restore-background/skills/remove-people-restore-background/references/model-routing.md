# Model routing and provenance

## Default route

Use deterministic, real-pixel methods for high-frequency content. Record original, donor, mask, parameters, source map, software versions, and output hashes.

## Generative route eligibility

Require all of the following:

1. The user authorizes generative reconstruction.
2. The edit remains within explicit target/support masks.
3. Protected subject and untouched locks remain mechanically enforceable.
4. The actual model route is inspectable enough to record the requested and effective model IDs and request ID when exposed.
5. Native output, exact prompt, input hashes, and postprocessing are retained.

If the user names a model, execute only that model or ask for revised authority. Do not substitute a built-in image editor and later claim the requested model. A prepared command, dry run, UI label, or provider route is not proof of an executed model snapshot.

## Required record

Record requested model, effective model, provider/tool, request ID, timestamp, exact prompt, input hashes, native output hash, postprocessing commands, authorization, and any unavailable fields as `null` with an explanation.

Apply the same hard locks, quantitative QA, risk crops, and visual gate to generated and deterministic candidates. Generation does not waive source truth or visual review.

`qa_candidate.py` binds declared hashes to the current inputs but deliberately never promotes `authorized-generative` to `FINAL`: local JSON is not independent provider attestation. Preserve `NOT_FINAL` until provider-side identity evidence and the high-magnification visual gate are independently reviewed.
