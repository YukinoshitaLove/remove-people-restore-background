#!/usr/bin/env python3
"""Validate target, protect, support, donor, and risk masks against an image."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

from _shared import fail_cli, inclusive_bbox, load_mask, load_supported_image, logical_path, sha256_file, write_json_new


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True, type=Path)
    parser.add_argument("--target", required=True, type=Path)
    parser.add_argument("--protect", required=True, type=Path)
    parser.add_argument("--support", required=True, type=Path)
    parser.add_argument("--donor", required=True, type=Path)
    parser.add_argument("--risk", type=Path)
    parser.add_argument("--min-donor-to-target-ratio", type=float, default=1.0)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.min_donor_to_target_ratio < 0:
            raise ValueError("minimum donor-to-target ratio must be nonnegative")
        image, _ = load_supported_image(args.image)
        paths = {"target": args.target, "protect": args.protect, "support": args.support, "donor": args.donor}
        if args.risk:
            paths["risk"] = args.risk
        masks: dict[str, np.ndarray] = {}
        records = {}
        for name, path in paths.items():
            _, mask, values = load_mask(path, image.size, f"{name} mask")
            masks[name] = mask
            records[name] = {
                "path": logical_path(path),
                "sha256": sha256_file(path),
                "pixels": int(mask.sum()),
                "fraction": float(mask.mean()),
                "bbox_inclusive_xyxy": inclusive_bbox(mask),
                "values": values,
            }
        conflicts = {
            "target_and_protect": int(np.count_nonzero(masks["target"] & masks["protect"])),
            "target_outside_support": int(np.count_nonzero(masks["target"] & ~masks["support"])),
            "support_and_protect": int(np.count_nonzero(masks["support"] & masks["protect"])),
            "donor_and_target": int(np.count_nonzero(masks["donor"] & masks["target"])),
            "donor_and_protect": int(np.count_nonzero(masks["donor"] & masks["protect"])),
        }
        failures = []
        if records["target"]["pixels"] == 0:
            failures.append("target mask is empty")
        if records["support"]["pixels"] == 0:
            failures.append("support mask is empty")
        if records["donor"]["pixels"] == 0:
            failures.append("donor mask is empty")
        donor_to_target_ratio = records["donor"]["pixels"] / max(records["target"]["pixels"], 1)
        if donor_to_target_ratio < args.min_donor_to_target_ratio:
            failures.append(
                f"donor-to-target ratio {donor_to_target_ratio:.6f} is below required {args.min_donor_to_target_ratio:.6f}"
            )
        for name, pixels in conflicts.items():
            if pixels:
                failures.append(f"{name} contains {pixels} conflicting pixels")
        report = {
            "schema_version": 1,
            "status": "PASS" if not failures else "FAIL",
            "path_reporting": "relative_or_basename_only",
            "image": {"path": logical_path(args.image), "sha256": sha256_file(args.image), "size": list(image.size), "mode": image.mode},
            "masks": records,
            "conflicts": conflicts,
            "donor_capacity": {
                "donor_to_target_ratio": donor_to_target_ratio,
                "minimum_required_ratio": args.min_donor_to_target_ratio,
            },
            "failures": failures,
            "policy": "All masks must be binary and image-sized; target must be nonempty, inside support, and disjoint from protect and donor.",
        }
        write_json_new(args.output, report)
        print(logical_path(args.output))
        return 0 if not failures else 3
    except Exception as exc:  # noqa: BLE001
        return fail_cli(parser, exc)


if __name__ == "__main__":
    sys.exit(main())
