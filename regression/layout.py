"""Exercise the OmniPDF layout checker on clean and deliberately defective PDFs."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_layout.py"
BODY = (
    "This paragraph contains enough material to exercise the text area.",
    "Each line uses the embedded body font supplied by PyMuPDF.",
    "A price comparison such as $20 instead of $15 is valid prose.",
    "The chapter continues on the same page after its heading.",
    "A new page begins with a running head and its own folio.",
)


def make_pdf(pdf, path, defect=None, *, book=False):
    with pdf.open() as document:
        width, height = (420, 595) if book else (595, 842)
        left = 69 if book else 75
        for number in (1, 2):
            page = document.new_page(width=width, height=height)
            page.insert_font(fontname="body", fontbuffer=pdf.Font("tiro").buffer)
            page.insert_font(fontname="heading", fontbuffer=pdf.Font("tibo").buffer)
            title = f"Chapter {number}"
            if defect != "head-missing" or number == 1:
                page.insert_text((left, 32), title, fontname="body", fontsize=9)
            page.insert_text((width / 2, height - 33), str(number), fontname="body", fontsize=9)
            if defect in {"page-sparse", "art-only"} and number == 2:
                if defect == "art-only":
                    page.draw_rect((left, 130, 320, 400), color=None, fill=(0.24, 0.28, 0.37))
                else:
                    page.insert_text((left, 115), "Only one line remains.", fontname="body")
                continue

            page.insert_text((left, 105), title, fontname="heading", fontsize=18)
            for row, line in enumerate(BODY):
                page.insert_text((left, 135 + row * 17), line, fontname="body", fontsize=11)
            if defect and number == 2:
                add_defect(page, left, defect)

        outline = [[1, "Chapter 1", 1], [1, "Chapter 2", 2]]
        if defect == "heading-isolated":
            outline.append([1, "Heading with no content", 2])
        document.set_toc(outline)
        document.save(path)


def add_defect(page, left, defect):
    if defect == "font-unembedded":
        page.insert_text((left, 250), "Default Helvetica", fontname="helv")
    elif defect == "raw-tex":
        page.insert_text((left, 250), r"An unrendered expression: $E=mc^2$ and \frac{a}{b}.",
                         fontname="body")
    elif defect == "heading-isolated":
        page.insert_text((left, 725), "Heading with no content", fontname="heading", fontsize=18)
    elif defect == "text-in-margin":
        page.insert_text((450, 250), "This line enters the margin", fontname="body")
    elif defect == "text-outside-page":
        page.insert_text((530, 250), "This line extends outside the page", fontname="body")


def check(path, expected, *args):
    cmd = [sys.executable, str(SCRIPT), str(path), "--json", "--strict", *args]
    proc = subprocess.run(cmd, capture_output=True, encoding="utf-8", timeout=60)
    want = int(bool(expected))
    if proc.returncode != want:
        raise AssertionError(f"Expected exit {want}, received {proc.returncode}: {proc.stderr or proc.stdout}")
    report = json.loads(proc.stdout)
    actual = {(item["code"], item["page"]) for item in report["findings"]}
    if actual != expected:
        raise AssertionError(f"Expected {expected}, found {actual}")
    if report["pages"] != 2 or not report["fonts"]:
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
          "--expect-font", "Nimbus Roman", "--allow-font", "Nimbus Roman")),
        ("book with mirrored margins", None, set(), ("--profile", "book")),
        ("unembedded font", "font-unembedded", {("font-unembedded", None)}, ()),
        ("missing expected font", None, {("font-missing", None)}, ("--expect-font", "Missing font")),
        ("unexpected fallback font", None, {("font-unexpected", None)}, ("--allow-font", "Regular")),
        ("text crossing the body margin", "text-in-margin", {("text-in-margin", 2)}, ()),
        ("text extending beyond the physical page", "text-outside-page", {("text-outside-page", 2)}, ()),
        ("literal TeX in extracted text", "raw-tex", {("raw-tex", 2)}, ()),
        ("bookmark heading stranded at the page end", "heading-isolated", {("heading-isolated", 2)}, ()),
        ("missing running head", "head-missing", {("head-missing", 2)}, ()),
        ("explicitly allowed omitted head", "head-missing", set(), ("--allow-missing-head", "2")),
        ("unexpected running head", None, {("head-unexpected", 2)}, ("--expect-head", "2=Other")),
        ("almost empty body with a head and folio", "page-sparse", {("page-sparse", 2)}, ()),
        ("explicitly allowed blank body", "page-sparse", set(), ("--allow-blank", "2")),
        ("material vector artwork in the absence of body text", "art-only", set(), ()),
    ]
    if pdf is None or not shutil.which("pdffonts"):
        record("layout checks", "skip", "PyMuPDF and Poppler pdffonts are required")
    else:
        with tempfile.TemporaryDirectory(prefix="omnipdf-layout-") as directory:
            for index, (name, defect, expected, options) in enumerate(tests):
                # Fresh bytes make each negative control independent of the others.
                path = Path(directory) / f"case-{index}.pdf"
                try:
                    make_pdf(pdf, path, defect, book="--profile" in options)
                    check(path, expected, "--running-head", *options)
                except (AssertionError, OSError, RuntimeError, subprocess.SubprocessError) as error:
                    record(name, "fail", str(error))
                else:
                    record(name, "pass", "expected layout findings and exit status")
    if args.json:
        print(json.dumps(results, indent=2))
    if any(row["status"] == "fail" for row in results):
        return 1
    return 2 if any(row["status"] == "skip" for row in results) else 0


if __name__ == "__main__":
    sys.exit(main())
