#!/usr/bin/env python3
"""Inspect an RGB/RGBA image without modifying it."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import ExifTags

from _shared import fail_cli, load_supported_image, logical_path, sha256_bytes, sha256_file, write_json_new


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True, type=Path, help="Input RGB/RGBA image")
    parser.add_argument("--output", required=True, type=Path, help="New JSON report path")
    args = parser.parse_args()
    try:
        image, array = load_supported_image(args.image)
        icc = image.info.get("icc_profile")
        exif_blob = image.info.get("exif")
        alpha = array[..., 3] if image.mode == "RGBA" else None
        exif_names = []
        try:
            exif_names = sorted(
                str(ExifTags.TAGS.get(key, key)) for key in image.getexif().keys()
            )
        except Exception:  # noqa: BLE001
            exif_names = ["unreadable"]
        report = {
            "schema_version": 1,
            "path_reporting": "relative_or_basename_only",
            "input": {
                "path": logical_path(args.image),
                "size_bytes": args.image.stat().st_size,
                "sha256": sha256_file(args.image),
            },
            "image": {
                "format": image.format,
                "width": image.width,
                "height": image.height,
                "mode": image.mode,
                "bands": list(image.getbands()),
                "icc_bytes": len(icc) if icc else 0,
                "icc_sha256": sha256_bytes(icc),
                "exif_bytes": len(exif_blob) if exif_blob else 0,
                "exif_tag_names": exif_names,
                "alpha": None
                if alpha is None
                else {"minimum": int(alpha.min()), "maximum": int(alpha.max()), "opaque_pixels": int(np.count_nonzero(alpha == 255))},
            },
            "normalization": {
                "required": image.mode not in {"RGB", "RGBA"},
                "recommendation": "Keep the authoritative bytes immutable. If conversion is required, write a new RGB/RGBA file and record the transform and ICC policy.",
            },
        }
        write_json_new(args.output, report)
        print(logical_path(args.output))
        return 0
    except Exception as exc:  # noqa: BLE001
        return fail_cli(parser, exc)


if __name__ == "__main__":
    sys.exit(main())
