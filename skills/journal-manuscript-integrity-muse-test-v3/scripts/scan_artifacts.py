#!/usr/bin/env python3
"""Locate chatbot residue and placeholders with context classification."""

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple


PATTERNS: List[Tuple[str, str]] = [
    ("ai_self_reference", r"as an?\s+(?:ai|artificial intelligence)\s+language model"),
    ("ai_self_reference", r"as a large language model"),
    ("assistant_refusal", r"\bi\s+cannot\s+(?:provide|browse|access|generate)\b"),
    ("knowledge_cutoff", r"as of my (?:last )?(?:knowledge|training)\s+(?:update|cut[\s-]?off)"),
    ("ui_scaffolding", r"\bregenerate response\b|\bcontinue generating\b"),
    ("ui_scaffolding", r"chatgpt\s+said:"),
    ("assistant_scaffolding", r"\b(?:certainly|sure)!\s+here'?s?\s+(?:a|an|the|your)\b"),
    ("assistant_closer", r"\bi hope this helps\b"),
    ("assistant_closer", r"\blet me know if you(?:'d| would)\s+like\b"),
    ("placeholder", r"\[\s*(?:insert|add|cite|reference|ref|citation needed)[^\]]*\]"),
    ("placeholder", r"\(\s*author\s*,?\s*year\s*\)"),
    ("placeholder", r"\bet al\.?,?\s*(?:XXXX|YYYY|\d{2}XX|20XX)\b"),
    ("placeholder", r"\bTODO\b|\bFIXME\b"),
]

AI_CONTEXT = re.compile(
    r"(?:prompt|chatgpt|large language model|\bllm\b|generative ai|model response|"
    r"assistant response|we asked|we prompted|quoted output|example output)",
    re.IGNORECASE,
)


def _line_span(text: str, start: int, end: int) -> Tuple[str, int, int]:
    line_start = text.rfind("\n", 0, start) + 1
    line_end = text.find("\n", end)
    if line_end < 0:
        line_end = len(text)
    line_number = text.count("\n", 0, start) + 1
    return text[line_start:line_end], line_number, start - line_start


def _inside_balanced_quotes(line: str, offset: int) -> bool:
    before = line[:offset]
    after = line[offset:]
    return (
        (before.count('"') % 2 == 1 and '"' in after)
        or ("“" in before and "”" in after)
        or ("‘" in before and "’" in after)
    )


def classify_context(text: str, start: int, end: int) -> str:
    line, _line_number, offset = _line_span(text, start, end)
    stripped = line.lstrip()
    if stripped.startswith(">") or _inside_balanced_quotes(line, offset):
        return "quoted_or_blockquoted"
    window = text[max(0, start - 350) : min(len(text), end + 150)]
    if AI_CONTEXT.search(window):
        return "ai_discussion_or_methods_context"
    return "unresolved_context"


def scan(text: str) -> Dict[str, Any]:
    actionable = []
    contextualized = []
    for label, pattern in PATTERNS:
        for match in re.finditer(pattern, text, flags=re.IGNORECASE | re.MULTILINE):
            line, line_number, _offset = _line_span(text, match.start(), match.end())
            context_type = classify_context(text, match.start(), match.end())
            entry = {
                "label": label,
                "match": match.group(0).strip(),
                "line": line_number,
                "character_start": match.start(),
                "character_end": match.end(),
                "context": re.sub(r"\s+", " ", line).strip()[:500],
                "context_classification": context_type,
            }
            if context_type == "unresolved_context":
                actionable.append(entry)
            else:
                contextualized.append(entry)
    return {
        "status": "COMPLETED",
        "actionable_hit_count": len(actionable),
        "contextualized_hit_count": len(contextualized),
        "actionable_hits": actionable,
        "contextualized_hits": contextualized,
        "interpretation": (
            "Located text requires context review; it is not proof of undisclosed AI use."
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Scan manuscript artifacts.")
    parser.add_argument("text", help="UTF-8 text path or '-' for stdin")
    parser.add_argument("--pretty", action="store_true")
    args = parser.parse_args()
    content = (
        sys.stdin.read()
        if args.text == "-"
        else Path(args.text).read_text(encoding="utf-8", errors="replace")
    )
    json.dump(scan(content), sys.stdout, ensure_ascii=False, indent=2 if args.pretty else None)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
