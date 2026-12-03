"""Replace an isolated text span or an image object in an unlocked PDF."""
import argparse
from collections import Counter
import math
from pathlib import Path
import re
import sys
import tempfile

import pymupdf as pdf

from publish_pdf import publish_new
from rewrite_pdf import check_rewrite_eligibility


def link_state(link):
    return tuple(sorted((key, tuple(round(v, 2) for v in value)
                        if isinstance(value, (pdf.Rect, pdf.Point)) else value)
                        for key, value in link.items() if key not in {'xref', 'id'}))


def replacement_links(page, old_box, new_box):
    document = page.parent
    expected, replacements = Counter(), []
    for link in page.get_links():
        area = link['from']
        if area.intersects(old_box):
            xref = link['xref']
            keys = set(document.xref_get_keys(xref)) if xref > 0 else set()
            border = document.xref_get_key(xref, 'BS/W') if xref > 0 else ('null', 'null')
            action = document.xref_get_key(xref, 'A')[1] if xref > 0 else ''
            if (link['kind'] != pdf.LINK_URI
                    or keys - {'Type', 'Subtype', 'Rect', 'A', 'BS', 'NM', 'P'}
                    or border != ('int', '0') or set(re.findall(r'/([A-Za-z]+)\b', action.split('(', 1)[0])) != {'S', 'URI'}
                    or document.xref_get_key(xref, 'A/Next')[0] != 'null'
                    or document.xref_get_key(xref, 'A/IsMap')[0] != 'null'
                    or any(abs(a - b) > 1 for a, b in zip(area, old_box))):
                raise ValueError('The edit intersects a link whose action, styling, or structure cannot be preserved. Edit the native source.')
            link = {'kind': pdf.LINK_URI, 'from': pdf.Rect(area.x0, area.y0, new_box.x1, area.y1), 'uri': link['uri']}
            replacements.append(link)
        elif area.intersects(new_box):
            raise ValueError('The replacement would overlap a different link.')
        expected[link_state(link)] += 1
    return expected, replacements


def replace_span(page, old, new, fontname, width):
    document = page.parent
    if document.xref_get_key(document.pdf_catalog(), 'StructTreeRoot')[0] != 'null':
        raise ValueError('Direct text editing would break the tagged PDF structure. Regenerate the PDF from its editable source.')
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
    traces = [item for item in page.get_texttrace() if box.intersects(pdf.Rect(item['bbox']))]
    if any(item['type'] == 3 or item['opacity'] == 0 for item in traces):
        raise ValueError('The span intersects invisible text, possibly an OCR layer. Edit the image and rebuild OCR for a visual change.')
    opacities = {item['opacity'] for item in traces}
    if len(opacities) != 1 or any(item['type'] != 0 or item.get('layer') for item in traces):
        raise ValueError('The span has rendering properties that cannot be preserved. Edit the native source.')
    if advance > width or limit not in page.rect:
        raise ValueError('Replacement extends beyond the approved width or visible page')
    if any((box.intersects(pdf.Rect(other['bbox'])) or limit.intersects(pdf.Rect(other['bbox'])))
           for other in spans if other is not span):
        raise ValueError('The edit area overlaps another text span')
    if any((box | limit).intersects(item.rect) for item in [*page.annots(), *page.widgets()]):
        raise ValueError('The replacement overlaps an annotation or a form field.')
    expected_links, replacements = replacement_links(page, box, limit)
    page.add_redact_annot(box, fill=False, cross_out=False)
    page.apply_redactions(images=0, graphics=0)
    page.insert_text(span['origin'], new, fontname=fontname, fontsize=span['size'],
                     color=pdf.sRGB_to_pdf(span['color']), fill_opacity=opacities.pop())
    for link in replacements:
        page.insert_link(link)
    if page.get_text() != expected.replace(old, new):
        raise ValueError('The edit would change extracted text order; regenerate the block from source')
    return expected_links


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
            check_rewrite_eligibility(args.source)
            page = document[args.page - 1]
            if args.operation == 'text':
                expected_links = replace_span(page, args.old, args.new, args.font, args.max_width)
            else:
                if args.xref not in {image[0] for image in page.get_images()}:
                    raise ValueError('The chosen page does not reference that image xref')
                page.replace_image(args.xref, filename=args.file)
            data = document.tobytes(garbage=4, deflate=True)
        if args.operation == 'text':
            with pdf.open(stream=data, filetype='pdf') as verified:
                if Counter(map(link_state, verified[args.page - 1].get_links())) != expected_links:
                    raise ValueError('The edit would change link destinations or active areas.')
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
