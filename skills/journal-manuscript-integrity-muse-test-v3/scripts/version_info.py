#!/usr/bin/env python3
"""Emit reproducibility metadata for a manuscript audit."""

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Optional


SKILL_ROOT = Path(__file__).resolve().parent.parent
LOCK_PATH = SKILL_ROOT / "assets" / "toolchain.lock.json"
TABLE_SUFFIXES = {".xlsx", ".xls", ".xlsm", ".xlsb", ".csv", ".tsv", ".pdf", ".docx"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp"}


def load_lock(path: Path = LOCK_PATH) -> Dict[str, Any]:
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("toolchain lock must be a JSON object")
    return data


def sha256_file(path: Optional[Path]) -> Optional[str]:
    if path is None:
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def resolve_auditor_root(explicit: Optional[Path] = None) -> Optional[Path]:
    if explicit is not None:
        candidate = explicit.expanduser()
        return candidate.resolve() if (candidate / "SKILL.md").is_file() else None
    candidates = []
    configured = os.environ.get("PAPER_FRAUD_AUDITOR_ROOT")
    if configured:
        candidates.append(Path(configured).expanduser())
    candidates.extend(
        [
            Path.home() / ".codex" / "skills" / "paper-fraud-auditor",
            Path.home() / ".claude" / "skills" / "paper-fraud-auditor",
        ]
    )
    for candidate in candidates:
        if (candidate / "SKILL.md").is_file():
            return candidate.resolve()
    return None


def installed_auditor_commit(root: Optional[Path]) -> Optional[str]:
    if root is None:
        return None
    commit_path = root / "UPSTREAM_COMMIT"
    if not commit_path.is_file():
        return None
    value = commit_path.read_text(encoding="utf-8", errors="replace").strip()
    return value or None


def resolve_paperconan_binary(explicit: Optional[Path] = None) -> Optional[Path]:
    if explicit is not None:
        resolved = shutil.which(str(explicit.expanduser()))
        return Path(resolved).resolve() if resolved else None
    candidates = []
    configured = os.environ.get("PAPERCONAN_BIN")
    if configured:
        candidates.append(configured)
    candidates.append("paperconan")
    for candidate in candidates:
        resolved = shutil.which(candidate)
        if resolved:
            return Path(resolved).resolve()
    return None


def installed_paperconan_version(binary: Optional[Path]) -> Optional[str]:
    if binary is None:
        return None
    try:
        process = subprocess.run(
            [str(binary), "--version"],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if process.returncode != 0:
        return None
    match = re.search(r"\b(\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?)\b", process.stdout)
    return match.group(1) if match else None


def verify_paperconan_release(binary: Path) -> Dict[str, Any]:
    python = binary.parent / "python"
    manifest = SKILL_ROOT / "assets" / "paperconan-wheel-files.json"
    if not python.is_file():
        return {"status": "unavailable", "error": "verified CLI requires an environment with bin/python"}
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
        if data["wheel_sha256"] != load_lock()["sources"]["paperconan"]["wheel_sha256"]:
            raise ValueError("release manifest disagrees with the toolchain lock")
        process = subprocess.run([str(python), "-I", str(SKILL_ROOT / "scripts" / "verify_paperconan_release.py"),
                                  str(manifest)], capture_output=True, text=True, timeout=30, check=False)
        result = json.loads(process.stdout)
        result["python"] = str(python)
        return result
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired) as exc:
        return {"status": "unavailable", "error": str(exc)}


def source_data_inventory(root: Optional[Path], include_images: bool = False) -> Optional[Dict[str, Any]]:
    if root is None:
        return None
    resolved = root.expanduser().resolve()
    if not resolved.is_dir():
        raise ValueError("source-data directory not found: %s" % resolved)
    suffixes = set(TABLE_SUFFIXES)
    if include_images:
        suffixes.update(IMAGE_SUFFIXES)
    files = []
    for path in sorted(resolved.iterdir(), key=lambda item: item.name.casefold()):
        if not path.is_file():
            continue
        if path.suffix.lower() not in suffixes and path.name != "paperconan_source.json":
            continue
        try:
            entry = {
                "name": path.name,
                "sha256": sha256_file(path),
                "bytes": path.stat().st_size,
            }
        except OSError as exc:
            entry = {
                "name": path.name,
                "sha256": None,
                "bytes": None,
                "error": str(exc),
            }
        files.append(entry)
    manifest_bytes = json.dumps(
        files, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return {
        "path": str(resolved),
        "files": files,
        "n_files": len(files),
        "bytes": sum(item["bytes"] or 0 for item in files),
        "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
        "images_included": include_images,
    }


def build_runtime_manifest(
    manuscript: Optional[Path] = None,
    refs: Optional[Path] = None,
    disclosure: Optional[Path] = None,
    auditor_root: Optional[Path] = None,
    source_data: Optional[Path] = None,
    include_source_images: bool = False,
    paperconan_bin: Optional[Path] = None,
) -> Dict[str, Any]:
    lock = load_lock()
    resolved_root = resolve_auditor_root(auditor_root)
    required = lock["sources"]["paper_fraud_auditor"]["required_commit"]
    installed = installed_auditor_commit(resolved_root)
    paperconan_lock = lock["sources"]["paperconan"]
    resolved_paperconan = resolve_paperconan_binary(paperconan_bin) if source_data is not None else None
    paperconan_version = installed_paperconan_version(resolved_paperconan) if source_data is not None else None

    inputs: Dict[str, Any] = {}
    for label, path in (
        ("manuscript", manuscript),
        ("references", refs),
        ("disclosure", disclosure),
    ):
        if path is None:
            inputs[label] = None
            continue
        resolved = path.expanduser().resolve()
        inputs[label] = {
            "path": str(resolved),
            "sha256": sha256_file(resolved),
            "bytes": resolved.stat().st_size,
        }
    inputs["source_data"] = source_data_inventory(source_data, include_source_images)

    return {
        "schema_version": 1,
        "skill": lock["skill"],
        "policy_snapshot": lock["policy_snapshot"],
        "runtime": {
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
        "inputs": inputs,
        "dependencies": {
            "paper_fraud_auditor": {
                "root": str(resolved_root) if resolved_root else None,
                "required_commit": required,
                "installed_commit": installed,
                "version_match": installed == required,
            },
            "paperconan": {
                "binary": str(resolved_paperconan) if resolved_paperconan else None,
                "required_version": paperconan_lock["required_version"],
                "installed_version": paperconan_version,
                "version_match": paperconan_version == paperconan_lock["required_version"],
                "scan_schema_version": paperconan_lock["scan_schema_version"],
            },
            "nature_reviewer": lock["sources"]["nature_reviewer"],
        },
        "lock_sha256": sha256_file(LOCK_PATH),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Emit audit version metadata.")
    parser.add_argument("--manuscript", type=Path)
    parser.add_argument("--refs", type=Path)
    parser.add_argument("--disclosure", type=Path)
    parser.add_argument("--auditor-root", type=Path)
    parser.add_argument("--source-data", type=Path)
    parser.add_argument("--source-images", action="store_true")
    parser.add_argument("--paperconan-bin", type=Path)
    parser.add_argument("--pretty", action="store_true")
    args = parser.parse_args()
    for path in (args.manuscript, args.refs, args.disclosure):
        if path is not None and not path.is_file():
            parser.error("input file not found: %s" % path)
    if args.source_data is not None and not args.source_data.is_dir():
        parser.error("source-data directory not found: %s" % args.source_data)
    manifest = build_runtime_manifest(
        args.manuscript,
        args.refs,
        args.disclosure,
        args.auditor_root,
        args.source_data,
        args.source_images,
        args.paperconan_bin,
    )
    json.dump(manifest, sys.stdout, ensure_ascii=False, indent=2 if args.pretty else None)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
