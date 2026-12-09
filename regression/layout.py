"""Exercise the OmniPDF layout checker on clean and deliberately defective PDFs."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_layout.py"
FONTS = SCRIPT.parents[1] / "assets" / "fonts"
EXAMPLES = SCRIPT.parents[1] / "examples"
BODY = (
    "This paragraph exercises the width of the normal text frame.",
    "Each line uses the embedded body font supplied by PyMuPDF.",
    "A price comparison such as $20 instead of $15 is valid prose.",
    "The chapter continues on the same page after its heading.",
    "A new page begins with a running head and its own folio.",
)


def make_pdf(pdf, path, defect=None, *, profile="report"):
    with pdf.open() as document:
        book = profile == "book"
        dimensions = {"book": (420, 595), "thesis": (612, 792), "report": (595, 842)}
        width, height = dimensions[profile]
        for number in (1, 2):
            left = (62.5 if number == 1 else 45.5) if book else 75
            page = document.new_page(width=width, height=height)
            page.insert_font(fontname="body", fontfile=FONTS / "SourceSerif4-Regular.otf")
            page.insert_font(fontname="heading", fontfile=FONTS / "SourceSerif4-Bold.otf")
            title = f"Chapter {number}"
            control = defect if number == 2 else None
            frontispiece = profile == "thesis" and number == 1
            omit_head = frontispiece or control == "head-missing" or (
                number == 1 and defect == "head-first-missing"
            )
            if not omit_head:
                head = "2" if control == "head-folio-only" else title
                page.insert_text((left, 26), head, fontname="body", fontsize=9)
            if control == "head-additional":
                page.insert_text((left, 41), "Extra header text", fontname="body", fontsize=9)
            if not frontispiece:
                page.insert_text((width / 2, height - 33), str(number), fontname="body", fontsize=9)
            if defect in {"page-sparse", "art-only"} and number == 2:
                if defect == "art-only":
                    page.draw_rect((left, 130, 320, 400), color=None, fill=(0.24, 0.28, 0.37))
                else:
                    page.insert_text((left, 115), "Only one line remains.", fontname="body")
                continue

            if control == "heading-undifferentiated":
                page.insert_text((left, 120), title, fontname="body", fontsize=11)
            else:
                heading_y = 123 if control == "heading-tight" else 105
                page.insert_text((left, heading_y), title, fontname="heading", fontsize=18)
            lines = (*BODY[:3], "A short ending.", *BODY[2:]) if book else BODY
            for row, line in enumerate(lines):
                inset = 12 if book and row == 4 and control not in {
                    "paragraph-undifferentiated", "paragraph-spacing"
                } else 0
                spacing = 6 if control == "paragraph-spacing" and row >= 4 else 0
                page.insert_text((left + inset, 135 + row * 15 + spacing), line,
                                 fontname="body", fontsize=11)
            if control:
                add_defect(pdf, page, left, control)

        outline = [[1, "Chapter 1", 1], [1, "Chapter 2", 2]]
        if defect == "heading-isolated":
            outline.append([1, "Heading with no content", 2])
        document.set_toc(outline)
        document.save(path)


def add_defect(pdf, page, left, defect):
    if defect == "font-unembedded":
        page.insert_text((left, 250), "Default Helvetica", fontname="helv")
    elif defect == "font-unexpected":
        page.insert_font(fontname="foreign", fontbuffer=pdf.Font("tiro").buffer)
        page.insert_text((left, 250), "Embedded foreign face", fontname="foreign")
    elif defect == "raw-tex":
        page.insert_text((left, 250), r"An unrendered expression: $E=mc^2$ and \frac{a}{b}.",
                         fontname="body")
    elif defect == "heading-isolated":
        page.insert_text((left, 725), "Heading with no content", fontname="heading", fontsize=18)
    elif defect == "text-in-margin":
        page.insert_text((450, 250), "This line enters the margin", fontname="body")
    elif defect == "text-outside-page":
        page.insert_text((530, 250), "This line extends outside the page", fontname="body")
    elif defect == "prose-text-overlap":
        for i in range(12):
            page.insert_text((left, 250 + i * 2), f"Compressed text {i} is unreadable at this spacing.", fontname="body")
    elif defect == "text-invisible-on-light-background":
        page.insert_text((left, 250), "This readable text exists only in extraction.",
                         fontname="body", color=(1, 1, 1))
    elif defect in {"text-invisible-on-dark-background", "dark-background-contrast"}:
        page.draw_rect((left, 230, left + 240, 275), color=None, fill=(0, 0, 0))
        color = (0, 0, 0) if defect == "text-invisible-on-dark-background" else (1, 1, 1)
        page.insert_text((left + 8, 252), "Key label", fontname="body", color=color)
    elif defect in {"masked-prose", "ghost-prose", "transparent-prose", "washed-out-prose"}:
        page.insert_text((left, 250), "This line should remain readable in the final PDF.", fontname="body",
                         color=(.78, .78, .78) if defect == "washed-out-prose" else (0, 0, 0),
                         render_mode=3 if defect == "ghost-prose" else 0,
                         fill_opacity=0 if defect == "transparent-prose" else 1)
        if defect == "masked-prose":
            page.draw_rect((left - 1, 237, left + 253, 254), color=None, fill=(1, 1, 1))
            # The unrelated rule passes through the word boxes. Its contrast
            # cannot establish that the obscured glyphs still have ink.
            page.draw_line((left, 246), (left + 250, 246), width=1)
    elif defect == "print-only-widget":
        page.insert_text((left, 250), "This label must print.", fontname="body")
        widget = pdf.Widget()
        widget.field_name = "cover"
        widget.field_type = pdf.PDF_WIDGET_TYPE_TEXT
        widget.fill_color = (1, 1, 1)
        widget.rect = pdf.Rect(left - 2, 235, left + 140, 255)
        annot = page.add_widget(widget)
        page.parent.xref_set_key(annot.xref, "F", str(pdf.PDF_ANNOT_IS_PRINT | pdf.PDF_ANNOT_IS_NO_VIEW))
    elif defect in {"printed-annotation-masked", "screen-only-annotation"}:
        page.insert_text((left, 250), "This line should remain readable in the final PDF.", fontname="body")
        mark = page.add_rect_annot(pdf.Rect(left - 2, 236, left + 255, 254))
        mark.set_colors(fill=(1, 1, 1), stroke=None)
        # Screen-only marks never reach the printed page, so only a printable
        # square can hide glyphs whose text operations are intact.
        mark.set_flags((mark.flags | pdf.PDF_ANNOT_IS_PRINT) if defect == "printed-annotation-masked"
                       else (mark.flags & ~pdf.PDF_ANNOT_IS_PRINT))
        mark.update()
    elif defect in {"wide-clear", "wide-cell-hidden", "wide-cell-small", "wide-columns-collide"}:
        columns = [left + 72 * column for column in range(6)]
        for row in range(5):
            y = 250 + row * 22
            if row % 2 == 0:
                page.draw_rect((left - 4, y - 14, columns[-1] + 52, y + 6), color=None, fill=(.9, .92, .94))
            for column, x in enumerate(columns):
                cell = str(100 + column + row)
                if defect == "wide-columns-collide" and row == 2 and column == 2:
                    cell = "Overlong value overlaps"
                size = 5 if defect == "wide-cell-small" and row == 2 and column == 5 else 10
                page.insert_text((x, y), cell, fontname="body", fontsize=size)
            if defect == "wide-cell-hidden" and row == 2:
                x = columns[-1]
                page.draw_rect((x - 1, y - 11, x + 24, y + 3), color=None, fill=(.9, .92, .94))
                page.draw_line((x - 1, y - 4), (x + 24, y - 4), width=.6)
    elif defect == "possible-prose-in-running-head":
        page.insert_text((left, 35), "A second line of body text entered the header by mistake.", fontname="body")
        page.insert_text((left, 47), "A third line makes this look more like prose than a running head.", fontname="body")
    elif defect in {"table-text-overlap", "table-text-clear"}:
        offset = -3 if defect == "table-text-overlap" else 4
        for index in range(3):
            y = 250 + index * 15
            for x, label in ((left + 5, "Part"), (left + 115, "Quantity"),
                             (left + 235, "Amount"), (left + 350, "Status")):
                page.insert_text((x, y), label, fontname="body", fontsize=9.5)
            page.draw_line((left, y + offset), (left + 410, y + offset), width=.35)


def make_profile_pdf(pdf, path, width, height, left, baseline=130):
    with pdf.open() as document:
        page = document.new_page(width=width, height=height)
        page.insert_font(fontname="body", fontfile=FONTS / "SourceSerif4-Regular.otf")
        if left is None:
            page.draw_rect(page.rect, color=None, fill=(0.07, 0.21, 0.24))
        else:
            for row, line in enumerate((*BODY, "End of the layout control.")):
                y = 130 + row * 16 if row else baseline
                page.insert_text((left, y), line, fontname="body", fontsize=11)
        document.save(path)


def check(path, expected, *args, pages=2):
    cmd = [sys.executable, str(SCRIPT), str(path), "--json", "--strict", *args]
    proc = subprocess.run(cmd, capture_output=True, encoding="utf-8", timeout=60)
    want = int(bool(expected))
    if proc.returncode != want:
        raise AssertionError(f"Expected exit {want}, received {proc.returncode}: {proc.stderr or proc.stdout}")
    report = json.loads(proc.stdout)
    actual = {(item["code"], item["page"]) for item in report["findings"]}
    if actual != expected:
        raise AssertionError(f"Expected {expected}, found {actual}")
    if report["pages"] != pages or not report["fonts"]:
        raise AssertionError("Expected page count and font inventory.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    results = []

    def record(name, status, detail):
        results.append(dict(name=name, status=status, detail=detail))
        if not args.json:
            print(f"{status.upper()} {name}: {detail}")

    try:
        import pymupdf as pdf
    except ImportError:
        pdf = None

    tests = [
        ("report with embedded fonts and known heads", None, set(),
         ("--expect-head", "1=Chapter 1", "--expect-head", "2=Chapter 2",
          "--expect-font", "Regular", "--allow-font", "Source")),
        ("book with mirrored margins and paragraph indents", None, set(), ("--profile", "book")),
        ("book using paragraph spacing", "paragraph-spacing", set(), ("--profile", "book")),
        ("book with visually undifferentiated paragraphs", "paragraph-undifferentiated",
         {("paragraph-undifferentiated", 2)}, ("--profile", "book")),
        ("book heading set like prose", "heading-undifferentiated",
         {("heading-undifferentiated", 2)}, ("--profile", "book")),
        ("book heading crowded against prose", "heading-tight",
         {("heading-undifferentiated", 2)}, ("--profile", "book")),
        ("unembedded font", "font-unembedded", {("font-unembedded", None)},
         ("--allow-font", "Helvetica", "--allow-font", "Source")),
        ("missing expected font", None, {("font-missing", None)}, ("--expect-font", "Missing font")),
        ("embedded foreign font under the default policy", "font-unexpected",
         {("font-unexpected", None)}, ()),
        ("explicit font policy allowing documented non-stock type", "font-unexpected", set(),
         ("--allow-font", "Source", "--allow-font", "Nimbus Roman")),
        ("text crossing the body margin", "text-in-margin", {("text-in-margin", 2)}, ()),
        ("text extending beyond the physical page", "text-outside-page", {("text-outside-page", 2)}, ()),
        ("illegibly close prose baselines", "prose-text-overlap", {("prose-text-overlap", 2)}, ()),
        ("white text on white paper", "text-invisible-on-light-background",
         {("text-invisible-on-light-background", 2)}, ()),
        ("short black label on black", "text-invisible-on-dark-background",
         {("text-invisible-on-dark-background", 2)}, ()),
        ("short white label on black", "dark-background-contrast", set(), ()),
        ("masked prose behind a dark rule", "masked-prose", {("text-obscured", 2)}, ()),
        ("selectable prose using invisible render mode", "ghost-prose", {("text-invisible", 2)}, ()),
        ("selectable prose with zero opacity", "transparent-prose", {("text-invisible", 2)}, ()),
        ("low contrast prose", "washed-out-prose", {("text-low-contrast", 2)}, ()),
        ("printable annotation covering prose", "printed-annotation-masked", {("text-obscured", 2)}, ()),
        ("print-only form field covering prose", "print-only-widget", {("text-obscured", 2),
         ("font-unembedded", None)}, ("--allow-font", "Helvetica", "--allow-font", "Source")),
        ("screen-only annotation over prose", "screen-only-annotation", set(), ()),
        ("wide table with contrast and column clearance", "wide-clear", set(), ()),
        ("masked last table cell with a contrasting stroke", "wide-cell-hidden", {("text-obscured", 2)}, ()),
        ("undersized last table cell", "wide-cell-small", {("table-text-too-small", 2)}, ()),
        ("adjacent table columns colliding", "wide-columns-collide", {("table-column-collision", 2)}, ()),
        ("custom minimum table type", "wide-clear", {("table-text-too-small", 2)}, ("--min-table-font", "11")),
        ("body content in the running-head zone", "possible-prose-in-running-head",
         {("possible-prose-in-running-head", 2)}, ()),
        ("literal TeX in extracted text", "raw-tex", {("raw-tex", 2)}, ()),
        ("bookmark heading stranded at the page end", "heading-isolated", {("heading-isolated", 2)}, ()),
        ("missing running head on a chapter opener", "head-missing",
         {("head-missing", 2)}, ("--profile", "book")),
        ("report with a missing first-page running head", "head-first-missing",
         {("head-missing", 1)}, ()),
        ("thesis with a headless frontispiece", None, set(), ("--profile", "thesis")),
        ("thesis with a missing running head after the frontispiece", "head-missing",
         {("head-missing", 2)}, ("--profile", "thesis")),
        ("thesis with an explicitly required frontispiece head", None,
         {("head-unexpected", 1)}, ("--profile", "thesis", "--expect-head", "1=Thesis Title")),
        ("top folio without a running head", "head-folio-only", {("head-missing", 2)}, ()),
        ("explicitly allowed omitted head", "head-missing", set(), ("--allow-missing-head", "2")),
        ("unexpected running head", None, {("head-unexpected", 2)}, ("--expect-head", "2=Other")),
        ("extra text alongside the expected running head", "head-additional",
         {("head-unexpected", 2)}, ("--expect-head", "2=Chapter 2")),
        ("almost empty body with a head and folio", "page-sparse", {("page-sparse", 2)}, ()),
        ("explicitly allowed blank body", "page-sparse", set(), ("--allow-blank", "2")),
        ("material vector artwork in the absence of body text", "art-only", set(), ()),
        ("horizontal table rules crossing visible text", "table-text-overlap",
         {("table-text-overlap", 2)}, ()),
        ("horizontal table rules with clear row padding", "table-text-clear", set(), ()),
    ]
    profile_tests = [
        ("poster body inside the 22 mm margin", "poster", (1190.55, 1683.78, 63), set(), ()),
        ("poster content crossing the body margin", "poster", (1190.55, 1683.78, 53),
         {("text-in-margin", 1)}, ()),
        ("slide text outside its inset", "slides", (864, 486, 48), {("text-in-margin", 1)}, ()),
        ("slide with background only", "slides", (864, 486, None),
         {("page-sparse", 1)}, ()),
        ("slide text enters its top margin", "slides", (864, 486, 58, 25),
         {("text-in-margin", 1)}, ()),
        ("slide with an explicitly expected running head", "slides", (864, 486, 58, 25),
         set(), ("--expect-head", f"1={BODY[0]}")),
        ("letter uses its deeper margin", "letter", (595.28, 841.89, 62),
         {("text-in-margin", 1)}, ()),
        ("letter text crossing the physical page", "letter", (595.28, 841.89, -12),
         {("text-outside-page", 1)}, ()),
        ("incorrect trim for a stock letter", "letter", (612, 792, 72),
         {("page-size-unexpected", 1)}, ()),
        ("explicit paper for a customized letter", "letter", (612, 792, 72),
         set(), ("--paper", "Letter")),
        ("custom margins and trim", "letter", (612, 792, 62),
         set(), ("--margins", "60", "60", "60", "60")),
    ]
    if pdf is None or not shutil.which("pdffonts"):
        record("layout checks", "skip", "PyMuPDF and Poppler pdffonts are required")
    else:
        with tempfile.TemporaryDirectory(prefix="omnipdf-layout-") as directory:
            for index, (name, defect, expected, options) in enumerate(tests):
                # Fresh bytes make each negative control independent of the others.
                path = Path(directory) / f"case-{index}.pdf"
                try:
                    profile = options[options.index("--profile") + 1] if "--profile" in options else "report"
                    make_pdf(pdf, path, defect, profile=profile)
                    check(path, expected, "--running-head", *options)
                except (AssertionError, OSError, RuntimeError, subprocess.SubprocessError) as error:
                    record(name, "fail", str(error))
                else:
                    record(name, "pass", "expected layout findings and exit status")
            for index, (name, profile, geometry, expected, options) in enumerate(profile_tests):
                path = Path(directory) / f"profile-{index}.pdf"
                try:
                    make_profile_pdf(pdf, path, *geometry)
                    check(path, expected, "--profile", profile, *options, pages=1)
                except (AssertionError, OSError, RuntimeError, subprocess.SubprocessError) as error:
                    record(name, "fail", str(error))
                else:
                    record(name, "pass", "expected profile layout findings and exit status")
            gallery = {
                "report": 1, "book": 3, "letter": 1, "thesis": 3, "scientific-article": 1,
                "manual": 1, "contract": 1, "cv": 1, "invoice": 1, "slides": 3,
                "poster": 1, "large-print": 1,
            }
            for profile, pages in gallery.items():
                name = f"native {profile} example"
                try:
                    check(EXAMPLES / f"{profile}.pdf", set(), "--profile", profile, "--gallery",
                          pages=pages)
                except (AssertionError, OSError, RuntimeError, subprocess.SubprocessError) as error:
                    record(name, "fail", str(error))
                else:
                    record(name, "pass", "no layout findings in strict mode")
    if args.json:
        print(json.dumps(results, indent=2))
    if any(row["status"] == "fail" for row in results):
        return 1
    return 2 if any(row["status"] == "skip" for row in results) else 0


if __name__ == "__main__":
    sys.exit(main())
