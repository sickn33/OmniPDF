"""Check publication fidelity on independent edits to a 30-row, 12-column ledger."""
import argparse
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from source_fidelity import source_checks
from typeset import ast_nodes, meta_text
from tool_runtime import executable_path

COLS = ["Region", "Q1", "Q2", "Q3", "Q4", "H1", "H2", "FY", "Plan", "Var", "Share", "Closing balance"]
def rows(n=30):
    out = []
    for i in range(1, n + 1):
        vals = [f"Region {i:02d}"] + [str(100 + i * k) for k in range(1, 10)] + [f"{(i * 7) % 23}.{i % 10}%", f"{1000 + i * 37:,}.{i % 100:02d}"]
        out.append(vals)
    return out

PROSE = ("The quarterly ledger below lists every region with its closing balance. "
         "Each balance in the last column must survive typesetting exactly as written in the source.")

def md(table_rows, cols=COLS, extra=""):
    head = "| " + " | ".join(cols) + " |\n|" + "|".join(["---"] + ["---:"] * (len(cols) - 1)) + "|\n"
    body = "".join("| " + " | ".join(r) + " |\n" for r in table_rows)
    return f"---\ntitle: Regional ledger\n---\n\n# Ledger\n\n{PROSE}\n\n{head}{body}\n# Closing note\n\nThe closing note confirms that the ledger was reconciled against the general ledger.{extra}\n"

base = rows()
variants = {
    "V0-identical": md(base),
    "V1-row17-deleted": md(base[:16] + base[17:]),
    "V2-row9-lastcol-changed": md([r if i != 8 else r[:-1] + ["1,334.09"] for i, r in enumerate(base)]),
    "V3-lastcol-dropped": md([r[:-1] for r in base], COLS[:-1]),
    "V4-row17-duplicated": md(base[:17] + [base[16]] + base[17:]),
    "V5-rows17-18-swapped": md(base[:16] + [base[17], base[16]] + base[18:]),
    "V6-extra-final-row": md(base + [["Region 99"] + ["1"] * 9 + ["0.0%", "9,999.99"]]),
    "V7-lastrow-deleted": md(base[:-1]),
    "V8-lastcol-blank-row9": md([r if i != 8 else r[:-1] + [""] for i, r in enumerate(base)]),
}

CODES = [None, "table-row-missing", "table-cell-mismatch", "table-column-missing",
         "table-row-duplicated", "table-row-order", "table-row-extra", "table-row-missing", "table-cell-mismatch"]


def manuscript_ast(path):
    return json.loads(subprocess.check_output([executable_path("pandoc"), "-f", "markdown+smart", "-t", "json", path],
                                              timeout=30))


def compare(pdf, ast, key_column=None):
    import pymupdf

    layout = subprocess.check_output([executable_path("pdftotext"), "-layout", pdf, "-"], encoding="utf-8", timeout=30)
    structure = subprocess.check_output([executable_path("pdfinfo"), "-enc", "UTF-8", "-struct-text", pdf],
                                        encoding="utf-8", stderr=subprocess.DEVNULL, timeout=30)
    with pymupdf.open(pdf) as doc:
        return source_checks(doc, ast, ast_nodes, meta_text, layout, structure_text=structure, key_column=key_column)


def render(manuscript, pdf):
    subprocess.run([sys.executable, ROOT / "scripts/typeset.py", manuscript, pdf, "--engine", "typst"],
                   check=True, capture_output=True, timeout=90)


def check(folder, source_ast, name, markdown, code):
    manuscript = folder / (name + ".md")
    manuscript.write_text(markdown, encoding="utf-8")
    pdf = manuscript.with_suffix(".pdf")
    render(manuscript, pdf)
    report = compare(pdf, source_ast, key_column=2)
    findings = report["findings"]
    if code is None:
        table = report["tables"][0]
        if (findings or table["rows_expected"] != 31 or table["rows_observed"] != 31 or table["rows_verified"] != 31
                or table["columns_expected"] != 12 or table["columns_observed"] != 12
                or table["key_column"]["column"] != 2 or not table["key_column"]["sha256_match"]
                or table["last_column"]["expected_nonempty"] != 30 or not table["last_column"]["sha256_match"]
                or table["last_column"]["expected_sum"] != "47209.65"):
            raise ValueError(f"Clean ledger failed: {findings}")
    elif report["status"] != "fail" or [item["code"] for item in findings] != [code]:
        raise ValueError(f"Expected {code}, found {findings}")


def rendered_visibility(folder, *, crop):
    import pymupdf

    intact = folder / "V0-identical.pdf"
    damaged = folder / ("cropped.pdf" if crop else "masked.pdf")
    with pymupdf.open(intact) as document:
        page, header = next((p, boxes[0]) for p in document if (boxes := p.search_for("Closing balance")))
        if crop:
            page.set_cropbox(pymupdf.Rect(0, 0, header.x0 - 2, page.rect.height))
        else:
            page.draw_rect(pymupdf.Rect(header.x0 - 2, header.y0 - 4, page.rect.width, page.rect.height - 65),
                           color=None, fill=(1, 1, 1), overlay=True)
        document.save(damaged)
    command = [sys.executable, ROOT / "scripts/check_layout.py", damaged, "--strict", "--json"]
    check = subprocess.run(command, capture_output=True, text=True, timeout=90)
    findings = json.loads(check.stdout)["findings"]
    expected = ({"text-outside-page", "text-low-contrast"} if crop else
                {"text-obscured", "text-invisible-on-dark-background", "text-low-contrast"})
    if check.returncode != 1 or not any(f["code"] in expected for f in findings):
        raise ValueError(f"Strict layout accepted damaged final-column paint: {findings}")
    return "Strict layout blocks unreadable final-column values"


def structural_proof(folder):
    import pymupdf

    src = folder / "structure.md"
    src.write_text("| Metric | Value |\n|--|--|\n| North | 42 |\n| South | 51 |\n", encoding="utf-8")
    ast = manuscript_ast(src)
    for ruled in (False, True):
        path = folder / f"structural-{ruled}.pdf"
        with pymupdf.open() as document:
            page = document.new_page()
            for i, (metric, value) in enumerate((("Metric", "Value"), ("North", "42"), ("South", "51"))):
                page.insert_text((84, 105 + i * 20), metric, fontname="cour")
                page.insert_text((165, 105 + i * 20), value, fontname="cour")
            if ruled:
                for x in (80, 160, 240):
                    page.draw_line((x, 90), (x, 150))
                for y in (90, 110, 130, 150):
                    page.draw_line((80, y), (240, y))
            document.save(path)
        report = compare(path, ast)
        if ruled:
            if report["status"] != "pass" or not report["tables"][0]["extractor"].startswith("find_tables:"):
                raise ValueError(report)
        elif report["status"] != "fail" or not any(f["code"] == "table-structure-missing" for f in report["findings"]):
            raise ValueError(report)
    return "Ruled structure passed, a monospaced facsimile failed"


def link_occurrences(folder):
    import pymupdf

    src = folder / "links.md"
    intact, damaged = src.with_suffix(".pdf"), folder / "link-removed.pdf"
    src.write_text("# References\n\nRead the [first report](https://example.com/a) and the "
                   "[second report](https://example.com/a) before comparing the two source descriptions.\n", encoding="utf-8")
    render(src, intact)
    ast = manuscript_ast(src)
    correct = compare(intact, ast)
    if correct["checked"].get("external link destinations") != 2 or correct["findings"]:
        raise ValueError(correct)
    with pymupdf.open(intact) as document:
        page = document[0]
        label = page.search_for("second report")[0]
        links = [link for link in page.get_links() if link["from"].intersects(label)]
        if len(links) != 1:
            raise ValueError(links)
        page.delete_link(links[0])
        document.save(damaged)
    result = compare(damaged, ast)
    if (result["status"] != "fail" or result["checked"].get("external link destinations") != 1
            or not any(f["code"] == "external-link-label-unverified" and f["label"] == "second report"
                       for f in result["findings"])):
        raise ValueError(result)
    return "Each occurrence of a shared URL needs an annotation on its label"


def complex_cell(folder):
    src = folder / "complex.md"
    src.write_text("| Metric | Equation | Value |\n|--|--|--|\n| North | $x^2$ | 42 |\n| South | none | 51 |\n",
                   encoding="utf-8")
    ast = manuscript_ast(src)
    intact = src.with_suffix(".pdf")
    render(src, intact)
    report = compare(intact, ast)
    summary = report["tables"][0]
    if (report["status"] != "partial" or report["manual_review"].get("complex table cells") != 1
            or summary["rows_partially_verified"] != 1 or summary["rows_verified"] != 2
            or not summary["last_column"]["sha256_match"]):
        raise ValueError(report)
    altered = folder / "complex-altered.md"
    altered.write_text(src.read_text(encoding="utf-8").replace("42", "64"), encoding="utf-8")
    candidate = altered.with_suffix(".pdf")
    render(altered, candidate)
    report = compare(candidate, ast)
    if report["status"] != "fail" or [f["code"] for f in report["findings"]] != ["table-cell-mismatch"]:
        raise ValueError(report)
    return "A math cell requires review while simple cells in the same row stay checked"


def midword_advisory(folder):
    import pymupdf

    src = folder / "wrapping.md"
    src.write_text("| Metric | Value |\n|--|--|\n| North | Experimental |\n| South | Revised |\n",
                   encoding="utf-8")
    pdf = src.with_suffix(".pdf")
    with pymupdf.open() as document:
        page = document.new_page()
        for x in (80, 160, 240):
            page.draw_line((x, 90), (x, 170))
        for y in (90, 110, 150, 170):
            page.draw_line((80, y), (240, y))
        for x, y, value in ((84, 105, "Metric"), (165, 105, "Value"), (84, 125, "North"),
                            (165, 125, "Experi"), (165, 138, "mental"), (84, 165, "South"), (165, 165, "Revised")):
            page.insert_text((x, y), value, fontsize=11)
        document.save(pdf)
    report = compare(pdf, manuscript_ast(src))
    if (report["status"] != "pass" or report["tables"][0]["rows_verified"] != 3
            or not any(f["code"] == "table-cell-wrapped-midword" and f["column"] == 2 for f in report["advisories"])):
        raise ValueError(report)
    return "A verified word split without a hyphen is reported as a legibility advisory"


def write_csv(path, table_rows, cols=COLS, bom=False):
    with path.open("w", encoding="utf-8-sig" if bom else "utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(cols)
        writer.writerows(table_rows)


def render_publication(source, pdf, csv_paths, key_column=None, allow_blank=()):
    command = [sys.executable, ROOT / "scripts/typeset.py", source, pdf, "--engine", "typst",
               "--quality", "publication"]
    for csv_path in csv_paths:
        command.extend(("--table-csv", csv_path))
    if key_column is not None:
        command.extend(("--key-column", str(key_column)))
    for page in allow_blank:
        command.extend(("--allow-blank", str(page)))
    result = subprocess.run(command, capture_output=True, text=True, timeout=90)
    qa = json.loads(pdf.with_suffix(".qa.json").read_text(encoding="utf-8"))
    return result.returncode, qa


def csv_identical(folder, csv_path):
    src = folder / "csv-identical.md"
    src.write_text(md(base), encoding="utf-8")
    pdf = src.with_suffix(".pdf")
    code, qa = render_publication(src, pdf, [csv_path], key_column=2, allow_blank=(1, 3))
    anchors = qa["checks"]["source_anchors"]
    table = anchors["tables"][0]
    if (code != 0 or qa["status"] != "ready-for-visual-review" or anchors["status"] != "partial"
            or anchors["findings"] or table["rows_expected"] != 31 or table["rows_observed"] != 31
            or table["rows_verified"] != 31 or table["rows_partially_verified"] != 0
            or table["columns_expected"] != 12 or table["columns_observed"] != 12
            or table["key_column"]["column"] != 2 or not table["key_column"]["sha256_match"]
            or table["last_column"]["expected_nonempty"] != 30 or not table["last_column"]["sha256_match"]
            or table["last_column"]["expected_sum"] != "47209.65"):
        raise ValueError(f"Clean CSV publication check failed: {qa}")
    return "Identical UTF-8 BOM CSV and PDF pass publication checks"


def csv_native_typst(folder, csv_path):
    src = folder / "csv-native.typ"
    header = ", ".join(f"[{col}]" for col in COLS)
    cells = ", ".join(f"[{val}]" for row in base for val in row)
    src.write_text(
        f'#set page(paper: "a4", flipped: true, margin: 25mm)\n'
        f'#set text(font: "Source Serif 4", size: 8pt)\n'
        f'= Regional ledger\n\n'
        f'#table(columns: {len(COLS)}, table.header({header}), {cells})\n',
        encoding="utf-8",
    )
    pdf = src.with_suffix(".pdf")
    code, qa = render_publication(src, pdf, [csv_path], key_column=2, allow_blank=(2,))
    anchors = qa["checks"]["source_anchors"]
    table = anchors["tables"][0]
    if (code != 0 or qa["status"] != "ready-for-visual-review" or anchors["status"] != "partial"
            or anchors["findings"] or table["rows_expected"] != 31 or table["rows_observed"] != 31
            or table["rows_verified"] != 31 or table["columns_expected"] != 12
            or table["columns_observed"] != 12 or table["key_column"]["column"] != 2
            or table["last_column"]["expected_sum"] != "47209.65"):
        raise ValueError(f"Native Typst CSV publication check failed: {qa}")
    return "Native Typst without Markdown verifies CSV-backed table and flags non-table content"


LEDGER_PROSE = ("The ledger below records the two approved amounts for the current quarter "
                "and repeats the closing note at the end of the page.")

def small_table(rows):
    return "| ID | Amount |\n|---|---:|\n" + "".join(f"| {key} | {value} |\n" for key, value in rows)

SINGLE = small_table([("A", "100"), ("B", "200")])
SECOND = small_table([("C", "900"), ("D", "950")])


def inventory_markdown(*tables):
    return (f"---\ntitle: Ledger\n---\n\n# Ledger\n\n{LEDGER_PROSE}\n\n"
            + "\n".join(tables) + "\n# Closing note\n\nThe closing note confirms the reconciliation.\n")


def table_inventory_cases(folder):
    """A whole table added or duplicated must not disappear from the verdict."""
    manifest = folder / "inventory-source.md"
    manifest.write_text(inventory_markdown(SINGLE), encoding="utf-8")
    source_ast = manuscript_ast(manifest)
    cases = {
        "inventory-identical": (SINGLE, [], "matched"),
        "inventory-duplicated": (SINGLE + "\n" + SINGLE, ["table-duplicated"], "unmatched-observed"),
        "inventory-second-table": (SINGLE + "\n" + SECOND, ["table-extra"], "unmatched-observed"),
    }
    for name, (body, codes, pairing) in cases.items():
        manuscript = folder / f"{name}.md"
        manuscript.write_text(inventory_markdown(body), encoding="utf-8")
        pdf = manuscript.with_suffix(".pdf")
        render(manuscript, pdf)
        report = compare(pdf, source_ast)
        findings = report["findings"]
        inventory = report.get("table_inventory")
        if [item["code"] for item in findings] != codes:
            raise ValueError(f"{name}: expected {codes}, found {findings}")
        if report["status"] != ("fail" if codes else "partial"):
            raise ValueError(f"{name}: unexpected status {report['status']}")
        if inventory != {"expected": 1, "observed": 2 if codes else 1, "compared": 1,
                         "missing": 0, "unmatched": 1 if codes else 0, "unverified": 0}:
            raise ValueError(f"{name}: unexpected inventory {inventory}")
        if report["tables"][0]["pairing"] != "matched":
            raise ValueError(f"{name}: the source table should stay matched: {report['tables']}")
        if codes and report["tables"][1]["pairing"] != pairing:
            raise ValueError(f"{name}: the extra table should stay reported: {report['tables']}")
        if codes:
            extra = findings[0]
            if extra.get("columns_observed") != 2 or extra.get("rows_observed") != 3:
                raise ValueError(f"{name}: the extra table needs its shape: {extra}")
    return "Added and duplicated tables are reported with their shape and inventory counts"


def draw_grid(page, top, rows):
    for x in (80, 160, 240):
        page.draw_line((x, top), (x, top + 20 * len(rows)))
    for index in range(len(rows) + 1):
        y = top + index * 20
        page.draw_line((80, y), (240, y))
    for index, row in enumerate(rows):
        for column, value in enumerate(row):
            page.insert_text((84 + column * 80, top + 15 + index * 20), value)


def partially_tagged_tables(folder):
    import pymupdf

    source = folder / "mixed-tables.md"
    source.write_text(SINGLE, encoding="utf-8")
    ast = manuscript_ast(source)
    typst = folder / "mixed-tables.typ"
    typst.write_text('#table(columns: 2, table.header([ID], [Amount]), [A], [100], [B], [200])')
    original = typst.with_suffix(".pdf")
    subprocess.run([executable_path("typst"), "compile", typst, original], check=True, timeout=30)
    for same_page in (True, False):
        output = folder / f"mixed-{same_page}.pdf"
        with pymupdf.open(original) as doc:
            page = doc[0] if same_page else doc.new_page()
            draw_grid(page, 400, [("City", "Count"), ("Rome", "3")])
            doc.save(output)
        report = compare(output, ast)
        if ([f["code"] for f in report["findings"]] != ["table-extra"]
                or report["tables"][0]["extractor"] != "tagged"
                or report["tables"][1]["page"] != (1 if same_page else 2)):
            raise ValueError(report)
    return "Extra ruled table detected beside a tagged table and on a separate page"


def adjacent_geometric_tables(folder):
    import pymupdf

    source = folder / "adjacent.md"
    source.write_text(SINGLE + "\nBetween tables.\n\n" + SECOND, encoding="utf-8")
    path = source.with_suffix(".pdf")
    with pymupdf.open() as doc:
        for body in ([("A", "100")], [("B", "200")], [("C", "900"), ("D", "950")]):
            draw_grid(doc.new_page(), 90, [("ID", "Amount"), *body])
        doc.save(path)
    report = compare(path, manuscript_ast(source))
    if [t["rows_verified"] for t in report["tables"]] != [3, 3] or any(
            f["code"].startswith("table-") for f in report["findings"]):
        raise ValueError(report)
    return "Repeated header joined across a page break and distinct second table preserved"


def csv_outside_inventory(folder, csv_path):
    """A partial CSV inventory reports untouched tables without failing the build."""
    src = folder / "csv-partial.typ"
    rows = ", ".join(f"[{value}]" for row in base for value in row)
    header = ", ".join(f"[{col}]" for col in COLS)
    src.write_text(
        f'#set page(paper: "a4", flipped: true, margin: 25mm)\n'
        f'#set text(font: "Source Serif 4", size: 8pt)\n'
        f'= Regional ledger\n\n'
        f'#table(columns: {len(COLS)}, table.header({header}), {rows})\n\n'
        f'#table(columns: 2, [Extra], [Value], [Note], [1])\n',
        encoding="utf-8",
    )
    pdf = src.with_suffix(".pdf")
    code, qa = render_publication(src, pdf, [csv_path], key_column=2)
    anchors = qa["checks"]["source_anchors"]
    if (code != 0 or qa["status"] != "ready-for-visual-review" or anchors["status"] != "partial"
            or anchors["findings"] or anchors["tables"][0]["rows_verified"] != 31):
        raise ValueError(f"Partial CSV inventory should still verify the covered table: {anchors}")
    if [item["code"] for item in anchors["advisories"]] != ["table-outside-source-inventory"]:
        raise ValueError(f"Expected one advisory for the uncovered table: {anchors['advisories']}")
    if anchors["table_inventory"] != {"expected": 1, "observed": 2, "compared": 1,
                                      "missing": 0, "unmatched": 1, "unverified": 1}:
        raise ValueError(f"Unexpected partial inventory counts: {anchors['table_inventory']}")
    return "A table outside a partial CSV inventory is advisory, not a silent pass"


def csv_mismatch_case(folder, name, markdown, csv_path, expected_code, expected_counts):
    src = folder / f"{name}.md"
    src.write_text(markdown, encoding="utf-8")
    pdf = src.with_suffix(".pdf")
    code, qa = render_publication(src, pdf, [csv_path], key_column=2)
    anchors = qa["checks"]["source_anchors"]
    findings = anchors["findings"]
    table = anchors["tables"][0]
    if (code == 0 or qa["status"] != "checks-failed" or anchors["status"] != "fail"
            or [item["code"] for item in findings] != [expected_code]
            or any(table[k] != v for k, v in expected_counts.items())):
        raise ValueError(f"{name}: expected {expected_code} with {expected_counts}, got {anchors}")
    if expected_code == "table-cell-mismatch" and findings[0].get("columns") != [12]:
        raise ValueError(f"{name}: expected mismatch on column 12, got {findings}")
    return expected_code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    missing = [exe for exe in ("typst", "pandoc", "pdftotext", "pdfinfo") if not executable_path(exe)]
    results = []
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        source = folder / "ledger.md"
        source.write_text(md(base), encoding="utf-8")
        full_csv = folder / "ledger.csv"
        narrow_csv = folder / "ledger-narrow.csv"
        write_csv(full_csv, base, bom=True)
        write_csv(narrow_csv, [r[:-1] for r in base], COLS[:-1])
        ast = manuscript_ast(source) if not missing else {}
        for (name, markdown), code in zip(variants.items(), CODES):
            try:
                if missing:
                    raise ModuleNotFoundError(", ".join(missing))
                check(folder, ast, name, markdown, code)
                status, detail = "pass", code or "Intact ledger"
            except ModuleNotFoundError as error:
                status, detail = "skip", str(error)
            except Exception as error:
                status, detail = "fail", str(error)
            results.append(dict(name=name, status=status, detail=detail))
        for name, run in (
            ("V9-masked-last-column", lambda: rendered_visibility(folder, crop=False)),
            ("V10-cropped-last-column", lambda: rendered_visibility(folder, crop=True)),
            ("table inventory of added tables", lambda: table_inventory_cases(folder)),
            ("partially tagged tables", lambda: partially_tagged_tables(folder)),
            ("adjacent geometric tables", lambda: adjacent_geometric_tables(folder)),
            ("table structural proof", lambda: structural_proof(folder)),
            ("partially verified table", lambda: complex_cell(folder)),
            ("distinct link annotations", lambda: link_occurrences(folder)),
            ("unmarked wrap within a word", lambda: midword_advisory(folder)),
            ("CSV0-identical", lambda: csv_identical(folder, full_csv)),
            ("CSV-native-typst", lambda: csv_native_typst(folder, full_csv)),
            ("CSV-partial-inventory", lambda: csv_outside_inventory(folder, full_csv)),
            ("CSV1-row17-deleted", lambda: csv_mismatch_case(
                folder, "CSV1-row17-deleted", variants["V1-row17-deleted"], full_csv,
                "table-row-missing", {"rows_expected": 31, "rows_observed": 30, "rows_verified": 30})),
            ("CSV2-row9-lastcol-changed", lambda: csv_mismatch_case(
                folder, "CSV2-row9-lastcol-changed", variants["V2-row9-lastcol-changed"], full_csv,
                "table-cell-mismatch", {"rows_expected": 31, "rows_observed": 31, "rows_verified": 30})),
            ("CSV3-row17-duplicated", lambda: csv_mismatch_case(
                folder, "CSV3-row17-duplicated", variants["V4-row17-duplicated"], full_csv,
                "table-row-duplicated", {"rows_expected": 31, "rows_observed": 32, "rows_verified": 31})),
            ("CSV4-rows17-18-swapped", lambda: csv_mismatch_case(
                folder, "CSV4-rows17-18-swapped", variants["V5-rows17-18-swapped"], full_csv,
                "table-row-order", {"rows_expected": 31, "rows_observed": 31, "rows_verified": 30})),
            ("CSV5-column-missing", lambda: csv_mismatch_case(
                folder, "CSV5-column-missing", variants["V3-lastcol-dropped"], full_csv,
                "table-column-missing", {"columns_expected": 12, "columns_observed": 11})),
            ("CSV6-column-extra", lambda: csv_mismatch_case(
                folder, "CSV6-column-extra", variants["V0-identical"], narrow_csv,
                "table-column-extra", {"columns_expected": 11, "columns_observed": 12})),
        ):
            try:
                if missing:
                    raise ModuleNotFoundError(", ".join(missing))
                status, detail = "pass", run()
            except ModuleNotFoundError as error:
                status, detail = "skip", str(error)
            except Exception as error:
                status, detail = "fail", str(error)
            results.append(dict(name=name, status=status, detail=detail))
    print(json.dumps(results, indent=2) if args.json else "\n".join(f"{r['status']} {r['name']} {r['detail']}" for r in results))
    return 1 if any(r["status"] == "fail" for r in results) else 2 if any(r["status"] == "skip" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
