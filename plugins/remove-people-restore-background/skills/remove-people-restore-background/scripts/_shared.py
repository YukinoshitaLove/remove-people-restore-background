#!/usr/bin/env python3
"""Shared, side-effect-free helpers for the restoration command-line tools."""

from __future__ import annotations

import argparse
import errno
import hashlib
import io
import json
import os
from pathlib import Path
from typing import Iterable

import numpy as np
from PIL import Image


SUPPORTED_MODES = {"RGB", "RGBA"}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_bytes(data: bytes | None) -> str | None:
    return hashlib.sha256(data).hexdigest() if data else None


def logical_path(path: Path) -> str:
    """Return a portable report label without disclosing an absolute host path."""
    if path.is_absolute() or ".." in path.parts:
        return path.name
    return path.as_posix()


def require_file(path: Path, label: str) -> Path:
    if not path.is_file():
        raise ValueError(f"{label} is not a readable file: {path}")
    return path


def require_new_path(path: Path, label: str, *, create_parent: bool = True) -> None:
    if path.exists() or path.is_symlink():
        raise FileExistsError(f"refusing to overwrite existing {label}: {path}")
    if create_parent:
        path.parent.mkdir(parents=True, exist_ok=True)


def require_new_directory(path: Path, label: str = "output directory") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        path.mkdir()
    except FileExistsError as exc:
        raise FileExistsError(f"refusing to overwrite existing {label}: {path}") from exc


def write_bytes_new(path: Path, data: bytes, label: str = "output") -> None:
    """Atomically claim a new regular file without following a final symlink."""
    path.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(path, flags, 0o600)
    except OSError as exc:
        if exc.errno in {errno.EEXIST, errno.ELOOP}:
            raise FileExistsError(f"refusing to overwrite existing {label}: {path}") from exc
        raise
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    except Exception:
        try:
            path.unlink()
        except OSError:
            pass
        raise


def write_json_new(path: Path, value: object) -> None:
    data = (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    write_bytes_new(path, data, "JSON output")


def load_supported_image(path: Path, label: str = "image") -> tuple[Image.Image, np.ndarray]:
    require_file(path, label)
    image = Image.open(path)
    image.load()
    if image.mode not in SUPPORTED_MODES:
        raise ValueError(f"{label} mode must be RGB or RGBA, got {image.mode}")
    return image, np.asarray(image).copy()


def load_mask(
    path: Path,
    expected_size: tuple[int, int],
    label: str,
    *,
    require_binary: bool = True,
) -> tuple[Image.Image, np.ndarray, list[int]]:
    require_file(path, label)
    image = Image.open(path)
    image.load()
    if image.size != expected_size:
        raise ValueError(f"{label} size {image.size} does not match image size {expected_size}")
    gray = image.convert("L")
    array = np.asarray(gray)
    values = np.unique(array).astype(int).tolist()
    if require_binary and any(value not in (0, 255) for value in values):
        raise ValueError(f"{label} must contain only 0 and 255; found {values[:20]}")
    return gray, array >= 128, values


def preserved_save_kwargs(image: Image.Image) -> dict[str, object]:
    kwargs: dict[str, object] = {}
    for key in ("icc_profile", "exif", "dpi"):
        value = image.info.get(key)
        if value:
            kwargs[key] = value
    return kwargs


def save_image_new(image: Image.Image, path: Path, source: Image.Image | None = None) -> None:
    kwargs = preserved_save_kwargs(source or image)
    suffix = path.suffix.lower()
    formats = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WEBP"}
    image_format = formats.get(suffix)
    if image_format is None:
        raise ValueError(f"unsupported output image extension: {suffix or '<none>'}")
    buffer = io.BytesIO()
    image.save(buffer, format=image_format, **kwargs)
    write_bytes_new(path, buffer.getvalue(), "image output")


def changed_pixels(first: np.ndarray, second: np.ndarray) -> np.ndarray:
    if first.shape != second.shape:
        raise ValueError(f"array shapes differ: {first.shape} vs {second.shape}")
    if first.ndim == 2:
        return first != second
    return np.any(first != second, axis=2)


def dilate(mask: np.ndarray, radius: int = 1) -> np.ndarray:
    result = mask.astype(bool).copy()
    for _ in range(max(0, radius)):
        padded = np.pad(result, 1, mode="constant", constant_values=False)
        result = np.logical_or.reduce(
            [padded[dy : dy + result.shape[0], dx : dx + result.shape[1]] for dy in range(3) for dx in range(3)]
        )
    return result


def erode(mask: np.ndarray, radius: int = 1) -> np.ndarray:
    result = mask.astype(bool).copy()
    for _ in range(max(0, radius)):
        padded = np.pad(result, 1, mode="constant", constant_values=False)
        result = np.logical_and.reduce(
            [padded[dy : dy + result.shape[0], dx : dx + result.shape[1]] for dy in range(3) for dx in range(3)]
        )
    return result


def boundary_ring(mask: np.ndarray, radius: int = 1) -> np.ndarray:
    return dilate(mask, radius) & ~erode(mask, radius)


def outer_ring(mask: np.ndarray, radius: int = 1) -> np.ndarray:
    return dilate(mask, radius) & ~mask


def inclusive_bbox(mask: np.ndarray) -> list[int] | None:
    ys, xs = np.nonzero(mask)
    if not len(xs):
        return None
    return [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]


def run_length_components(mask: np.ndarray, connectivity: int = 8) -> list[dict[str, object]]:
    """Return connected components using row runs to avoid a Python loop per pixel."""
    if mask.ndim != 2:
        raise ValueError("component mask must be 2D")
    if connectivity not in (4, 8):
        raise ValueError("connectivity must be 4 or 8")
    height, _ = mask.shape
    runs: list[tuple[int, int, int]] = []
    parents: list[int] = []

    def find(index: int) -> int:
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parents[rb] = ra

    previous: list[tuple[int, int, int]] = []
    gap = 1 if connectivity == 8 else 0
    for y in range(height):
        xs = np.flatnonzero(mask[y])
        if not len(xs):
            previous = []
            continue
        breaks = np.flatnonzero(np.diff(xs) > 1)
        starts = np.r_[0, breaks + 1]
        ends = np.r_[breaks, len(xs) - 1]
        current: list[tuple[int, int, int]] = []
        for start_index, end_index in zip(starts, ends, strict=True):
            start, end = int(xs[start_index]), int(xs[end_index])
            index = len(runs)
            runs.append((y, start, end))
            parents.append(index)
            current.append((start, end, index))
            for prev_start, prev_end, prev_index in previous:
                if prev_end + gap < start:
                    continue
                if prev_start - gap > end:
                    break
                union(index, prev_index)
        previous = current

    grouped: dict[int, list[tuple[int, int, int]]] = {}
    for index, run in enumerate(runs):
        grouped.setdefault(find(index), []).append(run)
    components: list[dict[str, object]] = []
    for component_runs in grouped.values():
        pixels = sum(end - start + 1 for _, start, end in component_runs)
        bbox = [
            min(start for _, start, _ in component_runs),
            min(y for y, _, _ in component_runs),
            max(end for _, _, end in component_runs),
            max(y for y, _, _ in component_runs),
        ]
        components.append({"runs": component_runs, "pixels": pixels, "bbox": bbox})
    components.sort(key=lambda item: (-int(item["pixels"]), item["bbox"]))
    return components


def component_mask(shape: tuple[int, int], runs: Iterable[tuple[int, int, int]]) -> np.ndarray:
    result = np.zeros(shape, dtype=bool)
    for y, start, end in runs:
        result[y, start : end + 1] = True
    return result


def grayscale(array: np.ndarray) -> np.ndarray:
    rgb = array[..., :3].astype(np.float32)
    return rgb[..., 0] * 0.2126 + rgb[..., 1] * 0.7152 + rgb[..., 2] * 0.0722


def gradient_magnitude(array: np.ndarray) -> np.ndarray:
    gray = grayscale(array)
    gx = np.zeros_like(gray)
    gy = np.zeros_like(gray)
    gx[:, 1:] = np.abs(gray[:, 1:] - gray[:, :-1])
    gy[1:, :] = np.abs(gray[1:, :] - gray[:-1, :])
    return np.hypot(gx, gy)


def sample_coordinates(mask: np.ndarray, maximum: int, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    ys, xs = np.nonzero(mask)
    if len(xs) <= maximum:
        return ys, xs
    rng = np.random.default_rng(seed)
    chosen = np.sort(rng.choice(len(xs), size=maximum, replace=False))
    return ys[chosen], xs[chosen]


def mask_png(mask: np.ndarray) -> Image.Image:
    return Image.fromarray(np.where(mask, 255, 0).astype(np.uint8), mode="L")


def source_map_visual(source_x: np.ndarray, source_y: np.ndarray, valid: np.ndarray) -> Image.Image:
    height, width = source_x.shape
    visual = np.zeros((height, width, 3), dtype=np.uint8)
    if np.any(valid):
        visual[..., 0][valid] = np.clip(source_x[valid] * 255 / max(width - 1, 1), 0, 255).astype(np.uint8)
        visual[..., 1][valid] = np.clip(source_y[valid] * 255 / max(height - 1, 1), 0, 255).astype(np.uint8)
        visual[..., 2][valid] = 192
    return Image.fromarray(visual, mode="RGB")


def fail_cli(parser: argparse.ArgumentParser, exc: Exception) -> int:
    parser.exit(2, f"error: {exc}\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    print("This module supplies shared helpers; invoke one of the public scripts instead.")
