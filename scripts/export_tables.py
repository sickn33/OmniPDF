"""Extract a reviewed PDF table and publish a verified CSV, Markdown, DOCX, or XLSX file."""

import argparse
import csv
import json
from pathlib import Path
import string
import sys
import tempfile

from publication_checks import digest
from publish_pdf import publish_new
from verify_export import (FORMATS, INPUT_ERRORS, PANDOC_MARKDOWN, command, emit_error,
                           reviewed_spec, source_rows, verify_candidate)


MARKDOWN_ESCAPES = {ord(char): "\\" + char for char in string.punctuation}


def markdown(rows):
    lines = []
    for index, row in enumerate(rows):
        lines.append("| " + " | ".join(cell.translate(MARKDOWN_ESCAPES) for cell in row) + " |")
        if index == 0:
            lines.append("| " + " | ".join(["---"] * len(row)) + " |")
    return "\n".join(lines) + "\n"


def workbook(path, rows):
    try:
        from openpyxl import Workbook
    except ImportError as error:
        raise ValueError("Install openpyxl in the selected Python environment for XLSX.") from error
    book = Workbook()
    sheet = book.active
    sheet.title = "Table"
    for i, row in enumerate(rows, 1):
        for j, value in enumerate(row, 1):
            cell = sheet.cell(i, j, value)
            cell.data_type = "s"
    book.save(path)
    book.close()


def write_candidate(path, rows):
    suffix = path.suffix.lower()
    if suffix == ".csv":
        with path.open("w", encoding="utf-8", newline="") as stream:
            csv.writer(stream, quoting=csv.QUOTE_ALL).writerows(rows)
    elif suffix == ".xlsx":
        workbook(path, rows)
    elif suffix == ".docx":
        intermediate = path.with_suffix(".md")
        intermediate.write_text(markdown(rows), encoding="utf-8")
        command("pandoc", "-f", PANDOC_MARKDOWN, "-t", "docx", str(intermediate), "-o", str(path))
    else:
        path.write_text(markdown(rows), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--spec", type=Path, help="reviewed JSON for ambiguous or multi-part tables")
    args = parser.parse_args()
    try:
        suffix = args.output.suffix.lower()
        if suffix not in FORMATS:
            raise ValueError("Use CSV, Markdown (.md or .markdown), DOCX, or XLSX.")
        if args.output.exists() or args.output.is_symlink():
            raise ValueError("Choose a new export destination.")
        review_hash = digest(args.spec) if args.spec else None
        spec = reviewed_spec(args.spec) if args.spec else None
        source_hash = digest(args.pdf)
        rows, spec = source_rows(args.pdf, spec)
        with tempfile.TemporaryDirectory(prefix=".omnipdf-export-", dir=args.output.parent.resolve()) as folder:
            candidate = Path(folder) / ("table" + suffix)
            write_candidate(candidate, rows)
            result = verify_candidate(candidate, rows, spec)
            if source_hash != digest(args.pdf) or (args.spec and review_hash != digest(args.spec)):
                raise ValueError("The source PDF or review file changed during export.")
            export_hash = digest(candidate)
            publish_new(candidate, args.output)
        if args.spec:
            result["review_sha256"] = review_hash
        print(json.dumps({**result, "source_sha256": source_hash, "export_sha256": export_hash}))
    except INPUT_ERRORS as error:
        return emit_error(error)
    return 0


if __name__ == "__main__":
    sys.exit(main())
