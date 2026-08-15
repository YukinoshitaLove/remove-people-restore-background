#!/usr/bin/env python3
"""Create original, redistributable synthetic fixtures for script and forward tests."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


def new_dir(path: Path) -> None:
    if path.exists() or path.is_symlink():
        raise FileExistsError(path)
    path.mkdir(parents=True)


def mask_image(mask: np.ndarray) -> Image.Image:
    return Image.fromarray(np.where(mask, 255, 0).astype(np.uint8), mode="L")


def ellipse_mask(width: int, height: int, boxes: list[tuple[float, float, float, float]]) -> np.ndarray:
    image = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(image)
    for x0, y0, x1, y1 in boxes:
        draw.ellipse((round(x0 * width), round(y0 * height), round(x1 * width), round(y1 * height)), fill=255)
    return np.asarray(image) > 0


def save_case(root: Path, name: str, width: int, height: int, people: list[tuple[float, float, float, float]], protect_box: tuple[float, float, float, float], donor_fraction: float) -> dict:
    case = root / name
    case.mkdir()
    y, x = np.mgrid[0:height, 0:width]
    perspective = 4 + (y / max(height - 1, 1)) * 18
    texture = 13 * np.sin(x / perspective) + 9 * np.cos((x + 2 * y) / (perspective * 1.7))
    base = np.empty((height, width, 3), dtype=np.float32)
    base[..., 0] = 85 + y * 70 / height + texture
    base[..., 1] = 112 + y * 60 / height + texture * 0.7
    base[..., 2] = 135 + y * 45 / height + texture * 0.4
    base = np.clip(base, 0, 255).astype(np.uint8)
    clean = base.copy()
    original = Image.fromarray(base, mode="RGB")
    draw = ImageDraw.Draw(original)
    palette = [(214, 75, 64), (65, 96, 205), (227, 169, 53), (84, 170, 92)]
    for index, box in enumerate(people):
        x0, y0, x1, y1 = [round(value * (width if axis % 2 == 0 else height)) for axis, value in enumerate(box)]
        color = palette[index % len(palette)]
        draw.ellipse((x0, y0, x1, y0 + max(3, (y1 - y0) // 3)), fill=color)
        draw.rectangle((x0, y0 + max(2, (y1 - y0) // 4), x1, y1), fill=color)
    px0, py0, px1, py1 = protect_box
    protect = np.zeros((height, width), dtype=bool)
    protect[round(py0 * height) : round(py1 * height), round(px0 * width) : round(px1 * width)] = True
    draw.rectangle((round(px0 * width), round(py0 * height), round(px1 * width), round(py1 * height)), fill=(35, 62, 205))
    target = ellipse_mask(width, height, people)
    support = target.copy()
    for _ in range(max(1, round(min(width, height) * 0.015))):
        padded = np.pad(support, 1)
        support = np.logical_or.reduce([padded[dy:dy+height, dx:dx+width] for dy in range(3) for dx in range(3)])
    support &= ~protect
    donor = np.zeros((height, width), dtype=bool)
    donor[:, : max(1, round(width * donor_fraction))] = True
    donor &= ~support & ~protect
    risk = support.copy()
    original_array = np.asarray(original).copy()
    candidate = original_array.copy()
    source_map = np.full((height, width, 2), -1, dtype=np.int32)
    ys, xs = np.nonzero(target)
    donor_ys, donor_xs = np.nonzero(donor)
    if len(donor_xs):
        for i, (yy, xx) in enumerate(zip(ys, xs, strict=True)):
            j = i % len(donor_xs)
            source_x, source_y = donor_xs[j], donor_ys[j]
            source_map[yy, xx] = (source_x, source_y)
            candidate[yy, xx] = original_array[source_y, source_x]
    original.save(case / "original.png")
    Image.fromarray(candidate, mode="RGB").save(case / "candidate.png")
    mask_image(target).save(case / "target.png")
    mask_image(protect).save(case / "protect.png")
    mask_image(support).save(case / "support.png")
    mask_image(donor).save(case / "donor.png")
    mask_image(risk).save(case / "risk.png")
    np.save(case / "source_map.npy", source_map)
    return {"name": name, "size": [width, height], "target_pixels": int(target.sum()), "donor_pixels": int(donor.sum()), "expected_route": "deterministic_real_pixel_fixture" if donor.sum() >= target.sum() else "refuse_insufficient_donor"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        new_dir(args.output)
        cases = [
            save_case(args.output, "case_large_crowd", 320, 180, [(0.52,0.38,0.62,0.88),(0.66,0.34,0.76,0.88),(0.79,0.42,0.88,0.9)], (0.36,0.25,0.49,0.94), 0.34),
            save_case(args.output, "case_near_subject", 257, 193, [(0.54,0.36,0.63,0.86)], (0.39,0.22,0.53,0.92), 0.34),
            save_case(args.output, "case_donor_shortage", 301, 211, [(0.42,0.25,0.84,0.94)], (0.22,0.22,0.39,0.94), 0.04),
        ]
        (args.output / "FIXTURES.json").write_text(json.dumps({"schema_version":1,"license":"CC0-1.0; procedurally generated in this build","cases":cases},indent=2)+"\n",encoding="utf-8")
        print(json.dumps({"output":str(args.output.resolve()),"cases":len(cases)}))
        return 0
    except Exception as exc:  # noqa: BLE001
        parser.exit(2, f"error: {exc}\n")


if __name__ == "__main__":
    sys.exit(main())
