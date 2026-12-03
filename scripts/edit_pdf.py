"""Replace an isolated text span or an image object in an unlocked PDF."""
import argparse
import math
from pathlib import Path
import sys
import tempfile

import pymupdf as pdf

from publish_pdf import publish_new


def replace_span(page, old, new, fontname, width):
    if page.rotation:
        raise ValueError('This text edit requires an unrotated page')
    if any(annot.type[0] == pdf.PDF_ANNOT_REDACT for annot in page.annots()):
        raise ValueError('Resolve the existing redaction annotations before editing this page')
    if not old.strip() or not new.strip() or '\n' in old or '\n' in new:
        raise ValueError('Supply nonempty single-line text')
    lines = [line for block in page.get_text('dict', flags=pdf.TEXTFLAGS_DICT & ~pdf.TEXT_PRESERVE_IMAGES)['blocks']
             for line in block.get('lines', ())]
    spans = [span for line in lines for span in line['spans']]
    matches = [(line, span) for line in lines for span in line['spans'] if span['text'] == old]
    expected = page.get_text()
    if len(matches) != 1 or expected.count(old) != 1:
        raise ValueError('Expected exactly one occurrence occupying a complete text span')
    line, span = matches[0]
    if tuple(line['dir']) != (1.0, 0.0) or not math.isfinite(width) or not 0 < width:
        raise ValueError('Expected a horizontal span and positive maximum replacement width')
    font = pdf.Font(fontname)
    if any(not font.has_glyph(ord(char)) for char in new):
        raise ValueError('The selected font cannot encode the replacement')
    advance = font.text_length(new, fontsize=span['size'])
    box = pdf.Rect(span['bbox'])
    limit = pdf.Rect(box.x0, box.y0, box.x0 + advance, box.y1)
    if advance > width or limit not in page.rect:
        raise ValueError('Replacement extends beyond the approved width or visible page')
    if any((box.intersects(pdf.Rect(other['bbox'])) or limit.intersects(pdf.Rect(other['bbox'])))
           for other in spans if other is not span):
        raise ValueError('The edit area overlaps another text span')
    page.add_redact_annot(box, fill=False, cross_out=False)
    page.apply_redactions(images=0, graphics=0)
    page.insert_text(span['origin'], new, fontname=fontname, fontsize=span['size'],
                     color=pdf.sRGB_to_pdf(span['color']))
    if page.get_text() != expected.replace(old, new):
        raise ValueError('The edit would change extracted text order; regenerate the block from source')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='operation', required=True)
    for operation in ('text', 'image'):
        sub = modes.add_parser(operation)
        sub.add_argument('source', type=Path)
        sub.add_argument('output', type=Path)
        sub.add_argument('--page', required=True, type=int)
        if operation == 'text':
            sub.add_argument('--old', required=True)
            sub.add_argument('--new', required=True)
            sub.add_argument('--font', choices=('helv', 'heit', 'hebo', 'hebi', 'tiro', 'tiit', 'tibo',
                                               'tibi', 'cour', 'coit', 'cobo', 'cobi'), required=True)
            sub.add_argument('--max-width', required=True, type=float, help='approved width in points')
        else:
            sub.add_argument('--xref', required=True, type=int, help='replace this object wherever it is reused')
            sub.add_argument('--file', required=True, type=Path)
    args = parser.parse_args()
    try:
        with pdf.open(args.source) as document:
            if not document.is_pdf or document.needs_pass or not 1 <= args.page <= len(document):
                raise ValueError('Supply an unlocked PDF and its physical page number')
            page = document[args.page - 1]
            if args.operation == 'text':
                replace_span(page, args.old, args.new, args.font, args.max_width)
            else:
                if args.xref not in {image[0] for image in page.get_images()}:
                    raise ValueError('The chosen page does not reference that image xref')
                page.replace_image(args.xref, filename=args.file)
            data = document.tobytes(garbage=4, deflate=True)
        with tempfile.TemporaryDirectory(prefix='omnipdf-edit-') as scratch:
            candidate = Path(scratch) / 'candidate.pdf'
            candidate.write_bytes(data)
            publish_new(candidate, args.output)
        return 0
    except (OSError, RuntimeError, TypeError, ValueError) as error:
        print(f'Edit incomplete: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
