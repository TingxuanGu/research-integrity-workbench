#!/usr/bin/env python3
"""Compute gain-weighted excess-vocabulary reference summaries."""

import argparse
import csv
import json
import math
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple


SKILL_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_WORDLIST = SKILL_ROOT / "assets" / "excess_words.csv"
WORD_RE = re.compile(r"[A-Za-z][A-Za-z'\-]*")
HEADING_RE = re.compile(
    r"^(?:#{1,6}\s*)?(?:\d+(?:\.\d+)*[.)]?\s*)?"
    r"(abstract|introduction|background|methods?|materials and methods|results?|"
    r"discussion|conclusions?|references)\b.*$",
    re.IGNORECASE,
)
STRONG_GAIN = 3.0
SIGNATURE_PHRASES = [
    r"delv(?:e|es|ing|ed)\s+into",
    r"shed(?:s|ding)?\s+light\s+on",
    r"plays?\s+a\s+(?:pivotal|crucial|vital|significant|key)\s+role",
    r"in\s+the\s+realm\s+of",
    r"underscor(?:e|es|ing)\s+the\s+(?:importance|need|significance)",
    r"paves?\s+the\s+way",
    r"holds?\s+(?:great\s+)?promise",
]


def load_markers(path: Path = DEFAULT_WORDLIST) -> Dict[str, Dict[str, float]]:
    markers: Dict[str, Dict[str, float]] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row.get("type", "").strip().lower() != "style":
                continue
            try:
                gain = float((row.get("excess_gain") or "").strip())
            except ValueError:
                continue
            if gain <= 0:
                continue
            markers[row["word"].strip().lower()] = {
                "gain": gain,
                "weight": max(0.0, math.log(gain, 2)),
            }
    if not markers:
        raise ValueError("no gain-annotated style markers found")
    return markers


def _descriptor(weighted_per_1000: float, strong_distinct: int, phrases: int) -> str:
    if phrases >= 2 or strong_distinct >= 4 or (strong_distinct >= 2 and phrases >= 1):
        return "elevated_reference_pattern"
    if phrases >= 1 or strong_distinct >= 2 or weighted_per_1000 >= 25:
        return "watch_reference_pattern"
    return "baseline_reference_pattern"


def score_unit(text: str, markers: Dict[str, Dict[str, float]]) -> Dict[str, Any]:
    tokens = [token.lower() for token in WORD_RE.findall(text)]
    found: Dict[str, int] = {}
    weighted_sum = 0.0
    strong = set()
    for token in tokens:
        marker = markers.get(token)
        if marker is None:
            continue
        found[token] = found.get(token, 0) + 1
        weighted_sum += marker["weight"]
        if marker["gain"] >= STRONG_GAIN:
            strong.add(token)
    phrase_hits: List[Dict[str, Any]] = []
    for pattern in SIGNATURE_PHRASES:
        count = len(re.findall(pattern, text, flags=re.IGNORECASE))
        if count:
            phrase_hits.append({"pattern": pattern, "count": count})
    phrase_count = sum(item["count"] for item in phrase_hits)
    normalized = round(1000 * weighted_sum / max(1, len(tokens)), 3)
    ranked: List[Tuple[str, int]] = sorted(
        found.items(),
        key=lambda item: (-(item[1] * markers[item[0]]["weight"]), item[0]),
    )
    return {
        "words": len(tokens),
        "weighted_excess_per_1000_words": normalized,
        "distinct_markers": len(found),
        "distinct_strong_markers": len(strong),
        "signature_phrase_count": phrase_count,
        "reference_descriptor": _descriptor(normalized, len(strong), phrase_count),
        "top_markers": [
            {
                "word": word,
                "count": count,
                "gain": markers[word]["gain"],
            }
            for word, count in ranked[:20]
        ],
        "signature_phrases": phrase_hits,
    }


def split_sections(text: str) -> List[Tuple[str, str]]:
    sections: List[Tuple[str, List[str]]] = [("unsectioned", [])]
    for line in text.splitlines():
        match = HEADING_RE.match(line.strip())
        if match and len(line.strip()) < 120:
            sections.append((match.group(1).lower(), []))
        else:
            sections[-1][1].append(line)
    return [(name, "\n".join(lines)) for name, lines in sections if lines]


def score(text: str, markers: Dict[str, Dict[str, float]]) -> Dict[str, Any]:
    whole = score_unit(text, markers)
    section_scores = []
    for name, section_text in split_sections(text):
        result = score_unit(section_text, markers)
        if result["words"] >= 80:
            section_scores.append({"section": name, **result})
    return {
        "status": "COMPLETED",
        "decision_effect": "none",
        "recommended_action": "none",
        "method": "gain_weighted_excess_vocabulary_reference",
        "whole_manuscript": whole,
        "sections": section_scores,
        "caveat": (
            "Corpus-level lexical resemblance only. Do not infer authorship, AI use, "
            "misconduct, or editorial action from this output."
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Reference-only lexical analysis.")
    parser.add_argument("text", help="UTF-8 text path or '-' for stdin")
    parser.add_argument("--wordlist", type=Path, default=DEFAULT_WORDLIST)
    parser.add_argument("--pretty", action="store_true")
    args = parser.parse_args()
    content = (
        sys.stdin.read()
        if args.text == "-"
        else Path(args.text).read_text(encoding="utf-8", errors="replace")
    )
    result = score(content, load_markers(args.wordlist))
    json.dump(result, sys.stdout, ensure_ascii=False, indent=2 if args.pretty else None)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
