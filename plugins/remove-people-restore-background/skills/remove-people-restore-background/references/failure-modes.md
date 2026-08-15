# Failure modes and responses

| Failure | Signal | Response |
|---|---|---|
| Outer seam | boundary gradient/color jump | change donor, structure, or commit edge; do not hide with blur |
| Repeated material | high coordinate reuse or visible repeated landmarks | increase donor capacity, enforce occupancy, or refuse |
| Scale island | texture granularity changes across a region | re-estimate perspective and use smaller adaptive regions |
| Grid or phase band | horizontal/vertical periodic edge | remove fixed blocks; change region topology and donor phase |
| Maze/cellular/fingerprint texture | synthetic high-frequency organization | replace with real donor high frequency or reject |
| Low-frequency human remnant | silhouette or shadow survives metrics | revise target/support masks and structural fill |
| Subject leakage | any protect change or edge deformation | reject automatically; tighten masks and rerun |
| Contact/support break | floating feet, missing shadow, broken railing/horizon | protect or explicitly reconstruct the support zone with elevated risk review |
| Blur concealment | unusually weak gradients or smeared texture | reject; solve coordinate and boundary causes directly |
| Seam proliferation | zero reuse but many source jumps | optimize coordinate continuity, not reuse alone |
| Metadata drift | mode, ICC, alpha, EXIF, or dimensions change | restore metadata policy or document an authorized conversion |
| Unverifiable generation | model/request identity missing | keep model id null; never claim a named model; refuse when exact identity is required |
