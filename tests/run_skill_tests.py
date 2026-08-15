#!/usr/bin/env python3
"""Run reproducible help, boundary, and end-to-end tests for the Skill scripts."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image


PUBLIC_SCRIPTS = ["inspect_input.py", "validate_masks.py", "plan_adaptive_regions.py", "compose_locked.py", "qa_candidate.py", "package_run.py"]


def run(command: list[str], *, expected: set[int] = {0}) -> dict[str, object]:
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    result = subprocess.run(command, text=True, capture_output=True, check=False, env=env)
    record = {"command": command, "returncode": result.returncode, "stdout": result.stdout, "stderr": result.stderr}
    if result.returncode not in expected:
        raise RuntimeError(json.dumps(record, ensure_ascii=False))
    return record


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skill", required=True, type=Path)
    parser.add_argument("--fixtures", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--python", type=Path, default=Path(sys.executable))
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output directory already exists")
    args.output.mkdir(parents=True)
    logs = []
    python = str(args.python)
    scripts = args.skill / "scripts"
    for script in PUBLIC_SCRIPTS:
        logs.append(run([python, str(scripts / script), "--help"]))

    case = args.fixtures / "case_near_subject"
    work = args.output / "e2e"
    work.mkdir()
    inspect = work / "inspect.json"
    masks = work / "masks.json"
    plan = work / "plan.json"
    preview = work / "plan.png"
    composed = work / "composed.png"
    compose_report = work / "compose.json"
    qa = work / "qa"
    logs.append(run([python, str(scripts/"inspect_input.py"), "--image", str(case/"original.png"), "--output", str(inspect)]))
    logs.append(run([python, str(scripts/"validate_masks.py"), "--image", str(case/"original.png"), "--target", str(case/"target.png"), "--protect", str(case/"protect.png"), "--support", str(case/"support.png"), "--donor", str(case/"donor.png"), "--risk", str(case/"risk.png"), "--output", str(masks)]))
    logs.append(run([python, str(scripts/"plan_adaptive_regions.py"), "--image", str(case/"original.png"), "--target", str(case/"target.png"), "--risk", str(case/"risk.png"), "--output-manifest", str(plan), "--output-preview", str(preview)]))
    logs.append(run([python, str(scripts/"compose_locked.py"), "--original", str(case/"original.png"), "--candidate", str(case/"candidate.png"), "--commit-mask", str(case/"target.png"), "--protect-mask", str(case/"protect.png"), "--support-mask", str(case/"support.png"), "--output-image", str(composed), "--output-report", str(compose_report)]))
    logs.append(run([python, str(scripts/"qa_candidate.py"), "--original", str(case/"original.png"), "--candidate", str(composed), "--target-mask", str(case/"target.png"), "--commit-mask", str(case/"target.png"), "--protect-mask", str(case/"protect.png"), "--support-mask", str(case/"support.png"), "--risk-mask", str(case/"risk.png"), "--route", "exact-donor-copy", "--donor-mask", str(case/"donor.png"), "--source-map", str(case/"source_map.npy"), "--output-dir", str(qa), "--max-source-reuse-fraction", "0.01", "--max-source-jump-fraction", "1", "--max-boundary-gradient-ratio", "100"] ))

    package_source = work / "package_source"
    package_source.mkdir()
    shutil.copy2(compose_report, package_source / "compose.json")
    shutil.copy2(qa / "qa_report.json", package_source / "qa_report.json")
    package_zip = work / "run.zip"
    logs.append(run([python, str(scripts/"package_run.py"), "--run-dir", str(package_source), "--output-zip", str(package_zip)]))
    with __import__("zipfile").ZipFile(package_zip) as packaged:
        run_manifest = json.loads(packaged.read(f"{package_source.name}/RUN_MANIFEST.json"))
        for item in run_manifest["files"]:
            payload = packaged.read(f"{package_source.name}/{item['path']}")
            if len(payload) != item["size"] or hashlib.sha256(payload).hexdigest() != item["sha256"]:
                raise RuntimeError("packaged bytes differ from the scanned manifest bytes")
    package_hash = hashlib.sha256(package_zip.read_bytes()).hexdigest()
    package_bytes = package_zip.read_bytes()
    logs.append(run([python, str(scripts/"package_run.py"), "--run-dir", str(package_source), "--output-zip", str(package_zip)], expected={2}))
    if package_zip.read_bytes() != package_bytes or hashlib.sha256(package_zip.read_bytes()).hexdigest() != package_hash:
        raise RuntimeError("existing package ZIP was modified on overwrite refusal")

    # Reserved generated-manifest name is rejected without creating a ZIP.
    reserved_source = work / "reserved_source"
    reserved_source.mkdir()
    (reserved_source / "RUN_MANIFEST.json").write_text("{}\n", encoding="utf-8")
    reserved_zip = work / "reserved.zip"
    logs.append(run([python, str(scripts/"package_run.py"), "--run-dir", str(reserved_source), "--output-zip", str(reserved_zip)], expected={2}))
    if reserved_zip.exists():
        raise RuntimeError("reserved manifest refusal left an output ZIP")

    # Absolute host paths and credential indicators are rejected.
    private_source = work / "private_source"
    private_source.mkdir()
    (private_source / "report.txt").write_text("local path: /home/example/private/image.png\n", encoding="utf-8")
    private_zip = work / "private.zip"
    logs.append(run([python, str(scripts/"package_run.py"), "--run-dir", str(private_source), "--output-zip", str(private_zip)], expected={2}))
    if private_zip.exists():
        raise RuntimeError("private-path refusal left an output ZIP")

    # Other common host roots and standard AWS secret fields are rejected.
    aws_source = work / "aws_source"
    aws_source.mkdir()
    (aws_source / "report.txt").write_text('path=/workspace/acme/private/original.png\naws_secret_access_key="AbCdEfGhIjKlMnOpQrStUvWxYz0123456789ABCD"\n', encoding="utf-8")
    aws_zip = work / "aws.zip"
    logs.append(run([python, str(scripts/"package_run.py"), "--run-dir", str(aws_source), "--output-zip", str(aws_zip)], expected={2}))
    if aws_zip.exists():
        raise RuntimeError("AWS/path-indicator refusal left an output ZIP")

    # Pre-existing secondary output causes a clean refusal before the primary output is written.
    compose_existing = work / "compose-existing.json"
    compose_existing.write_text("sentinel\n", encoding="utf-8")
    compose_blocked = work / "compose-blocked.png"
    logs.append(run([python, str(scripts/"compose_locked.py"), "--original", str(case/"original.png"), "--candidate", str(case/"candidate.png"), "--commit-mask", str(case/"target.png"), "--protect-mask", str(case/"protect.png"), "--support-mask", str(case/"support.png"), "--output-image", str(compose_blocked), "--output-report", str(compose_existing)], expected={2}))
    if compose_blocked.exists() or compose_existing.read_text(encoding="utf-8") != "sentinel\n":
        raise RuntimeError("compose preflight modified an output")

    # Commit outside support is rejected before writing outputs.
    outside_support = work / "empty-support.png"
    Image.new("L", (257, 193), 0).save(outside_support)
    outside_image = work / "outside-support.png"
    outside_report = work / "outside-support.json"
    logs.append(run([python, str(scripts/"compose_locked.py"), "--original", str(case/"original.png"), "--candidate", str(case/"candidate.png"), "--commit-mask", str(case/"target.png"), "--protect-mask", str(case/"protect.png"), "--support-mask", str(outside_support), "--output-image", str(outside_image), "--output-report", str(outside_report)], expected={2}))
    if outside_image.exists() or outside_report.exists():
        raise RuntimeError("outside-support refusal wrote outputs")

    # Lossy output extensions are rejected before encoding.
    lossy_image = work / "lossy.jpg"
    lossy_report = work / "lossy.json"
    logs.append(run([python, str(scripts/"compose_locked.py"), "--original", str(case/"original.png"), "--candidate", str(case/"candidate.png"), "--commit-mask", str(case/"target.png"), "--protect-mask", str(case/"protect.png"), "--support-mask", str(case/"support.png"), "--output-image", str(lossy_image), "--output-report", str(lossy_report)], expected={2}))
    if lossy_image.exists() or lossy_report.exists():
        raise RuntimeError("lossy-output refusal wrote outputs")

    # A fabricated but in-bounds donor map cannot pass exact pixel binding.
    import numpy as np
    fake_map = work / "fake_source_map.npy"
    original_map = np.load(case / "source_map.npy")
    forged_map = original_map.copy()
    forged_map[forged_map[..., 0] >= 0] = (0, 0)
    np.save(fake_map, forged_map)
    fake_qa = work / "fake_qa"
    logs.append(run([python, str(scripts/"qa_candidate.py"), "--original", str(case/"original.png"), "--candidate", str(composed), "--target-mask", str(case/"target.png"), "--commit-mask", str(case/"target.png"), "--protect-mask", str(case/"protect.png"), "--support-mask", str(case/"support.png"), "--risk-mask", str(case/"risk.png"), "--route", "exact-donor-copy", "--donor-mask", str(case/"donor.png"), "--source-map", str(fake_map), "--output-dir", str(fake_qa), "--max-source-reuse-fraction", "1", "--max-source-jump-fraction", "1", "--max-boundary-gradient-ratio", "100"], expected={4}))
    fake_report = json.loads((fake_qa / "qa_report.json").read_text(encoding="utf-8"))
    if "candidate pixels do not match their claimed authoritative donors" not in fake_report["hard_failures"]:
        raise RuntimeError("forged source map was not rejected by pixel binding")

    # QA independently rejects donor/target overlap; it cannot rely on a prior mask report.
    overlap_qa = work / "overlap_qa"
    logs.append(run([python, str(scripts/"qa_candidate.py"), "--original", str(case/"original.png"), "--candidate", str(case/"original.png"), "--target-mask", str(case/"target.png"), "--commit-mask", str(case/"target.png"), "--protect-mask", str(case/"protect.png"), "--support-mask", str(case/"support.png"), "--risk-mask", str(case/"risk.png"), "--route", "exact-donor-copy", "--donor-mask", str(case/"target.png"), "--source-map", str(case/"source_map.npy"), "--output-dir", str(overlap_qa), "--visual-review-status", "pass"], expected={2}))
    if overlap_qa.exists():
        raise RuntimeError("donor/target mask-conflict refusal created QA output")

    # Empty-string generative provenance cannot make a candidate FINAL.
    bad_provenance = work / "bad-provenance.json"
    bad_provenance.write_text(json.dumps({"route":"authorized-generative","generative_edit_authorized":True,"requested_model":"","effective_model":"","provider_or_tool":"","request_id":"","timestamp":"","prompt":"","input_hashes":{},"native_output_sha256":"","postprocessing":[],"unavailable_fields":{}})+"\n", encoding="utf-8")
    bad_generative_qa = work / "bad_generative_qa"
    logs.append(run([python, str(scripts/"qa_candidate.py"), "--original", str(case/"original.png"), "--candidate", str(composed), "--target-mask", str(case/"target.png"), "--commit-mask", str(case/"target.png"), "--protect-mask", str(case/"protect.png"), "--support-mask", str(case/"support.png"), "--risk-mask", str(case/"risk.png"), "--route", "authorized-generative", "--provenance-json", str(bad_provenance), "--output-dir", str(bad_generative_qa), "--visual-review-status", "pass"], expected={2}))
    if bad_generative_qa.exists():
        raise RuntimeError("invalid generative provenance created QA output")

    # Well-formed but self-authored generative provenance is hash-bound and can never be FINAL here.
    bound_provenance = work / "bound-provenance.json"
    bound_provenance.write_text(json.dumps({
        "route":"authorized-generative",
        "generative_edit_authorized":True,
        "requested_model":"example-image-model",
        "effective_model":"example-image-model",
        "provider_or_tool":"example-provider",
        "request_id":"request-example-001",
        "timestamp":"2026-01-01T00:00:00Z",
        "prompt":"Synthetic fixture test only.",
        "input_hashes":{
            "original":hashlib.sha256((case/"original.png").read_bytes()).hexdigest(),
            "target_mask":hashlib.sha256((case/"target.png").read_bytes()).hexdigest(),
            "commit_mask":hashlib.sha256((case/"target.png").read_bytes()).hexdigest(),
            "protect_mask":hashlib.sha256((case/"protect.png").read_bytes()).hexdigest(),
            "support_mask":hashlib.sha256((case/"support.png").read_bytes()).hexdigest(),
        },
        "native_output_sha256":hashlib.sha256(composed.read_bytes()).hexdigest(),
        "postprocessing":[],
        "unavailable_fields":{},
    })+"\n", encoding="utf-8")
    bound_generative_qa = work / "bound_generative_qa"
    logs.append(run([python, str(scripts/"qa_candidate.py"), "--original", str(case/"original.png"), "--candidate", str(composed), "--target-mask", str(case/"target.png"), "--commit-mask", str(case/"target.png"), "--protect-mask", str(case/"protect.png"), "--support-mask", str(case/"support.png"), "--risk-mask", str(case/"risk.png"), "--route", "authorized-generative", "--provenance-json", str(bound_provenance), "--output-dir", str(bound_generative_qa), "--visual-review-status", "pass", "--max-boundary-gradient-ratio", "100"]))
    bound_report = json.loads((bound_generative_qa/"qa_report.json").read_text(encoding="utf-8"))
    if bound_report["status"] != "NOT_FINAL" or bound_report["numeric_status"] != "PASS" or bound_report["generative_binding"]["independent_provider_attestation_verified"] is not False:
        raise RuntimeError("authorized-generative route escaped the independent-attestation NOT_FINAL boundary")

    # Mapping must cover changed pixels in commit even when they are outside target.
    from PIL import Image as PILImage
    expanded_commit = work / "expanded-commit.png"
    expanded = np.asarray(PILImage.open(case / "target.png").convert("L")).copy()
    expanded[0, 0] = 255
    PILImage.fromarray(expanded, mode="L").save(expanded_commit)
    expanded_support = work / "expanded-support.png"
    expanded_support_array = np.asarray(PILImage.open(case / "support.png").convert("L")).copy()
    expanded_support_array[0, 0] = 255
    PILImage.fromarray(expanded_support_array, mode="L").save(expanded_support)
    expanded_candidate = work / "expanded-candidate.png"
    expanded_candidate_array = np.asarray(PILImage.open(composed).convert("RGB")).copy()
    expanded_candidate_array[0, 0] = np.array([1, 2, 3], dtype=np.uint8)
    PILImage.fromarray(expanded_candidate_array, mode="RGB").save(expanded_candidate)
    expanded_qa = work / "expanded_qa"
    logs.append(run([python, str(scripts/"qa_candidate.py"), "--original", str(case/"original.png"), "--candidate", str(expanded_candidate), "--target-mask", str(case/"target.png"), "--commit-mask", str(expanded_commit), "--protect-mask", str(case/"protect.png"), "--support-mask", str(expanded_support), "--risk-mask", str(case/"risk.png"), "--route", "exact-donor-copy", "--donor-mask", str(case/"donor.png"), "--source-map", str(case/"source_map.npy"), "--output-dir", str(expanded_qa), "--max-source-reuse-fraction", "1", "--max-source-jump-fraction", "1", "--max-boundary-gradient-ratio", "100"], expected={4}))
    expanded_report = json.loads((expanded_qa / "qa_report.json").read_text(encoding="utf-8"))
    if "source map does not cover every target or changed committed pixel" not in expanded_report["hard_failures"]:
        raise RuntimeError("changed commit pixel outside target did not require source mapping")

    # Invalid non-binary mask.
    invalid_mask = work / "invalid_mask.png"
    Image.new("L", (257, 193), 127).save(invalid_mask)
    logs.append(run([python, str(scripts/"validate_masks.py"), "--image", str(case/"original.png"), "--target", str(invalid_mask), "--protect", str(case/"protect.png"), "--support", str(case/"support.png"), "--donor", str(case/"donor.png"), "--output", str(work/"invalid_mask.json")], expected={2}))

    # Dimension mismatch.
    mismatch = work / "mismatch.png"
    Image.new("L", (17, 19), 255).save(mismatch)
    logs.append(run([python, str(scripts/"validate_masks.py"), "--image", str(case/"original.png"), "--target", str(mismatch), "--protect", str(case/"protect.png"), "--support", str(case/"support.png"), "--donor", str(case/"donor.png"), "--output", str(work/"mismatch.json")], expected={2}))

    # Explicit overlap conflict returns a gate failure.
    logs.append(run([python, str(scripts/"validate_masks.py"), "--image", str(case/"original.png"), "--target", str(case/"target.png"), "--protect", str(case/"target.png"), "--support", str(case/"support.png"), "--donor", str(case/"donor.png"), "--output", str(work/"overlap.json")], expected={3}))

    # Existing output refusal.
    logs.append(run([python, str(scripts/"inspect_input.py"), "--image", str(case/"original.png"), "--output", str(inspect)], expected={2}))

    # Donor-shortage case is rejected by the real mask-capacity gate.
    shortage = args.fixtures / "case_donor_shortage"
    shortage_report = work / "shortage.json"
    logs.append(run([python, str(scripts/"validate_masks.py"), "--image", str(shortage/"original.png"), "--target", str(shortage/"target.png"), "--protect", str(shortage/"protect.png"), "--support", str(shortage/"support.png"), "--donor", str(shortage/"donor.png"), "--risk", str(shortage/"risk.png"), "--output", str(shortage_report)], expected={3}))
    shortage_data = json.loads(shortage_report.read_text(encoding="utf-8"))
    capacity_status = "REFUSE_INSUFFICIENT_DONOR" if shortage_data["status"] == "FAIL" and shortage_data["donor_capacity"]["donor_to_target_ratio"] < shortage_data["donor_capacity"]["minimum_required_ratio"] else "PASS"
    if capacity_status != "REFUSE_INSUFFICIENT_DONOR":
        raise RuntimeError("shortage fixture did not trigger the donor-capacity gate")

    required_outputs = [inspect, masks, plan, preview, composed, compose_report, qa/"qa_report.json", qa/"risk_compare_400pct.png", package_zip]
    missing = [str(path) for path in required_outputs if not path.is_file()]
    if missing:
        raise RuntimeError("missing outputs: " + ", ".join(missing))
    report = {
        "schema_version": 1,
        "status": "PASS",
        "python": python,
        "help_tests": len(PUBLIC_SCRIPTS),
        "boundary_tests": 17,
        "end_to_end": "PASS",
        "donor_shortage": capacity_status,
        "commands": logs,
        "outputs": [{"path": str(path.relative_to(args.output)), "size": path.stat().st_size, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()} for path in required_outputs],
    }
    (args.output/"TEST_REPORT.json").write_text(json.dumps(report, indent=2, ensure_ascii=False)+"\n",encoding="utf-8")
    print(json.dumps({"status":"PASS","help_tests":len(PUBLIC_SCRIPTS),"boundary_tests":17,"end_to_end":"PASS"}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
