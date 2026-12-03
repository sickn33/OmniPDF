"""Check observable source properties and render review pages for a PDF candidate."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
import unicodedata

from publish_pdf import publish_new


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def normalized(text):
    # Expand common PDF ligatures without folding accents, signs or superscripts.
    ligatures = str.maketrans({"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl"})
    text = unicodedata.normalize("NFC", text.translate(ligatures))
    return " ".join(text.replace("\u00ad", "").split())


def simple_table_rows(table, inline_text):
    _, specs, head, bodies, foot = table["c"][1:]
    for row in [*head[1], *(row for body in bodies for row in [*body[2], *body[3]]), *foot[1]]:
        cells = row[1]
        if len(cells) != len(specs) or any(cell[2:4] != [1, 1] or len(cell[4]) != 1 for cell in cells):
            yield None
            continue
        labels = [normalized(inline_text(cell[4])) for cell in cells]
        yield labels if all(0 < len(label) <= 32 for label in labels) else None


def source_checks(document, ast, nodes, inline_text, layout_text):
    extracted = "\n".join(page.get_text(sort=True) for page in document)
    text_samples = [normalized(text) for text in (extracted, layout_text)]
    text_samples.extend(normalized(re.sub(r"(?<=\w)-[ \t]*\n\s*(?=\w)", "", text))
                        for text in (extracted, layout_text))
    headings = Counter(normalized(title) for _, title, _ in document.get_toc())
    rendered_rows = Counter(normalized(line) for line in layout_text.splitlines())
    uris = {link["uri"] for page in document for link in page.get_links() if link.get("uri")}
    checked = Counter()
    deferred = Counter()
    problems = []
    for node in nodes(ast["blocks"]):
        kind, payload = node["t"], node.get("c")
        if kind == "Header":
            label = normalized(inline_text(payload[2]))
            if not label:
                deferred["empty or nontext heading"] += 1
                continue
            checked["headings"] += 1
            if label not in headings and not any(label in sample for sample in text_samples):
                problems.append({"code": "heading-missing", "expected": label})
        elif kind == "Para":
            unsupported = {"Math", "Note", "Image", "Cite", "RawInline"}
            label = normalized(inline_text(payload))
            if len(label) >= 30 and not any(item["t"] in unsupported for item in nodes(payload)):
                checked["plain paragraphs"] += 1
                if not any(label in sample for sample in text_samples):
                    problems.append({"code": "plain-paragraph-unverified", "expected": label})
            else:
                deferred["short or complex paragraphs"] += 1
        elif kind == "Table":
            for row in simple_table_rows(node, inline_text):
                if row is None:
                    deferred["complex table rows"] += 1
                    continue
                checked["simple table rows"] += 1
                line = normalized(" ".join(row))
                if rendered_rows[line]:
                    rendered_rows[line] -= 1
                else:
                    problems.append({"code": "table-row-unverified", "expected": row})
        elif kind == "Link":
            target = payload[2][0]
            if target.startswith(("https://", "http://", "mailto:")):
                checked["external link destinations"] += 1
                if target not in uris:
                    problems.append({"code": "external-link-missing", "expected": target})
            else:
                deferred["internal or relative links"] += 1
        elif kind in {"Math", "Note", "Image", "Cite", "RawBlock", "RawInline"}:
            deferred[kind] += 1
    return {"status": "fail" if problems else ("pass" if checked else "not-applicable"),
            "checked": dict(checked), "manual_review": dict(deferred), "findings": problems}


def verify(args, source, work, candidate, engine, run, tool, nodes, inline_text, weasy_environment):
    try:
        import pymupdf as pdf
    except ImportError as error:
        raise ValueError("Publication checks require PyMuPDF in the selected Python.") from error

    checks = {}
    report = {"schema": 1, "source": str(source), "source_sha256": digest(source),
              "candidate_sha256": digest(candidate), "output": str(args.output.absolute()),
              "engine": engine, "requested_engine": args.engine, "profile": args.profile, "checks": checks,
              "visual_review": {"status": "pending", "scope": "Review all pages and verify reader-facing content."}}
    skill = Path(__file__).resolve().parents[1]
    report["omnipdf_version"] = re.search(r'^  version: "([^"]+)"',
                                          (skill / "SKILL.md").read_text(encoding="utf-8"), re.M)[1]
    for name in (engine, "qpdf", "pdftotext"):
        probe = run([tool(name), "-v" if name == "pdftotext" else "--version"], capture_output=True,
                    env=weasy_environment() if name == "weasyprint" else None)
        report.setdefault("tools", {})[name] = (probe.stdout or probe.stderr).splitlines()[0]
    if (work / "source.json").exists():
        probe = run([tool("pandoc"), "--version"], capture_output=True)
        report["tools"]["pandoc"] = probe.stdout.splitlines()[0]

    run([tool("qpdf"), "--check", candidate], capture_output=True)
    checks["pdf_structure"] = {"status": "pass"}
    checks["page_count"] = {"status": "pass", "expected": args.expect_pages} if args.expect_pages else {"status": "not-requested"}
    checks["pdf_ua_1"] = {"status": "pass"} if args.pdf_ua else {"status": "not-requested"}

    command = [sys.executable, skill / "scripts" / "check_layout.py", candidate, "--strict", "--json",
               "--profile", "latex-preprint" if engine == "tectonic" else args.profile]
    if args.paper:
        command += ["--paper", args.paper]
    if args.running_head:
        command.append("--running-head")
    if args.anonymous:
        command.append("--anonymous")
    for option in ("allow_blank", "allow_missing_head", "expect_head"):
        for value in getattr(args, option):
            command.extend(("--" + option.replace("_", "-"), str(value)))
    layout_check = run(command, capture_output=True, check=False)
    if not layout_check.stdout.strip():
        raise ValueError(f"Unable to run the layout checks: {layout_check.stderr.strip()}")
    report["layout"] = json.loads(layout_check.stdout)
    report["layout"].pop("pdf", None)
    report["layout"]["review_options"] = {name: getattr(args, name) for name in
                                          ("allow_blank", "allow_missing_head", "expect_head", "anonymous")}
    checks["layout"] = {"status": "fail" if layout_check.returncode else "pass"}
    with pdf.open(candidate) as document:
        report["pages"] = len(document)
        if args.expect_pages:
            checks["page_count"]["observed"] = len(document)
        ast = work / "source.json"
        if ast.exists():
            text = run([tool("pdftotext"), "-layout", candidate, "-"], capture_output=True).stdout
            checks["source_anchors"] = source_checks(document, json.loads(ast.read_text(encoding="utf-8")),
                                                      nodes, inline_text, text)
        else:
            checks["source_anchors"] = {"status": "manual-review", "reason": "No Markdown source inventory for native inputs."}
        previews = work / "preview"
        previews.mkdir()
        for index, page in enumerate(document, 1):
            # Bound thumbnail dimensions even for unusually large or custom stock.
            scale = min(1.25, 1440 / max(page.rect.width, page.rect.height))
            page.get_pixmap(matrix=pdf.Matrix(scale, scale), alpha=False).save(previews / f"page-{index:04d}.png")
    report["visual_review"]["preview_directory"] = str(args.preview_dir)
    report["visual_review"]["pages_rendered"] = report["pages"]
    report["status"] = "checks-failed" if any(item["status"] == "fail" for item in checks.values()) else "ready-for-visual-review"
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
