"""Apply a reviewed redaction map and verify a fresh PDF before retaining it."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from publish_pdf import publish_new
from qpdf_json import qpdf_executable
from verify_pdf import (
    RedactionInputError, VerificationToolError, check_redaction_tools, load_redaction_spec, validate_redaction_spec,
)


def redact(source_path, candidate, spec):
    try:
        import pymupdf
        # Native parser diagnostics can contain names and text from the source.
        pymupdf.TOOLS.mupdf_display_errors(False)
        pymupdf.TOOLS.mupdf_display_warnings(False)
    except (AttributeError, ImportError, OSError):
        raise RedactionInputError('PyMuPDF could not load its redaction API. '
                                  'Run scripts/doctor.py --route redact with this Python.') from None
    validate_redaction_spec(spec)
    regions = spec['regions']
    if not source_path.is_file():
        raise RedactionInputError('Supply a readable source PDF file.')
    try:
        source = pymupdf.open(source_path)
    except (OSError, RuntimeError, ValueError):
        raise RedactionInputError('PyMuPDF could not open the source. Check whether it is a readable, valid PDF.') from None
    with source, pymupdf.open() as document:
        if source.needs_pass:
            raise RedactionInputError('The source requires a password. Supply an authorized unlocked copy.')
        if not source.is_pdf or not len(source):
            raise RedactionInputError('Supply a valid source PDF with at least one page.')
        for page in source:
            if any(annot.type[0] == pymupdf.PDF_ANNOT_REDACT for annot in page.annots()):
                raise RedactionInputError('Review and remove existing redaction annotations before using this map.')
        document.insert_pdf(source, links=False, annots=False, widgets=False)
        pages = {}
        for index, region in enumerate(regions, 1):
            number, coords = region['page'], region['rect']
            if number > len(document):
                raise RedactionInputError(f'Region {index} refers to a physical page outside the PDF.')
            page = document[number - 1]
            if coords[2] > page.rect.x1 or coords[3] > page.rect.y1:
                raise RedactionInputError(f'Region {index} must be inside the rotated visible page.')
            rect = pymupdf.Rect(coords)
            if rect.is_empty or rect not in page.rect:
                raise RedactionInputError(f'Region {index} must be inside the rotated visible page.')
            color = region['fill']
            if color not in ('#000000', '#FFFFFF', '#ffffff'):
                raise RedactionInputError(f'Region {index} needs an opaque black or white fill.')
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
            try:
                page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS,
                                      graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED,
                                      text=pymupdf.PDF_REDACT_TEXT_REMOVE)
            except (AttributeError, TypeError):
                raise RedactionInputError('Upgrade PyMuPDF to a version with explicit text, graphics and image redaction policies.') from None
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
    failure = 'Could not prepare the private redaction candidate. Check the source PDF and temporary directory locally.'
    try:
        spec = load_redaction_spec(args.spec)
        if args.output.exists() or args.output.is_symlink():
            raise RedactionInputError('The destination already exists. Choose a new output file.')
        if not args.output.parent.is_dir():
            raise RedactionInputError('The destination directory does not exist. Choose an existing writable directory.')
        with tempfile.TemporaryDirectory(prefix='omnipdf-redact-') as scratch:
            candidate = Path(scratch) / 'candidate.pdf'
            redact(args.source, candidate, spec)
            check_redaction_tools()
            try:
                subprocess.run([qpdf_executable(), '--check', str(candidate)], check=True,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
            except OSError:
                raise VerificationToolError('Could not start qpdf. Check its installation and executable permissions.') from None
            except subprocess.CalledProcessError:
                raise VerificationToolError('The candidate failed qpdf validation. Inspect the source PDF locally.') from None
            except subprocess.TimeoutExpired:
                raise VerificationToolError('qpdf timed out while validating the candidate.') from None
            failure = 'Could not complete independent verification. Run scripts/doctor.py --route redact to check prerequisites.'
            result = subprocess.run(
                [sys.executable, str(Path(__file__).with_name('verify_pdf.py')), 'redaction',
                 str(candidate), '--spec', '-'],
                input=json.dumps(spec), capture_output=True, encoding='utf-8', timeout=120)
            if result.returncode not in (0, 1, 2):
                raise VerificationToolError(failure)
            report = json.loads(result.stdout) if result.stdout else {}
            if result.returncode in (0, 1) and not report:
                raise VerificationToolError(failure)
            review_candidate = (result.returncode == 2 and args.keep_review_candidate
                                and report.get('review_required'))
            if result.returncode == 0 or review_candidate:
                failure = 'Could not write the destination. Choose a fresh file in a writable directory with sufficient space.'
                publish_new(candidate, args.output, mode=0o600)
            if result.stdout:
                print(result.stdout, end='')
            if result.returncode == 2 and result.stderr.startswith('Check incomplete. '):
                print(result.stderr, file=sys.stderr, end='')
            return result.returncode
    except (RedactionInputError, VerificationToolError) as error:
        print(f'Redaction incomplete. {error}', file=sys.stderr)
        return 2
    except FileExistsError:
        print('Redaction incomplete. The destination already exists. Choose a new output file.', file=sys.stderr)
        return 2
    except (AttributeError, OSError, RuntimeError, TypeError, ValueError, LookupError, OverflowError,
            subprocess.SubprocessError):
        print(f'Redaction incomplete. {failure}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
