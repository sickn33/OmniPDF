"""Rebuild five synthetic fixtures with redistributable font assets.

Run with PyMuPDF, pikepdf and WeasyPrint (including native libraries). Then run
the general, tagged and specialist regression groups before refreshing hashes.
"""
import argparse
from pathlib import Path

import pikepdf as pdf
import pymupdf
from weasyprint import CSS, HTML
from weasyprint.text.fonts import FontConfiguration

ROOT = Path(__file__).resolve().parent
FONTS = ROOT.parent / "assets" / "fonts"


def render(html, output, variant=None, style=""):
    regular = (FONTS / "SourceSans3-Regular.otf").as_uri()
    bold = (FONTS / "SourceSans3-Bold.otf").as_uri()
    stylesheet = f"""
    @font-face {{ font-family: "Source Sans 3"; src: url("{regular}"); }}
    @font-face {{ font-family: "Source Sans 3"; font-weight: bold; src: url("{bold}"); }}
    html {{ font-family: "Source Sans 3"; }}
    """
    config = FontConfiguration()
    options = dict(pdf_variant=variant) if variant else {}
    HTML(string=html).write_pdf(
        output, stylesheets=[CSS(string=stylesheet + style, font_config=config)],
        font_config=config, **options,
    )


def build_accessible(brief, output):
    # The inline color ensures a Span is present for the figure-alt mutation.
    tagged_brief = brief.replace("Revenue rose.", 'Revenue <span style="color:#123">rose.</span>')
    tagged = output.with_name("ua-unindexed.pdf")
    render(tagged_brief, tagged, "pdf/ua-1")
    with pdf.open(tagged) as doc:
        headers = [obj for obj in doc.objects
                   if isinstance(obj, pdf.Dictionary) and obj.get("/S") == pdf.Name.TH]
        cells = [obj for obj in doc.objects
                 if isinstance(obj, pdf.Dictionary) and obj.get("/S") == pdf.Name.TD]
        if len(headers) != 2 or len(cells) != 2:
            raise ValueError("Expected two column headers and two data cells")
        names = pdf.Array()
        for header, cell, identifier in zip(headers, cells, ("header-month", "header-units")):
            header.ID = pdf.String(identifier)
            header.A = pdf.Dictionary(O=pdf.Name.Table, Scope=pdf.Name.Column)
            cell.A = pdf.Dictionary(O=pdf.Name.Table, Headers=pdf.Array([header.ID]))
            names.extend([header.ID, header])
        doc.Root.StructTreeRoot.IDTree = doc.make_indirect(pdf.Dictionary(Names=names))
        doc.save(output)
    tagged.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="directory for generated fixture PDFs")
    output = parser.parse_args().output
    output.mkdir(parents=True, exist_ok=True)
    brief = (ROOT / "executor" / "brief.html").read_text(encoding="utf-8")
    build_accessible(brief, output / "ua.pdf")
    render(brief, output / "keyboard.pdf")
    render("""<!doctype html><html lang="en"><title>Chapter proof</title>
<h1>Morning</h1><p>First line.</p><p>Second paragraph.</p>
<h1>Evening</h1><p>First line.</p><p>Second paragraph.</p>""",
           output / "pdfa.pdf", "pdf/a-2b",
           "@page { size: A5; margin: 20mm; } h1:nth-of-type(2) { break-before: right; }")
    with pymupdf.open(ROOT / "inputs" / "scan.pdf") as scan:
        scan[1].insert_text((84, 192), "TestZ       <2,5 mg/L", fontsize=13, render_mode=3)
        scan.save(output / "joined-identifier.pdf", deflate=True)
    with pymupdf.open() as report:
        report.new_page(width=595.28, height=841.89).insert_text((52, 65), """Launch strategy

Launch strategy

Objective
Reach 24 enquiries in 30 days.

Budget
Events 125.50
Print 89.75

Returning readers
New readers
Launch
Review

Proposed target, subject to approval.""", fontsize=13)
        report.save(output / "duplicate-title.pdf")


if __name__ == "__main__":
    main()
