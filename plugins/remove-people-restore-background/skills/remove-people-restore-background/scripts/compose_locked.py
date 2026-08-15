#!/usr/bin/env python3
"""Hard-compose a candidate through a binary commit mask and prove the pixel locks."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from _shared import changed_pixels, fail_cli, load_mask, load_supported_image, logical_path, require_new_path, save_image_new, sha256_file, write_json_new


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original", required=True, type=Path)
    parser.add_argument("--candidate", required=True, type=Path)
    parser.add_argument("--commit-mask", required=True, type=Path)
    parser.add_argument("--protect-mask", required=True, type=Path)
    parser.add_argument("--support-mask", required=True, type=Path)
    parser.add_argument("--output-image", required=True, type=Path)
    parser.add_argument("--output-report", required=True, type=Path)
    args = parser.parse_args()
    created_image = False
    try:
        require_new_path(args.output_image, "image output")
        require_new_path(args.output_report, "JSON output")
        if args.output_image.resolve() == args.output_report.resolve():
            raise ValueError("image and report outputs must be different paths")
        if args.output_image.suffix.lower() != ".png":
            raise ValueError("output image must use lossless PNG encoding")
        original_image, original = load_supported_image(args.original, "original")
        candidate_image, candidate = load_supported_image(args.candidate, "candidate")
        if candidate_image.size != original_image.size or candidate_image.mode != original_image.mode:
            raise ValueError("candidate size and mode must exactly match the original")
        _, commit, _ = load_mask(args.commit_mask, original_image.size, "commit mask")
        if not np.any(commit):
            raise ValueError("commit mask is empty")
        _, protect, _ = load_mask(args.protect_mask, original_image.size, "protect mask")
        _, support, _ = load_mask(args.support_mask, original_image.size, "support mask")
        overlap = int(np.count_nonzero(commit & protect))
        if overlap:
            raise ValueError(f"commit and protect masks overlap at {overlap} pixels")
        outside_support = int(np.count_nonzero(commit & ~support))
        if outside_support:
            raise ValueError(f"commit mask extends outside support at {outside_support} pixels")
        result = original.copy()
        result[commit] = candidate[commit]
        result_image = Image.fromarray(result, mode=original_image.mode)
        changed = changed_pixels(original, result)
        changed_outside = int(np.count_nonzero(changed & ~commit))
        protect_changed = int(np.count_nonzero(changed & protect))
        alpha_changed = 0
        if original_image.mode == "RGBA":
            alpha_changed = int(np.count_nonzero(original[..., 3] != result[..., 3]))
        if changed_outside or protect_changed or alpha_changed:
            raise RuntimeError("locked composition invariant failed")
        save_image_new(result_image, args.output_image, original_image)
        created_image = True
        disk_image, disk = load_supported_image(args.output_image, "encoded output")
        if disk_image.size != original_image.size or disk_image.mode != original_image.mode:
            raise RuntimeError("encoded output size or mode changed")
        if not np.array_equal(disk, result):
            raise RuntimeError("encoded output pixels differ from the composed array")
        disk_changed = changed_pixels(original, disk)
        disk_changed_outside = int(np.count_nonzero(disk_changed & ~commit))
        disk_protect_changed = int(np.count_nonzero(disk_changed & protect))
        disk_alpha_changed = int(np.count_nonzero(original[..., 3] != disk[..., 3])) if original_image.mode == "RGBA" else 0
        if disk_changed_outside or disk_protect_changed or disk_alpha_changed:
            raise RuntimeError("encoded output violates a pixel lock")
        report = {
            "schema_version": 1,
            "status": "PASS",
            "path_reporting": "relative_or_basename_only",
            "original": {"path": logical_path(args.original), "sha256": sha256_file(args.original), "size": list(original_image.size), "mode": original_image.mode},
            "candidate": {"path": logical_path(args.candidate), "sha256": sha256_file(args.candidate)},
            "commit_mask": {"path": logical_path(args.commit_mask), "sha256": sha256_file(args.commit_mask), "pixels": int(commit.sum())},
            "protect_mask": {"path": logical_path(args.protect_mask), "sha256": sha256_file(args.protect_mask), "pixels": int(protect.sum())},
            "support_mask": {"path": logical_path(args.support_mask), "sha256": sha256_file(args.support_mask), "pixels": int(support.sum())},
            "commit_outside_support": outside_support,
            "changed_pixels": int(disk_changed.sum()),
            "changed_outside_commit": disk_changed_outside,
            "protect_changed": disk_protect_changed,
            "alpha_changed": disk_alpha_changed,
            "hard_composite": True,
            "encoded_output_matches_composed_array": True,
            "output": {"path": logical_path(args.output_image), "sha256": sha256_file(args.output_image), "format": "PNG"},
        }
        write_json_new(args.output_report, report)
        print(json.dumps({"image": logical_path(args.output_image), "report": logical_path(args.output_report), "status": "PASS"}))
        return 0
    except Exception as exc:  # noqa: BLE001
        if created_image and args.output_image.is_file() and not args.output_report.exists():
            args.output_image.unlink()
        return fail_cli(parser, exc)


if __name__ == "__main__":
    sys.exit(main())
