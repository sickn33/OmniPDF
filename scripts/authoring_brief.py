"""Validate an optional manuscript brief and assess its requirements in the PDF."""

from collections import Counter
import re

from authoring_config import fields, load_object, sha256, string
from source_fidelity import body_lines, inventory, normalized, note_patterns, toc_annotations, word_pattern


BRIEF_FIELDS = {"schema", "profile", "lang", "paper", "max_pages", "audience", "purpose", "tone",
                "required_headings", "required_text", "required_rows", "required_charts", "required_images",
                "chart_data_sha256", "review"}
CHECKLISTS = {
    "report": "Check figures against their source, category/value associations, and table continuations.",
    "scientific-article": "Check equations, symbols, citations, captions, and their references.",
    "latex-preprint": "Check equations, symbols, citations, captions, and their references.",
    "book": "Check reading rhythm, chapter openings, folios, and transitions between pages.",
    "thesis": "Check front matter, chapter openings, contents destinations, citations, and folios.",
    "poster": "Check the reading order, labels and figure legibility at final size and viewing distance.",
    "slides": "Check the reading order, labels and figure legibility at presentation size.",
    "letter": "Check sender and recipient, date, salutation, closing, and signature placement.",
    "manual": "Check step order, warnings, tables and navigation.",
    "contract": "Check clause numbering, cross-references, schedules and the execution blocks.",
    "cv": "Check names, dates, links and role hierarchy.",
    "invoice": "Check party details, amounts, units, totals and payment instructions.",
    "large-print": "Check reading size, contrast, line lengths and navigation at actual size.",
}


def text_list(value, field):
    if not isinstance(value, list) or len(value) > 40:
        raise ValueError(f"{field} must be a list of up to 40 entries.")
    return [string(item, field, 500) for item in value]


def read_brief(inputs, args, ast, nodes, inline_text, actual_paper):
    path = args.brief.resolve(strict=True)
    data = inputs.read(path)
    brief = load_object(path, data)
    fields(brief, BRIEF_FIELDS, "Brief")
    for field in ("profile", "lang", "paper", "audience", "purpose", "tone"):
        if field in brief:
            brief[field] = string(brief[field], f"Brief {field}", 500)
    for field, selected in {"profile": args.profile, "lang": inputs.lang, "paper": actual_paper}.items():
        if field in brief and brief[field].lower() != selected.lower():
            raise ValueError(f"Brief requires {field} {brief[field]!r}, but the selected value is {selected!r}.")
    if "max_pages" in brief:
        limit = brief["max_pages"]
        if type(limit) is not int or limit < 1:
            raise ValueError("Brief max_pages must be a positive integer.")
        if args.expect_pages is not None and args.expect_pages > limit:
            raise ValueError("Brief max_pages conflicts with --expect-pages.")
    for key in ("required_headings", "required_text", "required_charts", "required_images", "review"):
        if key in brief:
            brief[key] = text_list(brief[key], f"Brief {key}")
    if "required_rows" in brief:
        rows = brief["required_rows"]
        if not isinstance(rows, list) or len(rows) > 40:
            raise ValueError("Brief required_rows must be a list of up to 40 rows.")
        brief["required_rows"] = [text_list(item, "Brief row") for item in rows]
        if any(len(row) < 2 for row in rows):
            raise ValueError("Each brief row requires at least two cells.")
    anchors, tables, _ = inventory(ast, nodes, inline_text)
    headings = Counter(text for kind, text in anchors if kind == "headings")
    rows = Counter(row for table in tables for row in table.body_rows)
    for name, available in (("required_headings", headings), ("required_rows", rows)):
        requested = Counter(tuple(map(normalized, value)) if isinstance(value, list) else normalized(value)
                            for value in brief.get(name, ()))
        if missing := requested - available:
            raise ValueError(f"Brief {name} missing from Markdown source: {list(missing.elements())!r}.")
    charts = Counter(chart["reference"] for chart in inputs.charts)
    if missing := Counter(brief.get("required_charts", ())) - charts:
        raise ValueError(f"Brief charts missing from Markdown source: {list(missing.elements())!r}.")
    pins = brief.get("chart_data_sha256", {})
    if not isinstance(pins, dict) or any(not isinstance(pin, str) or not re.fullmatch(r"[a-f0-9]{64}", pin)
                                         for pin in pins.values()):
        raise ValueError("Brief chart_data_sha256 must map chart paths to lowercase SHA-256 digests.")
    for reference, pin in pins.items():
        data_hashes = {item["data_sha256"] for item in inputs.charts if item["reference"] == reference}
        if data_hashes != {pin}:
            raise ValueError(f"Chart {reference!r} differs from the original CSV hash pinned independently in the brief.")
    inputs.snapshot("brief" + path.suffix.lower(), data)
    images = []
    for name, count in Counter(brief.get("required_images", ())).items():
        alternatives = [inline_text(node["c"][1]) for node in nodes(ast["blocks"])
                        if node["t"] == "Image" and node["c"][2][0] == name]
        if len(alternatives) < count or any(not alt.strip() for alt in alternatives[:count]):
            raise ValueError(f"Brief image {name!r} requires {count} matching source image(s) with alternative text.")
        images.extend((name, alt) for alt in alternatives[:count])
    inputs.brief = {"sha256": sha256(data), "specification": brief, "paper": actual_paper, "images": images}


def figure_tags(document):
    return Counter(document.xref_get_key(xref, "Alt")[1] for xref in range(1, document.xref_length())
                   if document.xref_get_key(xref, "S") == ("name", "/Figure"))


def assess_brief(inputs, args, document, ast, nodes, inline_text, text, structure, source_report, chart_report,
                 *, tags=None, page_text=None):
    brief = inputs.brief["specification"]
    results = []

    def result(kind, expected, verified, *, observed=None, **extra):
        value = {"requirement": kind, "expected": expected,
                 "status": "review" if verified is None else "verified" if verified else "unsatisfied", **extra}
        if observed is not None:
            value["observed"] = observed
        results.append(value)

    for name, value in (("profile", args.profile), ("lang", inputs.lang), ("paper", inputs.brief["paper"])):
        if name in brief:
            # The stock and language are checked on the produced pages/catalog.
            if name == "paper":
                from check_layout import PAPER_SIZES, PROFILES
                from math import isclose

                stock = sorted(PAPER_SIZES.get(value, PROFILES[args.profile][0]))
                observed = sorted({tuple(sorted((page.rect.width, page.rect.height))) for page in document})
                match = all(isclose(a, b, abs_tol=1.5) for size in observed for a, b in zip(size, stock))
            elif name == "lang":
                _, observed = document.xref_get_key(document.pdf_catalog(), "Lang")
                # Typst may emit only the primary subtag when the region is a
                # script or numeric region unsupported by its text setting.
                match = value.lower() == observed.lower()
            else:
                observed, match = value, True
            result(name, brief[name], match, observed=observed)
    if "max_pages" in brief:
        result("max_pages", brief["max_pages"], len(document) <= brief["max_pages"], observed=len(document))
    anchors, tables, _ = inventory(ast, nodes, inline_text)
    findings = source_report["findings"]
    headings = Counter(text for kind, text in anchors if kind == "headings")
    headings.subtract(item["expected"] for item in findings if item.get("kind") == "headings")
    failed_tables = {item["table"] for item in findings
                     if item["code"] in {"table-structure-missing", "table-column-missing", "table-column-extra"}}
    failed_rows = {(item["table"], event["source_row"]) for item in findings
                   if item["code"] in {"table-row-missing", "table-row-order", "table-cell-mismatch"}
                   for event in item.get("occurrences", [item])}
    rows = Counter(row for number, table in enumerate(tables, 1) if number not in failed_tables
                   for i, row in enumerate(table.body_rows, table.header_count + 1) if (number, i) not in failed_rows)
    for name, observed in (("required_headings", headings), ("required_rows", rows)):
        requested = Counter(tuple(map(normalized, v)) if isinstance(v, list) else normalized(v)
                            for v in brief.get(name, ()))
        for expected, count in requested.items():
            result(name, list(expected) if isinstance(expected, tuple) else expected,
                   observed[expected] >= count, observed=max(0, observed[expected]), minimum=count)
    if required := brief.get("required_text"):
        has_toc = bool(ast["meta"].get("omni-toc"))
        flows = body_lines(document, text, args.profile, args.paper, has_toc,
                           toc_annotations(structure), note_patterns(ast, nodes, inline_text), page_text=page_text)
        # Use the same reading-order candidates as the source-fidelity check.
        for anchor, count in Counter(map(normalized, required)).items():
            expression = r"(?<!\w)" + r"\s+".join(map(word_pattern, anchor.split())) + r"(?!\w)"
            observed = max(sum(1 for _ in re.finditer(expression, "\n".join(lines))) for lines, _ in flows)
            result("required_text", anchor, observed >= count, observed=observed, minimum=count)
    observed_charts = Counter(item["reference"] for item in chart_report["assets"] if item["figure_tag"] == "verified")
    for name, count in Counter(brief.get("required_charts", ())).items():
        result("required_charts", name, observed_charts[name] >= count, observed=observed_charts[name], minimum=count)
    for name, pin in brief.get("chart_data_sha256", {}).items():
        result("chart_data_sha256", pin, True, chart=name)
    if tags is None and inputs.brief["images"]:
        tags = figure_tags(document)
        tags.subtract(item["alt"] for item in chart_report["assets"] if item["figure_tag"] == "verified")
        tags.subtract(item["alt"] for item in inputs.math)
    for reference, alt in inputs.brief["images"]:
        result("required_images", reference, tags[alt] > 0, alternative=alt)
        tags[alt] -= 1
    for field in ("audience", "purpose", "tone"):
        if field in brief:
            result(field, brief[field], None, review_key=f"brief: {field}")
    for index, value in enumerate(brief.get("review", ()), 1):
        result("review", value, None, review_key=f"brief: review {index}")
    return {"status": "fail" if any(item["status"] == "unsatisfied" for item in results) else "pass",
            "sha256": inputs.brief["sha256"], "requirements": results}
