#!/usr/bin/env python3
"""Regenerate the OmniPDF examples or check a fresh build and the stored PDFs."""

import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unicodedata
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
A4 = (595.276, 841.89)
SANS = "sourcesans3"
SERIF = "sourceserif4"

# (editable extension, page count, point size, required families, content on each page)
PRESETS = {
    "scientific-article": ("typ", 1, A4, (SERIF, SANS, "stixtwomath"),
                           ("Equation 1",)),
    "thesis": ("html", 3, (612, 792), (SERIF,),
               ("Seasonal Drift", "Abstract", "Missing references")),
    "book": ("html", 3, (432, 648), (SERIF, SANS),
             ("The Tide Register", "The first mark", "The keeper’s key")),
    "report": ("html", 1, A4, (SANS,), ("22 / 24",)),
    "manual": ("html", 1, A4, (SANS, "sourcecodepro"),
               ("Rinse the probe with clean water.",)),
    "contract": ("html", 1, A4, (SERIF, SANS), ("For Harbor Study Cooperative",)),
    "letter": ("html", 1, A4, (SERIF, SANS), ("Equipment collection on 3 November",)),
    "cv": ("html", 1, A4, (SANS,), ("Technical skills",)),
    "invoice": ("html", 1, A4, (SANS,), ("€ 414.00",)),
    "slides": ("html", 3, (864, 486), (SANS,),
               ("Can we monitor", "96%", "Extend the pilot")),
    "poster": ("html", 1, (1190.55, 1683.78), (SANS,), ("9 of 12",)),
    "large-print": ("html", 1, A4, (SANS,), ("Change your collection time",)),
}


def run(args, *, env=None):
    env = dict(os.environ if env is None else env, LC_ALL="C")
    result = subprocess.run(
        args, cwd=ROOT, env=env, encoding="utf-8", capture_output=True, check=False,
    )
    if result.returncode:
        raise ValueError(f"{Path(args[0]).name} failed: {result.stderr.strip()}")
    return result.stdout


def render(name, extension, pdf, env):
    source = EXAMPLES / f"{name}.{extension}"
    if extension == "typ":
        run([
            "typst", "compile", "--root", str(ROOT), "--font-path", str(ROOT / "assets/fonts"),
            "--ignore-system-fonts", "--ignore-embedded-fonts", str(source), str(pdf),
        ], env=env)
    else:
        run(["weasyprint", "--pdf-tags", str(source), str(pdf)], env=env)


def normalize_text(text):
    text = unicodedata.normalize("NFC", text)
    text = re.sub(r"\u00ad\s*", "", text)
    return " ".join(text.split())


def audit(pdf, preset):
    _, pages, (width, height), families, markers = preset
    info = run(["pdfinfo", str(pdf)])
    if not re.search(rf"^Pages:\s+{pages}\s*$", info, re.MULTILINE):
        raise ValueError(f"{pdf.name}: expected {pages} pages")
    if not re.search(r"^Tagged:\s+yes\s*$", info, re.MULTILINE):
        raise ValueError(f"{pdf.name}: expected PDF tags")

    extraction = run(["pdftotext", "-enc", "UTF-8", "-layout", str(pdf), "-"])
    page_text = [normalize_text(page) for page in extraction.rstrip("\f\n").split("\f")]
    for index, (text, marker) in enumerate(zip(page_text, markers, strict=True), start=1):
        if marker not in text:
            raise ValueError(f"{pdf.name} page {index}: missing {marker!r}")
        if "\ufffd" in text:
            raise ValueError(f"{pdf.name} page {index}: extraction replacement character")
    if pdf.stem == "multilingual-manual" and not all(s in extraction for s in ("اشطف", "المجس", "النظيف")):
        raise ValueError(f"{pdf.name}: Arabic text did not survive extraction")

    inventory = run(["pdffonts", str(pdf)]).splitlines()[2:]
    found = []
    for row in inventory:
        fields = row.split()
        name = fields[0].split("+", 1)[-1]
        if fields[-5:-2] != ["yes", "yes", "yes"]:
            raise ValueError(f"{pdf.name}: expected embedded subset with Unicode mapping: {name}")
        found.append(re.sub(r"[^a-z0-9]", "", name.lower()))
    for family in families:
        if not any(font.startswith(family) for font in found):
            raise ValueError(f"{pdf.name}: missing bundled family {family}")

    document = ElementTree.fromstring(run(["pdftotext", "-enc", "UTF-8", "-bbox", str(pdf), "-"]))
    for index, page in enumerate(document.findall(".//{*}page"), start=1):
        actual_width = float(page.attrib["width"])
        actual_height = float(page.attrib["height"])
        if abs(actual_width - width) > .25 or abs(actual_height - height) > .25:
            raise ValueError(f"{pdf.name} page {index}: unexpected page dimensions")
        for word in page.findall("{*}word"):
            left, top, right, bottom = [
                float(word.attrib[key]) for key in ("xMin", "yMin", "xMax", "yMax")
            ]
            if left < -.25 or top < -.25 or right > width + .25 or bottom > height + .25:
                raise ValueError(f"{pdf.name} page {index}: text outside the page: {word.text}")
    return page_text


def main():
    from typeset import verify_bundled_fonts

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("preset", choices=PRESETS, nargs="?", help="select one preset")
    parser.add_argument("--check", action="store_true", help="compare a fresh build with stored PDFs")
    args = parser.parse_args()
    try:
        verify_bundled_fonts()
    except (OSError, ValueError) as error:
        parser.exit(1, f"Gallery font check failed: {error}\n")
    selected = (args.preset,) if args.preset else tuple(PRESETS)
    tools = {"pdfinfo", "pdffonts", "pdftotext"}
    tools.update("typst" if PRESETS[name][0] == "typ" else "weasyprint" for name in selected)
    missing = sorted(tool for tool in tools if not shutil.which(tool))
    if missing:
        parser.exit(2, f"Missing required programs: {', '.join(missing)}\n")
    env = os.environ.copy()
    # Opt in to stable PDF creation times if the environment did not specify one.
    env.setdefault("SOURCE_DATE_EPOCH", "1780272000")

    try:
        with tempfile.TemporaryDirectory(prefix="omnipdf-gallery-") as work:
            for name in selected:
                preset = PRESETS[name]
                pdf = Path(work) / f"{name}.pdf"
                render(name, preset[0], pdf, env)
                fresh = audit(pdf, preset)
                if args.check:
                    stored = audit(EXAMPLES / pdf.name, preset)
                    if fresh != stored:
                        raise ValueError(f"{pdf.name}: text differs between stored PDF and fresh build")
                print(f"{name}: {preset[1]} page(s), tags, text and font checks passed")
            multilingual = ROOT / "regression" / "multilingual-manual.html"
            if args.check and "manual" in selected and multilingual.is_file():
                proof = Path(work) / "multilingual-manual.pdf"
                run(["weasyprint", "--pdf-tags", str(multilingual), str(proof)], env=env)
                audit(proof, ("html", 1, A4, (SANS, "notosansarabic", "notosanscjksc"),
                              ("用清水冲洗探头。",)))
            if not args.check:
                for name in selected:
                    filename = f"{name}.pdf"
                    shutil.copyfile(Path(work) / filename, EXAMPLES / filename)
    except (OSError, ValueError, ElementTree.ParseError) as error:
        parser.exit(1, f"Gallery failed: {error}\n")


if __name__ == "__main__":
    main()
