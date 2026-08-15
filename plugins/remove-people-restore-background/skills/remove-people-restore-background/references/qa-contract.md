# QA contract

## Hard locks

- Dimensions and RGB/RGBA mode match the original.
- Alpha is unchanged unless separately authorized and audited.
- Pixels outside `commit` are identical to the original.
- Pixels inside `protect` are identical to the original.
- `commit` is binary, nonempty, disjoint from protect, and inside support.

Any hard-lock failure rejects the candidate.

## Quantitative signals

- **Source coverage:** every target pixel and every changed committed pixel in `exact-donor-copy` has an in-bounds authorized source coordinate.
- **Source binding:** every required candidate pixel in `exact-donor-copy` exactly equals the authoritative original pixel at its mapped donor coordinate. Transformed or blended donor routes need a separate auditable transform contract; do not mislabel them as exact copy.
- **Source reuse:** `1 - unique source coordinates / mapped target pixels`. High reuse warns of duplicated material; low reuse does not prove visual continuity.
- **Source occupancy:** unique source coordinates divided by authorized donor pixels. Interpret with donor capacity and perspective bands.
- **Source-coordinate continuity:** neighboring mapped target pixels are compared by donor-coordinate step; report mean, p95, and the fraction above the declared jump threshold. Calibrate the threshold to texture scale and patch topology.
- **Boundary-gradient ratio:** mean candidate gradient on the commit boundary divided by mean original gradient just outside it. High values warn of seams; low values can also indicate blur.
- **Color error:** channel-wise absolute difference on target and boundary. Large target error may be intentional; boundary error should be inspected.
- **Local spectrum distance:** normalized one-dimensional spectral difference between restored target samples and nearby original context. It detects some scale/frequency mismatch but ignores spatial phase.

Treat thresholds as declared run configuration, not universal constants. Report the values and calibration basis.

## Visual gate

Inspect side-by-side and 100%, 200%, and 400% risk crops for:

- identity, protected silhouettes, hands, clothing, and reflections;
- feet, contact shadows, supports, railings, horizons, and pool/ground boundaries;
- repeated donor patches, source-coordinate jumps, grid phase, and scale islands;
- blur used to conceal discontinuity;
- maze, cellular, fingerprint, or synthetic high-frequency texture;
- color/illumination discontinuity and low-frequency human-shaped remnants.

Record visual review as `PASS`, `FAIL`, or `PENDING`. Numeric PASS plus `PENDING` remains `NOT_FINAL`.

## Known metric blind spots

Zero reuse can create many seams. Low boundary-gradient ratio can mean blur. Similar spectra can retain visible phase discontinuity. Color agreement can preserve human-shaped structure. Visual review remains mandatory.
