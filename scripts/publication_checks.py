"""Check observable source properties and render review pages for a PDF candidate."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys

from publish_pdf import publish_new
from source_fidelity import source_checks


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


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
            manuscript = json.loads(ast.read_text(encoding="utf-8"))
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
