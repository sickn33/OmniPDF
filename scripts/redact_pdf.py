"""Apply a reviewed redaction map and verify a fresh PDF before retaining it."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

import pymupdf

from publish_pdf import publish_new
from qpdf_json import qpdf_executable


def redact(source_path, candidate, spec):
    targets = spec['targets']
    if not isinstance(targets, list) or not targets or not all(isinstance(t, str) and t.strip() for t in targets):
        raise ValueError('Expected nonempty target strings')
    regions = spec['regions']
    if not isinstance(regions, list) or not regions:
        raise ValueError('Expected at least one reviewed region')
    with pymupdf.open(source_path) as source, pymupdf.open() as document:
        if not source.is_pdf or source.needs_pass:
            raise ValueError('Supply an unlocked PDF')
        for page in source:
            if any(annot.type[0] == pymupdf.PDF_ANNOT_REDACT for annot in page.annots()):
                raise ValueError('Review and remove existing redaction annotations before using this map')
        document.insert_pdf(source, links=False, annots=False, widgets=False)
        pages = {}
        for region in regions:
            number, coords = region['page'], region['rect']
            if type(number) is not int or not 1 <= number <= len(document):
                raise ValueError('Unknown physical page')
            if not isinstance(coords, list) or len(coords) != 4 or not all(
                type(value) in (float, int) and math.isfinite(value) for value in coords
            ):
                raise ValueError('Expected four finite point coordinates')
            page = document[number - 1]
            rect = pymupdf.Rect(coords)
            if rect.is_empty or rect not in page.rect:
                raise ValueError('Redaction region must be inside the rotated visible page')
            color = region['fill']
            if color not in ('#000000', '#FFFFFF', '#ffffff'):
                raise ValueError('The helper supports opaque black or white')
            fill = (0, 0, 0) if color == '#000000' else (1, 1, 1)
            pages.setdefault(number - 1, []).append((rect * page.derotation_matrix, fill))
        for index, regions_for_page in pages.items():
            page = document[index]
            rotation = page.rotation
            # Apply with the page unrotated so PyMuPDF draws the fills at the
            # same offsets as its removal regions on a nonzero CropBox.
            page.set_rotation(0)
            for rect, fill in regions_for_page:
                page.add_redact_annot(rect, fill=fill, cross_out=False)
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS,
                                  graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED,
                                  text=pymupdf.PDF_REDACT_TEXT_REMOVE)
            page.set_rotation(rotation)
        document.scrub(metadata=True, xml_metadata=True, redactions=False)
        document.save(candidate, garbage=4, deflate=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--spec', required=True, help='private UTF-8 JSON path, or - for stdin')
    parser.add_argument('--keep-review-candidate', action='store_true',
                        help='retain the private output on exit 2 if independent embedded-image review is required')
    args = parser.parse_args()
    try:
        if args.spec == '-':
            spec = json.load(sys.stdin)
        else:
            spec = json.loads(Path(args.spec).read_text(encoding='utf-8'))
        with tempfile.TemporaryDirectory(prefix='omnipdf-redact-') as scratch:
            candidate = Path(scratch) / 'candidate.pdf'
            redact(args.source, candidate, spec)
            subprocess.run([qpdf_executable(), '--check', str(candidate)], check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
            result = subprocess.run(
                [sys.executable, str(Path(__file__).with_name('verify_pdf.py')), 'redaction',
                 str(candidate), '--spec', '-'],
                input=json.dumps(spec), capture_output=True, encoding='utf-8', timeout=120)
            if result.stdout:
                print(result.stdout, end='')
            if result.stderr:
                print(result.stderr, file=sys.stderr, end='')
            review_candidate = (result.returncode == 2 and args.keep_review_candidate and result.stdout
                                and json.loads(result.stdout).get('review_required'))
            if result.returncode == 0 or review_candidate:
                publish_new(candidate, args.output, mode=0o600)
            return result.returncode
    except (OSError, RuntimeError, TypeError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(f'Redaction incomplete ({type(error).__name__}). Check the PDF, map, dependencies and fresh output path.',
              file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
