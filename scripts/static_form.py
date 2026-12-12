"""Preview or overlay approved fields in a static PDF using displayed points."""

import argparse
import json
import math
from pathlib import Path
import tempfile

import pymupdf as pdf

from authoring_config import string
from check_delivery import read_object
from publication_checks import digest
from publish_pdf import publish_new
from rewrite_pdf import check_rewrite_eligibility


FONT = Path(__file__).resolve().parents[1] / "assets/fonts/SourceSans3-Regular.otf"


def fields(document, mapping):
    font = pdf.Font(fontfile=str(FONT))
    used = {}
    for item in mapping["fields"]:
        name = string(item["id"], "Field ID", 80)
        page_num = item["page"]
        if type(page_num) is not int or not 1 <= page_num <= len(document):
            raise ValueError(f"{name}: physical page is outside the PDF.")
        page = document[page_num - 1]
        rect = pdf.Rect(item["rect"])
        if rect.is_empty or not all(math.isfinite(x) for x in rect) or not page.rect.contains(rect):
            raise ValueError(f"{name}: field is outside the displayed CropBox.")
        if name in used or any(n == page_num and rect.intersects(box) for n, box in used.values()):
            raise ValueError(f"{name}: field identifier is repeated or field boxes overlap.")
        used[name] = (page_num, rect)
        value = string(item["value"], f"{name} value", 300)
        size = item.get("font_size", 11)
        if (type(size) not in (int, float) or not math.isfinite(size) or not 6 <= size <= 30
                or any(not font.has_glyph(ord(char)) for char in value)
                or font.text_length(value, fontsize=size) > rect.width - 4
                or (font.ascender - font.descender) * size > rect.height - 4):
            raise ValueError(f"{name}: value does not fit using the selected font and size.")
        yield name, page, rect, value, size


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("preview", "fill"))
    parser.add_argument("pdf", type=Path)
    parser.add_argument("map", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--approval", help="Preview approval hash returned by preview")
    args = parser.parse_args()
    try:
        from authoring_config import canonical, sha256
        source_hash, map_hash = digest(args.pdf), digest(args.map)
        approval = sha256(canonical({"pdf_sha256": source_hash, "map_sha256": map_hash}).encode())
        mapping = read_object(args.map)
        if args.operation == "fill":
            if args.approval != approval:
                raise ValueError("Supply the approval hash for the current PDF and mapping after checking the preview.")
            check_rewrite_eligibility(args.pdf)
        with pdf.open(args.pdf) as document:
            if document.needs_pass or document.is_form_pdf:
                raise ValueError("Use the protection or AcroForm workflow for this input.")
            if args.operation == "fill" and document.xref_get_key(document.pdf_catalog(), "StructTreeRoot")[0] != "null":
                raise ValueError("Use an accessibility-aware editor for a tagged form.")
            placed = list(fields(document, mapping))
            if not placed:
                raise ValueError("Map at least one field.")
            for name, page, rect, value, size in placed:
                unrotated = rect * page.derotation_matrix
                if args.operation == "preview":
                    # draw_rect otherwise shifts the overlay on rotated, cropped pages.
                    rotation = page.rotation
                    try:
                        page.set_rotation(0)
                        page.draw_rect(unrotated, color=(0.05, .34, .58), fill=(.75, .88, 1), fill_opacity=.3)
                    finally:
                        page.set_rotation(rotation)
                    page.insert_textbox(unrotated, name, fontsize=8, rotate=page.rotation, color=(.05, .25, .48))
                else:
                    inset = pdf.Rect(rect.x0+2, rect.y0+2, rect.x1-2, rect.y1-2) * page.derotation_matrix
                    result = page.insert_textbox(inset, value, fontsize=size, fontname="OmniForm",
                                                 fontfile=str(FONT), rotate=page.rotation)
                    if result < 0:
                        raise ValueError(f"{name}: the text exceeds the mapped rectangle.")
            with tempfile.TemporaryDirectory(dir=args.output.parent) as temp:
                staged = Path(temp)
                if args.operation == "preview":
                    if args.output.exists() or args.output.is_symlink():
                        raise ValueError("Choose a fresh preview directory.")
                    for number in sorted({page.number for _, page, _, _, _ in placed}):
                        document[number].get_pixmap(matrix=pdf.Matrix(1.5, 1.5), alpha=False).save(
                            staged / f"page-{number+1:04d}.png")
                    args.output.mkdir()
                    for item in staged.glob("*.png"):
                        publish_new(item, args.output / item.name)
                else:
                    candidate = staged / "filled.pdf"
                    document.save(candidate, garbage=3, deflate=True)
                    with pdf.open(candidate) as final:
                        for name, page, rect, value, _ in placed:
                            reopened = final[page.number]
                            if not any(rect.contains(hit * reopened.rotation_matrix) for hit in reopened.search_for(value)):
                                raise ValueError(f"{name}: copied text was not found inside the approved displayed rectangle.")
                    if digest(args.pdf) != source_hash or digest(args.map) != map_hash:
                        raise ValueError("The PDF or field map changed during the operation.")
                    publish_new(candidate, args.output)
        print(json.dumps({"status": "preview-ready" if args.operation == "preview" else "filled",
                          "approval": approval, "fields": len(placed)}, indent=2))
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as error:
        parser.exit(1, f"Static form: {error}\n")


if __name__ == "__main__":
    main()
