"""Publish paired long-document trials and measure revision preservation."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from threading import Lock
from time import perf_counter
import unicodedata

from long_document_sources import preprint_source, report_source, thesis_source

ROOT = Path(__file__).resolve().parents[1]
# PyMuPDF requires serial access within this process. Renderer subprocesses run concurrently.
PDF_LOCK = Lock()
PROFILES = {
    "report": ("typst", ("--profile", "report", "--running-head"), (15, 20)),
    "preprint": ("tectonic", ("--anonymous",), (6, 10)),
    "thesis": ("typst", ("--profile", "thesis", "--toc", "--toc-depth", "1",
                         "--paper", "a4", "--running-head", "--allow-blank", "1"), (26, 34)),
}


def normalized(text):
    return " ".join(unicodedata.normalize("NFC", text.replace("\u00ad", "")).split())


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def tool(name):
    return shutil.which(os.environ.get("OMNIPDF_" + name.upper()) or name)


def output_text(path):
    return subprocess.check_output([tool("pdftotext"), "-layout", "-enc", "UTF-8", path, "-"],
                                   encoding="utf-8", timeout=60)


def fixture(directory, profile, revised):
    if profile == "preprint":
        template = (ROOT / "assets/scientific-preprint.tex").read_text(encoding="utf-8")
        return preprint_source(directory, revised, template)
    generate = report_source if profile == "report" else thesis_source
    return generate(directory, revised)


def independent_checks(profile, path, plan):
    import pymupdf as pdf

    text = output_text(path)
    lines = {" ".join(line.split()) for line in text.splitlines()}
    flat = normalized(text)
    with pdf.open(path) as document:
        if profile == "report":
            for row in plan["rows"]:
                expected = " ".join(row)
                require(expected in lines, f"The observation register lost {expected!r}.")
            table_pages = sum(bool(re.search(r"^\s*H-\d{3}\s", page, re.MULTILINE)) for page in text.split("\f"))
            require(table_pages >= 3, "The observation register must span at least three pages.")
            require(document[0].get_image_info() or len(document[0].get_drawings()) > 20,
                    "The chart is missing.")
            require(any(link.get("uri") for page in document for link in page.get_links()), "The external link is missing.")
            require("The sample excludes aborted windows." in flat, "The report's footnote is missing.")
            return {"verified_observations": len(plan["rows"]), "register_pages": table_pages}
        if profile == "preprint":
            for i, baseline, adjusted in plan["rows"]:
                expected = f"{i:02d} {baseline:.1f} {adjusted:.1f}"
                require(expected in lines, f"The results table lost {expected!r}.")
            marker = f"from {plan['means'][0]:.2f} to {plan['means'][1]:.2f} dB"
            require(marker in flat and "??" not in text, "A mean or a cross-reference is missing.")
            require("Equation (1)" in flat and "Figure 1" in flat and "Table 1" in flat,
                    "Expected equation, figure and table references are not resolved.")
            require("Synthetic bench protocol." in flat and "Synthetic release ledger." in flat,
                    "Both references must be present in the bibliography.")
            require("Appendix" in flat or "Record integrity checklist" in flat, "The appendix is missing.")
            return {"verified_observations": len(plan["rows"]), "formula_references": 3,
                    "bibliography_entries": 2}
        chapter_pages = []
        outline = {normalized(title): page for _, title, page in document.get_toc()}
        for heading, italian, french, *_ in plan["chapters"]:
            require(heading in outline, f"The outline lacks {heading}.")
            chapter_pages.append(outline[heading])
            require(italian in flat and french in flat, f"Accented text changed in {heading}.")
        require(len(set(chapter_pages)) == len(chapter_pages) and chapter_pages == sorted(chapter_pages),
                "Chapter openings must be distinct and ordered.")
        require(plan["title"] in flat, "The thesis title is missing.")
        return {"chapter_opening_pages": chapter_pages, "languages_sampled": ["English", "Italian", "French"]}


def build_variant(profile, directory, revised):
    engine, flags, limits = PROFILES[profile]
    directory.mkdir()
    source, plan = fixture(directory, profile, revised)
    output = directory / f"{profile}.pdf"
    command = [sys.executable, ROOT / "scripts/typeset.py", source, output,
               "--quality", "publication", "--engine", engine, *flags]
    start = perf_counter()
    result = subprocess.run(command, timeout=180, capture_output=True, encoding="utf-8")
    (directory / "render.log").write_text(result.stdout + result.stderr, encoding="utf-8")
    qa_path = output.with_suffix(".qa.json")
    qa = json.loads(qa_path.read_text(encoding="utf-8")) if qa_path.exists() else {}
    if result.returncode:
        findings = [(item["code"], item.get("page")) for item in qa.get("layout", {}).get("findings", ())]
        anchors = qa.get("checks", {}).get("source_anchors", {}).get("findings", ())
        raise ValueError(f"{result.stderr.strip()} Layout: {findings}. Source: {list(anchors)[:3]}")
    require(qa["status"] == "ready-for-visual-review" and qa["candidate_sha256"] == digest(output),
            "The publication report does not match the candidate.")
    require(limits[0] <= qa["pages"] <= limits[1], f"{profile} produced {qa['pages']} pages, expected {limits}.")
    with PDF_LOCK:
        independent = independent_checks(profile, output, plan)
    return {
        "pdf_sha256": qa["candidate_sha256"], "source_sha256": qa["source_sha256"],
        "pages": qa["pages"], "engine": engine, "tools": qa["tools"],
        "build_seconds": round(perf_counter() - start, 3), "title": plan.get("title"),
        "layout_findings": len(qa["layout"]["findings"]), "review": qa["visual_review"]["status"],
        "observed_source_checks": qa["checks"]["source_anchors"],
        "independent_checks": independent,
    }


def run_trial(profile, output):
    directory = output / profile
    directory.mkdir()
    base = build_variant(profile, directory / "base", False)
    revision = build_variant(profile, directory / "revision", True)
    require(base["pdf_sha256"] != revision["pdf_sha256"] and base["source_sha256"] != revision["source_sha256"],
            "The revision must produce a distinct source and PDF.")
    lookup = "independent_checks"
    if profile == "report":
        require(revision[lookup]["verified_observations"] - base[lookup]["verified_observations"] == 11,
                "The revised register must add eleven records.")
    elif profile == "preprint":
        require(revision[lookup]["verified_observations"] - base[lookup]["verified_observations"] == 2,
                "The revised paper must add two held-out blocks.")
    else:
        require(base["title"] != revision["title"], "The revision must change the thesis title.")
    evidence = {"profile": profile, "planned_revisions": 1, "build_attempts": 2, "base": base, "revision": revision}
    (directory / "evidence.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    return f"{base['pages']} then {revision['pages']} pages, two accepted builds, independent content checks passed"


def check_profile(profile, output):
    engine, _, _ = PROFILES[profile]
    names = [engine, "qpdf", "pdftotext", "pdffonts", "pdfinfo"]
    if profile != "preprint":
        names.append("pandoc")
    missing = [name for name in names if not tool(name)]
    if missing:
        status, detail = "skip", "Missing " + ", ".join(missing)
    else:
        try:
            status, detail = "pass", run_trial(profile, output)
        except (OSError, ValueError, ImportError, KeyError, subprocess.SubprocessError) as error:
            status, detail = "fail", str(error)
    return {"name": profile, "status": status, "detail": detail}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=PROFILES, action="append")
    parser.add_argument("--output-dir", type=Path, help="fresh directory that will retain PDFs, sources and reports")
    parser.add_argument("--tex", help="Tectonic executable outside PATH")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if args.tex:
        os.environ["OMNIPDF_TECTONIC"] = args.tex
    cases = args.case or tuple(PROFILES)
    with tempfile.TemporaryDirectory(prefix="omnipdf-long-") as ephemeral:
        output = args.output_dir.resolve() if args.output_dir else Path(ephemeral)
        if args.output_dir:
            output.mkdir()
        with ThreadPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
            results = list(pool.map(partial(check_profile, output=output), dict.fromkeys(cases)))
    if args.json:
        print(json.dumps(results, indent=2))
    else:
        for row in results:
            print(f"{row['status'].upper()} {row['name']}: {row['detail']}")
    return 1 if any(row["status"] == "fail" for row in results) else 2 if any(row["status"] == "skip" for row in results) else 0


if __name__ == "__main__":
    sys.exit(main())
