#!/usr/bin/env python3
"""Pinned local adapter for PaperConan source-data scans."""

import argparse
import json
import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from muse_guard import protect

from version_info import (
    installed_paperconan_version,
    load_lock,
    resolve_paperconan_binary,
    source_data_inventory,
    verify_paperconan_release,
)


BLOCK_FINDING_GROUPS = (
    "relations",
    "progressions",
    "equal_pairs",
    "row_pairs",
    "row_relations",
    "within_col",
    "identical_after_rounding",
    "grim",
    "block_dups",
)
TOP_LEVEL_FINDING_GROUPS = (
    "cross_sheet_findings",
    "decimal_tail_clusters",
    "image_findings",
)
REVIEW_SEVERITIES = {"high", "medium"}


def _run(command: List[str], timeout: int) -> Dict[str, Any]:
    try:
        process = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {
            "ok": False,
            "returncode": None,
            "stdout": getattr(exc, "stdout", "") or "",
            "stderr": str(exc),
        }
    return {
        "ok": process.returncode == 0,
        "returncode": process.returncode,
        "stdout": process.stdout.strip(),
        "stderr": process.stderr.strip(),
    }


def _read_json(path: Path) -> Dict[str, Any]:
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object: %s" % path)
    return data


def _is_within(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
    except ValueError:
        return False
    return True


def _severity(finding: Dict[str, Any]) -> Optional[str]:
    value = str(finding.get("raw_severity") or finding.get("severity") or "").lower()
    if value in REVIEW_SEVERITIES:
        return value
    return None


def _iter_review_leads(scan: Dict[str, Any]) -> Iterable[Tuple[Dict[str, Any], Dict[str, Any]]]:
    for block_index, block in enumerate(scan.get("relations_blocks", []) or []):
        if not isinstance(block, dict):
            continue
        raw_block = block.get("block") or {}
        location = {
            "file": block.get("file"),
            "sheet": block.get("sheet"),
            "block": {
                "rows": raw_block.get("rows"),
                "cols": raw_block.get("cols"),
            },
        }
        for group in BLOCK_FINDING_GROUPS:
            for finding_index, finding in enumerate(block.get(group, []) or []):
                if isinstance(finding, dict) and _severity(finding):
                    yield dict(location, source_ref="/relations_blocks/%s/%s/%s" % (block_index, group, finding_index)), finding

    for group in TOP_LEVEL_FINDING_GROUPS:
        for finding_index, finding in enumerate(scan.get(group, []) or []):
            if not isinstance(finding, dict) or not _severity(finding):
                continue
            location = {
                "file": finding.get("file") or finding.get("file_a"),
                "sheet": finding.get("sheet") or finding.get("sheet_a"),
                "file_b": finding.get("file_b"),
                "sheet_b": finding.get("sheet_b"),
                "source_ref": "/%s/%s" % (group, finding_index),
            }
            yield location, finding

    for finding_index, finding in enumerate(scan.get("digit_distribution", []) or []):
        if isinstance(finding, dict) and finding.get("fdr_significant") is True:
            label = str(finding.get("label") or "")
            file_name, _, sheet = label.partition("::")
            normalized = dict(finding)
            normalized.setdefault("kind", "digit_distribution")
            normalized.setdefault("severity", "medium")
            normalized.setdefault("rule", "last-digit distribution remains significant after FDR correction")
            yield {"file": file_name or None, "sheet": sheet or None,
                   "source_ref": "/digit_distribution/%s" % finding_index}, normalized


def _lead_summary(scan: Dict[str, Any], limit: int = 20) -> Tuple[int, int, List[Dict[str, Any]]]:
    leads = list(_iter_review_leads(scan))
    leads.sort(
        key=lambda item: (
            0 if _severity(item[1]) == "high" else 1,
            str(item[0].get("file") or ""),
            str(item[0].get("sheet") or ""),
            str(item[1].get("kind") or ""),
        )
    )
    summary = []
    for location, finding in leads[:limit]:
        item = {
            "kind": finding.get("kind"),
            "severity": _severity(finding),
            "rule": finding.get("rule"),
            "n": finding.get("n") or finding.get("same_position_count"),
            "finding_id": finding.get("finding_id"),
            "display_severity": finding.get("severity"),
            "profile_action": finding.get("profile_action"),
            "benign_explanation": finding.get("likely_benign"),
            "prefilter_reason": finding.get("prefilter_reason"),
            "parameters": {key: finding[key] for key in
                           ("col_a", "col_b", "row_a", "row_b", "col", "offset", "ratio",
                            "slope", "intercept", "value_sample", "col_a_sample", "col_b_sample")
                           if key in finding},
        }
        item.update({key: value for key, value in location.items() if value is not None})
        summary.append(item)
    high_count = sum(1 for _, finding in leads if _severity(finding) == "high")
    return len(leads), high_count, summary


def validate_scan(scan: Dict[str, Any], source: Path) -> None:
    """Validate the consumed schema and its coverage, not just the version tag."""
    if not isinstance(scan.get("input_dir"), str) or Path(scan["input_dir"]).resolve() != source:
        raise ValueError("scan input directory does not match this run")
    coverage = scan.get("coverage")
    if not isinstance(coverage, dict):
        raise ValueError("scan coverage must be an object")
    for key in ("files_discovered", "files_succeeded", "files_failed", "sheets_succeeded",
                "sheets_skipped", "blocks_analyzed", "blocks_skipped"):
        value = coverage.get(key)
        if type(value) is not int or value < 0:
            raise ValueError("coverage.%s must be a nonnegative integer" % key)
    if coverage["files_succeeded"] + coverage["files_failed"] != coverage["files_discovered"]:
        raise ValueError("coverage file counts do not reconcile")
    if type(coverage.get("truncated")) is not bool or not isinstance(coverage.get("limitations"), list):
        raise ValueError("coverage truncation and limitations are required")
    if not all(isinstance(item, dict) for item in coverage["limitations"]):
        raise ValueError("coverage limitations must contain objects")
    for key in ("scan_errors", "relations_blocks", "image_assets") + TOP_LEVEL_FINDING_GROUPS + ("digit_distribution",):
        value = scan.get(key, [])
        if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
            raise ValueError("%s must contain objects" % key)
    for block in scan.get("relations_blocks", []):
        if not isinstance(block.get("block"), dict):
            raise ValueError("numeric block coordinates must be an object")
        for group in BLOCK_FINDING_GROUPS:
            value = block.get(group, [])
            if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
                raise ValueError("numeric finding group must contain objects: %s" % group)
    for key in ("findings_omitted",):
        if type(scan.get(key, 0)) is not int or scan.get(key, 0) < 0:
            raise ValueError("%s must be a nonnegative integer" % key)
    if type(coverage.get("limitations_omitted", 0)) is not int or coverage.get("limitations_omitted", 0) < 0:
        raise ValueError("coverage.limitations_omitted must be a nonnegative integer")


def run_source_data_audit(
    source_dir: Path,
    output_dir: Path,
    profile: str = "review",
    paperconan_bin: Optional[Path] = None,
    images: bool = False,
    allow_version_mismatch: bool = False,
    timeout: int = 1800,
) -> Dict[str, Any]:
    if profile not in {"review", "forensic", "triage"}:
        raise ValueError("PaperConan profile must be review, forensic or triage")

    source = source_dir.expanduser().resolve()
    out = output_dir.expanduser().resolve()
    if not source.is_dir():
        return {
            "status": "TECHNICAL_FAILURE",
            "error": "source-data directory not found: %s" % source,
        }
    if _is_within(out, source):
        return {
            "status": "TECHNICAL_FAILURE",
            "error": "PaperConan output must be outside the source-data directory",
        }

    lock = load_lock()["sources"]["paperconan"]
    required_version = lock["required_version"]
    required_schema = lock["scan_schema_version"]
    binary = resolve_paperconan_binary(paperconan_bin)
    if binary is None:
        return {
            "status": "TECHNICAL_FAILURE",
            "error": "paperconan is not installed or could not be located",
            "required_version": required_version,
        }
    installed_version = installed_paperconan_version(binary)
    if installed_version != required_version and not allow_version_mismatch:
        return {
            "status": "VERSION_MISMATCH",
            "error": "source-data scan refused an unpinned PaperConan version",
            "binary": str(binary),
            "required_version": required_version,
            "installed_version": installed_version,
        }

    release = verify_paperconan_release(binary)
    if release.get("status") != "verified" and not allow_version_mismatch:
        return {"status": "VERSION_MISMATCH", "error": "installed package does not match the pinned wheel",
                "release_verification": release}
    before = source_data_inventory(source, images)
    if any(item.get("error") for item in before["files"]):
        return {"status": "TECHNICAL_FAILURE", "error": "source inventory is unreadable"}
    protect(out, directory=True)
    out.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix="run-", dir=str(out)))
    command = [
        str(binary),
        str(source),
        "--out",
        str(out),
        "--profile",
        profile,
    ]
    if images:
        command.append("--images")
    if release.get("status") == "verified" and release.get("python"):
        command = [release["python"], "-I", "-m", "paperconan"] + command[1:]
    executed = _run(command, timeout)
    scan_path = out / "scan.json"
    if not executed["ok"] or not scan_path.is_file():
        return {
            "status": "TECHNICAL_FAILURE",
            "error": executed["stderr"] or executed["stdout"] or "PaperConan scan failed",
            "binary": str(binary),
            "required_version": required_version,
            "installed_version": installed_version,
            "external_network_used": False,
        }

    try:
        scan = _read_json(scan_path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return {
            "status": "TECHNICAL_FAILURE",
            "error": "invalid PaperConan scan.json: %s" % exc,
            "scan_json_path": str(scan_path),
            "external_network_used": False,
        }
    if scan.get("tool") != "paperconan":
        return {
            "status": "TECHNICAL_FAILURE",
            "error": "scan.json was not produced by PaperConan",
            "scan_json_path": str(scan_path),
            "external_network_used": False,
        }
    if scan.get("schema_version") != required_schema:
        return {
            "status": "VERSION_MISMATCH",
            "error": "unsupported PaperConan scan schema",
            "required_schema_version": required_schema,
            "scan_schema_version": scan.get("schema_version"),
            "scan_json_path": str(scan_path),
            "external_network_used": False,
        }
    if scan.get("tool_version") != installed_version and not allow_version_mismatch:
        return {
            "status": "VERSION_MISMATCH",
            "error": "PaperConan CLI and scan.json report different versions",
            "installed_version": installed_version,
            "scan_tool_version": scan.get("tool_version"),
            "scan_json_path": str(scan_path),
            "external_network_used": False,
        }
    if scan.get("profile") != profile:
        return {
            "status": "VERSION_MISMATCH",
            "error": "PaperConan scan profile does not match the requested profile",
            "requested_profile": profile,
            "scan_profile": scan.get("profile"),
            "scan_json_path": str(scan_path),
            "external_network_used": False,
        }

    try:
        validate_scan(scan, source)
        after = source_data_inventory(source, images)
        if after["manifest_sha256"] != before["manifest_sha256"]:
            raise ValueError("source files changed while scanning")
    except (OSError, ValueError, TypeError) as exc:
        return {"status": "TECHNICAL_FAILURE", "error": str(exc),
                "scan_json_path": str(scan_path), "external_network_used": False}

    scan_status = scan.get("scan_status")
    if scan_status not in {"complete", "partial", "failed"}:
        return {
            "status": "TECHNICAL_FAILURE",
            "error": "unsupported PaperConan scan status: %r" % scan_status,
            "scan_json_path": str(scan_path),
            "external_network_used": False,
        }
    if scan_status == "failed":
        return {
            "status": "TECHNICAL_FAILURE",
            "error": "PaperConan discovered inputs but could not analyze any of them",
            "scan_status": scan_status,
            "coverage": scan.get("coverage") or {},
            "scan_errors": scan.get("scan_errors") or [],
            "scan_json_path": str(scan_path),
            "external_network_used": False,
        }

    lead_count, high_count, all_leads = _lead_summary(scan, limit=sys.maxsize)
    summary = all_leads[:20]
    leads_path = out / "review_leads.json"
    leads_path.write_text(json.dumps(all_leads, ensure_ascii=False, indent=2), encoding="utf-8")
    coverage = scan.get("coverage") or {}
    report_path = out / "report.html"
    partial = bool(scan_status == "partial" or coverage["truncated"] or coverage["limitations"]
                   or coverage["files_failed"] or coverage["sheets_skipped"]
                   or coverage["blocks_skipped"] or scan.get("scan_errors") or scan.get("findings_omitted")
                   or coverage.get("limitations_omitted"))
    assets = scan.get("image_assets", [])
    image_review = {"status": "not_requested" if not images else "not_reviewed",
                    "registered_count": len(assets),
                    "pending_asset_ids": [asset.get("asset_id") for asset in assets]}
    return {
        "status": "COMPLETED_PARTIAL" if partial else "COMPLETED",
        "scan_status": "partial" if partial else scan_status,
        "reported_scan_status": scan_status,
        "profile": scan.get("profile"),
        "binary": str(binary),
        "required_version": required_version,
        "installed_version": installed_version,
        "version_match": installed_version == required_version,
        "compatibility_trial": allow_version_mismatch,
        "release_verification": release,
        "scan_schema_version": scan.get("schema_version"),
        "required_schema_version": required_schema,
        "source_data_dir": str(source),
        "scan_json_path": str(scan_path),
        "scan_sha256": hashlib.sha256(scan_path.read_bytes()).hexdigest(),
        "review_leads_path": str(leads_path),
        "input_manifest": before,
        "budget_environment": {key: value for key, value in os.environ.items()
                               if key.startswith("PAPERCONAN_") and key != "PAPERCONAN_BIN"
                               and any(word in key for word in ("MAX", "LIMIT", "BUDGET", "ROWS", "COLS"))},
        "report_html_path": str(report_path) if report_path.is_file() else None,
        "coverage": coverage,
        "scan_errors": scan.get("scan_errors") or [],
        "n_files": scan.get("n_files"),
        "n_blocks_with_findings": scan.get("n_blocks_with_findings"),
        "findings_omitted": int(scan.get("findings_omitted") or 0),
        "lead_count": lead_count,
        "high_priority_count": high_count,
        "lead_summary": summary,
        "lead_summary_omitted": max(0, lead_count - len(summary)),
        "requires_manual_review": bool(lead_count or partial),
        "review_coverage": "raw high/medium and FDR-significant digit leads; other low signals remain in scan.json",
        "detector_coverage_exhaustive": False,
        "known_coverage_limit": "PaperConan 0.8.5 does not report every whole-detector skip",
        "image_review": image_review,
        "bounded_negative_statement_only": True,
        "images_requested": images,
        "external_network_used": False,
        "interpretation": (
            "Deterministic source-data signals require original-table and manuscript-context review; "
            "a quiet scan is not proof that the paper or unexamined regions are clean."
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a pinned local PaperConan source-data scan.")
    parser.add_argument("source_dir", type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--profile", choices=["review", "forensic", "triage"], default="review")
    parser.add_argument("--paperconan-bin", type=Path)
    parser.add_argument("--images", action="store_true")
    parser.add_argument("--allow-version-mismatch", action="store_true")
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--pretty", action="store_true")
    args = parser.parse_args()
    result = run_source_data_audit(
        args.source_dir,
        args.output_dir,
        args.profile,
        args.paperconan_bin,
        args.images,
        args.allow_version_mismatch,
        args.timeout,
    )
    json.dump(result, sys.stdout, ensure_ascii=False, indent=2 if args.pretty else None)
    sys.stdout.write("\n")
    if result.get("status") in {"TECHNICAL_FAILURE", "VERSION_MISMATCH"}:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
