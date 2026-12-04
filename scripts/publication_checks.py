"""Check observable source properties and render review pages for a PDF candidate."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
from statistics import median
import sys

from publish_pdf import publish_new
from source_fidelity import inventory, normalized, source_checks
from authoring_brief import CHECKLISTS, assess_brief


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def figure_checks(document, figures):
    tags = Counter(document.xref_get_key(xref, "Alt")[1] for xref in range(1, document.xref_length())
                   if document.xref_get_key(xref, "S") == ("name", "/Figure"))
    assets = []
    for figure in figures:
        alt = figure["alt"]
        visible_tag = tags[alt] > 0
        tags[alt] -= 1
        assets.append({**figure, "svg_verification": "verified", "figure_tag": "verified" if visible_tag else "missing",
                       "visual_review": "pending"})
    return {"status": "pass" if all(item["figure_tag"] == "verified" for item in assets) else "fail", "assets": assets}


def prose_advisories(document, manuscript, nodes, inline_text, profile):
    from pymupdf import TEXTFLAGS_DICT, TEXT_PRESERVE_IMAGES

    if profile not in {"report", "book", "thesis", "scientific-article", "manual", "large-print"}:
        return []
    anchors, _, _ = inventory(manuscript, nodes, inline_text)
    paragraphs = {text for kind, text in anchors if kind == "plain paragraphs" and len(text) > 140}
    findings = []
    for page in document:
        for block in page.get_text("dict", flags=TEXTFLAGS_DICT & ~TEXT_PRESERVE_IMAGES)["blocks"]:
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


def verify(args, source, work, candidate, engine, run, tool, nodes, inline_text, weasy_environment):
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
            manuscript = json.loads(ast.read_text(encoding="utf-8"))
            report["visual_review"]["advisories"] = prose_advisories(document, manuscript, nodes, inline_text, args.profile)
            text = run([tool("pdftotext"), "-layout", candidate, "-"], capture_output=True).stdout
            structure = ""
            if (manuscript.get("meta", {}).get("omni-toc")
                    or any(node["t"] == "Table" for node in nodes(manuscript["blocks"]))):
                pdfinfo = tool("pdfinfo")
                version = run([pdfinfo, "-v"], capture_output=True)
                report["tools"]["pdfinfo"] = (version.stdout or version.stderr).splitlines()[0]
                structure = run([pdfinfo, "-enc", "UTF-8", "-struct-text", candidate],
                                capture_output=True, check=False).stdout
            checks["source_anchors"] = source_checks(document, manuscript, nodes, inline_text, text,
                                                      profile=args.profile, paper=args.paper, structure_text=structure)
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
            if inputs.charts:
                checks["charts"] = figure_checks(document, inputs.charts)
                manual["chart legibility, data and captions"] = len(inputs.charts)
            if inputs.math:
                equations = figure_checks(document, inputs.math)
                checks["math_svg"] = {"status": equations["status"], "equations": equations["assets"],
                                      "visual_review": "pending"}
                manual["SVG equations and alternatives"] = len(inputs.math)
            if inputs.brief:
                checks["brief"] = assess_brief(inputs, args, document, manuscript, nodes, inline_text, text, structure,
                                               checks["source_anchors"], checks.get("charts", {"assets": []}))
                for requirement in checks["brief"]["requirements"]:
                    if requirement["status"] == "review":
                        manual[requirement["review_key"]] = 1
        else:
            checks["source_anchors"] = {"status": "manual-review", "reason": "No Markdown source inventory for native inputs."}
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
