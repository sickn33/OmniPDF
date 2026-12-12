"""Verify one logical table in a CSV, Markdown, DOCX, or XLSX export against a PDF."""

import argparse
from bisect import bisect_right
from collections import defaultdict
from contextlib import redirect_stdout
import csv
from decimal import Decimal, localcontext
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import unicodedata
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

from publication_checks import digest
from rendered_text import rendered_text_findings
from typeset import tool

FORMATS = {".csv", ".md", ".markdown", ".docx", ".xlsx"}
PANDOC_MARKDOWN = "gfm-autolink_bare_uris"


class ExtractionError(ValueError):
    """The selected PDF region could not provide reliable cell evidence."""


def command(*args):
    result = subprocess.run([tool(args[0]), *args[1:]], check=False, capture_output=True,
                            encoding="utf-8", timeout=180)
    if result.returncode:
        raise ValueError(f"{args[0]} failed: {result.stderr.strip()}")
    return result.stdout


def normalized(text):
    return " ".join(unicodedata.normalize("NFC", text).split())


def positive(value, name, maximum=None):
    if type(value) is not int or value < 1 or (maximum is not None and value > maximum):
        raise ValueError(f"{name} must be a positive integer" + (f" up to {maximum}." if maximum else "."))
    return value


def reviewed_spec(path):
    spec = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(spec, dict):
        raise ValueError("The review file must contain a JSON object.")
    row_count = positive(spec.get("rows"), "rows")
    width = positive(spec.get("columns"), "columns")
    if width < 2:
        raise ValueError("A table must have at least two columns.")
    parts = spec.get("parts")
    if not isinstance(parts, list) or not parts:
        raise ValueError("List at least one source part in PDF reading order.")
    locations = []
    for index, part in enumerate(parts):
        if not isinstance(part, dict):
            raise ValueError("Each source part must be a JSON object.")
        location = (positive(part.get("page"), "part page"), positive(part.get("table", 1), "part table"))
        if locations and location <= locations[-1]:
            raise ValueError("Source parts must be distinct and in PDF reading order.")
        header = part.get("header", True)
        if type(header) is not bool or (index == 0 and not header):
            raise ValueError("The first part must have a header, and header must be a boolean.")
        if "grid" in part:
            grid = part["grid"]
            if not isinstance(grid, dict):
                raise ValueError("Each explicit grid must contain x and y boundary lists.")
            for axis, minimum, maximum in (("x", width + 1, width + 1), ("y", 2, row_count + 2)):
                edges = grid.get(axis)
                if (not isinstance(edges, list) or not minimum <= len(edges) <= maximum
                        or any(type(edge) not in (int, float) or not math.isfinite(edge) or edge < 0 for edge in edges)
                        or any(right <= left for left, right in zip(edges, edges[1:]))):
                    raise ValueError(f"Explicit grid {axis} boundaries must be finite and strictly increasing.")
        locations.append(location)
    samples = spec.get("samples")
    if not isinstance(samples, list) or not samples:
        raise ValueError("Supply at least one reviewed data row for every selected source part.")
    sampled = set()
    seen_rows = set()
    for sample in samples:
        if not isinstance(sample, dict):
            raise ValueError("Each sample must be a JSON object.")
        location = (positive(sample.get("page"), "sample page"), positive(sample.get("table", 1), "sample table"))
        row = positive(sample.get("row"), "sample row", row_count)
        cells = sample.get("cells")
        if location not in locations or row in seen_rows:
            raise ValueError("Sample rows must be distinct and point to a selected source part.")
        if not isinstance(cells, list) or len(cells) != width or any(not isinstance(cell, str) for cell in cells):
            raise ValueError(f"Sample row {row} requires exactly {width} text cells.")
        sampled.add(location)
        seen_rows.add(row)
    if sampled != set(locations):
        raise ValueError("Supply at least one reviewed data row for every selected source part.")
    totals = spec.get("subtotals", [])
    if not isinstance(totals, list):
        raise ValueError("subtotals must be a list.")
    for total in totals:
        if not isinstance(total, dict):
            raise ValueError("Each subtotal must be a JSON object.")
        start = positive(total.get("first_row"), "subtotal first_row", row_count)
        end = positive(total.get("last_row"), "subtotal last_row", row_count)
        positive(total.get("column"), "subtotal column", width)
        reported = total.get("total_row")
        if reported is not None:
            positive(reported, "subtotal total_row", row_count)
        if start > end or (reported is not None and start <= reported <= end):
            raise ValueError("Subtotal row range is reversed or includes its own total row.")
        decimal_mark = total.get("decimal_mark", ".")
        group_mark = total.get("group_mark")
        if decimal_mark not in (".", ",") or group_mark == decimal_mark or group_mark not in (None, ".", ",", " ", "'"):
            raise ValueError("Use different decimal and grouping marks from the supported characters.")
        number(total.get("expected"))
    return spec


def positions(pdf):
    root = ElementTree.fromstring(command("pdftotext", "-cropbox", "-bbox-layout", "-enc", "UTF-8",
                                          str(pdf.resolve()), "-"))
    return root.findall(".//{*}page")


def page_cell_reader(page):
    """Reuse whole text lines and delegate partial-line selection to PyMuPDF."""
    textpage = page.get_textpage()
    lines = []
    for block in textpage.extractRAWDICT()["blocks"]:
        for line in block.get("lines", []):
            chars = [char for span in line["spans"] for char in span["chars"]]
            if not chars:
                continue
            bounds = [char["bbox"] for char in chars]
            # Pad for float rounding and route edge-touching glyphs to get_textbox.
            x0 = min(box[0] for box in bounds) - .01
            y0 = min(box[1] for box in bounds) - .01
            x1 = max(box[2] for box in bounds) + .01
            y1 = max(box[3] for box in bounds) + .01
            lines.append((x0, y0, x1, y1, "".join(char["c"] for char in chars)))

    def read(cell):
        left, top, right, bottom = cell
        parts = []
        for x0, y0, x1, y1, text in lines:
            if right <= x0 or bottom <= y0 or left >= x1 or top >= y1:
                continue
            if left > x0 or top > y0 or right < x1 or bottom < y1:
                return normalized(page.get_textbox(cell, textpage=textpage))
            parts.append(text)
        return normalized("\n".join(parts))

    return read


def source_cells(page, boxes, region, positioned, columns, read_cell):
    from pymupdf import Rect

    if (page.rotation or abs(float(positioned.attrib["width"]) - page.rect.width) > 1
            or abs(float(positioned.attrib["height"]) - page.rect.height) > 1):
        raise ExtractionError("The two extractors do not share unrotated page coordinates.")
    region = Rect(region)
    if not page.rect.contains(region):
        raise ExtractionError("The table grid extends outside the source page.")
    if any((region & Rect(info["bbox"])).get_area() > 0 for info in page.get_image_info()):
        raise ExtractionError("The selected table contains raster content.")
    if not boxes or any(len(row) != columns or any(cell is None for cell in row) for row in boxes):
        raise ExtractionError(f"Expected a complete {columns}-column grid with no merged cells.")
    x_edges = [cell[0] for cell in boxes[0]]
    y_edges = [row[0][1] for row in boxes]
    values = [[read_cell(cell) for cell in row] for row in boxes]
    independent = [[[] for _ in row] for row in boxes]
    for word in positioned.findall(".//{*}word"):
        box = Rect(*(float(word.attrib[edge]) for edge in ("xMin", "yMin", "xMax", "yMax")))
        if (box & region).get_area() <= 0:
            continue
        x = (box.x0 + box.x1) / 2
        y = (box.y0 + box.y1) / 2
        i, j = bisect_right(y_edges, y) - 1, bisect_right(x_edges, x) - 1
        if i < 0 or j < 0:
            raise ExtractionError("Text crosses the outer table boundary.")
        bounds = Rect(boxes[i][j]) + (-1, -1, 1, 1)
        if not bounds.contains(box):
            raise ExtractionError(f"Text crosses a cell boundary at grid row {i + 1}, column {j + 1}.")
        independent[i][j].append(word.text or "")
    for i, row in enumerate(values):
        for j, value in enumerate(row):
            if "\ufffd" in value or value != normalized(" ".join(independent[i][j])):
                raise ExtractionError(f"Cell text differs between extractors at grid row {i + 1}, column {j + 1}.")
    return values


def ruled_tables(page):
    with redirect_stdout(sys.stderr):
        tables = page.find_tables(strategy="lines_strict").tables
    return sorted(tables, key=lambda table: (table.bbox[1], table.bbox[0]))


def automatic_spec(document):
    parts = []
    for page in document:
        for table in ruled_tables(page):
            parts.append({"page": page.number + 1, "columns": table.col_count})
    if len(parts) != 1:
        raise ExtractionError(f"Detected {len(parts)} ruled tables. Supply --spec to identify the source parts or an explicit grid.")
    if parts[0]["columns"] < 2:
        raise ExtractionError("The automatically detected table has fewer than two columns.")
    return {"parts": parts, "columns": parts[0]["columns"], "samples": []}


def source_rows(pdf, spec=None):
    try:
        import pymupdf
    except ImportError as error:
        raise ExtractionError("Install PyMuPDF in the selected Python environment.") from error
    try:
        with pymupdf.open(pdf) as document:
            if not document.is_pdf or document.needs_pass:
                raise ExtractionError("Use a readable, unlocked source PDF.")
            spec = spec or automatic_spec(document)
            positioned = positions(pdf)
            if len(positioned) != len(document):
                raise ExtractionError("PyMuPDF and Poppler disagree on the PDF page count.")
            header, rows, locations = None, [], []
            regions = defaultdict(list)
            page = None
            for part in spec["parts"]:
                page_number, table_number = part["page"], part.get("table", 1)
                location = f"PDF page {page_number}, table {table_number}"
                if page_number > len(document):
                    raise ExtractionError(f"{location}: source page is missing.")
                if page is None or page.number != page_number - 1:
                    page = document[page_number - 1]
                    read_cell = page_cell_reader(page)
                if "grid" in part:
                    x, y = part["grid"]["x"], part["grid"]["y"]
                    region = (x[0], y[0], x[-1], y[-1])
                    boxes = [[(left, top, right, bottom) for left, right in zip(x, x[1:])]
                             for top, bottom in zip(y, y[1:])]
                else:
                    tables = ruled_tables(page)
                    if table_number > len(tables):
                        raise ExtractionError(f"{location}: no ruled table found at that position. Supply a reviewed grid if the table has no rules.")
                    table = tables[table_number - 1]
                    boxes, region = [row.cells for row in table.rows], table.bbox
                try:
                    values = source_cells(page, boxes, region, positioned[page_number - 1], spec["columns"], read_cell)
                except ExtractionError as error:
                    raise ExtractionError(f"{location}: {error}") from error
                if part.get("header", True):
                    if header is None:
                        header = values[0]
                        if not any(header):
                            raise ExtractionError(f"{location}: the header has no verifiable text.")
                    elif values[0] != header:
                        raise ExtractionError(f"{location}: the repeated header differs from the first header.")
                    values = values[1:]
                elif values[0] == header:
                    raise ExtractionError(f"{location}: a header was detected where the review says there is none.")
                if not values:
                    raise ExtractionError(f"{location}: the selected part contains no data rows.")
                rows.extend(values)
                locations.extend([(page_number, table_number)] * len(values))
                regions[page_number].append(region)
            for page_number, selected in regions.items():
                findings = rendered_text_findings(pymupdf, document[page_number - 1], regions=selected)
                if findings:
                    raise ExtractionError(f"PDF page {page_number}: table text could not be verified as visible. "
                                          + " ".join(findings.values()))
    except (OSError, RuntimeError, subprocess.SubprocessError, ElementTree.ParseError, AttributeError) as error:
        raise ExtractionError(str(error)) from error
    if "rows" in spec and len(rows) != spec["rows"]:
        raise ExtractionError(f"Expected {spec['rows']} data rows, extracted {len(rows)}.")
    for sample in spec["samples"]:
        number = sample["row"]
        if (locations[number - 1] != (sample["page"], sample.get("table", 1))
                or rows[number - 1] != [normalized(cell) for cell in sample["cells"]]):
            raise ExtractionError(f"Reviewed sample row {number} does not match the extracted PDF cells and origin.")
    return [header, *rows], spec


def number(value, decimal_mark=".", group_mark=None):
    integer = r"[0-9]+"
    if group_mark is not None:
        integer = rf"(?:{integer}|[0-9]{{1,3}}(?:{re.escape(group_mark)}[0-9]{{3}})+)"
    if not isinstance(value, str) or not re.fullmatch(rf"[+−-]?{integer}(?:{re.escape(decimal_mark)}[0-9]+)?", value):
        raise ValueError("A subtotal cell or expected value is not a number in its declared convention.")
    if group_mark is not None:
        value = value.replace(group_mark, "")
    return Decimal(value.replace(decimal_mark, ".").replace("−", "-"))


def subtotal_checks(rows, spec):
    results = []
    for total in spec.get("subtotals", []):
        first, last, column = (total[key] for key in ("first_row", "last_row", "column"))
        convention = total.get("decimal_mark", "."), total.get("group_mark")
        expected = number(total["expected"])
        values = [number(row[column - 1], *convention) for row in rows[first:last + 1]]
        with localcontext() as context:
            digits = [value.as_tuple() for value in values]
            scale = max(-value.exponent for value in digits)
            whole = max(len(value.digits) + value.exponent for value in digits)
            context.prec = max(whole, 1) + scale + len(str(len(values)))
            observed = sum(values)
        if observed != expected:
            raise ValueError(f"Subtotal for rows {first}–{last}, column {column} differs from the reviewed value.")
        total_row = total.get("total_row")
        if total_row is not None and number(rows[total_row][column - 1], *convention) != observed:
            raise ValueError(f"Printed subtotal at row {total_row}, column {column} differs from the computed subtotal.")
        results.append({"first_row": first, "last_row": last, "column": column, "total_row": total_row,
                        "observed": str(observed), "expected": str(expected)})
    return results


def inline_text(node):
    kind = node["t"]
    if kind == "Str":
        return node["c"]
    if kind in {"Space", "SoftBreak", "LineBreak"}:
        return " "
    if kind in {"Plain", "Para", "Emph", "Strong", "Underline", "Strikeout", "Superscript", "Subscript"}:
        return "".join(map(inline_text, node["c"]))
    if kind == "Code":
        return node["c"][1]
    raise ValueError(f"Cannot verify a table cell containing {kind}.")


def pandoc_rows(path, width):
    source = "docx" if path.suffix.lower() == ".docx" else PANDOC_MARKDOWN
    if source == "docx":
        # Pandoc retains text from runs that Word hides from print.
        ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        with ZipFile(path) as archive:
            document = ElementTree.fromstring(archive.read("word/document.xml"))
        for run in document.iterfind(f".//{ns}tc//{ns}r"):
            hidden = run.find(f"{ns}rPr/{ns}vanish")
            if (hidden is not None and hidden.get(ns + "val", "true").lower() not in ("0", "false", "off")
                    and any((node.text or "").strip() for node in run.findall(ns + "t"))):
                raise ValueError("A DOCX table cell contains explicitly hidden text.")
    if source == PANDOC_MARKDOWN:
        lines = [line.strip() for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
        if any(not line.startswith("|") or not line.endswith("|")
               or len(re.findall(r"(?<!\\)(?:\\\\)*\|", line)) != width + 1 for line in lines):
            raise ValueError("Markdown must contain one pipe table with an explicit cell for every column.")
    ast = json.loads(command("pandoc", "-f", source, "-t", "json", str(path.resolve())))
    tables = [block for block in ast["blocks"] if block["t"] == "Table"]
    if len(tables) != 1:
        raise ValueError("The export must contain one editable table.")
    _, _, specs, head, bodies, foot = tables[0]["c"]
    if len(specs) != width:
        raise ValueError(f"Expected {width} columns in the editable table, found {len(specs)}.")
    groups = [head[1], *(rows for body in bodies for rows in body[2:4]), foot[1]]
    result = []
    for group in groups:
        for _, cells in group:
            if len(cells) != width or any(cell[2:4] != [1, 1] for cell in cells):
                raise ValueError("The editable table has missing or merged cells.")
            result.append([normalized(" ".join(map(inline_text, cell[4]))) for cell in cells])
    return result


def read_workbook(path, height, width):
    try:
        from openpyxl import load_workbook
    except ImportError as error:
        raise ValueError("Install openpyxl in the selected Python environment for XLSX.") from error
    book = load_workbook(path, data_only=False, keep_links=False)
    try:
        if len(book.sheetnames) != 1:
            raise ValueError("An XLSX table export must contain one visible worksheet.")
        sheet = book.active
        if sheet.sheet_state != "visible" or sheet.merged_cells.ranges:
            raise ValueError("The XLSX worksheet is hidden or contains merged cells.")
        if any(row.hidden and 1 <= row.index <= height for row in sheet.row_dimensions.values()):
            raise ValueError("The verified XLSX grid contains hidden rows.")
        if any(col.hidden and col.min <= width and col.max >= 1 for col in sheet.column_dimensions.values()):
            raise ValueError("The verified XLSX grid contains hidden columns.")
        if (sheet.max_row, sheet.max_column) != (height, width):
            raise ValueError(f"XLSX grid has {sheet.max_row} rows by {sheet.max_column} columns, expected {height} by {width}.")
        result = []
        for row in sheet.iter_rows():
            if any(cell.value is not None and cell.data_type != "s" for cell in row):
                raise ValueError("XLSX cells must preserve source values as text, including numbers and formula-like text.")
            result.append([cell.value if cell.value is not None else "" for cell in row])
        return result
    finally:
        book.close()


def verify_candidate(path, rows, spec):
    suffix = path.suffix.lower()
    height, width = len(rows), spec["columns"]
    if suffix == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as stream:
            actual = list(csv.reader(stream, strict=True))
    elif suffix == ".xlsx":
        actual = read_workbook(path, height, width)
    elif suffix in FORMATS:
        actual = pandoc_rows(path, width)
    else:
        raise ValueError("Use CSV, Markdown (.md or .markdown), DOCX, or XLSX.")
    if len(actual) != height:
        raise ValueError(f"Expected {height} rows including the header, found {len(actual)}.")
    for row_number, (source, output) in enumerate(zip(rows, actual)):
        label = f"Data row {row_number}" if row_number else "The header"
        if len(output) != width:
            raise ValueError(f"{label} has {len(output)} columns, expected {width}.")
        for col_number, (expected, observed) in enumerate(zip(source, output), 1):
            if observed != expected:
                raise ValueError(f"{label}, column {col_number} differs from the PDF.")
    return {"status": "pass", "assessment": "reviewed-samples" if spec["samples"] else "machine-checked",
            "rows": height - 1, "columns": width,
            "verified_cells": height * width, "subtotals": subtotal_checks(actual, spec),
            "samples": [{"page": sample["page"], "table": sample.get("table", 1), "row": sample["row"]}
                        for sample in spec["samples"]]}


def emit_error(error):
    inconclusive = isinstance(error, ExtractionError)
    print(json.dumps({"status": "inconclusive" if inconclusive else "fail", "reason": str(error)}))
    return 2 if inconclusive else 1


INPUT_ERRORS = (ValueError, OSError, TypeError, KeyError, AttributeError, IndexError, csv.Error,
                BadZipFile, ElementTree.ParseError, subprocess.SubprocessError)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("export", type=Path)
    parser.add_argument("--spec", type=Path, help="reviewed JSON for ambiguous or multi-part tables")
    args = parser.parse_args()
    try:
        review_hash = digest(args.spec) if args.spec else None
        spec = reviewed_spec(args.spec) if args.spec else None
        source_hash, export_hash = digest(args.pdf), digest(args.export)
        rows, spec = source_rows(args.pdf, spec)
        result = verify_candidate(args.export, rows, spec)
        if source_hash != digest(args.pdf) or export_hash != digest(args.export):
            raise ValueError("The source PDF or export changed during verification.")
        if args.spec:
            if review_hash != digest(args.spec):
                raise ValueError("The review file changed during verification.")
            result["review_sha256"] = review_hash
        print(json.dumps({**result, "source_sha256": source_hash, "export_sha256": export_hash}))
    except INPUT_ERRORS as error:
        return emit_error(error)
    return 0


if __name__ == "__main__":
    sys.exit(main())
