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
US_LETTER = (612, 792)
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
ACADEMIC_RHYTHM = """First paragraph opens here.\\
The same paragraph continues.

Another paragraph begins.

## Editorial notes

The subsection text starts here."""
WIDE_SECTION = """
# All measurements

| Sample | Depth | Width | Sensor | Site  | Date  | Reading | Flag |
|--------|-------|-------|--------|-------|-------|---------|------|
| S103   | 3.4   | 4.5   | AP7    | Creek | Dec 1 | 104     | High |

# Following material

The conclusion should return to portrait.
"""
WIDE_REPORT = """# Monthly cash flow

The reserve target was reviewed at the start of the year.

| Item | Jan | Feb | Mar | Apr | May | Jun | Jul | Aug | Sep | Oct | Nov | Dec |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Card receipts | 10,250 | 9,750 | 11,415 | 11,520 | 13,400 | 12,337 | 12,150 | 12,550 | 12,120 | 10,610 | 12,880 | 14,460 |
| Warehouse lease | 3,800 | 3,800 | 3,800 | 3,800 | 3,800 | 3,800 | 4,100 | 4,100 | 4,100 | 4,100 | 4,100 | 4,100 |
| Reserve | 6,450 | 5,950 | 7,615 | 7,720 | 9,600 | 8,537 | 8,050 | 8,450 | 8,020 | 6,510 | 8,780 | 10,360 |

The annual review is scheduled for February.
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
POSTER_PARAGRAPH = (
    "The afternoon survey measured the waterline at every established reference point. "
    "Each team used the same instrument and recorded wind conditions before moving to the next station. "
) * 2
POSTER = f"""---
title: Surveying the afternoon tide
---

{POSTER_PARAGRAPH}

::: poster-columns
## Why visit twice?

{POSTER_PARAGRAPH}

## How we collected samples

4. Establish fixed survey points
5. Record morning and afternoon readings

## Results from both visits

{POSTER_PARAGRAPH}
:::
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


def matching_span(page, phrase):
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", ()):
            for span in line["spans"]:
                if span["text"].startswith(phrase):
                    return span
    require(False, f"Could not locate text span {phrase!r}")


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


def custom_landscape(pdf):
    mm = 72 / 25.4
    geometry(pdf, 240 * mm, 170 * mm)
    require(len(pdf) == 3 and "S103" in words(pdf[1]), "Missing landscape table insert")
    spans = {span["text"]: span for block in pdf[0].get_text("dict")["blocks"]
             for line in block.get("lines", []) for span in line["spans"]}
    first = spans.get("First paragraph opens here.")
    second = spans.get("The same paragraph continues.")
    require(first and second, "Missing body typography sample")
    require(abs(first["origin"][0] - 15 * mm) < 0.1, "Wrong left margin")
    require(abs(first["size"] - 11) < 0.1, "Wrong body size")
    require(abs(second["origin"][1] - first["origin"][1] - 16.5) < 0.1, "Wrong baseline spacing")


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

    sender_x, sender_y = matching_span(pdf[0], "36 Harbor Approach")["origin"]
    recipient_x, recipient_y = matching_span(pdf[0], "Nicola Price")["origin"]
    date_x, _ = matching_span(pdf[0], "7 December 2026")["origin"]
    require(recipient_y - sender_y >= 24 and recipient_x - sender_x >= 8,
            "The recipient block is too close to the sender")
    require(abs(date_x - sender_x) < 1, "The recipient inset also moved the date")


def thesis(pdf, size=US_LETTER, localized=False):
    geometry(pdf, *size)
    require(len(pdf) == 5, "Expected cover, abstract, contents and two chapters")
    require(all(phrase in words(pdf[0]) for phrase in ("A study of patch reefs", "Evelyn Sato",
                                                        "Master of Marine Science", "Larkside College")),
            "Cover lost source metadata")
    require("ten shallow stations" in words(pdf[1]), "Abstract is missing")
    contents_label = "Indice" if localized else "Contents"
    title = matching_span(pdf[2], contents_label)
    require(title["size"] >= 22.5 and "serif" in title["font"].lower(),
            "The contents heading lost its chapter typography")
    chapter = matching_span(pdf[2], "Sampling")
    subsection = matching_span(pdf[2], "Depth measurements")
    body = matching_span(pdf[3], "The north station was deepest.")
    require(all(entry["color"] == body["color"] for entry in (chapter, subsection)),
            "The contents entries lost their body text color")
    require(subsection["origin"][0] - chapter["origin"][0] >= 10,
            "The contents lost its subsection indentation")
    require({3, 4} <= {link.get("page") for link in pdf[2].get_links()},
            "The contents lost links to the chapter pages")
    require([level for level, label, _ in pdf.get_toc()
             if label in {"Sampling", "Depth measurements", "Discussion"}] == [1, 2, 1],
            "The PDF bookmarks lost their chapter hierarchy")
    require("north station was deepest" in words(pdf[3]), "The first chapter lost its subsection")
    require("surveyed after rain" in words(pdf[4]), "The second chapter did not open on a page")
    require(not any(line.strip() == "1" for line in pdf[0].get_text().splitlines()),
            "Thesis cover has a folio")
    if localized:
        require(words(pdf[0]).count("A study of patch reefs") == 1, "The cover shows its running head")
        require("A study of patch reefs" in words(pdf[1]), "The later running head is missing")
        require("Riassunto" in words(pdf[1]), "The thesis abstract label is not localized")
        academic_rhythm(pdf[3], 18)


def academic_rhythm(page, heading_to_text):
    phrases = ("First paragraph opens", "The same paragraph continues", "Another paragraph begins",
               "Editorial notes", "The subsection text starts")
    baselines = {}
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                for phrase in phrases:
                    if span["text"].startswith(phrase):
                        baselines[phrase] = span["origin"][1]
    require(baselines.keys() == set(phrases), "The spacing proof lost a text line")
    first, continuation, second, heading, body = (baselines[phrase] for phrase in phrases)
    require(second - continuation >= continuation - first + 4,
            "The paragraph boundary has insufficient space")
    require(body - heading >= heading_to_text, "The subsection heading is too close to its body")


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


def wide_article(pdf, size=A4):
    require(len(pdf) == 3, "Expected portrait, landscape table and portrait pages")
    geometry((pdf[0], pdf[2]), *size)
    geometry((pdf[1],), *reversed(size))
    require("S103" in words(pdf[1]) and "return to portrait" in words(pdf[2]),
            "The landscape insert lost its data or subsequent text")


def article_letter(pdf):
    geometry(pdf, *US_LETTER)
    require("Riassunto." in words(pdf[0]), "The article abstract label is not localized")
    academic_rhythm(pdf[0], 13)


def poster(pdf):
    geometry(pdf, 1190.55, 1683.78)
    require(len(pdf) == 1, "Poster did not fit one A2 page")
    page = pdf[0]
    spans = {span["text"].strip(): span for block in page.get_text("dict")["blocks"]
             for line in block.get("lines", ()) for span in line["spans"]}
    expected = ("Surveying the afternoon tide", "Why visit twice?", "How we collected samples",
                "Establish fixed survey points", "Record morning and afternoon readings", "4.", "5.")
    require(all(label in spans for label in expected), "Poster lost expected text or list numbers")
    title, question, heading, first, second, first_marker, second_marker = (
        spans[label] for label in expected
    )
    require(title["size"] > heading["size"] > first["size"],
            "Poster section heading is smaller than the body")
    require(question["origin"][0] < page.rect.width / 2 < heading["origin"][0],
            "Poster content did not fill two columns")
    require(heading["origin"][0] <= first["origin"][0] == second["origin"][0] and
            heading["origin"][1] < first["origin"][1] < second["origin"][1],
            "Poster list was split across columns or separated from its heading")
    for marker, item in ((first_marker, first), (second_marker, second)):
        require(heading["origin"][0] <= marker["origin"][0] < item["origin"][0] and
                abs(marker["origin"][1] - item["origin"][1]) < 1,
                "Poster list markers separated from their entries")


def wide_report(pdf):
    require(len(pdf) == 3, "Expected portrait, landscape table and portrait pages")
    geometry((pdf[0], pdf[2]), *A4)
    geometry((pdf[1],), *reversed(A4))
    require("reserve target" in words(pdf[0]) and "annual review" in words(pdf[2]),
            "The landscape insert changed the surrounding portrait flow")
    page = pdf[1]
    extracted = page.get_text("words")
    rows = []
    for label in ("Item", "Card", "Warehouse", "Reserve"):
        first = next((word for word in extracted if word[4] == label), None)
        require(first is not None, f"Could not extract the {label!r} table row")
        rows.append(sorted((word for word in extracted if abs(word[1] - first[1]) < 1),
                           key=lambda word: word[0]))
    require(all(lower[0][1] - upper[0][1] >= 11 for upper, lower in zip(rows, rows[1:])),
            "Table rows lost their vertical padding")
    require(max(row[0][0] for row in rows) - min(row[0][0] for row in rows) < .5,
            "Description column lost its left alignment")
    require(" ".join(word[4] for word in rows[0][1:]) == "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec",
            "Expected all twelve month headers in a single row")
    source_rows = [line for line in WIDE_REPORT.splitlines() if line.startswith("|")]
    for row, expected in zip(rows[1:], source_rows[2:]):
        values = [value.strip() for value in expected.strip("|").split("|")[1:]]
        require([word[4] for word in row[-12:]] == values, "A month value is missing or out of order")
    months = [rows[0][1:], *(row[-12:] for row in rows[1:])]
    for column in zip(*months):
        require(max(word[2] for word in column) - min(word[2] for word in column) < .5,
                f"The {column[0][4]} column lost its right alignment")
    require(all(word[0] >= 68 and word[2] <= page.rect.width - 68 for row in rows for word in row),
            "Table text extends beyond the landscape body margins")


def layout(pdf, profile):
    size = {"book": (419.53, 595.28), "slides": (864, 486)}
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
             description=None, expected_error=None, verify_publication=False):
    label = description or profile
    row = {"name": f"{label} / {engine}"}
    tools = ("pandoc", engine, "qpdf") if "--expect-pages" in extra else ("pandoc", engine)
    missing = [exe for exe in tools if not shutil.which(os.environ.get("OMNIPDF_" + exe.upper(), exe))]
    if missing and not (profile == "scientific-article" and engine == "weasyprint"):
        return {**row, "status": "skip", "detail": f"Missing executables: {', '.join(missing)}"}
    try:
        with tempfile.TemporaryDirectory(prefix="omnipdf profiles é ") as temp:
            directory = Path(temp)
            (directory / "references.bib").write_text(BIBLIOGRAPHY, encoding="utf-8")
            (directory / "plot.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="600" height="600">'
                '<path d="M25 250L300 40L575 250H520V560H80V250Z" fill="#137572"/>'
                '<rect x="250" y="350" width="100" height="210" fill="#ecf1f0"/></svg>',
                encoding="utf-8",
            )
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
                if verify_publication:
                    checks = json.loads(output.with_suffix(".qa.json").read_text())["checks"]
                    for key in ("source_anchors", "layout"):
                        require(checks[key]["status"] == "pass", str(checks[key]))
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        return {**row, "status": "fail", "detail": str(error)}
    return {"detail": "Published output preserves source content and profile layout", **row, "status": "pass"}


SLIDE_DECK = """---
title: Close the rehearsal
---

# Decision

Choose a two-week pilot. Keep the 17:20 collection run.

# Evidence

:::: {.slide-evidence}
![Pitched roof and a door.](plot.svg)

::: {.takeaway}
The observed count fell from 14 to 7.
:::
::::

# Who starts when

**6 April**

Intake lead: log requests. Desk manager: notify dispatch.

# Keep or revise

**At least 96% complete kits.**
"""
PAGE_START = """# First sheet

The decision goes here.

::: {.page-start}
## Second sheet

The evidence goes here.
:::
"""


def deck_sequence(pdf):
    geometry(pdf, 864, 486)
    require(len(pdf) == 4, "Expected four slides")
    for page, marker in zip(pdf, ("Decision", "Evidence", "Who starts when", "Keep or revise")):
        require(marker in words(page), f"Missing slide heading: {marker}")
    require("Close the rehearsal" in words(pdf[0]), "Deck title lost")
    require("14 to 7" in words(pdf[1]), "Evidence interpretation spilled")
    figure_caption = pdf[1].search_for("Pitched roof and a door.")[0]
    interpretation = pdf[1].search_for("The observed count")[0]
    require(interpretation.x0 > figure_caption.x1 and interpretation.y0 < figure_caption.y0,
            "The slide evidence and takeaway did not render side by side")
    require("At least 96% complete kits." in words(pdf[3]), "Projected threshold lost")


def page_start(pdf):
    require(len(pdf) == 2, "Explicit page start did not yield two sheets")
    require("decision goes here" in words(pdf[0]) and "evidence goes here" in words(pdf[1]),
            "Explicit page start lost or moved source text")


DENSE_ARTICLE = """---
title: Calibration lookup
---

# Evidence

| Site | Low | Mid | High | Median | Count |
| --- | ---: | ---: | ---: | ---: | ---: |
| Oak | 34 | 48 | 60 | 50 | 16 |
| Elm | 27 | 43 | 59 | 40 | 26 |
| Ash | 25 | 47 | 61 | 41 | 30 |

Inspect the calibration range before comparing samples.
"""
LANDSCAPE_POSTER = """# The station reading

::: {.poster-logistics}
April 16 at the South Gate
:::

The paired campaign used twelve sites.

::: {.poster-evidence}
![Regional plot.](plot.svg)

| Site | Count |
| ---- | ----: |
| Fern | 12 |
| Alder | 22 |
:::


::: {.takeaway}
The shaded site was cooler at both times.
:::
"""


def banded_article(pdf):
    geometry(pdf, *A4)
    require(len(pdf) == 1, "A six-column evidence table should fit on a single portrait page")
    page = pdf[0]
    for label in ("Oak", "Elm", "Ash"):
        require(page.search_for(label), f"Missing article table label {label}")
    row = page.search_for("Elm")[0]
    row_fills = [draw for draw in page.get_drawings()
                 if draw["fill"] and draw["rect"].y0 <= (row.y0 + row.y1) / 2 <= draw["rect"].y1]
    require(any(draw["fill"][0] < .99 for draw in row_fills),
            "The dense article table lost alternating shading")


def landscape_poster(pdf):
    geometry(pdf, 1190.55, 841.89)
    require(len(pdf) == 1, "The A3 landscape poster split across pages")
    page = pdf[0]
    logistics = page.search_for("April 16 at the South Gate")[0]
    takeaway = page.search_for("The shaded site was cooler at both times.")[0]
    require(logistics.y1 < takeaway.y0, "Poster reading order changed")
    plot = page.search_for("Regional plot.")[0]
    table_header = page.search_for("Count")[0]
    require(table_header.x0 > plot.x1 and table_header.y0 < plot.y0 < takeaway.y0,
            "Poster did not place the evidence figure beside the table above its finding")
    require(any(draw["fill"] and draw["rect"].width > page.rect.width * .8
                and draw["rect"].y0 < takeaway.y0 < draw["rect"].y1 for draw in page.get_drawings()),
            "Poster takeaway lost its full-width band")


def reader_type_size(pdf):
    span = matching_span(pdf[0], "Retain the printed ticket.")
    require(abs(span["size"] - 22) < .15, "Large-print body size did not follow --body-size")


EDITORIAL_REPORT = """---
title: Repair turnaround
kicker: Operations review
deck: April workshop results
---

# Repair turnaround {#overview}

::: executive-summary
More repairs left the workshop on schedule.
:::

:::: metrics
::: kpi
42

Completed
:::

::: kpi
36

On time
:::

::: kpi
6

Delayed
:::
::::

::: key-finding
Parts supply determined the longest waits.
:::

::: pullquote
Every delayed repair needed a replacement.
:::

::: source
Workshop dispatch log
:::

:::: two-column
::: panel
Ordering now starts at intake.
:::

::: panel
Dispatch checks stock each morning.
:::
::::

[Return to overview](#overview)
"""


def editorial_report(pdf):
    text = " ".join(words(page) for page in pdf)
    cursor = 0
    for phrase in ("Operations review", "Repair turnaround", "April workshop results",
                   "More repairs left the workshop on schedule.", "42", "Completed", "36",
                   "On time", "6", "Delayed", "Parts supply determined the longest waits.",
                   "Every delayed repair needed a replacement.", "Workshop dispatch log",
                   "Ordering now starts at intake.", "Dispatch checks stock each morning.",
                   "Return to overview"):
        index = text.find(phrase, cursor)
        require(index >= 0, f"Missing or out-of-order editorial text: {phrase}")
        cursor = index + len(phrase)
    require(text.count("Repair turnaround") == 1, "The opening title was duplicated")
    require(any(link.get("page") == 0 for page in pdf for link in page.get_links()),
            "The link to the opening title lost its destination")
    check = subprocess.run([sys.executable, ROOT / "scripts/check_layout.py", pdf.name,
                            "--profile", "report", "--strict", "--json"],
                           capture_output=True, text=True, timeout=60)
    require(check.returncode == 0, check.stderr or check.stdout)
    require(json.loads(check.stdout)["findings"] == [], "Unexpected layout or visibility findings")


def auto_theme(pdf, expected):
    qa = json.loads(Path(pdf.name).with_suffix(".qa.json").read_text(encoding="utf-8"))
    require(qa["theme"]["name"] == expected, f"Expected {expected}, got {qa['theme']['name']}")
    require(qa["layout"]["findings"] == [], str(qa["layout"]["findings"]))


def wide_report_case(pymupdf):
    return run_case(pymupdf, "report", "typst", WIDE_REPORT, wide_report,
                    description="13-column report table with padded, aligned cells")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--wide-table-only", action="store_true",
                        help="Run the 13-column Typst report regression")
    args = parser.parse_args()
    try:
        import pymupdf
    except ModuleNotFoundError:
        pymupdf = None
    if pymupdf is None:
        rows = [{"name": "typeset profiles", "status": "skip", "detail": "PyMuPDF is required"}]
    elif args.wide_table_only:
        rows = [wide_report_case(pymupdf)]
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
            run_case(pymupdf, "thesis", engine, THESIS.replace("Each station was surveyed twice.", ACADEMIC_RHYTHM),
                     lambda pdf: thesis(pdf, A4, localized=True),
                     ("--toc", "--running-head", "--lang", "it-IT", "--paper", "A4"),
                     description="A4 thesis with Italian abstract and running heads")
            for engine in ("typst", "weasyprint")
        ] + [
            run_case(pymupdf, "scientific-article", "typst", article_source, article),
            run_case(pymupdf, "scientific-article", "typst", ARTICLE + ACADEMIC_RHYTHM, article_letter,
                     ("--lang", "it", "--paper", "letter"), description="Letter article with Italian abstract"),
            run_case(pymupdf, "scientific-article", "typst", ARTICLE + WIDE_SECTION,
                     lambda pdf: wide_article(pdf, US_LETTER), ("--paper", "letter"),
                     description="Letter article with a wide table"),
            run_case(pymupdf, "scientific-article", "typst", ARTICLE + WIDE_SECTION, wide_article,
                     description="scientific article with a wide table"),
            wide_report_case(pymupdf),
            run_case(pymupdf, "scientific-article", "weasyprint", article_source,
                     expected_error="requires Typst"),
            run_case(pymupdf, "letter", "weasyprint", LETTER + "\nThe value is $x$.\n",
                     description="letter with native math", expected_error="cannot preserve live equations for letter"),
            run_case(pymupdf, "manual", "weasyprint", GENERAL, lambda pdf: geometry(pdf, 612, 1008),
                     ("--paper", "legal"), description="Legal-size manual"),
            run_case(pymupdf, "slides", "weasyprint", GENERAL, extra=("--paper", "a4"),
                     description="fixed-size slides with a paper override", expected_error="fixed page size"),
        ] + [
            run_case(pymupdf, "report", engine, f"# {QUOTED_TITLE}\n\nBody paragraph.\n",
                     quoted_title, ("--running-head", *extra), description=description)
            for engine in ("typst", "weasyprint")
            for description, extra in (("matching quoted title override", ("--title", QUOTED_TITLE)),
                                       ("inferred quoted title", ()))
        ]
        rows.extend(
            run_case(pymupdf, "report", engine, EDITORIAL_REPORT, editorial_report,
                     ("--theme", theme), description=f"Editorial components with {theme} theme")
            for theme in ("executive", "swiss") for engine in ("typst", "weasyprint")
        )
        for profile in ("report", "book", "manual", "contract", "cv", "invoice", "slides", "large-print"):
            engine = "typst" if profile in {"report", "book"} else "weasyprint"
            rows.append(run_case(pymupdf, profile, engine, GENERAL,
                                 lambda pdf, genre=profile: layout(pdf, genre)))
        rows.extend([
            run_case(pymupdf, "report", engine, PAGE_START, page_start, ("--expect-pages", "2"),
                     description="Explicit page start and accepted page count")
            for engine in ("typst", "weasyprint")
        ])
        rows.extend([
            run_case(pymupdf, profile, engine, PAGE_START.replace(".page-start", "." + marker),
                     page_start, ("--expect-pages", "2"),
                     description=f"Explicit {profile} page group")
            for profile, engine, marker in (
                ("report", "typst", "decision-evidence"),
                ("report", "weasyprint", "decision-evidence"),
                ("contract", "weasyprint", "contract-execution"),
                ("cv", "weasyprint", "cv-publications"),
            )
        ])
        for profile, expected, engine in (
            ("report", "executive", "typst"), ("invoice", "executive", "weasyprint"),
            ("slides", "executive", "weasyprint"), ("book", "monograph", "typst"),
            ("thesis", "monograph", "typst"), ("scientific-article", "monograph", "typst"),
            ("cv", "swiss", "weasyprint"), ("poster", "swiss", "weasyprint"),
            ("manual", "technical", "weasyprint"), ("contract", "formal", "weasyprint"),
            ("letter", "formal", "typst"), ("large-print", "classic", "weasyprint"),
        ):
            source = "---\ntitle: Equipment log\n---\n\n# Inspection\n\nThe case holds two adapters.\n"
            options = ("--theme", "auto")
            if profile == "thesis":
                source = """---
title: A survey of patch reefs
author: Evelyn Sato
degree: Master of Marine Science
department: Department of Field Studies
institution: Larkside College
---

# Survey methods

The team visited ten stations over three days and used the same depth gauge throughout.

1. Calibrate the gauge at the start of each visit.
2. Record the depth and time at each station.
3. Compare the readings with the previous survey.
"""
            elif profile == "slides":
                options += ("--inline-slide-title",)
            elif profile == "letter":
                source = GENERAL.replace("title:", "theme: auto\ntitle:")
                options = ()
            rows.append(run_case(pymupdf, profile, engine, source,
                                 lambda pdf, theme=expected: auto_theme(pdf, theme),
                                 (*options, "--quality", "publication"),
                                 description=f"Auto theme for {profile}"))
        for engine in ("typst", "weasyprint"):
            rows.append(run_case(
                pymupdf, "report", engine,
                "# Field readings\n\n" + ACADEMIC_RHYTHM + "\n" + WIDE_SECTION + "\n" + ACADEMIC_RHYTHM,
                custom_landscape,
                ("--paper", "170x240mm", "--orientation", "landscape", "--margin", "15mm",
                 "--font-size", "11", "--line-height", "1.5", "--quality", "publication"),
                description="Custom landscape trim and typography including a wide table", verify_publication=True))
        two_reading_sheets = """# Collection instructions

::: {.reading-sheet}
## First visit

The decision goes here.
:::

::: {.reading-sheet}
## Second visit

The evidence goes here.
:::
"""
        rows.append(run_case(pymupdf, "large-print", "weasyprint", two_reading_sheets,
                             page_start, ("--expect-pages", "2", "--body-size", "22"),
                             description="Explicit large-print sheets at 22 points"))
        rows.extend([
            run_case(pymupdf, "slides", "weasyprint", SLIDE_DECK, deck_sequence,
                     ("--inline-slide-title", "--expect-pages", "4"),
                     description="Four slides with an inline title and tall figure"),
            run_case(pymupdf, "slides", "weasyprint", SLIDE_DECK,
                     extra=("--inline-slide-title", "--expect-pages", "3"),
                     expected_error="Expected 3 page(s), rendered 4",
                     description="Slide count mismatch rejects publication"),
            run_case(pymupdf, "book", "typst", GENERAL, lambda pdf: geometry(pdf, 432, 648),
                     ("--paper", "6x9"), description="Six by nine inch book trim"),
            run_case(pymupdf, "poster", "weasyprint", POSTER, poster),
            run_case(pymupdf, "scientific-article", "typst", DENSE_ARTICLE, banded_article,
                     description="Six-column portrait evidence table with alternating shading"),
            run_case(pymupdf, "poster", "weasyprint", LANDSCAPE_POSTER, landscape_poster,
                     ("--paper", "a3", "--orientation", "landscape"),
                     description="A3 landscape poster with full-width takeaway"),
            run_case(pymupdf, "large-print", "weasyprint", "# Ticket receipt\n\nRetain the printed ticket.",
                     reader_type_size, ("--body-size", "22"), description="22 point large-print body"),
        ])
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        for row in rows:
            print(f"{row['status'].upper()} {row['name']}  {row['detail']}")
    statuses = {row["status"] for row in rows}
    return 1 if "fail" in statuses else 2 if "skip" in statuses else 0


if __name__ == "__main__":
    sys.exit(main())
