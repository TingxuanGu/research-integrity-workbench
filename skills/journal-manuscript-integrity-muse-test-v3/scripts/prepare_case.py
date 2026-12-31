#!/usr/bin/env python3
"""Run deterministic manuscript screening and write a versioned case bundle."""

import argparse
import json
import hashlib
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from muse_guard import protect

from check_disclosure import assess_disclosure
from extract_text import ExtractionError, extract_manuscript
from integrity_adapter import run_integrity
from lexical_reference import load_markers, score as lexical_score
from paperconan_adapter import run_source_data_audit
from scan_artifacts import scan as artifact_scan

from version_info import build_runtime_manifest


def _read_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def _write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def _technical_failures(modules: Dict[str, Dict[str, Any]]) -> List[str]:
    failures = []
    for name, result in modules.items():
        if result.get("status") in {"TECHNICAL_FAILURE", "VERSION_MISMATCH"}:
            failures.append(name)
    citations = modules.get("citations", {})
    if citations.get("status_counts", {}).get("lookup_failed", 0):
        failures.append("citation_lookup")
    return sorted(set(failures))


def derive_action(modules: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    reasons = []
    artifacts = modules.get("artifacts", {})
    disclosure = modules.get("ai_disclosure", {})
    citations = modules.get("citations", {})
    integrity = modules.get("research_integrity", {})
    source_integrity = integrity.get("source_data_screen", {})

    if artifacts.get("actionable_hit_count", 0):
        reasons.append("context-unresolved manuscript artifact")
    if disclosure.get("assessment") in {
        "POTENTIAL_POLICY_CONFLICT",
        "INCONSISTENT",
        "INCOMPLETE",
    }:
        reasons.append("AI-use declaration requires editorial review")
    if citations.get("n_manual_review", 0):
        reasons.append("citation metadata requires manual verification")
    if integrity.get("lead_count", 0):
        reasons.append("deterministic research-integrity leads require review")
    if source_integrity.get("scan_status") == "partial":
        reasons.append("source-data scan coverage is partial")

    failures = _technical_failures(modules)
    if reasons:
        action = "MANUAL_REVIEW"
    elif failures:
        action = "TECHNICAL_FAILURE"
    else:
        action = "NO_ACTION"
    return {
        "state": action,
        "reasons": reasons or (["requested checks did not complete"] if failures else []),
        "technical_failures": failures,
        "human_editor_required_for_promotion": True,
    }


def _combine_integrity_results(
    manuscript_result: Dict[str, Any],
    source_result: Dict[str, Any],
) -> Dict[str, Any]:
    combined = dict(manuscript_result)
    combined["manuscript_screen"] = manuscript_result
    combined["source_data_screen"] = source_result
    manuscript_leads = int(manuscript_result.get("lead_count") or 0)
    source_leads = int(source_result.get("lead_count") or 0)
    combined["lead_count"] = manuscript_leads + source_leads
    combined["source_data_lead_count"] = source_leads

    source_status = source_result.get("status")
    manuscript_status = manuscript_result.get("status")
    if source_status in {"TECHNICAL_FAILURE", "VERSION_MISMATCH"}:
        combined["status"] = source_status
    elif manuscript_status in {"TECHNICAL_FAILURE", "VERSION_MISMATCH"}:
        combined["status"] = manuscript_status
    elif source_status == "COMPLETED_PARTIAL":
        combined["status"] = "COMPLETED_PARTIAL"
    return combined


def prepare_case(
    manuscript: Path,
    output_dir: Path,
    references_path: Optional[Path] = None,
    disclosure_path: Optional[Path] = None,
    integrity_mode: str = "screen",
    mailto: str = "",
    ncbi_key: str = "",
    auditor_root: Optional[Path] = None,
    allow_version_mismatch: bool = False,
    minimum_chars: int = 500,
    source_data_dir: Optional[Path] = None,
    source_profile: str = "review",
    paperconan_bin: Optional[Path] = None,
    source_images: bool = False,
    allow_paperconan_version_mismatch: bool = False,
    facts_path: Optional[Path] = None,
    previous_case: Optional[Path] = None,
    decisions_path: Optional[Path] = None,
) -> Dict[str, Any]:
    if any((output_dir / name).exists() for name in ("case.json", "run_manifest.json", "manuscript.txt")):
        raise ValueError("case output already contains a run; use a new directory for each revision")
    if source_data_dir is not None:
        try:
            output_dir.resolve().relative_to(source_data_dir.resolve())
        except ValueError:
            pass
        else:
            raise ValueError("case output must be outside the source-data directory")
    if manuscript.resolve() == (output_dir / "manuscript.txt").resolve():
        raise ValueError("output would overwrite the input manuscript")
    protect(output_dir, directory=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    runtime_manifest = build_runtime_manifest(
        manuscript,
        references_path,
        disclosure_path,
        auditor_root,
        source_data_dir,
        source_images,
        paperconan_bin,
    )
    runtime_manifest["created_at"] = datetime.now(timezone.utc).isoformat()
    _write_json(output_dir / "run_manifest.json", runtime_manifest)

    if source_data_dir is None:
        source_integrity = {"status": "NOT_PROVIDED", "reason": "no source-data directory supplied"}
    elif integrity_mode == "off":
        source_integrity = {"status": "NOT_RUN", "reason": "research-integrity checks were disabled"}
    else:
        source_integrity = run_source_data_audit(
            source_data_dir, output_dir / "integrity" / "source_data", source_profile,
            paperconan_bin, source_images, allow_paperconan_version_mismatch)
    modules: Dict[str, Dict[str, Any]] = {
        "research_integrity": _combine_integrity_results(
            {"status": "NOT_RUN", "mode": integrity_mode}, source_integrity)}
    runtime_manifest["source_data_run"] = {
        key: source_integrity[key] for key in
        ("scan_sha256", "input_manifest", "budget_environment", "installed_version",
         "compatibility_trial", "release_verification") if key in source_integrity}
    _write_json(output_dir / "run_manifest.json", runtime_manifest)
    try:
        extraction = extract_manuscript(manuscript, minimum_chars)
    except ExtractionError as exc:
        modules["extraction"] = {"status": "TECHNICAL_FAILURE", "error": str(exc)}
        case = {
            "schema_version": 2,
            "case_id": manuscript.stem + "-" + runtime_manifest["inputs"]["manuscript"]["sha256"][:12],
            "manuscript": str(manuscript.resolve()),
            "action": derive_action(modules),
            "modules": modules,
            "runtime_manifest_path": str(output_dir / "run_manifest.json"),
        }
        return _finalize(case, output_dir, runtime_manifest, facts_path, previous_case, decisions_path)


    text_path = output_dir / "manuscript.txt"
    text_path.write_text(extraction["text"], encoding="utf-8")
    modules["extraction"] = {
        "status": "COMPLETED" if extraction["quality"]["status"] == "ok" else "TECHNICAL_FAILURE",
        "backend": extraction["backend"],
        "pages": extraction["pages"],
        "quality": extraction["quality"],
        "text_path": str(text_path),
        "blocks": extraction.get("blocks", []),
    }

    if extraction["quality"]["status"] == "ok":
        modules["artifacts"] = artifact_scan(extraction["text"])
        try:
            modules["lexical_reference"] = lexical_score(
                extraction["text"], load_markers()
            )
        except FileNotFoundError:
            modules["lexical_reference"] = {
                "status": "NOT_RUN", "decision_effect": "none",
                "reason": "optional vocabulary data not distributed"
            }
        except (OSError, ValueError) as exc:
            modules["lexical_reference"] = {
                "status": "TECHNICAL_FAILURE",
                "decision_effect": "none",
                "error": str(exc),
            }
    else:
        modules["artifacts"] = {
            "status": "TECHNICAL_FAILURE",
            "error": "artifact scan skipped because extraction quality failed",
        }
        modules["lexical_reference"] = {
            "status": "TECHNICAL_FAILURE",
            "decision_effect": "none",
            "error": "lexical reference skipped because extraction quality failed",
        }

    if disclosure_path is None:
        modules["ai_disclosure"] = {
            "status": "NOT_PROVIDED",
            "assessment": "NOT_ASSESSED",
        }
    else:
        try:
            modules["ai_disclosure"] = assess_disclosure(_read_json(disclosure_path))
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            modules["ai_disclosure"] = {
                "status": "TECHNICAL_FAILURE",
                "assessment": "NOT_ASSESSED",
                "error": str(exc),
            }

    if references_path is not None:
        raise ValueError("Online lookups disabled in private review")
    modules["citations"] = {"status": "NOT_RUN", "reason": "private review"}

    if extraction["quality"]["status"] == "ok":
        manuscript_integrity = run_integrity(
            text_path,
            manuscript,
            output_dir / "integrity",
            integrity_mode,
            auditor_root,
            allow_version_mismatch,
        )
        modules["research_integrity"] = _combine_integrity_results(
            manuscript_integrity, source_integrity
        )
    else:
        modules["research_integrity"] = _combine_integrity_results({
            "status": "TECHNICAL_FAILURE",
            "mode": integrity_mode,
            "error": "integrity screen skipped because extraction quality failed",
        }, source_integrity)

    action = derive_action(modules)
    manuscript_hash = runtime_manifest["inputs"]["manuscript"]["sha256"]
    case = {
        "schema_version": 2,
        "case_id": manuscript.stem + "-" + manuscript_hash[:12],
        "created_at": runtime_manifest["created_at"],
        "manuscript": str(manuscript.resolve()),
        "action": action,
        "modules": modules,
        "review_packet": {
            "profile": "muse-bf16",
            "status": "READY" if extraction["quality"]["status"] == "ok" else "NOT_READY",
            "shared_fact_base_required": True,
            "review_levels": ["low", "high_if_flagged"],
            "final_editorial_decision_allowed": False,
            "text_path": str(text_path),
        },
        "runtime_manifest_path": str(output_dir / "run_manifest.json"),
    }
    return _finalize(case, output_dir, runtime_manifest, facts_path, previous_case, decisions_path)


def _finalize(case, output_dir, manifest, facts_path, previous_case, decisions_path):
    from author_preflight import finalize_preflight
    case["schema_version"] = 3
    identity = {"inputs": manifest["inputs"], "skill": manifest["skill"],
                "source": manifest.get("source_data_run"),
                "mode": case["modules"].get("research_integrity", {}).get("mode")}
    case["run_id"] = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()[:24]
    try:
        finalize_preflight(case, output_dir, facts_path, previous_case, decisions_path)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        case["modules"]["author_preflight"] = {"status": "TECHNICAL_FAILURE", "error": str(exc)}
        case["action"]["state"] = "TECHNICAL_FAILURE"
        case["action"]["technical_failures"].append("author_preflight")
        case["author_preflight"] = {"status": "TECHNICAL_FAILURE", "error": str(exc)}
    _write_json(output_dir / "case.json", case)
    return case


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare a manuscript integrity case.")
    parser.add_argument("manuscript", type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--refs", type=Path)
    parser.add_argument("--disclosure", type=Path)
    parser.add_argument("--integrity", choices=["off", "screen", "deep"], default="screen")
    parser.add_argument("--mailto", default="")
    parser.add_argument("--ncbi-key", default="")
    parser.add_argument("--auditor-root", type=Path)
    parser.add_argument("--allow-auditor-version-mismatch", action="store_true")
    parser.add_argument("--source-data", type=Path)
    parser.add_argument("--source-profile", choices=["review", "forensic", "triage"], default="review")
    parser.add_argument("--paperconan-bin", type=Path)
    parser.add_argument("--source-images", action="store_true")
    parser.add_argument("--allow-paperconan-version-mismatch", action="store_true")
    parser.add_argument("--facts", type=Path, help="source-anchored observations for cross-material checks")
    parser.add_argument("--previous-case", type=Path, help="previous revision case.json")
    parser.add_argument("--decisions", type=Path, help="review decisions bound to the previous run")
    parser.add_argument("--minimum-chars", type=int, default=500)
    parser.add_argument("--pretty", action="store_true")
    args = parser.parse_args()
    for path in (args.manuscript, args.refs, args.disclosure):
        if path is not None and not path.is_file():
            parser.error("input file not found: %s" % path)
    if args.source_data is not None and not args.source_data.is_dir():
        parser.error("source-data directory not found: %s" % args.source_data)
    case = prepare_case(
        manuscript=args.manuscript,
        output_dir=args.out_dir,
        references_path=args.refs,
        disclosure_path=args.disclosure,
        integrity_mode=args.integrity,
        mailto=args.mailto,
        ncbi_key=args.ncbi_key,
        auditor_root=args.auditor_root,
        allow_version_mismatch=args.allow_auditor_version_mismatch,
        minimum_chars=args.minimum_chars,
        source_data_dir=args.source_data,
        source_profile=args.source_profile,
        paperconan_bin=args.paperconan_bin,
        source_images=args.source_images,
        allow_paperconan_version_mismatch=args.allow_paperconan_version_mismatch,
        facts_path=args.facts,
        previous_case=args.previous_case,
        decisions_path=args.decisions,
    )
    json.dump(
        {
            "case_id": case["case_id"],
            "action": case["action"],
            "case_path": str(args.out_dir / "case.json"),
        },
        sys.stdout,
        ensure_ascii=False,
        indent=2 if args.pretty else None,
    )
    sys.stdout.write("\n")
    if case["action"]["state"] == "TECHNICAL_FAILURE":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
