"""Exercise native HTML source fidelity and optional version evidence through the CLI."""

if not __debug__:
    raise SystemExit("Run regressions without -O or PYTHONOPTIMIZE so all checks execute.")
import argparse
from importlib.util import find_spec
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
MANUSCRIPT = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Audit control</title>
<body><main>
<h1>Board allocations</h1>
<p>This paragraph identifies the approved allocation and explains how the board can apply the signed decision during the coming quarter.</p>
<ol><li>Review the candidate package.<li>Approve the final payment after delivery.</ol>
<table><thead><tr><th>Activity<th>Approved amount</thead>
<tbody><tr><td>Records conversion<td>77,001<br>euros
<tr><td>Help desk<td>46,591 euros</tbody></table>
<p>Visit the <a href="https://example.com/decisions">decision register</a> for the signed record.</p>
<pre>Example log entry requiring visual review.</pre>
</main></body></html>
"""


def typeset(work, title, *, env=None, extra=()):
    source = work / "control.html"
    source.write_text(MANUSCRIPT, encoding="utf-8")
    destination = work / f"{title}.pdf"
    result = subprocess.run([sys.executable, ROOT / "scripts" / "typeset.py", source, destination,
                             "--quality", "publication", *extra], capture_output=True,
                            encoding="utf-8", timeout=90, env=env)
    report = json.loads(destination.with_suffix(".qa.json").read_text(encoding="utf-8"))
    return result, report, destination


def html_fidelity(work):
    result, report, destination = typeset(work, "proof", extra=("--key-column", "1"))
    assert result.returncode == 0 and destination.exists(), (result.stderr, report.get("checks"), report.get("layout", {}).get("findings"))
    anchors = report["checks"]["source_anchors"]
    assert anchors["status"] == "partial" and not anchors["findings"], anchors
    assert anchors["checked"]["headings"] == 1, anchors
    assert anchors["checked"]["plain paragraphs"] == 4, anchors
    assert anchors["checked"]["external link destinations"] == 1, anchors
    assert anchors["checked"]["simple table rows"] == 3, anchors
    assert anchors["tables"][0]["key_column"]["sha256_match"] is True, anchors
    assert anchors["manual_review"]["HTML <pre> content"] == 1, anchors
    assert "pandoc" not in report["tools"], report

    for name, rule in (("missing-prose", "main > p:first-of-type { display: none; }"),
                       ("missing-table-column", "td:last-child { display: none; }"),
                       ("missing-link", "main > p:last-of-type { display: none; }")):
        css = work / f"{name}.css"
        css.write_text(rule, encoding="utf-8")
        result, report, destination = typeset(work, name, extra=("--css", css))
        assert result.returncode == 1 and not destination.exists(), (result.stderr, report)
        anchors = report["checks"]["source_anchors"]
        assert anchors["status"] in {"fail", "inconclusive"} and anchors["findings"], anchors
        if name == "missing-link":
            assert any(item["code"] == "external-link-missing" for item in anchors["findings"]), anchors
    result, report, destination = typeset(work, "invalid-key", extra=("--key-column", "50"))
    assert result.returncode == 1 and not destination.exists(), (result.stderr, report)
    assert report["status"] == "incomplete" and "widest source table has 2" in report["error"], report
    return "Native HTML prose, wrapped table cells and links verified; CSS omissions and invalid key column withheld the PDF"


def empty_version(work):
    real_qpdf = os.environ.get("OMNIPDF_QPDF") or shutil.which("qpdf")
    if os.name == "nt":
        shim = work / "quiet-qpdf.cmd"
        shim.write_text(f'@echo off\nif "%~1"=="--version" exit /b 0\n"{real_qpdf}" %*\n', encoding="utf-8")
    else:
        shim = work / "quiet-qpdf"
        shim.write_text(f'#!/bin/sh\n[ "$1" = --version ] && exit 0\nexec {shlex.quote(real_qpdf)} "$@"\n', encoding="utf-8")
        shim.chmod(0o755)
    result, report, destination = typeset(work, "quiet-version", env={**os.environ, "OMNIPDF_QPDF": str(shim)})
    assert result.returncode == 0 and destination.exists(), (result.stderr, report)
    assert report["status"] == "ready-for-visual-review" and report["tools"]["qpdf"] is None, report
    assert report["tools"]["pdftotext"], report
    return "qpdf verified the candidate while QA recorded its absent version as null; Poppler stderr version retained"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    results = []
    missing = [tool for tool in ("weasyprint", "qpdf", "pdffonts", "pdftotext", "pdfinfo")
               if not shutil.which(os.environ.get("OMNIPDF_" + tool.upper()) or tool)]
    if find_spec("pymupdf") is None:
        missing.append("PyMuPDF")
    with tempfile.TemporaryDirectory(prefix="omnipdf-native-publication-") as temporary:
        for test in (html_fidelity, empty_version):
            folder = Path(temporary) / test.__name__
            folder.mkdir()
            if missing:
                status, detail = "skip", ", ".join(missing) + " unavailable"
            else:
                try:
                    detail, status = test(folder), "pass"
                except Exception as error:
                    status, detail = "fail", str(error)
            results.append({"name": test.__name__.replace("_", " "), "status": status, "detail": detail})
    if args.json:
        print(json.dumps(results, indent=2))
    else:
        for result in results:
            print(result["status"].upper(), result["name"], result["detail"])
    return 1 if any(result["status"] == "fail" for result in results) else 2 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
