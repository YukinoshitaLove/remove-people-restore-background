#!/usr/bin/env python3
"""Package a run into a self-explaining ZIP after conservative privacy-indicator checks."""

from __future__ import annotations

import argparse
import errno
import hashlib
import json
import os
import re
import stat
import sys
import zipfile
from pathlib import Path

from _shared import fail_cli, logical_path, sha256_file, write_bytes_new


SECRET_PATTERNS = {
    "private_key": re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "api_key": re.compile(rb"\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{20,}\b"),
    "github_token": re.compile(rb"\b(?:ghp|github_pat)_[A-Za-z0-9_]{20,}\b"),
    "aws_access_key": re.compile(rb"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    "google_api_key": re.compile(rb"\bAIza[0-9A-Za-z_-]{30,}\b"),
    "slack_token": re.compile(rb"\bxox(?:a|b|p|r|s)-[A-Za-z0-9-]{10,}\b"),
    "aws_secret_access_key": re.compile(rb"(?i)\baws_secret_access_key\b\s*[:=]\s*['\"]?[A-Za-z0-9/+=]{32,}"),
    "aws_session_token": re.compile(rb"(?i)\baws_session_token\b\s*[:=]\s*['\"]?[A-Za-z0-9/+=]{32,}"),
    "bearer": re.compile(rb"(?i)\bAuthorization\s*:\s*Bearer\s+[A-Za-z0-9._~+/-]{20,}"),
    "credential_assignment": re.compile(rb"(?i)\b(?:password|passwd|secret|api[_-]?key|access[_-]?token|private[_-]?token)\s*[:=]\s*['\"]?[A-Za-z0-9._~+/-]{12,}"),
    "unix_absolute_path": re.compile(rb"(?<![A-Za-z0-9_.-])/(?:home|Users|root|tmp|var|etc|opt|mnt|media|run|workspace|workspaces|data|srv|app|project|projects|code|repos?)/[^\s\"']+"),
    "windows_absolute_path": re.compile(rb"(?i)\b[A-Z]:\\(?:Users|Windows|Temp|ProgramData)\\[^\r\n\"']+"),
    "file_uri": re.compile(rb"(?i)\bfile://(?:/|localhost/)"),
}
SENSITIVE_NAME = re.compile(r"(^|/)(\.env(?:\.|$)|\.netrc$|\.npmrc$|\.pypirc$|credentials(?:\.|$)|secrets?(?:\.|$)|id_(rsa|dsa|ecdsa|ed25519)|[^/]*\.(pem|key|p12|pfx))", re.I)


def allowed_file(root: Path, path: Path, include_input: bool) -> bool:
    rel = path.relative_to(root)
    if any(part in {".git", "__pycache__", ".venv", "node_modules"} for part in rel.parts):
        return False
    if path.is_symlink() or not path.is_file():
        return False
    if not include_input and rel.as_posix().startswith("input/"):
        return False
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", required=True, type=Path)
    parser.add_argument("--output-zip", required=True, type=Path)
    parser.add_argument("--include-input", action="store_true", help="Include run-dir/input only when redistribution is authorized")
    args = parser.parse_args()
    created_output = False
    try:
        if not args.run_dir.is_dir():
            raise ValueError("run directory does not exist")
        if args.output_zip.exists() or args.output_zip.is_symlink():
            raise FileExistsError(f"refusing to overwrite existing ZIP output: {args.output_zip}")
        symlinks = [path.relative_to(args.run_dir).as_posix() for path in args.run_dir.rglob("*") if path.is_symlink()]
        if symlinks:
            raise ValueError(f"symbolic links are not packageable: {symlinks[0]}")
        files = [path for path in sorted(args.run_dir.rglob("*")) if allowed_file(args.run_dir, path, args.include_input)]
        if not files:
            raise ValueError("run directory contains no packageable files")
        relative_names = []
        for path in files:
            rel = path.relative_to(args.run_dir).as_posix()
            if rel.casefold() == "run_manifest.json":
                raise ValueError("RUN_MANIFEST.json is reserved for the generated package manifest")
            if SENSITIVE_NAME.search(rel):
                raise ValueError(f"sensitive filename rejected: {rel}")
            relative_names.append(rel)
        folded_names = [name.casefold() for name in relative_names]
        if len(folded_names) != len(set(folded_names)):
            raise ValueError("case-insensitive duplicate package path detected")
        root_name = args.run_dir.name
        if root_name in {"", ".", ".."} or not re.fullmatch(r"[A-Za-z0-9._-]+", root_name):
            raise ValueError("run directory must have a safe portable basename")
        output_buffer = __import__("io").BytesIO()
        archive = zipfile.ZipFile(output_buffer, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6)
        with archive:
            records = []
            for path, rel in zip(files, relative_names, strict=True):
                # Open without following the final component, verify a regular
                # file, and archive the exact byte string that was scanned.
                flags = os.O_RDONLY
                if hasattr(os, "O_NOFOLLOW"):
                    flags |= os.O_NOFOLLOW
                try:
                    descriptor = os.open(path, flags)
                except OSError as exc:
                    if exc.errno == errno.ELOOP:
                        raise ValueError(f"symbolic link appeared during packaging: {rel}") from exc
                    raise
                try:
                    file_stat = os.fstat(descriptor)
                    if not stat.S_ISREG(file_stat.st_mode):
                        raise ValueError(f"non-regular file rejected during packaging: {rel}")
                    with os.fdopen(descriptor, "rb") as handle:
                        data = handle.read()
                except Exception:
                    try:
                        os.close(descriptor)
                    except OSError:
                        pass
                    raise
                for name, pattern in SECRET_PATTERNS.items():
                    if pattern.search(data):
                        raise ValueError(f"privacy indicator {name} rejected in {rel}")
                records.append({"path": rel, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()})
                info = zipfile.ZipInfo(f"{root_name}/{rel}", date_time=(2026, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = (0o100644 & 0xFFFF) << 16
                archive.writestr(info, data)
            manifest = json.dumps({"schema_version": 1, "input_included": args.include_input, "privacy_scan": {"status": "PASS", "scope": "sensitive filenames plus common credential, host-path, and file-URI indicators; not a guarantee that arbitrary secrets are absent"}, "files": records}, indent=2, ensure_ascii=False).encode() + b"\n"
            archive.writestr(f"{root_name}/RUN_MANIFEST.json", manifest)
        payload = output_buffer.getvalue()
        write_bytes_new(args.output_zip, payload, "ZIP output")
        created_output = True
        with zipfile.ZipFile(__import__("io").BytesIO(payload)) as archive:
            if archive.testzip() is not None:
                raise RuntimeError("ZIP CRC verification failed")
        print(json.dumps({"path": logical_path(args.output_zip), "size": args.output_zip.stat().st_size, "sha256": sha256_file(args.output_zip), "files": len(files) + 1}))
        return 0
    except Exception as exc:  # noqa: BLE001
        if created_output and args.output_zip.is_file():
            args.output_zip.unlink()
        return fail_cli(parser, exc)


if __name__ == "__main__":
    sys.exit(main())
