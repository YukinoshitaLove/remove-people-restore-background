#!/usr/bin/env python3
"""Plan content-scaled, variable restoration regions from a validated target mask."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import ImageDraw

from _shared import (
    component_mask,
    fail_cli,
    gradient_magnitude,
    load_mask,
    load_supported_image,
    logical_path,
    mask_png,
    run_length_components,
    save_image_new,
    sha256_file,
    require_new_path,
    write_json_new,
)


def split_region(mask: np.ndarray, bbox: list[int], min_extent: int, max_extent: int, max_depth: int, depth: int = 0) -> list[dict[str, object]]:
    x0, y0, x1, y1 = bbox
    width, height = x1 - x0 + 1, y1 - y0 + 1
    local = mask[y0 : y1 + 1, x0 : x1 + 1]
    occupancy = float(local.mean()) if local.size else 0.0
    if depth >= max_depth or max(width, height) <= max_extent or min(width, height) <= min_extent:
        return [{"bbox_inclusive_xyxy": bbox, "depth": depth, "target_pixels": int(local.sum()), "occupancy": occupancy}]
    if width >= height:
        cut = x0 + width // 2 - 1
        children = ([x0, y0, cut, y1], [cut + 1, y0, x1, y1])
    else:
        cut = y0 + height // 2 - 1
        children = ([x0, y0, x1, cut], [x0, cut + 1, x1, y1])
    leaves: list[dict[str, object]] = []
    for child in children:
        cx0, cy0, cx1, cy1 = child
        if cx0 > cx1 or cy0 > cy1 or not np.any(mask[cy0 : cy1 + 1, cx0 : cx1 + 1]):
            continue
        leaves.extend(split_region(mask, child, min_extent, max_extent, max_depth, depth + 1))
    return leaves


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True, type=Path)
    parser.add_argument("--target", required=True, type=Path)
    parser.add_argument("--risk", type=Path)
    parser.add_argument("--output-manifest", required=True, type=Path)
    parser.add_argument("--output-preview", required=True, type=Path)
    parser.add_argument("--min-block-fraction", type=float, default=0.02)
    parser.add_argument("--max-block-fraction", type=float, default=0.12)
    parser.add_argument("--max-depth", type=int, default=6)
    args = parser.parse_args()
    try:
        if not (0 < args.min_block_fraction <= args.max_block_fraction <= 1):
            raise ValueError("block fractions must satisfy 0 < min <= max <= 1")
        if args.max_depth < 0:
            raise ValueError("max depth must be nonnegative")
        require_new_path(args.output_manifest, "JSON output")
        require_new_path(args.output_preview, "image output")
        if args.output_manifest.resolve() == args.output_preview.resolve():
            raise ValueError("manifest and preview outputs must be different paths")
        image, array = load_supported_image(args.image)
        _, target, _ = load_mask(args.target, image.size, "target mask")
        if not np.any(target):
            raise ValueError("target mask is empty")
        risk = np.zeros_like(target)
        if args.risk:
            _, risk, _ = load_mask(args.risk, image.size, "risk mask")
        components = run_length_components(target)
        reference_extent = min(image.size)
        min_extent = max(4, round(reference_extent * args.min_block_fraction))
        max_extent = max(min_extent, round(reference_extent * args.max_block_fraction))
        gradient = gradient_magnitude(array)
        regions = []
        region_id = 0
        for component_index, component in enumerate(components):
            mask = component_mask(target.shape, component["runs"])
            for leaf in split_region(mask, list(component["bbox"]), min_extent, max_extent, args.max_depth):
                x0, y0, x1, y1 = leaf["bbox_inclusive_xyxy"]
                local_mask = mask[y0 : y1 + 1, x0 : x1 + 1]
                local_gradient = gradient[y0 : y1 + 1, x0 : x1 + 1]
                local_risk = risk[y0 : y1 + 1, x0 : x1 + 1]
                record = dict(leaf)
                record.update(
                    {
                        "region_id": f"region-{region_id:04d}",
                        "component_index": component_index,
                        "risk_pixels": int(np.count_nonzero(local_risk & local_mask)),
                        "mean_input_gradient": float(local_gradient[local_mask].mean()) if np.any(local_mask) else 0.0,
                        "parent_signal_policy": "structure_low_frequency_boundary_only",
                        "high_frequency_policy": "prefer_real_donor_pixels",
                    }
                )
                regions.append(record)
                region_id += 1
        preview = image.convert("RGB")
        draw = ImageDraw.Draw(preview)
        for record in regions:
            bbox = tuple(record["bbox_inclusive_xyxy"])
            color = (255, 64, 64) if record["risk_pixels"] else (32, 220, 255)
            draw.rectangle(bbox, outline=color, width=max(1, round(reference_extent / 500)))
        manifest = {
            "schema_version": 1,
            "status": "PASS",
            "path_reporting": "relative_or_basename_only",
            "input": {"path": logical_path(args.image), "sha256": sha256_file(args.image), "size": list(image.size)},
            "target": {"path": logical_path(args.target), "sha256": sha256_file(args.target), "pixels": int(target.sum())},
            "planner": {
                "algorithm": "connected components plus content-scaled recursive variable partitioning",
                "min_block_fraction": args.min_block_fraction,
                "max_block_fraction": args.max_block_fraction,
                "resolved_min_extent": min_extent,
                "resolved_max_extent": max_extent,
                "max_depth": args.max_depth,
            },
            "components": [{"component_index": index, "pixels": item["pixels"], "bbox_inclusive_xyxy": item["bbox"]} for index, item in enumerate(components)],
            "regions": regions,
            "dependency_rule": "Process independent components separately. When hierarchical edits are used, pass only structure, low frequency, and boundary conditions to children; do not propagate unreviewed generated high frequency.",
        }
        write_json_new(args.output_manifest, manifest)
        save_image_new(preview, args.output_preview, image)
        print(json.dumps({"manifest": logical_path(args.output_manifest), "preview": logical_path(args.output_preview), "regions": len(regions)}))
        return 0
    except Exception as exc:  # noqa: BLE001
        return fail_cli(parser, exc)


if __name__ == "__main__":
    sys.exit(main())
