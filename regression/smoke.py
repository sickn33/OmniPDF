"""Exercise a PDF creation, edit and extraction round trip without native CLI dependencies."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

INSPECT = Path(__file__).resolve().parents[1] / "scripts" / "inspect_pdf.py"
ORIGINAL = ("Café record A", "Record B: 12.5 mg/L")
ADDITION = "Reviewed"


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def inspect(path):
    result = subprocess.run([sys.executable, INSPECT, path], capture_output=True, timeout=30)
    if result.returncode:
        reason = result.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"inspect_pdf.py exited {result.returncode}: {reason}")
    report = json.loads(result.stdout)
    require(report["inspection_status"] == "complete" and report["page_count"] == 2,
            "The inventory must report exactly two readable pages")
    require([p["media_box_pt"] for p in report["pages"]] == [[0, 0, 240, 320]] * 2,
            "Unexpected media boxes in the inventory")
    return report["pages"]


def create(pymupdf, source):
    with pymupdf.open() as document:
        for label in ORIGINAL:
            page = document.new_page(width=240, height=320)
            page.insert_text((32, 54), label, fontsize=12)
        document.save(source)
    pages = inspect(source)
    require([p["text_characters"] for p in pages] == [len(label) for label in ORIGINAL],
            "New PDF does not contain both text records")
    return "Created and inventoried two synthetic pages with embedded text"


def edit(pymupdf, source, edited):
    original_bytes = source.read_bytes()
    with pymupdf.open(source) as document:
        document.select([1, 0])
        first = document[0]
        first.insert_text((32, 78), ADDITION, fontsize=12)
        first.set_rotation(90)
        document.save(edited)
    require(source.read_bytes() == original_bytes, "The original PDF changed")
    pages = inspect(edited)
    require([p["rotation_degrees"] for p in pages] == [90, 0],
            "The edited copy lost its selective page rotation")
    require(pages[0]["text_characters"] > len(ORIGINAL[1]),
            "The edited copy lacks the added text")
    return "Reordered two pages, added text and rotated the first page in a fresh copy"


def extract(reader, source, edited, output):
    def page_texts(path):
        with path.open("rb") as stream:
            return [" ".join(page.extract_text().split()) for page in reader(stream, strict=True).pages]

    before = page_texts(source)
    after = page_texts(edited)
    require(before == list(ORIGINAL), f"Incorrect original extraction: {before!r}")
    expected = [f"{ORIGINAL[1]} {ADDITION}", ORIGINAL[0]]
    require(after == expected, f"Incorrect edited extraction: {after!r}")
    output.write_text("\n".join(after) + "\n", encoding="utf-8", newline="\n")
    require(output.read_bytes() == ("\n".join(expected) + "\n").encode("utf-8"),
            "UTF-8 extraction output differs from the expected text")
    return "pypdf independently verified exact text, accented characters and physical page order"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    results = []

    def check(name, step, *parameters):
        if any(row["status"] != "pass" for row in results):
            status, detail = "skip", "A preceding smoke step failed"
        else:
            try:
                status, detail = "pass", step(*parameters)
            except Exception as error:
                status, detail = "fail", f"{type(error).__name__}: {error}"
        results.append(dict(name=name, status=status, detail=detail))

    try:
        import pymupdf
        from pypdf import PdfReader
    except ModuleNotFoundError as error:
        if error.name not in {"pymupdf", "pypdf"}:
            raise
        results.append(dict(name="dependencies", status="skip", detail=f"Missing Python package: {error.name}"))
    else:
        with tempfile.TemporaryDirectory(prefix="omnipdf smoke ") as tmp:
            work = Path(tmp) / "résultats PDF"
            work.mkdir()
            source = work / "source report.pdf"
            edited = work / "edited report.pdf"
            check("create and inspect PDF", create, pymupdf, source)
            check("edit and inspect PDF", edit, pymupdf, source, edited)
            check("extract UTF-8 text", extract, PdfReader, source, edited, work / "extracted report.txt")
    if args.json:
        print(json.dumps(results, indent=2))
    else:
        for row in results:
            print(f"{row['status'].upper():4} {row['name']}  {row['detail']}")
    return 1 if any(row["status"] == "fail" for row in results) else 2 if any(
        row["status"] == "skip" for row in results
    ) else 0


if __name__ == "__main__":
    sys.exit(main())
