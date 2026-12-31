#!/usr/bin/env python3
"""Compare installed package contents to a manifest derived from the pinned wheel."""
import argparse
import hashlib
import importlib.metadata
import json
from pathlib import Path


def verify(manifest_path):
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    distribution = importlib.metadata.distribution("paperconan")
    mismatches = []
    for name, expected in manifest["files"].items():
        path = Path(distribution.locate_file(name))
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            mismatches.append(name)
    package_root = Path(distribution.locate_file("paperconan"))
    extras = [str(path.relative_to(package_root.parent)) for path in package_root.rglob("*")
              if path.is_file() and "__pycache__" not in path.parts
              and str(path.relative_to(package_root.parent)) not in manifest["files"]]
    dependencies = {}
    for name in ("numpy", "scipy", "openpyxl", "python-calamine", "python-docx", "pdfplumber"):
        try:
            dependencies[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            dependencies[name] = None
    return {"status": "verified" if not mismatches and not extras and distribution.version == manifest["version"]
            else "mismatch", "version": distribution.version, "wheel_sha256": manifest["wheel_sha256"],
            "mismatches": mismatches, "unexpected_files": extras, "dependencies": dependencies,
            "verified_package_files": len(manifest["files"])}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    try:
        result = verify(args.manifest)
    except (OSError, ValueError, importlib.metadata.PackageNotFoundError) as exc:
        result = {"status": "unavailable", "error": str(exc)}
    print(json.dumps(result))
