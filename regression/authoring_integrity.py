"""Reproduce the reported authoring defects through the public typesetting command."""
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
    result = cli(ROOT / "examples/first-report.md", dst, "--quality", "publication", "--engine", "typst")
    assert result.returncode == 0, result.stderr
    report = json.loads(dst.with_suffix(".qa.json").read_text())
    assert report["status"] == "ready-for-visual-review"
    assert report["candidate_sha256"] == hashlib.sha256(dst.read_bytes()).hexdigest()
    assert report["checks"]["source_anchors"]["checked"]["simple table rows"] == 4
    assert report["visual_review"]["status"] == "pending"
    assert list(dst.with_suffix(".qa-pages").glob("*.png"))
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
    assert {"code": "table-row-unverified", "expected": ["42000", "12000"]} in findings, findings
    return "A stylesheet that hid the data produced an exact missing-row finding and no final PDF"


def publication_rejects_missing_image(work):
    source, output = work / "missing.md", work / "missing.pdf"
    source.write_text("# A report\n\n![A chart that must be present](unavailable.svg)\n", encoding="utf-8")
    result = cli(source, output, "--quality", "publication", "--engine", "weasyprint")
    assert result.returncode == 1 and not output.exists(), result.stderr
    report = json.loads(output.with_suffix(".qa.json").read_text())
    assert report["status"] == "incomplete" and "asset or rendering error" in report["error"]
    return "An unavailable image stopped the publication build and produced an incomplete status"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    checks = [
        ("raw HTML table", raw_table, ("typst", "weasyprint")),
        ("nested Typst contents", lambda work: nested_toc(work, "typst"), ("typst",)),
        ("nested HTML contents", lambda work: nested_toc(work, "weasyprint"), ("weasyprint",)),
        ("profile-compatible math diagnosis", unsupported_math, ()),
        ("verified first report", publication, ("typst", "qpdf", "pdffonts")),
        ("publication blocks missing table", publication_rejects_loss, ("weasyprint", "qpdf", "pdffonts")),
        ("publication blocks missing images", publication_rejects_missing_image, ("weasyprint",)),
    ]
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
