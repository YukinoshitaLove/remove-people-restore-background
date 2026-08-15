#!/usr/bin/env python3
"""Measure hard locks, boundary behavior, donor reuse, color, spectrum, and risk crops."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from _shared import (
    boundary_ring,
    changed_pixels,
    fail_cli,
    gradient_magnitude,
    grayscale,
    inclusive_bbox,
    load_mask,
    load_supported_image,
    logical_path,
    mask_png,
    outer_ring,
    require_file,
    require_new_directory,
    sample_coordinates,
    save_image_new,
    sha256_file,
    source_map_visual,
    write_json_new,
)


def parse_source_map(path: Path, size: tuple[int, int]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    require_file(path, "source map")
    data = np.load(path, allow_pickle=False)
    if isinstance(data, np.lib.npyio.NpzFile):
        try:
            if not {"source_x", "source_y"}.issubset(data.files):
                raise ValueError("NPZ source map must contain source_x and source_y")
            source_x = np.asarray(data["source_x"])
            source_y = np.asarray(data["source_y"])
        finally:
            data.close()
    else:
        array = np.asarray(data)
        if array.ndim != 3 or array.shape[2] != 2:
            raise ValueError("NPY source map must have shape HxWx2")
        source_x, source_y = array[..., 0], array[..., 1]
    expected_shape = (size[1], size[0])
    if source_x.shape != expected_shape or source_y.shape != expected_shape:
        raise ValueError(f"source map shape must be {expected_shape}")
    if np.issubdtype(source_x.dtype, np.bool_) or np.issubdtype(source_y.dtype, np.bool_):
        raise ValueError("source map coordinates must be integer-valued, not boolean")
    for name, array in (("source_x", source_x), ("source_y", source_y)):
        if not np.issubdtype(array.dtype, np.number):
            raise ValueError(f"{name} must be numeric")
        if not np.all(np.isfinite(array)):
            raise ValueError(f"{name} contains NaN or infinity")
        if not np.all(array == np.rint(array)):
            raise ValueError(f"{name} must contain integer-valued coordinates")
    source_x = source_x.astype(np.int64)
    source_y = source_y.astype(np.int64)
    if np.any((source_x < 0) != (source_y < 0)):
        raise ValueError("source_x and source_y must both be -1 outside mapped pixels")
    if np.any((source_x < -1) | (source_y < -1)):
        raise ValueError("unmapped source coordinates must use -1")
    valid = (source_x >= 0) & (source_y >= 0)
    if np.any(valid & ((source_x >= size[0]) | (source_y >= size[1]))):
        raise ValueError("source map contains out-of-bounds coordinates")
    return source_x, source_y, valid


def source_continuity_metrics(
    source_x: np.ndarray,
    source_y: np.ndarray,
    mapped_target: np.ndarray,
    jump_step: float,
) -> dict[str, float | int | None]:
    steps: list[np.ndarray] = []
    horizontal = mapped_target[:, 1:] & mapped_target[:, :-1]
    if np.any(horizontal):
        dx = source_x[:, 1:][horizontal] - source_x[:, :-1][horizontal]
        dy = source_y[:, 1:][horizontal] - source_y[:, :-1][horizontal]
        steps.append(np.hypot(dx, dy))
    vertical = mapped_target[1:, :] & mapped_target[:-1, :]
    if np.any(vertical):
        dx = source_x[1:, :][vertical] - source_x[:-1, :][vertical]
        dy = source_y[1:, :][vertical] - source_y[:-1, :][vertical]
        steps.append(np.hypot(dx, dy))
    if not steps:
        return {"neighbor_pairs": 0, "step_mean": None, "step_p95": None, "jump_pairs": 0, "jump_fraction": None}
    values = np.concatenate(steps).astype(np.float64)
    jumps = values > jump_step
    return {
        "neighbor_pairs": int(values.size),
        "step_mean": float(values.mean()),
        "step_p95": float(np.percentile(values, 95)),
        "jump_pairs": int(np.count_nonzero(jumps)),
        "jump_fraction": float(jumps.mean()),
    }


def spectrum_distance(original: np.ndarray, candidate: np.ndarray, target: np.ndarray, maximum: int = 200000) -> float | None:
    ring = outer_ring(target, radius=3)
    ys_a, xs_a = sample_coordinates(target, maximum, seed=11)
    ys_b, xs_b = sample_coordinates(ring, maximum, seed=17)
    if not len(xs_a) or not len(xs_b):
        return None
    a = grayscale(candidate)[ys_a, xs_a]
    b = grayscale(original)[ys_b, xs_b]
    a = a - a.mean()
    b = b - b.mean()
    common_samples = min(len(a), len(b))
    if common_samples == 0:
        return None
    fft_samples = 1 << max(5, min(12, int(math.floor(math.log2(max(common_samples, 32))))))
    fa = np.abs(np.fft.rfft(a, n=fft_samples))
    fb = np.abs(np.fft.rfft(b, n=fft_samples))
    fa /= max(float(fa.sum()), 1e-9)
    fb /= max(float(fb.sum()), 1e-9)
    return float(np.mean(np.abs(fa - fb)))


def make_contact_sheet(original: Image.Image, candidate: Image.Image, target: np.ndarray, bbox: list[int], scale: int) -> Image.Image:
    x0, y0, x1, y1 = bbox
    pad = max(2, round(min(original.size) * 0.02))
    crop = (max(0, x0 - pad), max(0, y0 - pad), min(original.width, x1 + pad + 1), min(original.height, y1 + pad + 1))
    a = original.convert("RGB").crop(crop)
    b = candidate.convert("RGB").crop(crop)
    new_size = (max(1, a.width * scale), max(1, a.height * scale))
    a = a.resize(new_size, Image.Resampling.NEAREST)
    b = b.resize(new_size, Image.Resampling.NEAREST)
    sheet = Image.new("RGB", (a.width * 2, a.height), "white")
    sheet.paste(a, (0, 0))
    sheet.paste(b, (a.width, 0))
    return sheet


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original", required=True, type=Path)
    parser.add_argument("--candidate", required=True, type=Path)
    parser.add_argument("--target-mask", required=True, type=Path)
    parser.add_argument("--commit-mask", required=True, type=Path)
    parser.add_argument("--protect-mask", required=True, type=Path)
    parser.add_argument("--support-mask", required=True, type=Path)
    parser.add_argument("--donor-mask", type=Path, help="Required when --source-map is used")
    parser.add_argument("--risk-mask", type=Path)
    parser.add_argument("--route", required=True, choices=("exact-donor-copy", "authorized-generative"))
    parser.add_argument("--source-map", type=Path, help="NPZ with source_x/source_y or HxWx2 NPY; use -1 outside mapped pixels")
    parser.add_argument("--provenance-json", type=Path, help="Required for authorized-generative route")
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--visual-review-status", choices=("pending", "pass", "fail"), default="pending")
    parser.add_argument("--max-source-reuse-fraction", type=float, default=0.25)
    parser.add_argument("--source-jump-step", type=float, default=8.0)
    parser.add_argument("--max-source-jump-fraction", type=float, default=0.25)
    parser.add_argument("--max-boundary-gradient-ratio", type=float, default=2.0)
    args = parser.parse_args()
    try:
        if not (0 <= args.max_source_reuse_fraction <= 1) or not (0 <= args.max_source_jump_fraction <= 1):
            raise ValueError("reuse and source-jump fractions must be in [0,1]")
        if args.source_jump_step <= 0 or args.max_boundary_gradient_ratio <= 0:
            raise ValueError("source-jump step and boundary ratio must be positive")
        if args.route == "exact-donor-copy" and (not args.source_map or not args.donor_mask):
            raise ValueError("exact-donor-copy requires --source-map and --donor-mask")
        if args.route == "authorized-generative" and (args.source_map or args.donor_mask):
            raise ValueError("authorized-generative must not claim a donor source map")
        provenance = None
        if args.route == "authorized-generative":
            if not args.provenance_json:
                raise ValueError("authorized-generative requires --provenance-json")
            provenance = json.loads(args.provenance_json.read_text(encoding="utf-8"))
            if not isinstance(provenance, dict):
                raise ValueError("provenance JSON must be an object")
            if provenance.get("route") != args.route or provenance.get("generative_edit_authorized") is not True:
                raise ValueError("provenance JSON must match the route and record explicit generative authorization")
            for field in (
                "requested_model", "effective_model", "provider_or_tool", "request_id",
                "timestamp", "prompt", "input_hashes", "native_output_sha256",
                "postprocessing", "unavailable_fields",
            ):
                if field not in provenance:
                    raise ValueError(f"provenance JSON is missing required field: {field}")
            for field in ("requested_model", "effective_model", "provider_or_tool", "request_id", "timestamp", "prompt"):
                if not isinstance(provenance[field], str) or not provenance[field].strip():
                    raise ValueError(f"provenance field {field} must be a nonempty string")
            if not re.fullmatch(r"[0-9a-fA-F]{64}", str(provenance["native_output_sha256"])):
                raise ValueError("provenance native_output_sha256 must be a 64-character SHA-256")
            if not isinstance(provenance["input_hashes"], dict) or not provenance["input_hashes"]:
                raise ValueError("provenance input_hashes must be a nonempty object")
            for label, value in provenance["input_hashes"].items():
                if not isinstance(label, str) or not label or not isinstance(value, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", value):
                    raise ValueError("every provenance input hash must have a nonempty label and 64-character SHA-256")
            if not isinstance(provenance["postprocessing"], list) or not all(isinstance(item, str) for item in provenance["postprocessing"]):
                raise ValueError("provenance postprocessing must be a list of command or transform strings")
            if not isinstance(provenance["unavailable_fields"], dict):
                raise ValueError("provenance unavailable_fields must be an object")
            try:
                dt.datetime.fromisoformat(provenance["timestamp"].replace("Z", "+00:00"))
            except ValueError as exc:
                raise ValueError("provenance timestamp must be ISO 8601") from exc
        elif args.provenance_json:
            raise ValueError("--provenance-json is reserved for authorized-generative route")
        original_image, original = load_supported_image(args.original, "original")
        candidate_image, candidate = load_supported_image(args.candidate, "candidate")
        if candidate_image.size != original_image.size or candidate_image.mode != original_image.mode:
            raise ValueError("candidate size and mode must exactly match original")
        _, target, _ = load_mask(args.target_mask, original_image.size, "target mask")
        _, commit, _ = load_mask(args.commit_mask, original_image.size, "commit mask")
        _, protect, _ = load_mask(args.protect_mask, original_image.size, "protect mask")
        _, support, _ = load_mask(args.support_mask, original_image.size, "support mask")
        donor = np.zeros_like(target)
        risk = target.copy()
        if args.donor_mask:
            _, donor, _ = load_mask(args.donor_mask, original_image.size, "donor mask")
        if args.risk_mask:
            _, risk, _ = load_mask(args.risk_mask, original_image.size, "risk mask")
        if not np.any(target) or not np.any(commit):
            raise ValueError("target and commit masks must be nonempty")
        mask_conflicts = {
            "target_and_protect": int(np.count_nonzero(target & protect)),
            "target_outside_support": int(np.count_nonzero(target & ~support)),
            "support_and_protect": int(np.count_nonzero(support & protect)),
            "donor_and_target": int(np.count_nonzero(donor & target)),
            "donor_and_protect": int(np.count_nonzero(donor & protect)),
        }
        active_conflicts = {name: pixels for name, pixels in mask_conflicts.items() if pixels}
        if active_conflicts:
            raise ValueError("mask conflict: " + ", ".join(f"{name}={pixels}" for name, pixels in active_conflicts.items()))
        if args.route == "exact-donor-copy" and not np.any(donor):
            raise ValueError("exact-donor-copy donor mask is empty")
        if np.any(commit & protect):
            raise ValueError("commit mask overlaps protect mask")
        parsed_source_map = parse_source_map(args.source_map, original_image.size) if args.source_map else None
        require_new_directory(args.output_dir)

        changed = changed_pixels(original, candidate)
        target_outside_commit = int(np.count_nonzero(target & ~commit))
        commit_outside_support = int(np.count_nonzero(commit & ~support))
        changed_outside = int(np.count_nonzero(changed & ~commit))
        protect_changed = int(np.count_nonzero(changed & protect))
        changed_target = int(np.count_nonzero(changed & target))
        alpha_changed = int(np.count_nonzero(original[..., 3] != candidate[..., 3])) if original_image.mode == "RGBA" else 0
        ring = boundary_ring(commit, radius=1)
        outer = outer_ring(commit, radius=2)
        gradient_original = gradient_magnitude(original)
        gradient_candidate = gradient_magnitude(candidate)
        candidate_boundary = float(gradient_candidate[ring].mean()) if np.any(ring) else 0.0
        original_outer = float(gradient_original[outer].mean()) if np.any(outer) else 0.0
        boundary_ratio = candidate_boundary / max(original_outer, 1e-6)
        color_delta = np.abs(candidate[..., :3].astype(np.float32) - original[..., :3].astype(np.float32))
        target_color_mae = float(color_delta[target].mean()) if np.any(target) else 0.0
        boundary_color_mae = float(color_delta[ring].mean()) if np.any(ring) else 0.0

        source_metrics = {"status": "NOT_APPLICABLE_GENERATIVE", "mapped_pixels": 0, "unique_sources": 0, "reuse_fraction": None, "source_occupancy_fraction": None, "source_outside_donor": 0, "pixel_binding_mismatches": 0, "continuity": None}
        if parsed_source_map:
            source_x, source_y, valid = parsed_source_map
            changed_committed = changed & commit
            required_source = target | changed_committed
            mapped_required = valid & required_source
            coordinates = np.stack((source_y[mapped_required], source_x[mapped_required]), axis=1) if np.any(mapped_required) else np.empty((0, 2), dtype=np.int64)
            unique = np.unique(coordinates, axis=0) if len(coordinates) else coordinates
            reuse_fraction = 1.0 - len(unique) / max(len(coordinates), 1)
            source_outside_donor = 0
            if len(coordinates):
                source_outside_donor = int(np.count_nonzero(~donor[coordinates[:, 0], coordinates[:, 1]]))
            pixel_binding_mismatches = 0
            if np.any(mapped_required):
                expected_pixels = original[source_y[mapped_required], source_x[mapped_required]]
                actual_pixels = candidate[mapped_required]
                pixel_binding_mismatches = int(np.count_nonzero(np.any(expected_pixels != actual_pixels, axis=1)))
            continuity = source_continuity_metrics(source_x, source_y, mapped_required, args.source_jump_step)
            issues = []
            if not np.all(valid[required_source]):
                issues.append("INCOMPLETE_REQUIRED_MAPPING")
            if source_outside_donor:
                issues.append("SOURCE_OUTSIDE_DONOR")
            if pixel_binding_mismatches:
                issues.append("PIXEL_BINDING_MISMATCH")
            extraneous_mapping = int(np.count_nonzero(valid & ~commit))
            if extraneous_mapping:
                issues.append("MAPPING_OUTSIDE_COMMIT")
            source_metrics = {
                "status": "PASS" if not issues else "FAIL",
                "issues": issues,
                "required_pixels": int(np.count_nonzero(required_source)),
                "mapped_pixels": int(np.count_nonzero(mapped_required)),
                "unique_sources": int(len(unique)),
                "reuse_fraction": float(reuse_fraction),
                "donor_pixels": int(donor.sum()),
                "source_occupancy_fraction": float(len(unique) / max(int(donor.sum()), 1)),
                "source_outside_donor": source_outside_donor,
                "pixel_binding_mismatches": pixel_binding_mismatches,
                "mapping_outside_commit": extraneous_mapping,
                "binding_contract": "Each required candidate pixel must exactly equal its mapped authoritative original donor pixel.",
                "continuity": continuity,
            }
            save_image_new(source_map_visual(source_x, source_y, valid), args.output_dir / "source_map.png")

        hard_failures = []
        if target_outside_commit:
            hard_failures.append("target mask extends outside commit mask")
        if commit_outside_support:
            hard_failures.append("commit mask extends outside support mask")
        if changed_outside:
            hard_failures.append("changed pixels exist outside commit mask")
        if protect_changed:
            hard_failures.append("changed protected pixels exist")
        if alpha_changed:
            hard_failures.append("alpha channel changed")
        if changed_target == 0:
            hard_failures.append("no target pixel changed; removal is unproven")
        if source_metrics["status"] == "FAIL" and "INCOMPLETE_REQUIRED_MAPPING" in source_metrics.get("issues", []):
            hard_failures.append("source map does not cover every target or changed committed pixel")
        if source_metrics["source_outside_donor"]:
            hard_failures.append("source map references pixels outside the donor mask")
        if source_metrics["pixel_binding_mismatches"]:
            hard_failures.append("candidate pixels do not match their claimed authoritative donors")
        if source_metrics.get("mapping_outside_commit"):
            hard_failures.append("source map contains mappings outside commit")
        quantitative_failures = []
        if source_metrics["reuse_fraction"] is not None and source_metrics["reuse_fraction"] > args.max_source_reuse_fraction:
            quantitative_failures.append("source-coordinate reuse exceeds threshold")
        continuity = source_metrics.get("continuity")
        if continuity and continuity["jump_fraction"] is not None and continuity["jump_fraction"] > args.max_source_jump_fraction:
            quantitative_failures.append("source-coordinate jump fraction exceeds threshold")
        if boundary_ratio > args.max_boundary_gradient_ratio:
            quantitative_failures.append("boundary-gradient ratio exceeds threshold")
        numeric_status = "PASS" if not hard_failures and not quantitative_failures else "FAIL"
        generative_binding = None
        if args.route == "authorized-generative":
            expected_input_hashes = {
                "original": sha256_file(args.original),
                "target_mask": sha256_file(args.target_mask),
                "commit_mask": sha256_file(args.commit_mask),
                "protect_mask": sha256_file(args.protect_mask),
                "support_mask": sha256_file(args.support_mask),
            }
            supplied_input_hashes = {str(key): str(value).lower() for key, value in provenance["input_hashes"].items()}
            hash_mismatches = {
                key: {"expected": value, "supplied": supplied_input_hashes.get(key)}
                for key, value in expected_input_hashes.items()
                if supplied_input_hashes.get(key) != value
            }
            native_output_matches_candidate = provenance["native_output_sha256"].lower() == sha256_file(args.candidate)
            generative_binding = {
                "expected_input_hashes": expected_input_hashes,
                "hash_mismatches": hash_mismatches,
                "native_output_matches_candidate": native_output_matches_candidate,
                "independent_provider_attestation_verified": False,
            }
            if hash_mismatches:
                hard_failures.append("generative provenance input hashes do not match current inputs")
            if provenance["postprocessing"] == [] and not native_output_matches_candidate:
                hard_failures.append("native output hash does not match candidate without declared postprocessing")
            numeric_status = "PASS" if not hard_failures and not quantitative_failures else "FAIL"
        # A local self-authored JSON cannot prove provider identity. Generative
        # runs remain NOT_FINAL until an independent provider attestation is
        # verified outside this script and recorded in the human decision.
        final_status = (
            "FINAL"
            if args.route == "exact-donor-copy" and numeric_status == "PASS" and args.visual_review_status == "pass"
            else "NOT_FINAL"
        )

        save_image_new(mask_png(target), args.output_dir / "target_mask.png")
        save_image_new(mask_png(commit), args.output_dir / "commit_mask.png")
        save_image_new(mask_png(ring), args.output_dir / "boundary_ring.png")
        save_image_new(mask_png(risk), args.output_dir / "risk_mask.png")
        bbox = inclusive_bbox(risk) or inclusive_bbox(target)
        if bbox:
            for scale in (1, 2, 4):
                save_image_new(make_contact_sheet(original_image, candidate_image, risk, bbox, scale), args.output_dir / f"risk_compare_{scale}00pct.png")
        side = Image.new("RGB", (original_image.width * 2, original_image.height), "white")
        side.paste(original_image.convert("RGB"), (0, 0))
        side.paste(candidate_image.convert("RGB"), (original_image.width, 0))
        save_image_new(side, args.output_dir / "original_candidate_side_by_side.png")

        report = {
            "schema_version": 1,
            "status": final_status,
            "numeric_status": numeric_status,
            "visual_review_status": args.visual_review_status.upper(),
            "route": args.route,
            "path_reporting": "relative_or_basename_only",
            "warning": "Numeric PASS alone never makes a candidate FINAL.",
            "inputs": {
                "original": {"path": logical_path(args.original), "sha256": sha256_file(args.original)},
                "candidate": {"path": logical_path(args.candidate), "sha256": sha256_file(args.candidate)},
                "target_mask": {"path": logical_path(args.target_mask), "sha256": sha256_file(args.target_mask)},
                "commit_mask": {"path": logical_path(args.commit_mask), "sha256": sha256_file(args.commit_mask)},
                "protect_mask": {"path": logical_path(args.protect_mask), "sha256": sha256_file(args.protect_mask)},
                "support_mask": {"path": logical_path(args.support_mask), "sha256": sha256_file(args.support_mask)},
                "donor_mask": {"path": logical_path(args.donor_mask), "sha256": sha256_file(args.donor_mask)} if args.donor_mask else None,
                "source_map": {"path": logical_path(args.source_map), "sha256": sha256_file(args.source_map)} if args.source_map else None,
                "provenance_json": {"path": logical_path(args.provenance_json), "sha256": sha256_file(args.provenance_json)} if args.provenance_json else None,
            },
            "generative_provenance": provenance,
            "generative_binding": generative_binding,
            "locks": {
                "changed_pixels": int(changed.sum()),
                "changed_target_pixels": changed_target,
                "target_outside_commit": target_outside_commit,
                "commit_outside_support": commit_outside_support,
                "changed_outside_commit": changed_outside,
                "protect_changed": protect_changed,
                "alpha_changed": alpha_changed,
            },
            "metrics": {
                "boundary_gradient_candidate_mean": candidate_boundary,
                "outer_original_gradient_mean": original_outer,
                "boundary_gradient_ratio": boundary_ratio,
                "target_color_mae": target_color_mae,
                "boundary_color_mae": boundary_color_mae,
                "local_spectrum_distance": spectrum_distance(original, candidate, target),
                "source": source_metrics,
            },
            "thresholds": {
                "max_changed_outside_commit": 0,
                "max_protect_changed": 0,
                "max_source_reuse_fraction": args.max_source_reuse_fraction,
                "source_jump_step": args.source_jump_step,
                "max_source_jump_fraction": args.max_source_jump_fraction,
                "max_boundary_gradient_ratio": args.max_boundary_gradient_ratio,
            },
            "hard_failures": hard_failures,
            "mask_conflicts": mask_conflicts,
            "quantitative_failures": quantitative_failures,
            "required_visual_checks": ["identity and protected edges", "outer boundary and contact/support continuity", "texture scale and perspective", "repeated donors or source-coordinate jumps", "100/200/400 percent risk crops"],
        }
        write_json_new(args.output_dir / "qa_report.json", report)
        print(json.dumps({"output_dir": logical_path(args.output_dir), "numeric_status": numeric_status, "status": final_status}))
        return 0 if numeric_status == "PASS" else 4
    except Exception as exc:  # noqa: BLE001
        return fail_cli(parser, exc)


if __name__ == "__main__":
    sys.exit(main())
