#!/usr/bin/env python3
"""Extract manuscript text locally and report extraction quality."""

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, Tuple


sys.path.insert(0, str(Path(__file__).resolve().parent))
from muse_guard import protect

class ExtractionError(RuntimeError):
    """Raised when a manuscript cannot be extracted locally."""


def _extract_plain(path: Path) -> Tuple[str, str, int]:
    return path.read_text(encoding="utf-8", errors="replace"), "plain_text", 1


def _extract_pdf(path: Path) -> Tuple[str, str, int]:
    try:
        import pdfplumber  # type: ignore

        parts = []
        with pdfplumber.open(str(path)) as pdf:
            for page in pdf.pages:
                parts.append(page.extract_text() or "")
            return "\n\f\n".join(parts), "pdfplumber", len(pdf.pages)
    except ImportError:
        pass
    except Exception as exc:
        raise ExtractionError("pdfplumber failed: %s" % exc) from exc

    try:
        from pypdf import PdfReader  # type: ignore

        reader = PdfReader(str(path))
        return (
            "\n\f\n".join((page.extract_text() or "") for page in reader.pages),
            "pypdf",
            len(reader.pages),
        )
    except ImportError as exc:
        raise ExtractionError(
            "no local PDF backend; install pdfplumber or pypdf"
        ) from exc
    except Exception as exc:
        raise ExtractionError("pypdf failed: %s" % exc) from exc


def _extract_docx(path: Path):
    try:
        import docx  # type: ignore
    except ImportError as exc:
        raise ExtractionError("python-docx is required for DOCX files") from exc
    try:
        document = docx.Document(str(path))
    except Exception as exc:
        raise ExtractionError("DOCX open failed: %s" % exc) from exc
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    from docx.oxml.ns import qn

    def paragraph_text(paragraph):
        tokens = []
        for node in paragraph._p.iter():
            if node.tag in {qn("w:t"), qn("m:t")}:
                tokens.append(node.text or "")
            elif node.tag == qn("w:tab"):
                tokens.append("\t")
            elif node.tag in {qn("w:br"), qn("w:cr")}:
                tokens.append("\n")
        return "".join(tokens)

    lines = []
    blocks = []
    table_number = 0
    for element in document.element.body.iterchildren():
        tag = element.tag.rsplit("}", 1)[-1]
        start = len(lines) + 1
        if tag == "p":
            value = paragraph_text(Paragraph(element, document))
            lines.extend(value.split("\n"))
            blocks.append({"kind": "paragraph", "block_id": "p-%s" % (len(blocks) + 1),
                           "start_line": start, "end_line": len(lines)})
        elif tag == "tbl":
            table_number += 1
            table = Table(element, document)
            rows = [["\n".join(paragraph_text(p) for p in cell.paragraphs)
                     for cell in row.cells] for row in table.rows]
            lines.append("[Table %s]" % table_number)
            for row in rows:
                escaped = [cell.replace("|", "&#124;").replace("\n", "<br>") for cell in row]
                lines.append("| " + " | ".join(escaped) + " |")
            lines.append("")
            blocks.append({"kind": "table", "block_id": "table-%s" % table_number,
                           "start_line": start, "end_line": len(lines), "cells": rows,
                           "coordinate_system": "1-based row and column within table"})
    return "\n".join(lines), "python-docx", None, blocks


def quality_metrics(text: str, minimum_chars: int = 500) -> Dict[str, Any]:
    characters = len(text)
    words = len(re.findall(r"\b\w+\b", text, flags=re.UNICODE))
    replacement_ratio = text.count("\ufffd") / max(1, characters)
    visible = [char for char in text if not char.isspace()]
    alnum_ratio = sum(char.isalnum() for char in visible) / max(1, len(visible))
    # Chinese and Japanese often have no whitespace between words.
    cjk = len(re.findall(r"[一-鿿㐀-䶿ぁ-ヿ가-힣]", text))
    if characters < minimum_chars or (words < 80 and cjk < 160):
        status = "insufficient_text"
    elif replacement_ratio > 0.01 or alnum_ratio < 0.30:
        status = "likely_garbled"
    else:
        status = "ok"
    return {
        "status": status,
        "characters": characters,
        "words": words,
        "cjk_characters": cjk,
        "replacement_character_ratio": round(replacement_ratio, 6),
        "alphanumeric_ratio": round(alnum_ratio, 6),
        "minimum_characters": minimum_chars,
    }


def extract_manuscript(path: Path, minimum_chars: int = 500) -> Dict[str, Any]:
    if not path.is_file():
        raise ExtractionError("file not found: %s" % path)
    suffix = path.suffix.lower()
    blocks = []
    if suffix in {".txt", ".md", ".text"}:
        text, backend, pages = _extract_plain(path)
    elif suffix == ".pdf":
        text, backend, pages = _extract_pdf(path)
    elif suffix == ".docx":
        text, backend, pages, blocks = _extract_docx(path)
    else:
        raise ExtractionError("unsupported manuscript type: %s" % suffix)
    return {
        "text": text,
        "backend": backend,
        "pages": pages,
        "quality": quality_metrics(text, minimum_chars),
        "blocks": blocks,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract manuscript text locally.")
    parser.add_argument("path", type=Path)
    parser.add_argument("-o", "--out", type=Path)
    parser.add_argument("--metadata", type=Path)
    parser.add_argument("--minimum-chars", type=int, default=500)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        result = extract_manuscript(args.path, args.minimum_chars)
    except ExtractionError as exc:
        print("[extract_text] %s" % exc, file=sys.stderr)
        raise SystemExit(2)

    if args.out:
        protect(args.out)
        args.out.write_text(result["text"], encoding="utf-8")
    metadata = {key: value for key, value in result.items() if key != "text"}
    if args.metadata:
        protect(args.metadata)
        args.metadata.write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    if args.json:
        json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
    elif not args.out:
        sys.stdout.write(result["text"])


if __name__ == "__main__":
    main()
