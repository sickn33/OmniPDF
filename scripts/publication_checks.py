"""Check observable source properties and render review pages for a PDF candidate."""
from collections import Counter
import json
import os
from pathlib import Path
import re
import shutil
from statistics import median

from check_layout import inspect_document, layout_options
from native_html import read_html
from publish_pdf import publish_new
from source_fidelity import PageText, inventory, normalized, source_checks
from table_fidelity import assess_tables, csv_table, pandoc_table, table_inventory
from authoring_brief import CHECKLISTS, assess_brief, figure_tags
from authoring_config import DEFAULT_PAPER, digest, margin_points
from tool_runtime import probe_version, weasy_environment


def figure_checks(document, figures, *, tags=None):
    if tags is None:
        tags = figure_tags(document)
    assets = []
    for figure in figures:
        alt = figure["alt"]
        visible_tag = tags[alt] > 0
        tags[alt] -= 1
        assets.append({**figure, "svg_verification": "verified", "figure_tag": "verified" if visible_tag else "missing",
                       "visual_review": "pending"})
    return {"status": "pass" if all(item["figure_tag"] == "verified" for item in assets) else "fail", "assets": assets}


def prose_advisories(document, manuscript, nodes, inline_text, profile, page_text=None):
    page_text = page_text or PageText()

    if profile not in {"report", "book", "thesis", "scientific-article", "manual", "large-print"}:
        return []
    anchors, _, _ = inventory(manuscript, nodes, inline_text)
    paragraphs = {text for kind, text in anchors if kind == "plain paragraphs" and len(text) > 140}
    findings = []
    for page in document:
        for block in page_text.read(page):
            lines = block.get("lines", [])
            if len(lines) < 3 or any(line["dir"] != (1.0, 0.0) for line in lines):
                continue
            fragments = ["".join(span["text"] for span in line["spans"]) for line in lines]
            final = fragments[-1].strip()
            widths = [line["bbox"][2] - line["bbox"][0] for line in lines]
            if (0 < len(final) <= 11 and widths[-1] < .12 * median(widths[:-1])
                    and normalized(" ".join(fragments)) in paragraphs):
                findings.append({"code": "short-final-prose-line", "page": page.number + 1, "text": final})
    return findings


def apply_csv_tables(manuscript, csv_tables):
    """Replace logical tables in document order with CSV-backed tables, appending any extras."""
    remaining = iter(csv_tables)

    def replace(node):
        if isinstance(node, dict):
            if node.get("t") == "Table":
                replacement = next(remaining, None)
                if replacement is not None:
                    updated = pandoc_table(replacement)
                    updated["c"][1] = node["c"][1]
                    return updated
                return node
            return {key: replace(value) for key, value in node.items()}
        if isinstance(node, list):
            return [replace(item) for item in node]
        return node

    manuscript["blocks"] = replace(manuscript["blocks"])
    for extra in remaining:
        manuscript["blocks"].append(pandoc_table(extra))


def verify(args, source, work, candidate, engine, run, tool, nodes, inline_text, validation=None):
    try:
        import pymupdf as pdf
    except ImportError as error:
        raise ValueError("Publication checks require PyMuPDF in the selected Python.") from error

    checks = {}
    report = {"schema": 1, "source": str(source), "source_sha256": digest(source),
              "candidate_sha256": digest(candidate), "output": str(args.output.absolute()),
              "engine": engine, "requested_engine": args.engine, "profile": args.profile, "checks": checks,
              "visual_review": {"status": "pending", "scope": "Review all pages and verify reader-facing content.",
                                "previews": []}}
    report["build_inputs"] = []
    for path, fingerprint in sorted(args.design.files.items()):
        # A Windows file on another volume has no relative path from the manuscript.
        if path.anchor == source.anchor:
            relative = Path(os.path.relpath(path, source.parent)).as_posix()
            report["build_inputs"].append({"path": relative, "sha256": fingerprint})
    skill = Path(__file__).resolve().parents[1]
    report["omnipdf_version"] = re.search(r'^  version: "([^"]+)"',
                                          (skill / "SKILL.md").read_text(encoding="utf-8"), re.M)[1]
    report["visual_review"]["checklist"] = [CHECKLISTS["latex-preprint" if engine == "tectonic" else args.profile]]
    report["tools"] = {}

    def record_version(name):
        status, banner = probe_version(name, tool(name), env=weasy_environment() if name == "weasyprint" else None)
        report["tools"][name] = banner if status == 0 else None

    for name in (engine, "qpdf", "pdftotext"):
        record_version(name)
    ast = work / "source.json"
    native_html = source.suffix.lower() in {".htm", ".html"}
    if ast.exists():
        record_version("pandoc")

    run([tool("qpdf"), "--check", candidate], capture_output=True)
    checks["pdf_structure"] = {"status": "pass"}
    checks["page_count"] = {"status": "pass", "expected": args.expect_pages} if args.expect_pages else {"status": "not-requested"}
    checks["pdf_ua_1"] = {"status": "not-requested"}
    if validation:
        checks["pdf_ua_1"] = {key: validation[key] for key in ("status", "flavour", "profile", "compliant", "validator")}
        # The validator's own report is published beside the QA record, so a
        # reviewer can re-read the clause results behind this verdict.
        checks["pdf_ua_1"]["report"] = {"file": args.validator_report.name, "sha256": validation["report_sha256"]}

    options_argv = [str(candidate), "--profile", "latex-preprint" if engine == "tectonic" else args.profile]
    if args.paper or args.margin:
        options_argv += ["--paper", args.paper or DEFAULT_PAPER.get(args.profile, "a4")]
    if args.orientation:
        options_argv.extend(("--orientation", args.orientation))
    if args.margin:
        options_argv.extend(("--margins", *map(str, margin_points(args.margin))))
    for family in sorted(set(args.design.fonts.values()) | args.design.font_aliases):
        options_argv.extend(("--custom-font", family))
    if args.running_head:
        options_argv.append("--running-head")
    if args.anonymous:
        options_argv.append("--anonymous")
    for option in ("allow_blank", "allow_missing_head", "expect_head"):
        for value in getattr(args, option):
            options_argv.extend(("--" + option.replace("_", "-"), str(value)))
    _, options, heads = layout_options(options_argv)
    with pdf.open(candidate) as document:
        try:
            report["layout"] = inspect_document(pdf, document, options, heads)
        except RuntimeError as error:
            raise ValueError(f"Unable to run the layout checks: {error}") from error
        report["layout"].pop("pdf", None)
        report["layout"]["review_options"] = {name: getattr(args, name) for name in
                                              ("allow_blank", "allow_missing_head", "expect_head", "anonymous")}
        checks["layout"] = {"status": "fail" if report["layout"]["findings"] else "pass"}
        report["pages"] = len(document)
        if args.expect_pages:
            checks["page_count"]["observed"] = len(document)
        csv_tables = [csv_table(path) for path in getattr(args, "table_csv", ())]
        if ast.exists() or native_html:
            if native_html:
                manuscript, manual_html = read_html(source)
                if args.css:
                    manual_html["HTML stylesheet effects and generated content"] += 1
            else:
                manuscript = json.loads(ast.read_text(encoding="utf-8"))
            page_text = PageText()
            page_text.margins = options.margins
            report["visual_review"]["advisories"] = prose_advisories(document, manuscript, nodes, inline_text,
                                                                    args.profile, page_text)
            if csv_tables:
                apply_csv_tables(manuscript, csv_tables)
            text = run([tool("pdftotext"), "-layout", candidate, "-"], capture_output=True).stdout
            structure = ""
            tables = [node for node in nodes(manuscript["blocks"]) if node["t"] == "Table"]
            if args.key_column is not None:
                widest = max((len(table["c"][2]) for table in tables), default=0)
                if widest < args.key_column:
                    detail = f"The widest source table has {widest} column(s)." if widest else "No source table was found."
                    raise ValueError(f"--key-column {args.key_column} does not identify a source column. {detail}")
            if manuscript.get("meta", {}).get("omni-toc") or tables:
                record_version("pdfinfo")
                structure = run([tool("pdfinfo"), "-enc", "UTF-8", "-struct-text", candidate],
                                capture_output=True, check=False).stdout
            anchors = source_checks(document, manuscript, nodes, inline_text, text, profile=args.profile,
                                    paper=args.paper, structure_text=structure, key_column=args.key_column,
                                    page_text=page_text)
            checks["source_anchors"] = anchors
            if native_html and manual_html:
                anchors["manual_review"].update(manual_html)
                if anchors["status"] in {"pass", "not-applicable"}:
                    anchors["status"] = "partial" if anchors["checked"] else "manual-review"
        if ast.exists():
            inputs = args.design
            report["theme"] = inputs.palette_record()
            report["language"] = inputs.lang
            if inputs.brand:
                report["brand"] = inputs.brand
            manual = checks["source_anchors"]["manual_review"]
            if inputs.logo:
                manual["brand logo"] = 1
            for n, preference in enumerate(inputs.brand.get("editorial_preferences", ()), 1):
                report["visual_review"]["checklist"].append(preference)
                manual[f"brand: editorial preference {n}"] = 1
            tags = figure_tags(document) if inputs.charts or inputs.math or (inputs.brief and inputs.brief["images"]) else Counter()
            if inputs.charts:
                checks["charts"] = figure_checks(document, inputs.charts, tags=tags)
                manual["chart legibility, data and captions"] = len(inputs.charts)
            if inputs.math:
                equations = figure_checks(document, inputs.math, tags=tags)
                checks["math_svg"] = {"status": equations["status"], "equations": equations["assets"],
                                      "visual_review": "pending"}
                manual["SVG equations and alternatives"] = len(inputs.math)
            if inputs.brief:
                checks["brief"] = assess_brief(inputs, args, document, manuscript, nodes, inline_text, text, structure,
                                               checks["source_anchors"], checks.get("charts", {"assets": []}),
                                               tags=tags, page_text=page_text)
                for requirement in checks["brief"]["requirements"]:
                    if requirement["status"] == "review":
                        manual[requirement["review_key"]] = 1
        elif not native_html and csv_tables:
            if args.key_column is not None:
                widest = max((table.columns for table in csv_tables), default=0)
                if widest < args.key_column:
                    detail = f"The widest source table has {widest} column(s)." if widest else "No source table was found."
                    raise ValueError(f"--key-column {args.key_column} does not identify a source column. {detail}")
            text = run([tool("pdftotext"), "-layout", candidate, "-"], capture_output=True).stdout
            record_version("pdfinfo")
            structure = run([tool("pdfinfo"), "-enc", "UTF-8", "-struct-text", candidate],
                            capture_output=True, check=False).stdout
            checked = Counter()
            problems = []
            summaries = []
            advisories = []
            for summary, findings, warnings in assess_tables(document, csv_tables, structure, args.key_column, text,
                                                              inventory="partial"):
                summaries.append(summary)
                checked["simple table rows"] += summary["rows_verified"]
                checked["partially verified table rows"] += summary["rows_partially_verified"]
                problems.extend(findings)
                advisories.extend(warnings)
            checked = +checked
            manual = {"native source content": 1}
            status = ("fail" if any(item["assessment"] != "inconclusive" for item in problems)
                      else "inconclusive" if problems else "partial" if checked and manual
                      else "pass" if checked else "manual-review")
            checks["source_anchors"] = {
                "status": status, "checked": dict(checked), "manual_review": manual,
                "findings": problems, "tables": summaries, "table_inventory": table_inventory(summaries),
                "advisories": advisories,
            }
        elif not native_html:
            checks["source_anchors"] = {"status": "manual-review", "reason": "No automatic source inventory for this native format."}
        previews = work / "preview"
        previews.mkdir()
        for index, page in enumerate(document, 1):
            # Bound thumbnail dimensions even for unusually large or custom stock.
            scale = min(1.25, 1440 / max(page.rect.width, page.rect.height))
            file = previews / f"page-{index:04d}.png"
            page.get_pixmap(matrix=pdf.Matrix(scale, scale), alpha=False).save(file)
            report["visual_review"]["previews"].append({"page": index, "file": file.name, "sha256": digest(file)})
    report["visual_review"]["preview_directory"] = str(args.preview_dir)
    report["visual_review"]["pages_rendered"] = report["pages"]
    report["status"] = "checks-failed" if any(item["status"] in {"fail", "inconclusive"} for item in checks.values()) else "ready-for-visual-review"
    return report


def publish_report(report, work, destination):
    file = work / "report.json"
    file.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    publish_new(file, destination)


def publish_previews(work, destination):
    destination.mkdir()
    try:
        for page in sorted((work / "preview").glob("*.png")):
            publish_new(page, destination / page.name)
    except BaseException:
        shutil.rmtree(destination)
        raise
