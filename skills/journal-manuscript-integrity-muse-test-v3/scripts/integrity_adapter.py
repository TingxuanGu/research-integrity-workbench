#!/usr/bin/env python3
"""Pinned, local-only adapter for paper-fraud-auditor."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from muse_guard import protect

from version_info import installed_auditor_commit, load_lock, resolve_auditor_root


def _run(command: List[str], timeout: int = 120) -> Dict[str, Any]:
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
            "stdout": "",
            "stderr": "command failed: %s" % type(exc).__name__,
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


def _lead_count(data: Dict[str, Any]) -> int:
    duplicates = data.get("duplicates", {})
    return sum(
        [
            len(duplicates.get("repeated_values", [])),
            len(duplicates.get("repeated_fractional_parts", [])),
            len(data.get("table_relationships", [])),
        ]
    )


def run_integrity(
    extracted_text: Path,
    manuscript: Path,
    output_dir: Path,
    mode: str = "screen",
    auditor_root: Optional[Path] = None,
    allow_version_mismatch: bool = False,
) -> Dict[str, Any]:
    if mode == "off":
        return {"status": "NOT_RUN", "mode": "off"}
    if mode not in {"screen", "deep"}:
        raise ValueError("integrity mode must be off, screen or deep")

    lock = load_lock()
    required = lock["sources"]["paper_fraud_auditor"]["required_commit"]
    root = resolve_auditor_root(auditor_root)
    if root is None:
        return {
            "status": "TECHNICAL_FAILURE",
            "mode": mode,
            "error": "paper-fraud-auditor is not installed or could not be located",
            "required_commit": required,
        }
    installed = installed_auditor_commit(root)
    if installed != required and not allow_version_mismatch:
        return {
            "status": "VERSION_MISMATCH",
            "mode": mode,
            "root": str(root),
            "required_commit": required,
            "installed_commit": installed,
            "error": "research-integrity track refused an unpinned dependency version",
        }

    protect(output_dir, directory=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    update_check = {"status":"disabled_in_private_test"}
    numeric_script = root / "scripts" / "numeric_forensics.py"
    if not numeric_script.is_file():
        return {
            "status": "TECHNICAL_FAILURE",
            "mode": mode,
            "error": "numeric_forensics.py is missing",
            "upstream_check": update_check,
        }

    if mode == "screen":
        numeric_output = output_dir / "numeric_forensics.json"
        command = [
            sys.executable,
            str(numeric_script),
            str(extracted_text),
            "--output",
            str(numeric_output),
            "--scope",
            "tables",
        ]
        executed = _run(command, timeout=180)
        if not executed["ok"] or not numeric_output.is_file():
            return {
                "status": "TECHNICAL_FAILURE",
                "mode": mode,
                "error": executed["stderr"] or executed["stdout"] or "numeric screen failed",
                "upstream_check": update_check,
            }
        data = _read_json(numeric_output)
        return {
            "status": "COMPLETED" if data.get("table_count", 0) else "NOT_ASSESSED",
            "reason": None if data.get("table_count", 0) else "no structured numeric table recognized; whole-text digit tests were not run",
            "mode": mode,
            "root": str(root),
            "required_commit": required,
            "installed_commit": installed,
            "version_match": installed == required,
            "upstream_check": update_check,
            "numeric_forensics_path": str(numeric_output),
            "lead_count": _lead_count(data),
            "numeric_forensics": data,
            "interpretation": "Deterministic leads only; no finding of fabrication.",
        }

    convert_script = root / "scripts" / "mineru_convert.py"
    ledger_script = root / "scripts" / "build_evidence_ledger.py"
    if not convert_script.is_file() or not ledger_script.is_file():
        return {
            "status": "TECHNICAL_FAILURE",
            "mode": mode,
            "error": "deep-audit scripts are missing",
            "upstream_check": update_check,
        }
    work_dir = output_dir / "deep_local"
    convert = _run(
        [
            sys.executable,
            str(convert_script),
            str(manuscript),
            "--output",
            str(work_dir),
            "--mode",
            "local",
        ],
        timeout=1800,
    )
    if not convert["ok"]:
        return {
            "status": "TECHNICAL_FAILURE",
            "mode": mode,
            "error": convert["stderr"] or convert["stdout"] or "local MinerU conversion failed",
            "external_upload_attempted": False,
            "upstream_check": update_check,
        }
    ledger_output = output_dir / "evidence_ledger.json"
    ledger = _run(
        [
            sys.executable,
            str(ledger_script),
            str(work_dir),
            "--output",
            str(ledger_output),
            "--image-hash",
        ],
        timeout=600,
    )
    numeric_output = output_dir / "numeric_forensics.json"
    numeric = _run(
        [
            sys.executable,
            str(numeric_script),
            str(work_dir),
            "--output",
            str(numeric_output),
            "--scope",
            "tables",
        ],
        timeout=600,
    )
    if not ledger["ok"] or not numeric["ok"]:
        return {
            "status": "TECHNICAL_FAILURE",
            "mode": mode,
            "error": "deep local ledger or numeric analysis failed",
            "ledger_command": ledger,
            "numeric_command": numeric,
            "external_upload_attempted": False,
            "upstream_check": update_check,
        }
    numeric_data = _read_json(numeric_output)
    return {
        "status": "COMPLETED",
        "mode": mode,
        "root": str(root),
        "required_commit": required,
        "installed_commit": installed,
        "version_match": installed == required,
        "upstream_check": update_check,
        "external_upload_attempted": False,
        "mineru_mode": "local",
        "work_dir": str(work_dir),
        "evidence_ledger_path": str(ledger_output),
        "numeric_forensics_path": str(numeric_output),
        "lead_count": _lead_count(numeric_data),
        "numeric_forensics": numeric_data,
        "interpretation": "Deep local evidence leads require visual and editorial review.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run pinned local integrity checks.")
    parser.add_argument("manuscript", type=Path)
    parser.add_argument("--text", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--mode", choices=["off", "screen", "deep"], default="screen")
    parser.add_argument("--auditor-root", type=Path)
    parser.add_argument("--allow-version-mismatch", action="store_true")
    parser.add_argument("--pretty", action="store_true")
    args = parser.parse_args()
    result = run_integrity(
        args.text,
        args.manuscript,
        args.output_dir,
        args.mode,
        args.auditor_root,
        args.allow_version_mismatch,
    )
    json.dump(result, sys.stdout, ensure_ascii=False, indent=2 if args.pretty else None)
    sys.stdout.write("\n")
    if result.get("status") in {"TECHNICAL_FAILURE", "VERSION_MISMATCH"}:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
