"""List native PowerPoint math and fail if requested structures are absent."""
import argparse
import json
import re
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

MATH = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
SLIDE = re.compile(r"ppt/slides/slide(\d+)\.xml")


def inspect_slide(document):
    root = ET.fromstring(document)
    equations = list(root.iter(MATH + "oMath"))
    matrices = []
    for matrix in root.iter(MATH + "m"):
        rows = []
        for row in matrix.findall(MATH + "mr"):
            rows.append(["".join(cell.itertext()).strip() for cell in row.findall(MATH + "e")])
        matrices.append(rows)
    return {
        "equations": len(equations),
        "matrices": matrices,
        "radicals": sum(1 for _ in root.iter(MATH + "rad")),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("presentation", type=Path)
    parser.add_argument("--min-matrices", type=int, default=0)
    parser.add_argument("--min-radicals", type=int, default=0)
    args = parser.parse_args()
    if min(args.min_matrices, args.min_radicals) < 0:
        parser.error("minimum counts must be nonnegative")
    with ZipFile(args.presentation) as archive:
        slides = {name: inspect_slide(archive.read(name))
                  for name in archive.namelist() if SLIDE.fullmatch(name)}
    print(json.dumps(slides, indent=2))
    if not any(slide["equations"] for slide in slides.values()):
        parser.exit(1, "No native OMML equations found. Inspect any embedded equation objects in their editor.\n")
    if (sum(len(slide["matrices"]) for slide in slides.values()) < args.min_matrices
            or sum(slide["radicals"] for slide in slides.values()) < args.min_radicals):
        parser.exit(1, "The deck contains fewer native math structures than requested.\n")


if __name__ == "__main__":
    main()
