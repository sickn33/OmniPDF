"""Reproduce the reported authoring defects through the public typesetting command."""

if not __debug__:
    raise SystemExit("Run regressions without -O or PYTHONOPTIMIZE so all checks execute.")

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "typeset.py"

RAW_TABLE = """---
title: Audit control
---

# Financial results

```{=html}
<table><tr><th>Revenue</th><th>Cost</th></tr><tr><td>42000</td><td>12000</td></tr></table>
```
"""

NESTED_TOC = """---
title: Audit control
---

::: {.page-start}

# Nested introduction

One level down.

::: {.section}

## Nested findings

Two levels down.

:::
:::
"""


def cli(*args):
    return subprocess.run([sys.executable, SCRIPT, *args], capture_output=True,
                          encoding="utf-8", timeout=90)


def raw_table(work):
    src, dst = work / "raw.md", work / "report.pdf"
    src.write_text(RAW_TABLE, encoding="utf-8")
    result = cli(src, dst, "--engine", "typst")
    assert result.returncode == 1 and "raw content in html" in result.stderr and not dst.exists(), result.stderr
    result = cli(src, dst)
    assert result.returncode == 0 and "(weasyprint)" in result.stdout, result.stderr
    text = subprocess.check_output(["pdftotext", "-layout", dst, "-"], text=True)
    lines = [" ".join(line.split()) for line in text.splitlines()]
    assert "Revenue Cost" in lines and "42000 12000" in lines, text
    return "Explicit Typst stopped; automatic routing preserved both table columns in WeasyPrint"


def nested_toc(work, engine):
    src, dst = work / "nested.md", work / "nested.pdf"
    src.write_text(NESTED_TOC, encoding="utf-8")
    result = cli(src, dst, "--engine", engine, "--toc", "--keep-work", work / "intermediates")
    assert result.returncode == 0, result.stderr
    text = subprocess.check_output(["pdftotext", "-layout", dst, "-"], text=True)
    assert all(text.count(title) == 2 for title in ("Nested introduction", "Nested findings")), text
    if engine == "weasyprint":
        html = (work / "intermediates/work.html").read_text(encoding="utf-8")
        assert "chapter-opening" in html and 'href="#nested-findings"' in html
        assert 'id="TOC"' in html
    return "Nested headings appear in the visible contents and the body at both levels"


def unsupported_math(work):
    src, dst = work / "manual.md", work / "manual.pdf"
    src.write_text("# Measure\n\nUse $y = 2x$.", encoding="utf-8")
    result = cli(src, dst, "--profile", "manual")
    assert result.returncode == 1 and "pre-rendered SVGs" in result.stderr and not dst.exists(), result.stderr
    return "Manual route recommends an equation representation supported by the profile"


def publication(work):
    dst = work / "pilot.pdf"
    result = subprocess.run([sys.executable, ROOT / "scripts/first_report.py", dst], capture_output=True,
                            encoding="utf-8", timeout=90)
    assert result.returncode == 0, result.stderr
    report = json.loads(dst.with_suffix(".qa.json").read_text())
    assert report["status"] == "ready-for-visual-review"
    assert report["candidate_sha256"] == hashlib.sha256(dst.read_bytes()).hexdigest()
    assert report["checks"]["source_anchors"]["checked"]["simple table rows"] == 4
    assert report["checks"]["page_count"] == {"status": "pass", "expected": 1, "observed": 1}
    assert report["visual_review"]["status"] == "pending"
    assert len(list(dst.with_suffix(".qa-pages").glob("*.png"))) == report["pages"] == 1
    return "The example produced a hash-matched PDF, QA report and page proofs"


def publication_rejects_loss(work):
    md, dst, css = (work / label for label in ("report.md", "report.pdf", "omit.css"))
    md.write_text("""---
title: Audit control
---

# Recommendations

Visible recommendations and additional notes will be given to the review committee.
The audit comparison checks the table explicitly.

| Revenue | Cost |
|---:|---:|
| 42000 | 12000 |

# Next review

The file should retain both values so each row can be checked against the source.
Add the signed audit record after the committee votes.
""", encoding="utf-8")
    css.write_text("table { display: none; }", encoding="utf-8")
    result = cli(md, dst, "--engine", "weasyprint", "--css", css, "--quality", "publication")
    assert result.returncode == 1 and not dst.exists(), result.stderr
    report = json.loads(dst.with_suffix(".qa.json").read_text())
    assert report["status"] == "checks-failed"
    findings = report["checks"]["source_anchors"]["findings"]
    missing_rows = [item for item in findings if item["code"] == "table-row-missing"]
    if len(missing_rows) != 1 or not any(event["expected"] == ["42000", "12000"]
                                         for event in missing_rows[0].get("occurrences", missing_rows)):
        raise AssertionError(findings)
    return "A stylesheet that hid the data produced an exact missing-row finding and no final PDF"


def publication_rejects_missing_image(work):
    source, output = work / "missing.md", work / "missing.pdf"
    source.write_text("# A report\n\n![A chart that must be present](unavailable.svg)\n", encoding="utf-8")
    result = cli(source, output, "--quality", "publication", "--engine", "weasyprint")
    assert result.returncode == 1 and not output.exists(), result.stderr
    report = json.loads(output.with_suffix(".qa.json").read_text())
    assert report["status"] == "incomplete" and "asset or rendering error" in report["error"]
    return "An unavailable image stopped the publication build and produced an incomplete status"


def compare_source(source, candidate, *, toc=False):
    import pymupdf
    sys.path.insert(0, str(SCRIPT.parent))
    from source_fidelity import source_checks
    from typeset import ast_nodes, meta_text

    tools = lambda name: os.environ.get("OMNIPDF_" + name.upper(), name)
    ast = subprocess.check_output([tools("pandoc"), "-f", "markdown+smart", "-t", "json", source], timeout=30)
    manuscript = json.loads(ast)
    if toc:
        manuscript["meta"]["omni-toc"] = {"t": "MetaString", "c": "2"}
    layout = subprocess.check_output([tools("pdftotext"), "-layout", candidate, "-"], encoding="utf-8", timeout=30)
    structure = subprocess.check_output([tools("pdfinfo"), "-enc", "UTF-8", "-struct-text", candidate],
                                         encoding="utf-8", timeout=30)
    with pymupdf.open(candidate) as document:
        return source_checks(document, manuscript, ast_nodes, meta_text, layout, structure_text=structure)


def wrapped_cjk(work):
    import pymupdf as pdf

    first, second = "東京の交通計画について市", "民の意見を集める。"
    source = work / "plan.md"
    source.write_text(first + second, encoding="utf-8")
    for label, ending in (("complete", second), ("changed", second.replace("意見", "意図"))):
        path = work / f"{label}.pdf"
        with pdf.open() as document:
            page = document.new_page()
            page.insert_text((72, 120), first, fontname="japan")
            page.insert_text((72, 142), ending, fontname="japan")
            document.save(path)
        findings = compare_source(source, path)["findings"]
        assert bool(findings) == (label == "changed"), findings
    return "Wrapped Japanese prose verified and a substituted character detected"


def shared_figure_alt(work):
    chart = ROOT / "examples/marketing/base/charts/channels.chart.json"
    alt = json.loads(chart.read_text())["alt"]
    for path in (chart, chart.with_name("channels.csv")):
        shutil.copy(path, work)
    (work / "second.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="60" height="40">'
                                     '<rect width="60" height="40"/></svg>', encoding="utf-8")
    brief = work / "brief.json"
    brief.write_text(json.dumps({"schema": 1, "required_images": ["second.svg"]}), encoding="utf-8")
    css = work / "hide.css"
    css.write_text("figure:last-of-type { display: none; }", encoding="utf-8")
    source, output = work / "shared.md", work / "shared.pdf"
    source.write_text(f"# Allocations\n\n![Channel totals]({chart.name})\n\n![{alt}](second.svg)\n", encoding="utf-8")
    result = cli(source, output, "--quality", "publication", "--engine", "weasyprint",
                 "--brief", brief, "--css", css)
    report = json.loads(output.with_suffix(".qa.json").read_text())
    checks = report["checks"]
    assert checks["charts"]["status"] == "pass", report
    assert checks["brief"]["requirements"][0]["status"] == "unsatisfied", report
    assert result.returncode == 1 and not output.exists(), result.stderr
    complete = work / "complete.pdf"
    result = cli(source, complete, "--quality", "publication", "--engine", "weasyprint", "--brief", brief)
    checks = json.loads(complete.with_suffix(".qa.json").read_text())["checks"]
    assert checks["charts"]["status"] == checks["brief"]["status"] == "pass", checks
    return "Two matching Figure tags verified both assets, and hiding one failed the brief"


def contents_with_body_link(work, engine):
    import pymupdf

    source, target = work / "contents.md", work / "contents.pdf"
    text = """---
title: Navigation trial
---

# Overview

[Back to overview](#overview)

## Details

The two sections must remain visible and independently verifiable.
"""
    source.write_text(text, encoding="utf-8")
    result = cli(source, target, "--engine", engine, "--toc", "--quality", "publication")
    assert result.returncode == 0, result.stderr
    report = json.loads(target.with_suffix(".qa.json").read_text())["checks"]["source_anchors"]
    assert report["checked"]["plain paragraphs"] == 2 and not report["findings"], report
    with pymupdf.open(target) as pdf:
        page = pdf[0]
        label = page.search_for("Back to overview")[0]
        link = next(link for link in page.get_links() if link["from"].intersects(label))
        direct = work / "explicit-destination.pdf"
        with pymupdf.open(target) as converted:
            converted[0].delete_link(link)
            converted[0].insert_link({"kind": pymupdf.LINK_GOTO, "from": label, "page": 0,
                                      "to": pymupdf.Point(68, 200)})
            converted.save(direct)
        assert not compare_source(source, direct, toc=True)["findings"], "Explicit body destination hid the link text"
        for name, region, expected in (
            ("without-link", label, "Back to overview"),
            ("without-heading", page.search_for("Details")[-1], "Details"),
        ):
            negative = work / f"{name}.pdf"
            with pymupdf.open(target) as damaged:
                damaged[0].add_redact_annot(region, fill=False)
                damaged[0].apply_redactions()
                damaged.save(negative)
            findings = compare_source(source, negative, toc=True)["findings"]
            assert any(item["assessment"] == "text-not-found" and item["expected"] == expected
                       for item in findings), findings
    return f"{engine} retained the body link and rejected missing link text and a heading echoed in the contents"


def footnote_between_pages(work):
    import pymupdf

    note = "The field log excludes windows that never opened."
    first = "The audited allocation was exactly 42000 euros across three sites."
    second = "The committee retained this amount for the following review."
    expected = f"{first} {second}"
    source = work / "allocation.md"
    source.write_text(f"# Allocation\n\nThe field log follows the published sampling rule.[^log]\n\n"
                      f"{expected}\n\n[^log]: {note}\n", encoding="utf-8")
    for kind, body, marker, assessment in (
        ("complete", first, "1. ", None),
        ("unmarked", first, "", "inconclusive"),
        ("changed-amount", first.replace("42000", "4200"), "1. ", "text-not-found"),
        ("missing-word", first.replace("exactly ", ""), "1. ", "text-not-found"),
    ):
        candidate = work / f"{kind}.pdf"
        with pymupdf.open() as pdf:
            page = pdf.new_page(width=595, height=842)
            page.insert_text((72, 90), "Allocation")
            page.insert_text((72, 120), "The field log follows the published sampling rule.1")
            page.insert_text((72, 745), body)
            page.insert_text((72, 775), marker + note, fontsize=9)
            page.insert_text((296, 810), "1")
            page = pdf.new_page(width=595, height=842)
            page.insert_text((72, 34), "Allocation")
            page.insert_text((72, 90), second)
            pdf.save(candidate)
        report = compare_source(source, candidate)
        if assessment is None:
            assert not report["findings"] and report["checked"]["plain paragraphs"] == 1, report
        else:
            assert [(item["expected"], item["assessment"]) for item in report["findings"]] == [
                (expected, assessment)], report
    return "A numbered footnote was separated, an ambiguous boundary stayed inconclusive, and both content changes failed"


def flowing_footnote(work, engine):
    import pymupdf

    source, target = work / "allocation.md", work / "allocation.pdf"
    # Keep a substantial continuation on the last page across supported renderers.
    paragraph = " ".join(
        f"Record {i:03d} confirms the certified allocation and the audit rule for the entire operating window."
        for i in range(1, 87)
    )
    source.write_text("# Allocation\n\nThe field log follows the published sampling rule.[^log]\n\n"
                      f"{paragraph}\n\n[^log]: The field log excludes windows that never opened.\n", encoding="utf-8")
    result = cli(source, target, "--engine", engine, "--running-head", "--quality", "publication")
    report = json.loads(target.with_suffix(".qa.json").read_text())
    assert result.returncode == 0, (result.stderr, report["checks"])
    assert report["checks"]["source_anchors"]["checked"]["plain paragraphs"] == 1, report["checks"]
    with pymupdf.open(target) as pdf:
        assert len(pdf) > 1 and "Record 001" in pdf[0].get_text(), "Paragraph did not start on the note page"
        assert "excludes windows" in " ".join(pdf[0].get_text().split())
        assert "Record 086" in " ".join(pdf[-1].get_text().split()), "Fixture did not flow"
    return f"{engine} verified a complete paragraph split across pages with a footnote on the first page"


def revision_reflows(work):
    import re
    import pymupdf

    results = []
    for label, paragraphs, readings in (("baseline", 2, 20), ("revision", 28, 105)):
        source, candidate = work / f"{label}.md", work / f"{label}.pdf"
        opening = "\n\n".join(
            f"Study log {i:03d}. The recorder verifies the sensor and checks the calibration target before logging an "
            "observation. Each window has its own identifier so the supervisor can review the observation against the ledger. "
            "The value remains paired with the original identifier until the review is complete."
            for i in range(1, paragraphs + 1)
        )
        rows = [f"| REF-{i:03d} | {1370 + 13*i} |" for i in range(1, readings + 1)]
        table = "\n".join(["| Record | Certified value |", "|---|---:|", *rows])
        source.write_text("---\ntitle: Calibration Ledger\nauthor: Test Documentation Lab\n---\n\n# Collection protocol\n\n"
                          "[Open the conclusion](#conclusion)\n\n"
                          f"{opening}\n\n# Reading register\n\n{table}\n\n# Conclusion\n\n"
                          "The complete register remains the authority for every certified value. Review the full sequence "
                          "of record identifiers before comparing the readings with the signed ledger. The supervisor must "
                          "record the matching identifier before approving a value or recording an exception.\n\n"
                          "Retain the original value alongside any correction so the next reviewer can follow the decision. "
                          "Compare the two documents at the recorded chapter opening and inspect the register header on "
                          "each continuation page.\n", encoding="utf-8")
        result = cli(source, candidate, "--engine", "typst", "--profile", "thesis", "--paper", "a4",
                     "--toc", "--running-head", "--allow-blank", "1", "--quality", "publication")
        report = json.loads(candidate.with_suffix(".qa.json").read_text())
        assert result.returncode == 0, (result.stderr, report["checks"], report["layout"]["findings"])
        assert report["checks"]["source_anchors"]["checked"]["simple table rows"] == readings + 1, report["checks"]
        with pymupdf.open(candidate) as pdf:
            bookmarks = {title: page for _, title, page in pdf.get_toc()}
            titles = ("Collection protocol", "Reading register", "Conclusion")
            pages = [bookmarks[title] for title in titles]
            assert pages == sorted(set(pages)), pages
            for title, page in zip(titles, pages):
                opening_page = pdf[page - 1]
                assert title in opening_page.get_textbox(pymupdf.Rect(0, 0, opening_page.rect.width, 48))
                assert title in opening_page.get_textbox(pymupdf.Rect(0, 48, opening_page.rect.width, 140))
                toc_row = next(line for page in pdf.pages(0, pages[0] - 1) for line in page.get_text().splitlines()
                               if line.lstrip().startswith(title) and " . " in line)
                assert int(re.search(r"\d+$", toc_row)[0]) == page, toc_row
            first = pdf[pages[0] - 1]
            link_text = first.search_for("Open the conclusion")[0]
            assert any(link["from"].intersects(link_text) and link.get("page") == pages[-1] - 1
                       for link in first.get_links()), first.get_links()
            observed = []
            table_pages = 0
            for page in pdf:
                pairs = re.findall(r"(REF-\d{3})\s+(\d+)", page.get_text(sort=True))
                if pairs:
                    table_pages += 1
                    assert "Certified value" in page.get_text(), "Table header did not repeat"
                    observed.extend(pairs)
            assert observed == [(f"REF-{i:03d}", str(1370 + i*13)) for i in range(1, readings + 1)], observed
            results.append((len(pdf), pages[1], pages[2], table_pages))
    base, revised = results
    assert all(after > before for before, after in zip(base, revised)), results
    return (f"Reflowed from {base[0]} to {revised[0]} pages and from {base[3]} to {revised[3]} table pages. "
            "Checked shifted chapter openings, contents numbers, internal link, running heads and every table value.")


def missing_list_items(work):
    src, dst, css = (work / name for name in ("list.md", "list.pdf", "omit.css"))
    src.write_text("""# Decision report

This note reports the approved quantities for two budgets. Retain the prose and figures for later review.

- Revenue: 42000 euros.
- Cost: 12000 euros.

> Review both entries.

The project team should retain copies of these figures for independent review and reconciliation.
""", encoding="utf-8")
    css.write_text("ul { display: none; }", encoding="utf-8")
    result = cli(src, dst, "--engine", "weasyprint", "--css", css, "--quality", "publication")
    assert result.returncode == 1 and not dst.exists(), result.stderr
    source = json.loads(dst.with_suffix(".qa.json").read_text())["checks"]["source_anchors"]
    assert source["status"] == "fail" and source["checked"]["plain paragraphs"] == 3, source
    assert [item["expected"] for item in source["findings"]] == ["Revenue: 42000 euros.", "Cost: 12000 euros."], source
    return "Missing compact-list items were detected and short block quotes were checked once"


def ordered_prose(work):
    import pymupdf

    heading = "Calibration notes"
    first = "The maximum is 42000 euros after the latest adjustment."
    continuation = "Keep the complete figure in the annual summary for the external review."
    paragraph = f"{first} {continuation}"
    src = work / "flow.md"
    src.write_text(f"# {heading}\n\n{paragraph}\n\n{paragraph}\n\n## {heading}\n",
                   encoding="utf-8")
    for kind in ("correct", "missing-paragraph", "missing-heading", "changed-amount"):
        candidate = work / f"{kind}.pdf"
        with pymupdf.open() as document:
            page = document.new_page(width=595, height=842)
            page.insert_text((72, 90), heading)
            page.insert_text((72, 755), first if kind != "changed-amount" else first.replace("42000", "4200"))
            page.insert_text((296, 810), "1")
            page = document.new_page(width=595, height=842)
            # The running head contains the same heading as the manuscript.
            page.insert_text((72, 34), heading)
            page.insert_text((72, 90), continuation)
            if kind != "missing-paragraph":
                page.insert_text((72, 125), first)
                page.insert_text((72, 140), continuation)
            if kind != "missing-heading":
                page.insert_text((72, 180), heading)
            page.insert_text((296, 810), "2")
            document.save(candidate)
        report = compare_source(src, candidate)
        if kind == "correct":
            assert report["status"] == "pass" and report["checked"] == {"headings": 2, "plain paragraphs": 2}, report
        else:
            assert report["status"] in {"fail", "inconclusive"}, report
            expected_kind = "headings" if kind == "missing-heading" else "plain paragraphs"
            assert any(item["kind"] == expected_kind for item in report["findings"]), report
    return "Page furniture was excluded by position; repeated text, headings and numeric changes were tested separately"


def wrapped_cells(work):
    src, css = work / "table.md", work / "wrap.css"
    text = """# Observations

| Measure | Value |
|---|---:|
| International conversion rate | 0.39 |
| Domestic conversion rate | 0.93 |

The team will confirm the reported readings before changing its written policy.
"""
    src.write_text(text, encoding="utf-8")
    css.write_text("table { width: 125pt; table-layout: fixed; } table td:first-child, table th:first-child { width: 65pt; }",
                   encoding="utf-8")
    for kind, body in (("correct", text), ("changed", text.replace("0.39", "0.91")),
                       ("swapped", text.replace("0.39", "0.95").replace("0.93", "0.39").replace("0.95", "0.93"))):
        markdown, candidate = work / f"{kind}.md", work / f"{kind}.pdf"
        markdown.write_text(body, encoding="utf-8")
        flags = ("--quality", "publication") if kind == "correct" else ()
        result = cli(markdown, candidate, "--engine", "weasyprint", "--css", css, *flags)
        assert result.returncode == 0, result.stderr
        report = compare_source(src, candidate)
        if kind == "correct":
            assert report["status"] == "pass" and report["checked"]["simple table rows"] == 3, report
            display = subprocess.check_output(["pdftotext", "-layout", candidate, "-"], encoding="utf-8", timeout=30)
            assert "International conversion rate" not in display, display
        else:
            assert report["status"] == "fail", report
            assert any(item["assessment"] == "difference" and item["expected"] == ["International conversion rate", "0.39"]
                       for item in report["findings"]), report
    return "Wrapped cell labels passed while changed and swapped values failed against their own rows"


def nested_chapters(work, profile):
    import pymupdf

    chapters = """# North chapter

North winds rise in time and this chapter should start on its opening page.

# South chapter

South seas ebb at night and the next chapter needs its own opening page.
"""
    title = "---\ntitle: Calibration chapters\n---\n\n"
    results = []
    for name, body in (("flat", chapters), ("wrapped", f":::: {{.group}}\n::: {{.inner}}\n{chapters}\n:::\n::::\n")):
        source, target = work / f"{name}.md", work / f"{name}.pdf"
        source.write_text(title + body, encoding="utf-8")
        compiled = cli(source, target, "--engine", "typst", "--profile", profile, "--running-head")
        assert compiled.returncode == 0, compiled.stderr
        with pymupdf.open(target) as pdf:
            texts = [page.get_text() for page in pdf]
        pages = [next(i for i, body in enumerate(texts, 1) if anchor in body)
                 for anchor in ("North winds", "South seas")]
        results.append((pages, [i for i, body in enumerate(texts, 1) if not body.strip()]))
    assert results[0] == results[1], results
    pages, blanks = results[0]
    assert (pages == [1, 3] and blanks == [2]) if profile == "book" else pages == [2, 3], results
    return f"Nested and flat chapters in the {profile} render on the same pages with the same blank versos"


def multipage_report(work, engine):
    source, candidate = work / "harbor.md", work / "harbor.pdf"
    sentence = ("The service review considers the recorded count for each sampling window. "
                "Weather conditions alter travel time and access, so the review distinguishes a scheduling "
                "difference from an actual change in demand. The operations lead reviews the route observations "
                "before moving capacity to the new stop. The new route remains open during the assessment period.")
    blocks = ["---\ntitle: Harbor Route Review\n---", "# Purpose"]
    blocks.extend(f"The review for processing batch {32010 + i} follows the filed procedure. {sentence}" for i in range(19))
    rows = ["| Observation | Certified reading |", "|---|---:|"]
    rows.extend(f"| Observation {i:03d} | {43000 + i * 13} |" for i in range(1, 70))
    blocks.extend(["# Results", "\n".join(rows), "# Review plan"])
    blocks.extend(f"Follow-up {31010 + i} includes the recorded decision. {sentence}" for i in range(14))
    source.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
    rendered = cli(source, candidate, "--engine", engine, "--running-head", "--quality", "publication")
    report = json.loads(candidate.with_suffix(".qa.json").read_text())
    assert rendered.returncode == 0 and report["pages"] >= 5, (rendered.stderr, report["checks"])
    checked = report["checks"]["source_anchors"]["checked"]
    assert checked["plain paragraphs"] == 33 and checked["simple table rows"] == 70, checked
    return f"{engine} verified 33 paragraphs and 69 data rows across {report['pages']} pages"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--first-report-only", action="store_true", help="check the public quickstart")
    args = parser.parse_args()
    checks = [
        ("raw HTML table", raw_table, ("typst", "weasyprint")),
        ("nested Typst contents", lambda work: nested_toc(work, "typst"), ("typst",)),
        ("nested HTML contents", lambda work: nested_toc(work, "weasyprint"), ("weasyprint",)),
        ("profile-compatible math diagnosis", unsupported_math, ()),
        ("verified first report", publication, ("typst", "qpdf", "pdffonts", "pdfinfo")),
        ("publication blocks missing table", publication_rejects_loss, ("weasyprint", "qpdf", "pdffonts")),
        ("publication blocks missing images", publication_rejects_missing_image, ("weasyprint",)),
        ("chart and required image sharing alternative text", shared_figure_alt, ("weasyprint", "qpdf", "pdffonts")),
        ("wrapped CJK prose", wrapped_cjk, ("pdfinfo",)),
        ("compact lists and block quotes", missing_list_items, ("weasyprint", "qpdf", "pdffonts")),
        ("ordered body text across pages", ordered_prose, ("pdfinfo",)),
        ("Typst contents and body links", lambda work: contents_with_body_link(work, "typst"), ("typst", "pdfinfo")),
        ("WeasyPrint contents and body links", lambda work: contents_with_body_link(work, "weasyprint"),
         ("weasyprint", "pdfinfo")),
        ("footnote between paragraph pages", footnote_between_pages, ("pdfinfo",)),
        ("flowing Typst footnote", lambda work: flowing_footnote(work, "typst"), ("typst", "qpdf", "pdffonts")),
        ("flowing WeasyPrint footnote", lambda work: flowing_footnote(work, "weasyprint"),
         ("weasyprint", "qpdf", "pdffonts")),
        ("revision reflows a thesis", revision_reflows, ("typst", "qpdf", "pdffonts", "pdfinfo")),
        ("wrapped cells and row associations", wrapped_cells, ("weasyprint", "pdfinfo", "qpdf", "pdffonts")),
        ("nested recto book chapters", lambda work: nested_chapters(work, "book"), ("typst",)),
        ("nested thesis chapter openings", lambda work: nested_chapters(work, "thesis"), ("typst",)),
        ("multipage Typst report", lambda work: multipage_report(work, "typst"), ("typst", "pdfinfo", "qpdf", "pdffonts")),
        ("multipage WeasyPrint report", lambda work: multipage_report(work, "weasyprint"),
         ("weasyprint", "pdfinfo", "qpdf", "pdffonts")),
    ]
    if args.first_report_only:
        checks = [check for check in checks if check[1] is publication]
    rows = []
    for name, run, dependencies in checks:
        missing = [exe for exe in ("pandoc", "pdftotext", *dependencies)
                   if not shutil.which(os.environ.get("OMNIPDF_" + exe.upper(), exe))]
        if missing:
            status, detail = "skip", "Missing " + ", ".join(missing)
        else:
            try:
                with tempfile.TemporaryDirectory(prefix="omnipdf integrity café ") as temp:
                    status, detail = "pass", run(Path(temp))
            except Exception as error:
                status, detail = "fail", f"{type(error).__name__}: {error}"
        rows.append(dict(name=name, status=status, detail=detail))
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        for row in rows:
            print(f"{row['status'].upper()} {row['name']}: {row['detail']}")
    return 1 if any(row["status"] == "fail" for row in rows) else 2 if any(row["status"] == "skip" for row in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
