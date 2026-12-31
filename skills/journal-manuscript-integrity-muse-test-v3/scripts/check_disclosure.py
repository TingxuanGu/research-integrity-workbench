#!/usr/bin/env python3
"""Validate a structured journal AI-use declaration against the policy baseline."""

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List


NO_DISCLOSURE_REQUIRED = {"mechanical_copyedit"}
DISCLOSURE_REQUIRED = {
    "translation",
    "drafting",
    "reference_discovery",
    "research_analysis",
    "code",
    "data_presentation",
    "data_visualization",
    "illustrative_image",
    "synthetic_data",
}
PROHIBITED_DEFAULT = {
    "scientific_or_medical_image",
    "observed_data_or_results",
}
KNOWN_ACTIVITIES = NO_DISCLOSURE_REQUIRED | DISCLOSURE_REQUIRED | PROHIBITED_DEFAULT


def _missing_fields(item: Dict[str, Any]) -> List[str]:
    missing = []
    for field in ("tool", "purpose", "human_verification"):
        if not str(item.get(field, "")).strip():
            missing.append(field)
    if not item.get("sections"):
        missing.append("sections")
    if not str(item.get("model", "")).strip() and not str(item.get("version", "")).strip():
        missing.append("model_or_version")
    return missing


def assess_disclosure(data: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError("disclosure must be a JSON object")
    used = data.get("used")
    uses = data.get("uses", [])
    if not isinstance(used, bool):
        raise ValueError("disclosure.used must be boolean")
    if not isinstance(uses, list):
        raise ValueError("disclosure.uses must be an array")

    findings: List[Dict[str, Any]] = []
    incomplete = False
    inconsistent = False
    conflict = False

    if used and not uses:
        incomplete = True
        findings.append(
            {
                "type": "missing_use_details",
                "message": "AI use was declared but no activity details were supplied.",
            }
        )
    if not used and uses:
        inconsistent = True
        findings.append(
            {
                "type": "internal_inconsistency",
                "message": "used=false conflicts with a non-empty uses array.",
            }
        )

    for index, item in enumerate(uses):
        if not isinstance(item, dict):
            incomplete = True
            findings.append(
                {
                    "type": "invalid_use_entry",
                    "index": index,
                    "message": "Use entry must be an object.",
                }
            )
            continue
        activity = str(item.get("activity", "")).strip()
        if activity not in KNOWN_ACTIVITIES:
            incomplete = True
            findings.append(
                {
                    "type": "unknown_activity",
                    "index": index,
                    "activity": activity,
                    "message": "Activity is not mapped to the journal policy baseline.",
                }
            )
            continue
        if activity in PROHIBITED_DEFAULT:
            conflict = True
            findings.append(
                {
                    "type": "potential_policy_conflict",
                    "index": index,
                    "activity": activity,
                    "message": "Activity is prohibited by the default biomedical journal policy.",
                }
            )
        if activity in DISCLOSURE_REQUIRED or activity in PROHIBITED_DEFAULT:
            missing = _missing_fields(item)
            if missing:
                incomplete = True
                findings.append(
                    {
                        "type": "incomplete_activity_disclosure",
                        "index": index,
                        "activity": activity,
                        "missing_fields": missing,
                    }
                )

    if conflict:
        assessment = "POTENTIAL_POLICY_CONFLICT"
    elif inconsistent:
        assessment = "INCONSISTENT"
    elif incomplete:
        assessment = "INCOMPLETE"
    else:
        assessment = "COMPLETE"
    return {
        "status": "COMPLETED",
        "assessment": assessment,
        "declared_use": used,
        "activities": [
            item.get("activity") for item in uses if isinstance(item, dict)
        ],
        "findings": findings,
        "caveat": "This checks the supplied declaration; it cannot prove undisclosed use.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Check an AI-use declaration.")
    parser.add_argument("disclosure", type=Path)
    parser.add_argument("--pretty", action="store_true")
    args = parser.parse_args()
    try:
        data = json.loads(args.disclosure.read_text(encoding="utf-8"))
        result = assess_disclosure(data)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        json.dump(
            {"status": "TECHNICAL_FAILURE", "error": str(exc)},
            sys.stdout,
            ensure_ascii=False,
            indent=2 if args.pretty else None,
        )
        sys.stdout.write("\n")
        raise SystemExit(2)
    json.dump(result, sys.stdout, ensure_ascii=False, indent=2 if args.pretty else None)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
