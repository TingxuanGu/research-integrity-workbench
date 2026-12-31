#!/usr/bin/env python3
"""Author-facing evidence ledger, cross-material comparisons and revision review."""

import argparse
import copy
import hashlib
import json
import re
from pathlib import Path

from muse_guard import protect

from extract_text import extract_manuscript
from version_info import sha256_file


def _digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _load(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    return data


def _issue(track, key, title, evidence, priority="medium", suggestion="核对原始材料并记录解释或修改。"):
    return {"issue_id": "issue-" + _digest([track, key])[:16], "track": track,
            "key": key, "title": title, "priority": priority, "evidence": evidence,
            "fingerprint": _digest(evidence), "state": "open", "suggestion": suggestion,
            "history": []}


def _materials(case):
    manifest = _load(case["runtime_manifest_path"])
    result = {"manuscript": Path(case["manuscript"]).resolve()}
    source = manifest.get("inputs", {}).get("source_data")
    if source:
        for item in source["files"]:
            result[item["name"]] = (Path(source["path"]) / item["name"]).resolve()
    return result


def verify_evidence(evidence, case, cache=None):
    """Resolve only files explicitly supplied to this case; require an exact anchor."""
    if not isinstance(evidence, dict):
        raise ValueError("evidence must be an object")
    materials = _materials(case)
    name = evidence.get("file")
    if name not in materials:
        raise ValueError("evidence.file must name manuscript or a supplied source-data filename")
    path = materials[name]
    cache = cache if cache is not None else {}
    result = dict(evidence, path=str(path), sha256=sha256_file(path))
    manifest_inputs = _load(case["runtime_manifest_path"]).get("inputs", {})
    if name == "manuscript":
        expected = (manifest_inputs.get("manuscript") or {}).get("sha256")
    else:
        expected = next((item.get("sha256") for item in
                         (manifest_inputs.get("source_data") or {}).get("files", [])
                         if item["name"] == name), None)
    if expected and expected != result["sha256"]:
        raise ValueError("case evidence file changed since the recorded run; create a new revision case")
    if "sheet" in evidence or "cell" in evidence:
        if path.suffix.lower() not in {".xlsx", ".xlsm"}:
            raise ValueError("cell evidence currently supports XLSX/XLSM")
        if not isinstance(evidence.get("cell"), str) or not re.fullmatch(r"[A-Z]+[1-9][0-9]*", evidence["cell"]):
            raise ValueError("evidence.cell must be an A1 cell address")
        import openpyxl
        workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
        try:
            if evidence.get("sheet") not in workbook.sheetnames:
                raise ValueError("evidence sheet not found")
            value = workbook[evidence["sheet"]][evidence["cell"]].value
        finally:
            workbook.close()
        if value is None:
            raise ValueError("evidence cell is empty or has no cached value")
        result["observed"] = value
        return result
    quote = evidence.get("quote")
    line = evidence.get("line")
    if not isinstance(quote, str) or not quote.strip() or type(line) is not int or line < 1:
        raise ValueError("text evidence requires an exact quote and a positive line number")
    if path not in cache:
        if path.suffix.lower() in {".docx", ".pdf"}:
            cache[path] = extract_manuscript(path)["text"]
        else:
            cache[path] = path.read_text(encoding="utf-8")
    lines = cache[path].splitlines()
    if line > len(lines) or quote not in lines[line - 1]:
        raise ValueError("evidence quote was not found at the supplied line")
    result["observed"] = quote
    return result


def check_consistency(path, case):
    data = _load(path)
    if data.get("schema_version") != 1 or not isinstance(data.get("observations"), list):
        raise ValueError("facts require schema_version=1 and observations[]")
    allowed = {"n", "unit", "time", "dose", "condition", "statistical_test", "replicate_unit"}
    groups, verified, cache = {}, [], {}
    seen = set()
    for observation in data["observations"]:
        if not isinstance(observation, dict):
            raise ValueError("each observation must be an object")
        for key in ("observation_id", "entity", "field", "source"):
            if not isinstance(observation.get(key), str) or not observation[key].strip():
                raise ValueError("observation requires %s" % key)
        if observation["observation_id"] in seen:
            raise ValueError("duplicate observation_id")
        seen.add(observation["observation_id"])
        if observation["field"] not in allowed:
            raise ValueError("unsupported comparison field")
        value = observation.get("value")
        if type(value) not in {str, int, float} or isinstance(value, str) and not value.strip():
            raise ValueError("observation value must be a nonempty string or finite number")
        if type(value) in {int, float}:
            import math
            if not math.isfinite(value):
                raise ValueError("observation value must be finite")
        proof = verify_evidence(observation.get("evidence"), case, cache)
        observed = proof["observed"]
        if "cell" in proof:
            if value != observed:
                raise ValueError("observation does not match the source cell")
        elif type(value) in {int, float}:
            numbers = re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?", observed)
            if not any(float(number) == float(value) for number in numbers):
                raise ValueError("observation number does not occur in its evidence quote")
        elif value.casefold() not in observed.casefold():
            raise ValueError("observation text does not occur in its evidence quote")
        entry = dict(observation, evidence=proof)
        verified.append(entry)
        groups.setdefault((entry["entity"], entry["field"]), []).append(entry)
    issues, compared = [], []
    for key, entries in groups.items():
        if len({entry["source"] for entry in entries}) < 2:
            continue
        compared.append(list(key))
        values = {str(entry["value"]).casefold() if isinstance(entry["value"], str)
                  else float(entry["value"]) for entry in entries}
        if len(values) > 1:
            issues.append(_issue("consistency", list(key),
                "%s 的 %s 在材料间不一致" % key, entries, "high",
                "核对是否为同一实验/队列；确认分组、重复单位及单位换算后修订对应文字。"))
    checks = data.get("author_checks", [])
    if not isinstance(checks, list):
        raise ValueError("author_checks must be an array")
    for check in checks:
        if not isinstance(check, dict) or not all(
                isinstance(check.get(key), str) and check[key].strip()
                for key in ("check_id", "title", "suggestion")):
            raise ValueError("author check requires check_id, title and suggestion")
        if check["check_id"] in seen:
            raise ValueError("duplicate author check or observation id")
        seen.add(check["check_id"])
        proof = verify_evidence(check.get("evidence"), case, cache)
        issues.append(_issue("author_review", check["check_id"], check["title"],
                             proof, suggestion=check["suggestion"]))
    return {"status": "COMPLETED", "observations": verified, "compared_keys": compared,
            "issues": issues, "input_path": str(Path(path).resolve()),
            "input_sha256": sha256_file(Path(path)),
            "boundary": "Only explicitly mapped, source-anchored observations were compared."}


def collect_issues(case):
    modules = case["modules"]
    issues = []
    for finding in modules.get("artifacts", {}).get("actionable_hits", []):
        # Stable across inserted paragraphs; repeated identical artifacts form one issue.
        issues.append(_issue("artifacts", [finding["label"], finding["match"]],
            "稿件中有待核对的文字或占位内容", finding,
            suggestion="在标注段落核对语境，修正占位符或残留文字。"))
    for finding in modules.get("citations", {}).get("manual_review", []):
        issues.append(_issue("citations", [finding.get("id"), finding.get("doi"), finding.get("title")],
            "参考文献元数据需要核对", finding))
    for finding in modules.get("ai_disclosure", {}).get("findings", []):
        issues.append(_issue("ai_disclosure", [finding.get("type"), finding.get("index")],
            "AI 使用声明需要补充或核对", finding))
    integrity = modules.get("research_integrity", {})
    source = integrity.get("source_data_screen", {})
    findings = source.get("lead_summary", [])
    if source.get("review_leads_path"):
        findings = json.loads(Path(source["review_leads_path"]).read_text(encoding="utf-8"))
    for finding in findings:
        key = {key: finding.get(key) for key in ("kind", "file", "sheet", "file_b", "sheet_b", "block")}
        parameters = finding.get("parameters", {})
        key["columns"] = {key: parameters.get(key) for key in ("col_a", "col_b", "row_a", "row_b", "col")}
        proof = dict(finding)
        proof["input_hashes"] = {item["name"]: item["sha256"]
                                for item in source.get("input_manifest", {}).get("files", [])
                                if item["name"] in {finding.get("file"), finding.get("file_b")}}
        issues.append(_issue("source_data", key, "源数据候选：%s" % finding["kind"],
            proof, finding["severity"],
            "打开原表和对应图注，核对共享对照、单位换算、公式派生及独立重复。"))
    numeric = integrity.get("numeric_forensics", {})
    for finding in numeric.get("table_relationships", []):
        issues.append(_issue("manuscript_numeric", [finding.get("table_index"), finding.get("type"),
            finding.get("column_a"), finding.get("column_b")], "稿内表格存在需核对的数值关系", finding))
    for kind, findings in numeric.get("duplicates", {}).items():
        if isinstance(findings, list):
            for finding in findings:
                issues.append(_issue("manuscript_numeric", [kind, finding],
                    "稿内表格重复数值提示", finding))
    issues.extend(modules.get("consistency", {}).get("issues", []))
    grouped = {}
    for item in issues:
        if item["issue_id"] in grouped:
            existing = grouped[item["issue_id"]]
            existing.setdefault("additional_evidence", []).append(item["evidence"])
            existing["fingerprint"] = _digest([existing["evidence"], existing["additional_evidence"]])
        else:
            grouped[item["issue_id"]] = item
    return list(grouped.values())


def _track_checked(case, item):
    modules = case["modules"]
    track = item["track"]
    if track == "source_data":
        result = modules.get("research_integrity", {}).get("source_data_screen", {})
        return (result.get("scan_status") == "complete" and
                result.get("detector_coverage_exhaustive") is True)
    if track == "manuscript_numeric":
        return modules.get("research_integrity", {}).get("manuscript_screen", {}).get("status") == "COMPLETED"
    if track == "consistency":
        return item["key"] in modules.get("consistency", {}).get("compared_keys", [])
    if track == "author_review":
        return False  # Removing an Agent-authored concern is not an independent recheck.
    return modules.get(track, {}).get("status") == "COMPLETED"


def build_ledger(case, previous=None, decisions=None):
    current = {item["issue_id"]: item for item in collect_issues(case)}
    previous_items = {item["issue_id"]: item for item in (previous or {}).get("issues", [])}
    decision_map = {}
    if decisions is not None:
        if decisions.get("schema_version") != 1 or decisions.get("run_id") != (previous or {}).get("run_id"):
            raise ValueError("decisions must reference the previous ledger run_id")
        if not isinstance(decisions.get("decisions"), list):
            raise ValueError("decisions[] is required")
        for decision in decisions["decisions"]:
            if not isinstance(decision, dict) or decision.get("issue_id") not in previous_items:
                raise ValueError("decision references an unknown issue")
            if decision["issue_id"] in decision_map:
                raise ValueError("duplicate decision for an issue")
            if decision.get("state") not in {"open", "explained", "fixed", "deferred"}:
                raise ValueError("decision state must be open/explained/fixed/deferred")
            if not isinstance(decision.get("reason"), str) or not decision["reason"].strip():
                raise ValueError("decision reason is required")
            if decision["state"] in {"explained", "fixed"}:
                verify_evidence(decision.get("evidence"), case)
            decision_map[decision["issue_id"]] = decision
    delta = {"new": [], "persistent": [], "not_redetected": [], "resolved": [], "needs_recheck": []}
    for key in sorted(set(current) | set(previous_items)):
        old = previous_items.get(key)
        present = key in current
        item = current.get(key) or copy.deepcopy(old)
        item["detected_this_run"] = present
        if old:
            item["history"] = copy.deepcopy(old.get("history", []))
            same = present and item["fingerprint"] == old["fingerprint"]
            state = old.get("state", "open") if same else ("open" if present else "not_redetected")
            decision = decision_map.get(key)
            if decision:
                item["history"].append(dict(decision, reviewed_run_id=decisions["run_id"]))
                if decision["state"] == "fixed":
                    state = "open" if present else ("resolved" if _track_checked(case, item) else "needs_recheck")
                elif decision["state"] == "explained":
                    state = "explained" if same else "needs_recheck"
                else:
                    state = decision["state"]
            elif not present:
                state = "not_redetected" if _track_checked(case, item) else "needs_recheck"
            item["state"] = state
            if state in {"resolved", "needs_recheck", "not_redetected"}:
                delta[state].append(key)
            else:
                delta["persistent"].append(key)
        else:
            delta["new"].append(key)
        current[key] = item
    return {"schema_version": 1, "run_id": case["run_id"],
            "previous_run_id": (previous or {}).get("run_id"),
            "issues": sorted(current.values(), key=lambda item: (item["priority"] != "high", item["issue_id"])),
            "revision_delta": delta}


def finalize_preflight(case, output_dir, facts_path=None, previous_case=None, decisions_path=None):
    modules = case["modules"]
    modules["consistency"] = {"status": "NOT_PROVIDED", "reason": "no source-anchored observations supplied"}
    if facts_path:
        try:
            modules["consistency"] = check_consistency(facts_path, case)
        except (ValueError, OSError, ImportError, KeyError, TypeError) as exc:
            modules["consistency"] = {"status": "TECHNICAL_FAILURE", "error": str(exc)}
    previous = None
    if previous_case:
        prior = _load(previous_case)
        previous = _load(prior["issue_ledger_path"])
    if decisions_path and not previous:
        raise ValueError("--decisions requires --previous-case")
    # Observation evidence and settings are part of the run identity.
    case["run_id"] = _digest([case["run_id"], modules["consistency"]])[:24]
    ledger = build_ledger(case, previous, _load(decisions_path) if decisions_path else None)
    ledger_path = Path(output_dir) / "issue_ledger.json"
    ledger_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2), encoding="utf-8")
    case["issue_ledger_path"] = str(ledger_path.resolve())
    pending = [issue for issue in ledger["issues"] if issue["state"] not in {"explained", "resolved"}]
    incomplete = []
    for name in ("extraction", "citations", "ai_disclosure", "consistency"):
        if modules.get(name, {}).get("status") != "COMPLETED":
            incomplete.append(name)
    integrity = modules.get("research_integrity", {})
    if integrity.get("manuscript_screen", {}).get("status") != "COMPLETED":
        incomplete.append("manuscript_numeric")
    source = modules.get("research_integrity", {}).get("source_data_screen", {})
    if source.get("status") != "COMPLETED" or not source.get("detector_coverage_exhaustive"):
        incomplete.append("source_data")
    if source.get("image_review", {}).get("status") != "completed":
        incomplete.append("image_review")
    case["author_preflight"] = {
        "status": "REVISIONS_NEEDED" if pending else ("INCOMPLETE" if incomplete else "NO_OPEN_ISSUES_IN_REVIEWED_SCOPE"),
        "open_issue_count": len(pending), "incomplete_tracks": incomplete,
        "revision_delta": ledger["revision_delta"], "submission_decision": "author_required"}
    if modules["consistency"]["status"] == "TECHNICAL_FAILURE":
        case["action"]["technical_failures"].append("consistency")
    if pending or modules["consistency"]["status"] == "TECHNICAL_FAILURE":
        case["action"]["state"] = "MANUAL_REVIEW" if pending else "TECHNICAL_FAILURE"
        case["action"]["reasons"].append("author preflight requires review")
    report = render_preflight(case, ledger)
    report_path = Path(output_dir) / "submission_checklist.md"
    report_path.write_text(report, encoding="utf-8")
    case["submission_checklist_path"] = str(report_path.resolve())


def render_preflight(case, ledger):
    status = case["author_preflight"]
    state_names = {"open": "待处理", "explained": "已解释", "resolved": "已解决",
                   "deferred": "暂缓", "needs_recheck": "待复核", "not_redetected": "本次未再检出"}
    track_names = {"citations": "引文核验", "ai_disclosure": "AI使用声明",
                   "manuscript_numeric": "稿内数值检查", "source_data": "独立源数据",
                   "image_review": "原图核对", "extraction": "全文抽取", "consistency": "材料间一致性"}
    headline = {"REVISIONS_NEEDED": "有待核对或修改的问题", "INCOMPLETE": "检查范围尚不完整",
                "NO_OPEN_ISSUES_IN_REVIEWED_SCOPE": "已检查范围内无未关闭问题"}
    lines = ["# 投稿前自查清单", "", "状态：%s" % headline.get(status["status"], status["status"]),
             "待处理问题：%s；是否投稿由作者确认。" % status["open_issue_count"], "",
             "未完成或范围受限：" + "、".join(track_names.get(name, name) for name in status["incomplete_tracks"]), "",
             "## 优先处理", ""]
    pending = [item for item in ledger["issues"] if item["state"] not in {"explained", "resolved"}]
    for item in pending[:10]:
        lines.extend(["- %s（%s；%s）" % (item["title"], state_names.get(item["state"], item["state"]), item["issue_id"]),
                      "  建议：" + item["suggestion"],
                      "  证据：" + _evidence_text(item["evidence"], case), ""])
    if len(pending) > 10:
        lines.append("其余 %s 项见 issue_ledger.json。" % (len(pending) - 10))
    lines.extend(["", "已解释/已解决：" + str(len(ledger["issues"]) - len(pending)),
                  "修订变化：新增 %s；持续 %s；已解决 %s；待复核 %s。" %
                  tuple(len(ledger["revision_delta"][key]) for key in ("new", "persistent", "resolved", "needs_recheck")),
                  "", "一致性结论仅覆盖已映射且定位验证通过的字段。"])
    return "\n".join(lines) + "\n"


def _evidence_text(evidence, case):
    if isinstance(evidence, list):
        return "；".join(_evidence_text(item, case) for item in evidence)
    if not isinstance(evidence, dict):
        return str(evidence)[:240]
    if "evidence" in evidence:
        return "%s=%s，%s" % (evidence.get("source", "记录"), evidence.get("value", ""),
                              _evidence_text(evidence["evidence"], case))
    if "quote" in evidence:
        text_path = case.get("modules", {}).get("extraction", {}).get("text_path")
        line = evidence.get("line")
        label = "稿件第%s行" % line if evidence.get("file") == "manuscript" else "%s:%s" % (evidence.get("file"), line)
        if text_path and evidence.get("file") == "manuscript":
            label = "[%s](<%s:%s>)" % (label, Path(text_path).resolve(), line)
        return "%s「%s」" % (label, evidence["quote"][:220])
    if "cell" in evidence:
        return "%s / %s / %s = %s" % (evidence.get("file"), evidence.get("sheet"),
                                      evidence["cell"], evidence.get("observed"))
    if "rule" in evidence:
        block = evidence.get("block") or {}
        return "%s / %s，行%s 列%s：%s" % (evidence.get("file"), evidence.get("sheet"),
                    block.get("rows", "?"), block.get("cols", "?"), evidence["rule"])
    if "context" in evidence:
        return "稿件第%s行「%s」" % (evidence.get("line"), evidence["context"][:220])
    return json.dumps(evidence, ensure_ascii=False)[:240]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("--decisions", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    case = _load(args.case)
    if args.out_dir.exists() and any(args.out_dir.iterdir()):
        parser.error("review output must be empty")
    protect(args.out_dir, directory=True)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    prior = _load(case["issue_ledger_path"])
    ledger = build_ledger(case, prior, _load(args.decisions))
    case["issue_ledger_path"] = str((args.out_dir / "issue_ledger.json").resolve())
    pending = [item for item in ledger["issues"] if item["state"] not in {"explained", "resolved"}]
    case["author_preflight"]["open_issue_count"] = len(pending)
    case["author_preflight"]["status"] = "REVISIONS_NEEDED" if pending else "INCOMPLETE"
    case["author_preflight"]["revision_delta"] = ledger["revision_delta"]
    (args.out_dir / "issue_ledger.json").write_text(json.dumps(ledger, ensure_ascii=False, indent=2))
    (args.out_dir / "submission_checklist.md").write_text(render_preflight(case, ledger))
    case["submission_checklist_path"] = str((args.out_dir / "submission_checklist.md").resolve())
    (args.out_dir / "case.json").write_text(json.dumps(case, ensure_ascii=False, indent=2))
    print(json.dumps({"case_path": str(args.out_dir / "case.json"), "author_preflight": case["author_preflight"]}))


if __name__ == "__main__":
    main()
