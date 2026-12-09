"""Exercise table export, independent readback, and refusal to publish incomplete tables."""

if not __debug__:
    raise SystemExit("Run regressions without -O or PYTHONOPTIMIZE so all checks execute.")

import argparse
import csv
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
HEADER = ["ID", "Name", "Amount", "Note"]
FIRST = ["001", "Ada", "1.200,50", "< 2,5"]
SECOND = ["002", "Gino", "-200,25", ""]
THIRD = ["003", "Nora", "+50,00", "A\\|B"]
TOTAL = ["", "Total", "1.050,25", "=4+2"]


def ruled_pdf(path, *, multipage=True, conceal=None):
    import pymupdf

    with pymupdf.open() as pdf:
        for rows in ([HEADER, FIRST, SECOND], [HEADER, THIRD, TOTAL]) if multipage else ([HEADER, FIRST, SECOND],):
            page = pdf.new_page(width=620, height=410)
            title = "Table continuation" if page.number else "Source report"
            page.insert_text((48, 42), title, fontsize=11)
            for i, row in enumerate(rows):
                y = 110 + i * 36
                for j, value in enumerate(row):
                    if value:
                        color = (1, 1, 1) if conceal == "white" and value == "001" else (0, 0, 0)
                        page.insert_text((60 + j * 128, y + 22), value, fontsize=11, color=color)
            end = 110 + len(rows) * 36
            for x in range(50, 563, 128):
                page.draw_line((x, 110), (x, end), width=.5)
            for y in range(110, end + 1, 36):
                page.draw_line((50, y), (562, y), width=.5)
            if conceal == "overlay" and not page.number:
                page.draw_rect((59, 157, 82, 171), color=None, fill=(1, 1, 1))
        pdf.save(path)


def review(folder):
    spec = {"parts": [{"page": 1}, {"page": 2}], "rows": 4, "columns": 4,
            "samples": [{"page": 1, "row": 2, "cells": SECOND}, {"page": 2, "row": 3, "cells": THIRD}],
            "subtotals": [{"column": 3, "first_row": 1, "last_row": 3, "total_row": 4,
                           "expected": "1050.25", "decimal_mark": ",", "group_mark": "."}]}
    path = folder / "review.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    return path


def run(script, pdf, artifact, spec=None, *, status="pass"):
    args = [sys.executable, ROOT / "scripts" / script, pdf, artifact]
    if spec:
        args.extend(["--spec", spec])
    result = subprocess.run(args, capture_output=True, encoding="utf-8", timeout=60)
    code = {"pass": 0, "fail": 1, "inconclusive": 2}[status]
    assert result.returncode == code, (result.stderr, result.stdout)
    report = json.loads(result.stdout)
    assert report["status"] == status, report
    return report


def export(pdf, artifact, spec=None, **options):
    return run("export_tables.py", pdf, artifact, spec, **options)


def verify(pdf, artifact, spec=None, **options):
    return run("verify_export.py", pdf, artifact, spec, **options)


def csv_rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.reader(stream, strict=True))


def cell_selection(work):
    import pymupdf
    sys.path.insert(0, str(ROOT / "scripts"))
    from verify_export import normalized, page_cell_reader

    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_text((20, 35), "First line")
        page.insert_text((20, 55), "Next line")
        page.insert_text((110, 35), "Adjacent")
        char = page.get_text("rawdict")["blocks"][0]["lines"][0]["spans"][0]["chars"][0]
        left, top, right, bottom = char["bbox"]
        read = page_cell_reader(page)
        for cell in ((0, 0, 100, 70), (0, 0, left, 70), (right, top, 100, bottom),
                     (left + 1, top, right - 1, bottom), (100, 0, 200, 70)):
            assert read(cell) == normalized(page.get_textbox(cell)), cell


def simple_export(work):
    pdf, output = work / "one.pdf", work / "data.csv"
    ruled_pdf(pdf, multipage=False)
    receipt = export(pdf, output)
    assert receipt["assessment"] == "machine-checked" and receipt["verified_cells"] == 12, receipt
    assert csv_rows(output) == [HEADER, FIRST, SECOND]
    assert verify(pdf, output) == receipt
    original = output.read_bytes()
    export(pdf, output, status="fail")
    assert output.read_bytes() == original


def multiple_pages(work):
    pdf, output = work / "two.pdf", work / "data.csv"
    ruled_pdf(pdf)
    refused = export(pdf, output, status="inconclusive")
    assert "Supply --spec" in refused["reason"] and not output.exists(), refused
    spec = review(work)
    receipt = export(pdf, output, spec)
    assert receipt["assessment"] == "reviewed-samples" and receipt["rows"] == 4 and receipt["columns"] == 4, receipt
    assert receipt["subtotals"][0]["observed"] == "1050.25" and receipt["samples"][-1]["page"] == 2, receipt
    assert csv_rows(output) == [HEADER, FIRST, SECOND, THIRD, TOTAL]
    assert verify(pdf, output, spec) == receipt
    for payload, reason in ((output.read_bytes().replace(b'"A\\|B"', b'"A\\|C"'), "column 4"),
                            (b"\n".join(output.read_bytes().splitlines()[:-1]), "rows including the header"),
                            (output.read_bytes().replace(b',"< 2,5"', b''), "3 columns")):
        changed = work / "drift.csv"
        changed.write_bytes(payload)
        result = verify(pdf, changed, spec, status="fail")
        assert reason in result["reason"], result
    facts = json.loads(spec.read_text(encoding="utf-8"))
    facts["subtotals"][0]["expected"] = "1050.26"
    spec.write_text(json.dumps(facts), encoding="utf-8")
    missing = work / "no-release.csv"
    result = export(pdf, missing, spec, status="fail")
    assert "Subtotal" in result["reason"] and not missing.exists(), result
    facts["samples"][-1]["cells"][-1] = "altered"
    spec.write_text(json.dumps(facts), encoding="utf-8")
    result = export(pdf, missing, spec, status="inconclusive")
    assert "sample row 3" in result["reason"] and not missing.exists(), result


def editable_exports(work):
    pdf, markdown, word = work / "two.pdf", work / "data.md", work / "data.docx"
    ruled_pdf(pdf)
    spec = review(work)
    for artifact in (markdown, word):
        receipt = export(pdf, artifact, spec)
        assert verify(pdf, artifact, spec) == receipt
    with ZipFile(word) as archive:
        document = archive.read("word/document.xml")
        assert b"<w:tbl>" in document and document.count(b"<w:tc>") == 20
    content = markdown.read_text(encoding="utf-8").splitlines()
    content[2] += " ignored extra cell |"
    markdown.write_text("\n".join(content), encoding="utf-8")
    result = verify(pdf, markdown, spec, status="fail")
    assert "explicit cell" in result["reason"], result


def spreadsheet(work):
    from openpyxl import load_workbook

    pdf, output = work / "two.pdf", work / "data.xlsx"
    ruled_pdf(pdf)
    spec = review(work)
    assert export(pdf, output, spec) == verify(pdf, output, spec)
    book = load_workbook(output)
    sheet = book.active
    assert sheet["A2"].value == "001" and sheet["C3"].value == "-200,25"
    assert sheet["D5"].value == "=4+2" and sheet["D5"].data_type == "s"
    changed = work / "visibility.xlsx"
    sheet.row_dimensions[6].hidden = True
    sheet.column_dimensions.group("E", "G", hidden=True)
    book.save(changed)
    verify(pdf, changed, spec)
    sheet.row_dimensions[2].hidden = True
    book.save(changed)
    assert "hidden rows" in verify(pdf, changed, spec, status="fail")["reason"]
    sheet.row_dimensions[2].hidden = False
    sheet.column_dimensions.group("C", "F", hidden=True)
    book.save(changed)
    assert "hidden columns" in verify(pdf, changed, spec, status="fail")["reason"]
    sheet.column_dimensions["C"].hidden = False
    sheet["D5"] = "=4+2"
    changed = work / "formula.xlsx"
    book.save(changed)
    book.close()
    result = verify(pdf, changed, spec, status="fail")
    assert "preserve source values as text" in result["reason"], result


def explicit_grid(work):
    pdf = ROOT / "regression" / "specialist" / "fixtures" / "table.pdf"
    spec = {"rows": 4, "columns": 5,
            "parts": [{"page": 1, "grid": {"x": [39, 168, 246, 340, 475, 540], "y": [116, 145, 184, 230]}},
                      {"page": 2, "grid": {"x": [39, 168, 246, 340, 475, 540], "y": [116, 145, 184, 230]}}],
            "samples": [{"page": 1, "row": 1, "cells": ["ALPHA", "< 2,5", "mg/L", "0-4", ""]},
                        {"page": 2, "row": 4, "cells": ["GAMMA", "", "mmol/L", "", ""]}]}
    reviewed = work / "grid.json"
    reviewed.write_text(json.dumps(spec), encoding="utf-8")
    output = work / "grid.csv"
    receipt = export(pdf, output, reviewed)
    assert csv_rows(output)[3] == ["BETA absolute", "0,012", "10^9/L", "0,010-0,015", ""], receipt
    assert verify(pdf, output, reviewed) == receipt


def concealed_text(work):
    for conceal in ("white", "overlay"):
        pdf, output = work / f"{conceal}.pdf", work / f"{conceal}.csv"
        ruled_pdf(pdf, multipage=False, conceal=conceal)
        result = export(pdf, output, status="inconclusive")
        assert not output.exists() and "visible" in result["reason"], result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    base_tools = ("pymupdf", "pdftotext")
    checks = [("cached multiline and boundary cell selection", cell_selection, ("pymupdf",)),
              ("single-table CSV and readback", simple_export, base_tools),
              ("multi-page CSV counts, samples, subtotals and negative controls", multiple_pages, base_tools),
              ("editable Markdown and DOCX round trips", editable_exports, (*base_tools, "pandoc")),
              ("XLSX preserves text values and rejects formula drift", spreadsheet, (*base_tools, "openpyxl")),
              ("reviewed grid recovers a two-page borderless table", explicit_grid, base_tools),
              ("selectable but concealed values withhold export", concealed_text, base_tools)]
    results = []
    for name, check, requirements in checks:
        missing = [item for item in requirements if not (shutil.which(item) if item in {"pdftotext", "pandoc"}
                                                          else importlib.util.find_spec(item))]
        if missing:
            status, detail = "skip", "Missing " + ", ".join(missing)
        else:
            try:
                with tempfile.TemporaryDirectory(prefix="omnipdf-export-test-") as temp:
                    check(Path(temp))
                status, detail = "pass", ""
            except (AssertionError, OSError, ValueError, subprocess.SubprocessError) as error:
                status, detail = "fail", str(error)
        results.append({"name": name, "status": status, "detail": detail})
    if args.json:
        print(json.dumps(results, indent=2))
    else:
        for row in results:
            print(f"{row['status'].upper()} {row['name']} {row['detail']}")
    statuses = {row["status"] for row in results}
    return 1 if "fail" in statuses else 2 if "skip" in statuses else 0


if __name__ == "__main__":
    sys.exit(main())
