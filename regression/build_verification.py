"""Build the release verification bundle: suite evidence and inspectable examples.

Every example is produced by the shipped scripts at build time and then re-read
here, so the bundle cannot present a demonstration that the current code no
longer reproduces.
"""

if not __debug__:
    raise SystemExit("Build the verification bundle without -O or PYTHONOPTIMIZE.")

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from zipfile import BadZipFile, ZIP_STORED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from tool_runtime import executable_path, probe_version

COLUMNS = ["Activity", "Approved", "Quarter"]
ROWS = [["Records conversion", "77,001", "Q1"],
        ["Help desk", "12,300", "Q1"],
        ["Print supplies", "4,850", "Q2"]]
PROSE = ("The ledger below records the approved amounts for the current quarter. "
         "Each amount must survive typesetting exactly as written in the source.")
CLOSING = "The closing note confirms the reconciliation against the general ledger."


def ledger_markdown(extra_table=""):
    head = "| " + " | ".join(COLUMNS) + " |\n|" + "|".join(["---", "---:", "---"]) + "|\n"
    body = "".join("| " + " | ".join(row) + " |\n" for row in ROWS)
    return (f"---\ntitle: Ledger note\n---\n\n# Ledger note\n\n{PROSE}\n\n{head}{body}\n"
            f"{extra_table}\n# Closing note\n\n{CLOSING}\n")


def ledger_csv(change=None):
    lines = [",".join(COLUMNS)]
    for row in ROWS:
        cells = list(row)
        if change and cells[0] == change[0]:
            cells[change[1]] = change[2]
        lines.append(",".join(f'"{cell}"' if "," in cell else cell for cell in cells))
    return "\n".join(lines) + "\n"


def run(command, *, status=0, cwd=None):
    line = [str(part) for part in command]
    result = subprocess.run(line, capture_output=True, encoding="utf-8", errors="replace", timeout=300, cwd=cwd)
    if status is not None and result.returncode != status:
        detail = (result.stderr or result.stdout or "").strip()[-800:]
        raise ValueError(f"{Path(str(line[0])).name} exited with {result.returncode}, expected {status}. {detail}")
    return result


def typeset(python, source, pdf, *options, status=0):
    result = run([python, ROOT / "scripts" / "typeset.py", source, pdf, *options], status=status)
    return result


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def codes(items):
    return [item["code"] for item in items]


def copy_tree_files(source, destination, pattern="*"):
    destination.mkdir(parents=True, exist_ok=True)
    copied = []
    for item in sorted(Path(source).glob(pattern)):
        if item.is_file():
            shutil.copyfile(item, destination / item.name)
            copied.append(item.name)
    return copied


def tables_verified(python, folder):
    """A CSV-backed table passes the publication checks with its rows accounted for."""
    folder.mkdir(parents=True)
    source, table = folder / "ledger.md", folder / "ledger.csv"
    source.write_text(ledger_markdown(), encoding="utf-8")
    table.write_text(ledger_csv(), encoding="utf-8")
    pdf = folder / "ledger.pdf"
    typeset(python, source, pdf, "--quality", "publication", "--table-csv", table, "--key-column", "1")
    report = read_json(pdf.with_suffix(".qa.json"))
    anchors = report["checks"]["source_anchors"]
    summary = anchors["tables"][0]
    if report["status"] != "ready-for-visual-review" or anchors["findings"]:
        raise ValueError(f"tables-verified: expected a clean verified table, found {anchors['findings']}")
    if summary["rows_verified"] != summary["rows_expected"] or summary["columns_expected"] != len(COLUMNS):
        raise ValueError(f"tables-verified: unexpected table summary {summary}")
    if anchors["table_inventory"] != {"expected": 1, "observed": 1, "compared": 1,
                                      "missing": 0, "unmatched": 0, "unverified": 0}:
        raise ValueError(f"tables-verified: unexpected inventory {anchors['table_inventory']}")
    copy_tree_files(pdf.with_suffix(".qa-pages"), folder / "previews", "*.png")
    return {
        "title": "A CSV-backed table that passes publication checks",
        "shows": f"{len(ROWS)} rows and {len(COLUMNS)} columns verified against `ledger.csv`, "
                 "with the ledger inventory at expected 1, observed 1.",
        "inspect": "`ledger.qa.json` → `checks.source_anchors.tables[0]` and `table_inventory`.",
        "reproduce": "python3 scripts/typeset.py ledger.md ledger.pdf --quality publication "
                     "--table-csv ledger.csv --key-column 1",
    }


def tables_cell_changed(python, folder):
    """One altered amount blocks publication and leaves the rejected candidate inspectable."""
    folder.mkdir(parents=True)
    source, table = folder / "ledger.md", folder / "ledger-changed.csv"
    source.write_text(ledger_markdown(), encoding="utf-8")
    table.write_text(ledger_csv(change=("Help desk", 1, "13,200")), encoding="utf-8")
    pdf, work = folder / "ledger.pdf", folder / "work"
    typeset(python, source, pdf, "--quality", "publication", "--table-csv", table,
            "--key-column", "1", "--keep-work", work, status=1)
    report = read_json(pdf.with_suffix(".qa.json"))
    anchors = report["checks"]["source_anchors"]
    if report["status"] != "checks-failed" or codes(anchors["findings"]) != ["table-cell-mismatch"]:
        raise ValueError(f"tables-cell-changed: expected one cell finding, found {anchors['findings']}")
    if pdf.exists():
        raise ValueError("tables-cell-changed: the PDF was published despite a failing check")
    rejected = folder / "rejected"
    rejected.mkdir()
    candidates = sorted(work.glob("*.pdf"))
    if len(candidates) != 1:
        raise ValueError(f"tables-cell-changed: expected one retained candidate, found {candidates}")
    shutil.copyfile(candidates[0], rejected / "candidate.pdf")
    shutil.rmtree(work)
    finding = anchors["findings"][0]
    columns = ", ".join(str(item) for item in finding.get("columns") or [])
    return {
        "title": "A changed amount that stops publication",
        "shows": f"`table-cell-mismatch` in column {columns} of row {finding.get('row')}, "
                 f"expected `{finding['expected'][1]}`, observed `{finding['observed'][1]}`; "
                 "the PDF is withheld and the rejected candidate is kept for inspection.",
        "inspect": "`ledger.qa.json` → `checks.source_anchors.findings`; `rejected/candidate.pdf`.",
        "reproduce": "python3 scripts/typeset.py ledger.md ledger.pdf --quality publication "
                     "--table-csv ledger-changed.csv --key-column 1 --keep-work work",
    }


def tables_added(python, folder):
    """A whole table added in the PDF is reported, because the Markdown inventory is complete."""
    folder.mkdir(parents=True)
    added = "\n| Supplier | Terms |\n|---|---:|\n| Cartwright | 30 days |\n| Nakamura | 45 days |\n"
    source = folder / "ledger.md"
    source.write_text(ledger_markdown(), encoding="utf-8")
    altered = folder / "ledger-added.md"
    altered.write_text(ledger_markdown(added), encoding="utf-8")
    pdf = folder / "ledger-added.pdf"
    typeset(python, altered, pdf)
    comparison = compare(pdf, source)
    if codes(comparison["findings"]) != ["table-extra"]:
        raise ValueError(f"tables-added: expected one added table, found {comparison['findings']}")
    if comparison["table_inventory"] != {"expected": 1, "observed": 2, "compared": 1,
                                         "missing": 0, "unmatched": 1, "unverified": 0}:
        raise ValueError(f"tables-added: unexpected inventory {comparison['table_inventory']}")
    (folder / "comparison.json").write_text(json.dumps(comparison, indent=2, ensure_ascii=False) + "\n",
                                            encoding="utf-8")
    return {
        "title": "A table added to the PDF against a complete Markdown inventory",
        "shows": "`table-extra` for the whole added table, with its shape, plus "
                 "expected 1, observed 2, compared 1, unmatched 1.",
        "inspect": "`comparison.json` → `findings` and `table_inventory`.",
        "reproduce": "python3 scripts/typeset.py ledger-added.md ledger-added.pdf, then compare the result "
                     "with `ledger.md`: `source_fidelity.source_checks(document, inventory, nodes, "
                     "inline_text, layout_text, key_column=1)`",
    }


def links_unicode(python, folder):
    """A non-ASCII address matches the percent-encoded form the engine writes."""
    folder.mkdir(parents=True)
    source = folder / "addresses.html"
    source.write_text(
        """<!doctype html>
<html lang="it"><head><meta charset="utf-8"><title>Indirizzi</title>
<body><main>
<h1>Indirizzi</h1>
<p>Il paragrafo spiega come richiedere una copia autentica del registro firmato all'ufficio competente.</p>
<p>Leggi la <a href="https://example.com/caffè">pagina caffè</a> prima di presentare la richiesta.</p>
<p>La <a href="https://example.com/citt%C3%A0">pagina città</a> elenca invece gli sportelli aperti.</p>
</main></body></html>
""", encoding="utf-8")
    pdf = folder / "addresses.pdf"
    typeset(python, source, pdf, "--quality", "publication")
    report = read_json(pdf.with_suffix(".qa.json"))
    anchors = report["checks"]["source_anchors"]
    checked = anchors["checked"].get("external link destinations")
    if anchors["findings"] or checked != 2:
        raise ValueError(f"links-unicode: expected two matched destinations, found {checked} {anchors['findings']}")
    import pymupdf

    with pymupdf.open(pdf) as document:
        uris = [link["uri"] for page in document for link in page.get_links() if link.get("uri")]
    (folder / "destinations.json").write_text(json.dumps({"annotated": uris}, indent=2) + "\n", encoding="utf-8")
    if "https://example.com/caff%C3%A8" not in uris:
        raise ValueError(f"links-unicode: the encoded destination is missing from the PDF: {uris}")
    copy_tree_files(pdf.with_suffix(".qa-pages"), folder / "previews", "*.png")
    return {
        "title": "A non-ASCII address checked against its encoded annotation",
        "shows": "The source form `caffè` and the annotated `caff%C3%A8` are one link; an already encoded "
                 "`citt%C3%A0` is matched without decoding its escapes.",
        "inspect": "`destinations.json`; `addresses.qa.json` → `checked['external link destinations']`.",
        "reproduce": "python3 scripts/typeset.py addresses.html addresses.pdf --quality publication",
    }


def spanning_header(python, folder):
    """A spanning header keeps its logical width and is reported when the tree omits the spans."""
    folder.mkdir(parents=True)
    source = folder / "allocations.html"
    source.write_text(
        """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Allocations</title>
<body><main>
<h1>Allocations</h1>
<p>This paragraph introduces the approved allocations for the two quarters covered by the review.</p>
<table><thead><tr><th rowspan="2">Activity</th><th colspan="2">Approved amount</th></tr>
<tr><th>Q1</th><th>Q2</th></tr></thead>
<tbody><tr><td>Records conversion</td><td>77,001</td><td>46,591</td></tr>
<tr><td>Help desk</td><td>12,300</td><td>14,050</td></tr></tbody></table>
</main></body></html>
""", encoding="utf-8")
    pdf = folder / "allocations.pdf"
    typeset(python, source, pdf, "--quality", "publication", "--key-column", "1")
    report = read_json(pdf.with_suffix(".qa.json"))
    anchors = report["checks"]["source_anchors"]
    summary = anchors["tables"][0]
    if summary["columns_expected"] != 3 or summary["columns_observed"] != 3:
        raise ValueError(f"spanning-header: the spanned header lost its width: {summary}")
    from native_publication import expected_span_advisories
    expected = expected_span_advisories(pdf)
    if codes(anchors["advisories"]) != expected:
        raise ValueError(f"spanning-header: expected {expected}, found {anchors['advisories']}")
    copy_tree_files(pdf.with_suffix(".qa-pages"), folder / "previews", "*.png")
    return {
        "title": "A row and column spanning header",
        "shows": "A three-column logical grid from `rowspan` and `colspan`. " +
                 ("The structure omits spans, triggering `table-header-span-not-declared`."
                  if expected else "The structure declares both spans."),
        "inspect": "`allocations.qa.json` → `checks.source_anchors.tables[0]` and `advisories`.",
        "reproduce": "python3 scripts/typeset.py allocations.html allocations.pdf --quality publication "
                     "--key-column 1",
    }


def printed_annotation(folder):
    """A printable annotation over prose hides it; the same mark at screen only does not."""
    folder.mkdir(parents=True)
    import pymupdf

    lines = ("This paragraph exercises the width of the normal text frame.",
             "Each line uses the embedded body font supplied by PyMuPDF.",
             "A price comparison such as $20 instead of $15 is valid prose.",
             "The chapter continues on the same page after its heading.",
             "A new page begins with a running head and its own folio.")
    for name, printable in (("covered", True), ("screen-only", False)):
        path = folder / f"{name}.pdf"
        with pymupdf.open() as document:
            page = document.new_page(width=595, height=842)
            page.insert_font(fontname="body", fontfile=ROOT / "assets/fonts/SourceSerif4-Regular.otf")
            for row, line in enumerate(lines):
                page.insert_text((75, 135 + row * 15), line, fontname="body", fontsize=11)
            mark = page.add_rect_annot(pymupdf.Rect(70, 145, 400, 200))
            mark.set_colors(fill=(1, 1, 1), stroke=None)
            mark.set_flags((mark.flags | pymupdf.PDF_ANNOT_IS_PRINT) if printable
                           else (mark.flags & ~pymupdf.PDF_ANNOT_IS_PRINT))
            mark.update()
            document.save(path)
    reports = {}
    for name in ("covered", "screen-only"):
        pdf = folder / f"{name}.pdf"
        result = run([sys.executable, ROOT / "scripts" / "check_layout.py", pdf, "--strict", "--json"], status=None)
        reports[name] = json.loads(result.stdout)
        (folder / f"{name}.layout.json").write_text(json.dumps(reports[name], indent=2, ensure_ascii=False) + "\n",
                                                    encoding="utf-8")
    covered = codes(reports["covered"]["findings"])
    if "text-obscured" not in covered or "text-low-contrast" not in covered:
        raise ValueError(f"printed-annotation: the printable mark was not judged: {covered}")
    if "text-obscured" in codes(reports["screen-only"]["findings"]):
        raise ValueError("printed-annotation: the screen-only mark was treated as printed")
    return {
        "title": "Text hidden by a printable annotation",
        "shows": "`text-obscured` and `text-low-contrast` for the printable white square; "
                 "the page with the same square at screen only reports neither.",
        "inspect": "`covered.layout.json` against `screen-only.layout.json`.",
        "reproduce": "python3 scripts/check_layout.py covered.pdf --strict --json",
    }


def export_table(python, folder):
    """A ruled multi-page table survives an XLSX export and an independent readback."""
    folder.mkdir(parents=True)
    import pymupdf

    header = ["ID", "Name", "Amount", "Note"]
    pages = [["001", "Ada", "1.200,50", "< 2,5"], ["002", "Gino", "-200,25", ""],
             ["003", "Nora", "+50,00", "A|B"], ["", "Total", "1.050,25", "=4+2"]]
    pdf = folder / "record.pdf"
    with pymupdf.open() as document:
        for index, body in enumerate(([header, pages[0], pages[1]], [header, pages[2], pages[3]]), 1):
            page = document.new_page(width=620, height=410)
            page.insert_text((48, 42), "Table continuation" if index == 2 else "Source report", fontsize=11)
            for row, cells in enumerate(body):
                y = 110 + row * 36
                for column, value in enumerate(cells):
                    if value:
                        page.insert_text((60 + column * 128, y + 22), value.replace("|", "|"), fontsize=11)
            end = 110 + len(body) * 36
            for x in range(50, 563, 128):
                page.draw_line((x, 110), (x, end), width=.5)
            for y in range(110, end + 1, 36):
                page.draw_line((50, y), (562, y), width=.5)
        document.save(pdf)
    spec = {"parts": [{"page": 1}, {"page": 2}], "rows": 4, "columns": 4,
            "samples": [{"page": 1, "row": 2, "cells": pages[1]}, {"page": 2, "row": 3, "cells": pages[2]}],
            "subtotals": [{"column": 3, "first_row": 1, "last_row": 3, "total_row": 4,
                           "expected": "1050.25", "decimal_mark": ",", "group_mark": "."}]}
    spec_path = folder / "review.json"
    spec_path.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
    export = folder / "record.xlsx"
    results = {}
    for script, artifact in (("export_tables.py", export), ("verify_export.py", export)):
        result = run([sys.executable, ROOT / "scripts" / script, pdf, artifact, "--spec", spec_path])
        results[script] = json.loads(result.stdout)
        key = "export" if script.startswith("export") else "verify"
        (folder / f"{key}.report.json").write_text(json.dumps(results[script], indent=2, ensure_ascii=False) + "\n",
                                                   encoding="utf-8")
        if results[script]["status"] != "pass":
            raise ValueError(f"export-table: {script} reported {results[script]}")
    return {
        "title": "XLSX export with an independent readback",
        "shows": "A two-page ruled table exported to XLSX, then verified cell by cell against the PDF "
                 "with the reviewed sample rows and subtotal.",
        "inspect": "`export.report.json`, `verify.report.json`, `review.json`, `record.xlsx`.",
        "reproduce": "python3 scripts/export_tables.py record.pdf record.xlsx --spec review.json; "
                     "python3 scripts/verify_export.py record.pdf record.xlsx --spec review.json",
    }


def pdf_ua(python, folder, validator):
    """The retained veraPDF verdict, its build and its own report."""
    folder.mkdir(parents=True)
    source = folder / "accessible.html"
    source.write_text(
        """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Accessible note</title>
<body><main>
<h1>Accessible note</h1>
<p>This paragraph explains the approved allocation for the quarter and how the board applies it.</p>
<table><thead><tr><th>Activity</th><th>Approved amount</th></tr></thead>
<tbody><tr><td>Records conversion</td><td>77,001</td></tr>
<tr><td>Help desk</td><td>12,300</td></tr></tbody></table>
</main></body></html>
""", encoding="utf-8")
    pdf = folder / "accessible.pdf"
    typeset(python, source, pdf, "--quality", "publication", "--pdf-ua", "--validator", validator)
    report = read_json(pdf.with_suffix(".qa.json"))
    check = report["checks"]["pdf_ua_1"]
    retained = pdf.with_suffix(".verapdf.json")
    if check["status"] != "pass" or not check.get("validator", {}).get("version"):
        raise ValueError(f"pdf-ua: the verdict carries no validator identity: {check}")
    if not retained.is_file() or hashlib.sha256(retained.read_bytes()).hexdigest() != check["report"]["sha256"]:
        raise ValueError("pdf-ua: the retained validator report is missing or differs from its digest")
    copy_tree_files(pdf.with_suffix(".qa-pages"), folder / "previews", "*.png")
    return {
        "title": "A retained PDF/UA-1 verdict",
        "shows": f"`{check['profile']}` passed by {check['validator']['name']} {check['validator']['version']}, "
                 "with the validator's own report kept beside the QA record.",
        "inspect": "`accessible.qa.json` → `checks.pdf_ua_1`; `accessible.verapdf.json`.",
        "reproduce": "python3 scripts/typeset.py accessible.html accessible.pdf --quality publication --pdf-ua",
    }


def compare(pdf, inventory_path):
    """Compare a published PDF with a different complete Markdown inventory."""
    import pymupdf
    from source_fidelity import source_checks
    from typeset import ast_nodes, meta_text

    inventory = json.loads(subprocess.check_output([executable_path("pandoc"), "-f", "markdown+smart",
                                                    "-t", "json", inventory_path], timeout=60))
    layout = subprocess.check_output([executable_path("pdftotext"), "-layout", pdf, "-"],
                                     encoding="utf-8", timeout=60)
    structure = subprocess.check_output([executable_path("pdfinfo"), "-enc", "UTF-8", "-struct-text", pdf],
                                        encoding="utf-8", stderr=subprocess.DEVNULL, timeout=60)
    with pymupdf.open(pdf) as document:
        return source_checks(document, inventory, ast_nodes, meta_text, layout,
                             structure_text=structure, key_column=1)


def release_head():
    try:
        inside = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], cwd=ROOT, capture_output=True)
    except FileNotFoundError:
        return None
    if inside.returncode:
        return None
    return subprocess.check_output(["git", "rev-parse", "--verify", "HEAD"], cwd=ROOT, text=True).strip()


def evidence_records(pairs, version, head):
    records = {}
    for name, path in pairs:
        raw = path.read_bytes()
        data = json.loads(raw)
        commit = data.get("git_commit")
        if head or commit:
            if not head:
                raise ValueError(f"{path}: cannot verify git_commit {commit} without a release checkout")
            if commit != head:
                raise ValueError(f"{path}: evidence git_commit {commit!r} does not match HEAD {head}. "
                                 "Run regression/suite.py --json at the release commit.")
        if data.get("git_dirty"):
            print(f"Warning: {path} was tested with uncommitted changes.", file=sys.stderr)
        counts = data.get("counts")
        if not isinstance(counts, dict) or counts.get("fail"):
            raise ValueError(f"{path}: the evidence record reports failures: {counts}")
        records[f"{name}-{version}.json"] = raw
    return records


def readme(version, date, evidence, examples, tools):
    lines = [f"# OmniPDF {version} verification bundle", "",
             f"Generated {date}. This archive keeps the evidence behind the {version} release and the",
             "examples a reviewer can re-read or rebuild. Every example was produced by the shipped",
             "scripts while this archive was built, then read back here; a build aborts if an example",
             "stops showing what it claims.", "",
             "## Evidence records", ""]
    for name, counts in evidence:
        lines.append(f"- `{name}` — {counts['pass']} passed, {counts['fail']} failed, "
                     f"{counts['skip']} skipped, {counts['total']} total.")
    lines += ["", "Run the same suite from the full or regression-kit archive:", "",
              "```sh", "python3 regression/suite.py --json", "```", "",
              "## Examples", ""]
    for name, example in examples.items():
        lines += [f"### `examples/{name}/` — {example['title']}", "",
                  example["shows"], "",
                  f"Files: {', '.join(f'`{item}`' for item in example['files'])}.", "",
                  f"Inspect {example['inspect']}", "",
                  "```sh", example["reproduce"], "```", ""]
    lines += ["## Environment", ""]
    for name, banner in tools.items():
        lines.append(f"- {name}: {banner if banner else 'not recorded'}")
    lines += ["", "`MANIFEST.sha256` lists the digest of every member of this archive.", ""]
    return "\n".join(lines)


def write_zip(destination, files):
    with ZipFile(destination, "w", compression=ZIP_STORED) as archive:
        for name, data in sorted(files.items()):
            entry = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = (0o100644) << 16
            archive.writestr(entry, data)


def manifest(files):
    return "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in sorted(files.items()))


def collect(folder, prefix="examples"):
    """Copy an example tree, keeping one preview directory per example."""
    files = {}
    for path in sorted(folder.rglob("*")):
        relative = path.relative_to(folder)
        if not path.is_file() or any(part.endswith(".qa-pages") for part in relative.parts):
            continue
        files[f"{prefix}/{relative.as_posix()}"] = path.read_bytes()
    return files


def tool_banner(name):
    executable = executable_path(name)
    if not executable:
        return None
    status, banner = probe_version(name, executable)
    return banner if status == 0 else None


def publish_archive(staging, archive, files, sums, head):
    staged = staging / archive.name
    write_zip(staged, files)
    with ZipFile(staged) as bundle:
        if sorted(bundle.namelist()) != sorted(files) or any(bundle.read(k) != v for k, v in files.items()):
            raise ValueError("Staged verification archive differs from the verified files")
    digest = hashlib.sha256(staged.read_bytes()).hexdigest()
    if release_head() != head:
        raise ValueError("Release HEAD changed while building the verification archive")
    if sums is None:
        staged.replace(archive)
        return digest
    if sums.resolve() == archive.resolve():
        raise ValueError("--sums must be a separate file from the verification archive")
    entries = {}
    if sums.exists():
        for line in sums.read_text(encoding="utf-8").splitlines():
            if line.strip():
                checksum, name = line.split(maxsplit=1)
                if not re.fullmatch(r"[a-fA-F0-9]{64}", checksum):
                    raise ValueError(f"Invalid digest in {sums}: {checksum}")
                entries[name] = checksum
    entries[archive.name] = digest
    content = "".join(f"{checksum}  {name}\n" for name, checksum in sorted(entries.items())).encode("utf-8")
    with tempfile.TemporaryDirectory(prefix=".omnipdf-sums-", dir=sums.parent) as work:
        staged_sums = Path(work) / sums.name
        staged_sums.write_bytes(content)
        if staged_sums.read_bytes() != content:
            raise ValueError("Staged checksum file differs from the verified digests")
        previous = staging / "previous-archive"
        had_archive = archive.exists()
        if had_archive:
            shutil.copy2(archive, previous)
        staged.replace(archive)
        try:
            staged_sums.replace(sums)
        except BaseException:
            if had_archive:
                previous.replace(archive)
            else:
                archive.unlink()
            raise
    return digest


def main():
    runtime = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    runtime.add_argument("--python", help="Python with PyMuPDF and the optional PDF libraries")
    parser = argparse.ArgumentParser(description=__doc__, parents=[runtime], allow_abbrev=False)
    parser.add_argument("--version", required=True, help="version declared in SKILL.md")
    parser.add_argument("--output-dir", required=True, type=Path, help="directory for the archive")
    parser.add_argument("--evidence", action="append", default=[], metavar="NAME=PATH",
                        help="suite result to include, such as macos=regression/evidence/macos-1.8.1.json")
    parser.add_argument("--date", help="generation date recorded in README.md, default today (ISO 8601)")
    parser.add_argument("--validator", help="veraPDF executable; without it the PDF/UA-1 example is omitted")
    parser.add_argument("--sums", type=Path, help="append this archive to an existing SHA256SUMS file")
    args = parser.parse_args()
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:-[0-9A-Za-z]+(?:[.-][0-9A-Za-z]+)*)?", args.version):
        parser.error("--version must be a semantic version such as 1.8.1")
    if args.python:
        executable = shutil.which(args.python)
        if not executable:
            parser.error(f"--python executable not found: {args.python}")
        # Keep the virtualenv path, even when it symlinks to the base interpreter.
        if os.path.abspath(executable) != sys.executable:
            _, remaining = runtime.parse_known_args()
            os.execv(executable, [executable, __file__, *remaining])
    python = sys.executable
    metadata = (ROOT / "SKILL.md").read_text(encoding="utf-8").split("---", 2)[1]
    if not re.search(rf'^ +version: ["\']?{re.escape(args.version)}["\']?\s*$', metadata, re.MULTILINE):
        parser.error("--version does not match SKILL.md")
    pairs = []
    for item in args.evidence:
        name, _, path = item.partition("=")
        if not name or not path:
            parser.error("--evidence expects NAME=PATH")
        pairs.append((name, Path(path)))
    if not pairs:
        parser.error("include at least one --evidence record")
    date = args.date or __import__("datetime").date.today().isoformat()
    cases = {
        "tables-verified": lambda folder: tables_verified(python, folder),
        "tables-cell-changed": lambda folder: tables_cell_changed(python, folder),
        "tables-added": lambda folder: tables_added(python, folder),
        "links-unicode": lambda folder: links_unicode(python, folder),
        "header-spans": lambda folder: spanning_header(python, folder),
        "printed-annotation": lambda folder: printed_annotation(folder),
        "export-xlsx": lambda folder: export_table(python, folder),
    }
    if args.validator:
        cases["pdf-ua"] = lambda folder: pdf_ua(python, folder, args.validator)
    try:
        head = release_head()
        records = evidence_records(pairs, args.version, head)
        args.output_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".omnipdf-verification-", dir=args.output_dir) as work:
            staging = Path(work)
            examples = {}
            for name, build in cases.items():
                folder = staging / "examples" / name
                detail = build(folder)
                detail["files"] = sorted(path.name for path in folder.iterdir()
                                         if path.is_file() or path.name == "previews")
                examples[name] = detail
            banners = {name: tool_banner(name) for name in ("typst", "weasyprint", "pandoc", "qpdf", "pdftotext")}
            if args.validator:
                banners["veraPDF"] = tool_banner(args.validator)
            counts = {name.removesuffix(f"-{args.version}.json"): json.loads(raw)["counts"] for name, raw in records.items()}
            files = dict(records)
            for name in cases:
                files.update(collect(staging / "examples" / name, f"examples/{name}"))
            files["README.md"] = readme(args.version, date, sorted(counts.items()), examples, banners).encode("utf-8")
            files["MANIFEST.sha256"] = manifest({key: value for key, value in files.items()}).encode("utf-8")
            archive = args.output_dir / f"omnipdf-{args.version}-verification.zip"
            digest = publish_archive(staging, archive, files, args.sums, head)
            print(f"{digest}  {archive.name}")
            print(f"{len(files)} files from {len(examples)} examples", file=sys.stderr)
    except (BadZipFile, OSError, KeyError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
