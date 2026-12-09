"""Replace an isolated text span or an image object in an unlocked PDF."""
import argparse
from collections import Counter
from io import BytesIO
import math
from pathlib import Path
import re
import sys
import tempfile

import pymupdf as pdf

from publish_pdf import publish_new
from rewrite_pdf import check_rewrite_eligibility


FONT_NAMES = dict(zip(('helv', 'heit', 'hebo', 'hebi', 'tiro', 'tiit', 'tibo', 'tibi',
                       'cour', 'coit', 'cobo', 'cobi'),
                      ('Helvetica', 'Helvetica-Oblique', 'Helvetica-Bold', 'Helvetica-BoldOblique',
                       'Times-Roman', 'Times-Italic', 'Times-Bold', 'Times-BoldItalic',
                       'Courier', 'Courier-Oblique', 'Courier-Bold', 'Courier-BoldOblique')))
TAGGED_SOURCE = 'The edit cannot preserve the tagged PDF structure or font. Regenerate from the editable source.'


def link_state(link):
    return tuple(sorted((key, tuple(round(v, 2) for v in value)
                        if isinstance(value, (pdf.Rect, pdf.Point)) else value)
                        for key, value in link.items() if key not in {'xref', 'id'}))


def replacement_links(page, old_box, new_box, text_end):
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
            link = {'kind': pdf.LINK_URI, 'from': pdf.Rect(area.x0, area.y0, text_end, area.y1), 'uri': link['uri']}
            replacements.append(link)
        elif area.intersects(new_box):
            raise ValueError('The replacement would overlap a different link.')
        expected[link_state(link)] += 1
    return expected, replacements


def locate_span(page, old, new, width):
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
    box = pdf.Rect(span['bbox'])
    traces = [item for item in page.get_texttrace() if box.intersects(pdf.Rect(item['bbox']))]
    if any(item['type'] == 3 or item['opacity'] == 0 for item in traces):
        raise ValueError('The span intersects invisible text, possibly an OCR layer. Edit the image and rebuild OCR for a visual change.')
    opacities = {item['opacity'] for item in traces}
    if len(opacities) != 1 or any(item['type'] != 0 or item.get('layer') for item in traces):
        raise ValueError('The span has rendering properties that cannot be preserved. Edit the native source.')
    if len(traces) != 1 or ''.join(chr(char[0]) for char in traces[0]['chars']) != old:
        raise ValueError('Expected exactly one isolated painted run for the complete text span')
    return expected, span, traces[0], [other for other in spans if other is not span]


def check_area(page, span, trace, width, limit, other_spans):
    box = pdf.Rect(span['bbox'])
    if limit.x1 - span['origin'][0] > width or limit not in page.rect:
        raise ValueError('Replacement extends beyond the approved width or visible page')
    if any((box.intersects(pdf.Rect(other['bbox'])) or limit.intersects(pdf.Rect(other['bbox'])))
           for other in other_spans):
        raise ValueError('The edit area overlaps another text span')
    area = box | limit
    for kind, painted in page.get_bboxlog()[trace['seqno'] + 1:]:
        if kind != 'ignore-text' and area.intersects(pdf.Rect(painted)):
            raise ValueError('Later painted content overlaps the edit area. Edit the native source.')
    if any(area.intersects(item.rect) for item in [*page.annots(), *page.widgets()]):
        raise ValueError('The replacement overlaps an annotation or a form field.')


def replace_span(page, old, new, fontname, width):
    if fontname is None:
        raise ValueError('--font is required for an untagged text edit')
    expected, span, trace, other_spans = locate_span(page, old, new, width)
    font = pdf.Font(fontname)
    if any(not font.has_glyph(ord(char)) for char in new):
        raise ValueError('The selected font cannot encode the replacement')
    advance = font.text_length(new, fontsize=span['size'])
    box = pdf.Rect(span['bbox'])
    x, baseline = span['origin']
    size = span['size']
    # Measure ink with the same PDF text writer as the final edit. Glyphs such
    # as accented capitals can extend beyond the font's nominal line metrics.
    with pdf.open() as probe:
        sample = probe.new_page(width=page.rect.width, height=page.rect.height)
        sample.insert_text(span['origin'], new, fontname=fontname, fontsize=size)
        ink = pdf.Rect(sample.get_bboxlog()[-1][1])
    limit = pdf.Rect(min(x, ink.x0), min(ink.y0, baseline - size * font.ascender),
                     max(x + advance, ink.x1), max(ink.y1, baseline - size * font.descender))
    check_area(page, span, trace, width, limit, other_spans)
    expected_links, replacements = replacement_links(page, box, limit, x + advance)
    page.add_redact_annot(box, fill=False, cross_out=False)
    page.apply_redactions(images=0, graphics=0)
    page.insert_text(span['origin'], new, fontname=fontname, fontsize=span['size'],
                     color=pdf.sRGB_to_pdf(span['color']), fill_opacity=trace['opacity'])
    for link in replacements:
        page.insert_link(link)
    if page.get_text() != expected.replace(old, new):
        raise ValueError('The edit would change extracted text order; regenerate the block from source')
    return expected_links


def tagged_encoding(font):
    """Return a proven character-code map for standard simple fonts or Identity-H."""
    base = str(font.get('/BaseFont', ''))[1:]
    encoding = str(font.get('/Encoding', ''))
    cmap = font.get('/ToUnicode')
    if (str(font.get('/Subtype')) == '/Type1' and base in FONT_NAMES.values()
            and encoding in ('', '/WinAnsiEncoding', '/StandardEncoding')
            and cmap is None and '/FontDescriptor' not in font):
        codes = {bytes([code]): chr(code) for code in range(32, 127)}
        if encoding != '/WinAnsiEncoding':
            codes.pop(b"'")
            codes.pop(b'`')
        return 1, codes
    if encoding != '/Identity-H' or cmap is None or '/UseCMap' in cmap:
        return 1, {}
    source = re.sub(rb'%[^\r\n]*', b'', cmap.read_bytes())
    if re.search(rb'\busecmap\b', source):
        return 1, {}
    codes = {}

    def add(code, text):
        key = code.to_bytes(2, 'big')
        value = bytes.fromhex(text.decode()).decode('utf-16-be')
        if key in codes:
            raise ValueError(TAGGED_SOURCE)
        codes[key] = value

    for kind, body in re.findall(rb'begin(bfchar|bfrange)\b(.*?)\bend\1\b', source, re.S):
        token = rb'<([0-9a-fA-F]+)>'
        if kind == b'bfchar':
            pattern = rb'\s*<([0-9a-fA-F]{4})>\s*' + token
            for entry in re.finditer(pattern, body):
                start, target = entry.groups()
                add(int(start, 16), target)
        else:
            pattern = rb'\s*<([0-9a-fA-F]{4})>\s*<([0-9a-fA-F]{4})>\s*(?:' + token + rb'|\[((?:\s*<[0-9a-fA-F]+>)*\s*)\])'
            for entry in re.finditer(pattern, body):
                start, end, target, array = entry.groups()
                start, end = int(start, 16), int(end, 16)
                if end < start:
                    raise ValueError(TAGGED_SOURCE)
                if array is not None:
                    targets = re.findall(token, array)
                else:
                    targets = [f'{int(target, 16) + offset:0{len(target)}x}'.encode()
                               for offset in range(end - start + 1)]
                if len(targets) != end - start + 1:
                    raise ValueError(TAGGED_SOURCE)
                for code, text in enumerate(targets, start):
                    add(code, text)
        if re.sub(pattern, b'', body).strip():
            raise ValueError(TAGGED_SOURCE)
    return 2, codes


def structure_owner(document, page, mcid, objects):
    root = document.Root.StructTreeRoot
    index = page.obj.get('/StructParents')
    if type(index) is not int or type(mcid) is not int or mcid < 0:
        raise ValueError(TAGGED_SOURCE)
    trees, visited, matches = [root.ParentTree], set(), []
    while trees:
        tree = trees.pop()
        if tree.objgen != (0, 0):
            if tree.objgen in visited:
                raise ValueError(TAGGED_SOURCE)
            visited.add(tree.objgen)
        nums = list(tree.get('/Nums', []))
        if len(nums) % 2:
            raise ValueError(TAGGED_SOURCE)
        matches.extend(value for key, value in zip(nums[::2], nums[1::2]) if key == index)
        trees.extend(tree.get('/Kids', []))
    if len(matches) != 1 or not isinstance(matches[0], objects.Array) or mcid >= len(matches[0]):
        raise ValueError(TAGGED_SOURCE)
    owner = matches[0][mcid]
    allowed = {'/Document', '/Part', '/Sect', '/Div', '/NonStruct', '/P', '/Span', '/H', '/H1', '/H2', '/H3',
               '/H4', '/H5', '/H6', '/L', '/LI', '/LBody', '/Lbl', '/Table', '/TR', '/TH', '/TD',
               '/Caption', '/BlockQuote', '/Note', '/Reference', '/Code'}
    current, visited = owner, set()
    while current.objgen != root.objgen:
        if (current.objgen == (0, 0) or current.objgen in visited or str(current.get('/S')) not in allowed
                or set(current.keys()) & {'/ActualText', '/Alt', '/E'}):
            raise ValueError(TAGGED_SOURCE)
        visited.add(current.objgen)
        parent = current.P
        siblings = parent.K
        entries = list(siblings) if isinstance(siblings, objects.Array) else [siblings]
        if sum(isinstance(entry, objects.Dictionary) and entry.objgen == current.objgen
               for entry in entries) != 1:
            raise ValueError(TAGGED_SOURCE)
        current = parent
    children = owner.K
    children = list(children) if isinstance(children, objects.Array) else [children]
    if (owner.Pg.objgen != page.obj.objgen
            or sum(type(child) is int and child == mcid for child in children) != 1):
        raise ValueError(TAGGED_SOURCE)
    return str(owner.S)


def tagged_operator(document, page, old, new, fontname, objects):
    contents = page.obj.Contents
    array = isinstance(contents, objects.Array)
    if array and len(contents) != 1:
        raise ValueError(TAGGED_SOURCE)
    stream = contents[0] if array else contents
    if not isinstance(stream, objects.Stream) or set(stream.keys()) & {'/StructParent', '/StructParents'}:
        raise ValueError(TAGGED_SOURCE)
    instructions = objects.parse_content_stream(stream)
    active_tags, counts, encodings = [], Counter(), {}
    matches, shows = [], []
    text_object, font = None, None
    for index, instruction in enumerate(instructions):
        if not isinstance(instruction, objects.ContentStreamInstruction):
            continue
        args, operator = instruction.operands, str(instruction.operator)
        if operator in ('BMC', 'BDC'):
            properties = args[1] if operator == 'BDC' else objects.Dictionary()
            if isinstance(properties, objects.Name):
                properties = page.Resources.Properties[str(properties)]
            mcid = properties.get('/MCID')
            if mcid is not None:
                counts[mcid] += 1
            active_tags.append((str(args[0]), properties))
        elif operator == 'EMC':
            active_tags.pop()
        elif operator == 'BT':
            text_object, font, shows = index, None, []
        elif operator == 'ET':
            if len(shows) == 1 and isinstance(shows[0], tuple):
                matches.append(shows[0])
            text_object = None
        elif operator == 'Tf' and text_object is not None:
            font = str(args[0])
        elif operator in ('Tj', 'TJ', "'", '"') and text_object is not None:
            shows.append(None)
            if operator not in ('Tj', 'TJ') or font is None:
                continue
            if font not in encodings:
                encodings[font] = tagged_encoding(page.Resources.Font[font])
            size, codes = encodings[font]
            parts = list(args[0]) if operator == 'TJ' else [args[0]]
            strings = [bytes(part) for part in parts if isinstance(part, objects.String)]
            if any(len(part) % size for part in strings):
                continue
            keys = [part[offset:offset + size] for part in strings for offset in range(0, len(part), size)]
            if ''.join(codes.get(key, '\uFFFD') for key in keys) == old and all(key in codes for key in keys):
                shows[-1] = (index, font, list(active_tags))
    if active_tags or text_object is not None or len(matches) != 1:
        raise ValueError(TAGGED_SOURCE)
    index, font, tags = matches[0]
    if any(tag in ('/Artifact', '/OC') or set(props.keys()) & {'/ActualText', '/Alt', '/E'} for tag, props in tags):
        raise ValueError(TAGGED_SOURCE)
    ids = [props.MCID for _, props in tags if '/MCID' in props]
    if len(ids) != 1 or counts[ids[0]] != 1:
        raise ValueError(TAGGED_SOURCE)
    role = structure_owner(document, page, ids[0], objects)
    if fontname and str(page.Resources.Font[font].BaseFont)[1:] != FONT_NAMES[fontname]:
        raise ValueError('Tagged edits preserve the existing font. Omit --font to use that font.')
    codes = encodings[font][1]
    reverse = {value: key for key, value in codes.items()}
    frequencies = Counter(codes.values())
    if any(frequencies[character] != 1 or not character.isprintable() for character in new):
        raise ValueError('The existing tagged font cannot uniquely encode the replacement. Regenerate from the editable source.')
    encoded = b''.join(reverse[char] for char in new)
    instructions[index] = objects.ContentStreamInstruction([objects.String(encoded)], objects.Operator('Tj'))
    stream = document.make_stream(objects.unparse_content_stream(instructions))
    page.obj.Contents = objects.Array([stream]) if array else stream
    return ids[0], role


def replace_tagged(source, page, args):
    try:
        import pikepdf as objects
    except ImportError:
        raise ValueError('Tagged text edits require pikepdf. Regenerate from the editable source.') from None
    expected, span, trace, other_spans = locate_span(page, args.old, args.new, args.max_width)
    box = pdf.Rect(span['bbox'])
    check_area(page, span, trace, math.inf, box, other_spans)
    with BytesIO() as staged:
        try:
            with objects.open(source) as document:
                mcid, role = tagged_operator(document, document.pages[page.number], args.old, args.new,
                                             args.font, objects)
                document.save(staged)
            staged.seek(0)
            with objects.open(staged) as verified:
                if structure_owner(verified, verified.pages[page.number], mcid, objects) != role:
                    raise ValueError(TAGGED_SOURCE)
            data = staged.getvalue()
        except (objects.PdfError, AttributeError, IndexError, KeyError, TypeError) as error:
            raise ValueError(TAGGED_SOURCE) from error
    with pdf.open(stream=data, filetype='pdf') as verified:
        updated = verified[page.number]
        if updated.get_text() != expected.replace(args.old, args.new):
            raise ValueError('The edit would change extracted text order. Regenerate from the editable source.')
        _, replacement, painted, _ = locate_span(updated, args.new, args.new, args.max_width)
        if (any(char[1] <= 0 for char in painted['chars'])
                or any(abs(a - b) > .02 for a, b in zip(replacement['origin'], span['origin']))):
            raise ValueError(TAGGED_SOURCE)
        limit = pdf.Rect(replacement['bbox']) | pdf.Rect(updated.get_bboxlog()[painted['seqno']][1])
        check_area(page, span, trace, args.max_width, limit, other_spans)
        if any((box | limit).intersects(link['from']) for link in page.get_links()):
            raise ValueError('The edit overlaps tagged link geometry. Regenerate from the editable source.')
    return data, Counter(map(link_state, page.get_links()))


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
            sub.add_argument('--font', choices=FONT_NAMES, help='built-in font for editing an untagged PDF')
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
            tagged = document.xref_get_key(document.pdf_catalog(), 'StructTreeRoot')[0] != 'null'
            if args.operation == 'text' and tagged:
                data, expected_links = replace_tagged(args.source, page, args)
            elif args.operation == 'text':
                expected_links = replace_span(page, args.old, args.new, args.font, args.max_width)
            else:
                if args.xref not in {image[0] for image in page.get_images()}:
                    raise ValueError('The chosen page does not reference that image xref')
                page.replace_image(args.xref, filename=args.file)
            if args.operation != 'text' or not tagged:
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
