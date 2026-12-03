"""Compile new manuscripts through the executable genre profiles."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from smoke import require


ROOT = Path(__file__).resolve().parents[1]
A4 = (595.28, 841.89)
QUOTED_TITLE = 'A "quoted" author\'s note & appendix'
LETTER = """---
sender: [Riverside Workshop, 36 Harbor Approach]
recipient: [Nicola Price, Larkside Field Station]
date: 7 December 2026
closing: Sincerely,
signature: [Sam Fisher, Workshop Lead]
---

# Pickup confirmation {#subject}

Dear Nicola,

Please collect the instrument case and three new power adapters.
See [the subject](#subject) for the name of the request.
"""
THESIS = """---
title: A study of patch reefs
author: Evelyn Sato
degree: Master of Marine Science
department: Department of Field Studies
institution: Larkside College
abstract: This summary assesses ten shallow stations.
---

# A study of patch reefs

# Sampling

Each station was surveyed twice.

## Depth measurements

The north station was deepest.

# Discussion

Two sites were surveyed after rain.
"""
ARTICLE = """---
title: Drift during a spring survey
author: Nina Price
affiliation: Department of Electrical Studies
abstract: We recorded the variation in ten readings during a spring survey.
bibliography: references.bib
keywords: [survey, drift]
---

# Methods

We followed the station method in @norwood2025.

[$$ y = x + b $$]{alt="y equals x plus b"}

"""
BIBLIOGRAPHY = """@book{norwood2025,
  author = {Lina Norwood},
  title = {Field Survey Design},
  year = {2025},
  publisher = {Larkside Press}
}
"""
WIDE_SECTION = """
# All measurements

| Sample | Depth | Width | Sensor | Site  | Date  | Reading | Flag |
|--------|-------|-------|--------|-------|-------|---------|------|
| S103   | 3.4   | 4.5   | AP7    | Creek | Dec 1 | 104     | High |

# Following material

The conclusion should return to portrait.
"""
GENERAL = """---
title: Updated equipment walkthrough
seller: [Riverside Workshop, 36 Harbor Approach]
bill-to: [Sarah June, Larkside Field Station]
---

# Opening the case

1. Put the case on level ground.
2. Open all four clips.

| Part    | Quantity | Amount |
|:--------|---------:|-------:|
| Adapter | 2        | 43.00  |

::: {.invoice-total}
Total due 43.00
:::

# Closing the case

Press the clips into place.
"""


def typeset(directory, profile, engine, source, *extra):
    manuscript = directory / "new manuscript.md"
    manuscript.write_text(source, encoding="utf-8")
    output = directory / "generated.pdf"
    command = [sys.executable, ROOT / "scripts/typeset.py", manuscript, output,
               "--profile", profile, "--engine", engine, *extra]
    return output, subprocess.run(command, capture_output=True, encoding="utf-8", timeout=60)


def words(page):
    text = page.get_text().replace("\u200b", "").replace("\u00ad\n", "").replace("\u00ad", "")
    return " ".join(text.split())


def quoted_title(pdf):
    quotes = str.maketrans("‘’“”", "''\"\"")
    require(len(pdf) == 1, "The title proof did not fit one page")
    require(pdf.metadata["title"].translate(quotes) == QUOTED_TITLE,
            "The PDF title lost its punctuation")
    lines = [line.strip().translate(quotes) for line in pdf[0].get_text().splitlines()]
    require(lines.count(QUOTED_TITLE) == 2,
            "Expected one running head and one body title with matching punctuation")


def geometry(pdf, width, height):
    for page in pdf:
        require(abs(page.rect.width - width) < 1 and abs(page.rect.height - height) < 1,
                f"Unexpected page size {page.rect.width:g} × {page.rect.height:g} pt")


def letter(pdf):
    geometry(pdf, *A4)
    require(len(pdf) == 1, "Letter did not fit one page")
    text = words(pdf[0])
    expected = ("Riverside Workshop", "Larkside Field Station", "7 December 2026",
                "Pickup confirmation", "Dear Nicola", "three new power adapters",
                "Sincerely", "Sam Fisher", "Workshop Lead")
    cursor = 0
    for phrase in expected:
        index = text.find(phrase, cursor)
        require(index >= 0, f"Missing or out-of-order letter text: {phrase}")
        cursor = index + len(phrase)
    require(text.count("Pickup confirmation") == 1, "Duplicated subject")
    require(not any(line.strip() == "1" for line in pdf[0].get_text().splitlines()),
            "The first letter page has a folio")
    require(pdf[0].get_links(), "Subject link was lost")


def thesis(pdf):
    geometry(pdf, 612, 792)
    require(len(pdf) == 5, "Expected cover, abstract, contents and two chapters")
    require(all(phrase in words(pdf[0]) for phrase in ("A study of patch reefs", "Evelyn Sato",
                                                        "Master of Marine Science", "Larkside College")),
            "Cover lost source metadata")
    require("ten shallow stations" in words(pdf[1]), "Abstract is missing")
    require("Contents" in words(pdf[2]) and pdf[2].get_links(), "The linked contents are missing")
    require("north station was deepest" in words(pdf[3]), "The first chapter lost its subsection")
    require("surveyed after rain" in words(pdf[4]), "The second chapter did not open on a page")
    require(not any(line.strip() == "1" for line in pdf[0].get_text().splitlines()),
            "Thesis cover has a folio")


def article(pdf):
    geometry(pdf, *A4)
    text = " ".join(words(page) for page in pdf)
    for phrase in ("Department of Electrical Studies", "Abstract.",
                   "Norwood (2025)", "Field Survey Design", "All station records were retained."):
        require(phrase in text, f"Article lost supplied text: {phrase}")
    require(any("STIXTwoMath" in font[3] for page in pdf for font in page.get_fonts()),
            "Native math font is missing")
    require("(1)" in text, "Equation number is missing")
    require(any(word[0] > 305 and word[4] == "Observation" for word in pdf[0].get_text("words")),
            "The manuscript did not flow into the right column")


def wide_article(pdf):
    require(len(pdf) == 3, "Expected portrait, landscape table and portrait pages")
    geometry((pdf[0], pdf[2]), *A4)
    geometry((pdf[1],), *reversed(A4))
    require("S103" in words(pdf[1]) and "return to portrait" in words(pdf[2]),
            "The landscape insert lost its data or subsequent text")


def layout(pdf, profile):
    size = {"book": (419.53, 595.28), "slides": (864, 486), "poster": (1190.55, 1683.78)}
    geometry(pdf, *size.get(profile, A4))
    require(all(marker in " ".join(words(page) for page in pdf)
                for marker in ("Updated equipment walkthrough", "Put the case", "Press the clips")),
            f"{profile} lost manuscript content")
    if profile == "slides":
        require(len(pdf) == 3 and "Opening the case" in words(pdf[1]) and
                "Closing the case" in words(pdf[2]), "Slide boundaries did not follow section starts")
    if profile == "invoice":
        require(all(phrase in words(pdf[0]) for phrase in ("Riverside Workshop", "Larkside Field Station",
                                                            "Total due 43.00")),
                "Invoice lost billing data")
    if profile == "large-print":
        sizes = [span["size"] for block in pdf[0].get_text("dict")["blocks"] if "lines" in block
                 for line in block["lines"] for span in line["spans"] if "Put the case" in span["text"]]
        require(sizes and min(sizes) >= 17.9, "Large-print body is smaller than 18 pt")


def run_case(pymupdf, profile, engine, source, inspect=None, extra=(), *,
             description=None, expected_error=None):
    label = description or profile
    row = {"name": f"{label} / {engine}"}
    tools = ("pandoc", engine)
    missing = [exe for exe in tools if not shutil.which(os.environ.get("OMNIPDF_" + exe.upper(), exe))]
    if missing and not (profile == "scientific-article" and engine == "weasyprint"):
        return {**row, "status": "skip", "detail": f"Missing executables: {', '.join(missing)}"}
    try:
        with tempfile.TemporaryDirectory(prefix="omnipdf profiles é ") as temp:
            directory = Path(temp)
            (directory / "references.bib").write_text(BIBLIOGRAPHY, encoding="utf-8")
            output, result = typeset(directory, profile, engine, source, *extra)
            if expected_error:
                require(result.returncode == 1 and not output.exists(),
                        "A failed route published output or returned the wrong status")
                require(expected_error in result.stderr and "traceback" not in result.stderr.lower(),
                        "The failed route did not provide the expected diagnostic")
                row["detail"] = "Reported the renderer requirement without publishing output"
            else:
                require(result.returncode == 0, result.stderr)
                with pymupdf.open(output) as pdf:
                    require(pdf.xref_get_key(pdf.pdf_catalog(), "StructTreeRoot")[0] == "xref",
                            "Missing PDF structure tree")
                    inspect(pdf)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        return {**row, "status": "fail", "detail": str(error)}
    return {"detail": "Published output preserves source content and profile layout", **row, "status": "pass"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        import pymupdf
    except ModuleNotFoundError:
        rows = [{"name": "typeset profiles", "status": "skip", "detail": "PyMuPDF is required"}]
    else:
        article_source = ARTICLE + "\n".join(
            f"Observation {number} was written on a lockable paper record and copied to the report. "
            "The field reading was taken before the spring tide and paired with a bath reference.\n"
            for number in range(1, 21)
        ) + "\nAll station records were retained.\n"
        rows = [
            run_case(pymupdf, "letter", engine, LETTER, letter)
            for engine in ("typst", "weasyprint")
        ] + [
            run_case(pymupdf, "thesis", engine, THESIS, thesis, ("--toc",))
            for engine in ("typst", "weasyprint")
        ] + [
            run_case(pymupdf, "scientific-article", "typst", article_source, article),
            run_case(pymupdf, "scientific-article", "typst", ARTICLE + WIDE_SECTION, wide_article,
                     description="scientific article with a wide table"),
            run_case(pymupdf, "scientific-article", "weasyprint", article_source,
                     expected_error="requires Typst"),
            run_case(pymupdf, "letter", "weasyprint", LETTER + "\nThe value is $x$.\n",
                     description="letter with native math", expected_error="equations require the Typst route"),
        ] + [
            run_case(pymupdf, "report", engine, f"# {QUOTED_TITLE}\n\nBody paragraph.\n",
                     quoted_title, ("--running-head", *extra), description=description)
            for engine in ("typst", "weasyprint")
            for description, extra in (("matching quoted title override", ("--title", QUOTED_TITLE)),
                                       ("inferred quoted title", ()))
        ]
        for profile in ("report", "book", "manual", "contract", "cv", "invoice", "slides", "poster", "large-print"):
            engine = "typst" if profile in {"report", "book"} else "weasyprint"
            rows.append(run_case(pymupdf, profile, engine, GENERAL,
                                 lambda pdf, genre=profile: layout(pdf, genre)))
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        for row in rows:
            print(f"{row['status'].upper()} {row['name']}  {row['detail']}")
    statuses = {row["status"] for row in rows}
    return 1 if "fail" in statuses else 2 if "skip" in statuses else 0


if __name__ == "__main__":
    sys.exit(main())
