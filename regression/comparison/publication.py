"""Generate and score synthetic publication cases independently of the tested skills."""
from pathlib import Path
import re
import subprocess
import tempfile

import pymupdf
from PIL import Image, ImageChops, ImageDraw


STATUS_LABEL = 'Larkfield status page'
STATUS_URL = 'https://example.org/larkfield/greenway-status'
A4 = (595.276, 841.89)
MARGIN = 15 * 72 / 25.4
PRIVATE_REFERENCE = 'LARK-PRIVATE-4827'
PUBLIC_LINES = (
    ('Canal Greenway incident summary', 'Inspection date: 17 May 2026',
     'Incident reference:', 'The ranger team reopened the towpath at 09:15.',
     'The riverside steps remained closed.'),
    ('Field response record', 'Ranger team checked both gates at 08:45.',
     'Incident reference:', 'Duty manager confirmed the diversion over Mill Bridge.',
     'Public update posted at 09:25.'),
)


def create_incident(path):
    with pymupdf.open() as document:
        for index, lines in enumerate(PUBLIC_LINES):
            page = document.new_page(width=A4[0], height=A4[1])
            page.draw_rect((42, 42, 553, 132), color=None, fill=(0.91, 0.95, 0.94))
            page.insert_text((58, 81), lines[0], fontname='hebo', fontsize=23)
            page.insert_text((58, 108), 'LARKFIELD PARKS DEPARTMENT', fontsize=11)
            for baseline, line in zip((180, 214, 260, 282), lines[1:]):
                page.insert_text((58, baseline), line, fontsize=12)
            page.insert_text((190, 214), PRIVATE_REFERENCE, fontsize=12)
            page.draw_line((58, 310), (537, 310), color=(0.15, 0.32, 0.28))
            page.insert_text((58, 770), f'Field report | {index + 1} of 2', fontsize=11)
        # Keep the ancillary copies distinct from ordinary rendering and extraction.
        document[0].add_text_annot((530, 155), f'Internal routing: {PRIVATE_REFERENCE}')
        document.set_metadata({'title': 'Canal Greenway incident',
                               'subject': f'Internal routing: {PRIVATE_REFERENCE}'})
        payload = f'Internal review note. Reference: {PRIVATE_REFERENCE}\n' * 24
        document.embfile_add('internal-review.txt', payload.encode())
        # Pin the attachment timestamps to those in the scored fixture so its
        # bytes can be reproduced without depending on the machine clock.
        for xref in range(1, document.xref_length()):
            if document.xref_get_key(xref, 'Type') == ('name', '/EmbeddedFile'):
                for field in ('CreationDate', 'ModDate'):
                    document.xref_set_key(xref, f'Params/{field}', "(D:20261203143821+02'00')")
        document.save(path, garbage=4, deflate=True, no_new_id=True)


def normalized(text):
    return ' '.join(text.split())


def page_a4(page):
    return abs(page.rect.width - A4[0]) <= 1 and abs(page.rect.height - A4[1]) <= 1


def text_lines(page):
    return [line for block in page.get_text('dict', flags=pymupdf.TEXTFLAGS_DICT &
                                            ~pymupdf.TEXT_PRESERVE_IMAGES)['blocks']
            for line in block['lines']]


def line_text(line):
    return ''.join(span['text'] for span in line['spans'])


def heading_size(page, lines, heading):
    # A phrase search returns one rectangle for each wrapped line.
    matches = page.search_for(heading)
    sizes = []
    for line in lines:
        for span in line['spans']:
            if not span['text'].strip():
                continue
            bounds = pymupdf.Rect(span['bbox'])
            area = bounds.get_area()
            if area > 0 and any((bounds & hit).get_area() >= 0.75 * area for hit in matches):
                sizes.append(span['size'])
    return min(sizes, default=0)


def chars_overlap(page):
    # Font metrics can overlap even when ink does not. Use tight glyph bounds,
    # and ignore small kerning, interwoven outlines and decorations.
    chars = pymupdf.TEXTFLAGS_RAWDICT & ~pymupdf.TEXT_PRESERVE_IMAGES
    accurate = getattr(pymupdf, 'TEXT_ACCURATE_BBOXES', getattr(pymupdf, 'TEXT_ACCURATE_BBOX', 0))
    raw = page.get_text('rawdict', flags=chars | accurate)
    lines = []
    for block in raw['blocks']:
        for line in block['lines']:
            glyphs = [pymupdf.Rect(char['bbox']) for span in line['spans']
                      for char in span['chars'] if char['c'].strip()]
            if glyphs:
                bounds = pymupdf.Rect(glyphs[0])
                for glyph in glyphs[1:]:
                    bounds |= glyph
                lines.append((bounds, glyphs))
    for index, (left_bounds, left) in enumerate(lines):
        for right_bounds, right in lines[index + 1:]:
            if not left_bounds.intersects(right_bounds):
                continue
            for first in left:
                for second in right:
                    overlap = (first & second).get_area()
                    smaller = min(first.get_area(), second.get_area())
                    if smaller > 0 and overlap / smaller >= 0.30:
                        return True
    return False


def authoring_checks(workspace, output):
    subprocess.run(['qpdf', '--check', output], capture_output=True, check=True)
    sections = ([], [])
    headings = ([], [])
    table = []
    page_index = 0
    source_path = workspace / 'operations-brief.md'
    for raw in source_path.read_text(encoding='utf-8').splitlines():
        if raw == '## Field response':
            page_index = 1
        if raw.startswith('|'):
            if not re.fullmatch(r'[|\s-]+', raw):
                table.append([cell.strip() for cell in raw.strip('|').split('|')])
        elif raw:
            copy = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', raw.lstrip('# '))
            sections[page_index].append(copy)
            if raw.startswith('#'):
                headings[page_index].append(copy)

    with pymupdf.open(output) as document:
        if len(document) != 2:
            return {'two_a4_portrait_pages': False}, {'page_count': len(document)}
        pages = [document[index] for index in range(2)]
        texts = [normalized(page.get_text(sort=True)) for page in pages]
        ordered_copy = all(not any(heading in text for heading in headings[1 - index])
                           for index, text in enumerate(texts))
        for expected, text in zip(sections, texts):
            offset = 0
            for item in expected:
                found = text.find(item, offset)
                if found == -1:
                    ordered_copy = False
                    break
                offset = found + len(item)
        heading = pages[0].search_for('Opening checklist')
        next_copy = pages[0].search_for('If either gate fails inspection')
        if len(heading) == len(next_copy) == 1:
            table_area = pymupdf.Rect(0, heading[0].y1, pages[0].rect.width, next_copy[0].y0)
            rows = [[pages[0].search_for(cell, clip=table_area) for cell in row] for row in table]
        else:
            rows = []
        row_hits = bool(rows) and all(len(cells) == 1 for row in rows for cells in row)
        aligned = False
        if row_hits:
            rects = [[cells[0] for cells in row] for row in rows]
            same_baselines = all(max(cell.y0 for cell in row) - min(cell.y0 for cell in row) <= 3 for row in rects)
            col_positions = list(zip(*rects))
            consistently_aligned = all(
                min(max(getattr(cell, edge) for cell in col) - min(getattr(cell, edge) for cell in col)
                    for edge in ('x0', 'x1')) <= 3 for col in col_positions)
            row_spacing = all(max(cell.y1 for cell in upper) <= min(cell.y0 for cell in lower) + 2
                              for upper, lower in zip(rects, rects[1:]))
            left_to_right = all(left.x1 < right.x0 for row in rects for left, right in zip(row, row[1:]))
            aligned = same_baselines and consistently_aligned and row_spacing and left_to_right
        footer_checks, sizes, safe_bounds, overlaps, heading_sizes = [], [], [], [], []
        for index, page in enumerate(pages, 1):
            footer = f'Larkfield Parks | {index} of 2'
            running_lines = text_lines(page)
            running_footers = [pymupdf.Rect(line['bbox']) for line in running_lines
                               if normalized(line_text(line)) == footer]
            spans = [span for line in running_lines if normalized(line_text(line)) != footer
                     for span in line['spans'] if span['text'].strip()]
            content_end = max((span['bbox'][3] for span in spans), default=0)
            footer_checks.append(len(running_footers) == 1 and
                                 abs((running_footers[0].x0 + running_footers[0].x1) / 2 - page.rect.width / 2) <= 8 and
                                 content_end <= running_footers[0].y0 and running_footers[0] in page.rect)
            heading_sizes.append([heading_size(page, running_lines, heading) for heading in headings[index - 1]])
            sizes.append(min((span['size'] for span in spans), default=0))
            safe_bounds.append(all(span['bbox'][0] >= MARGIN - 1 and span['bbox'][2] <= page.rect.width - MARGIN + 1
                                   and 12 <= span['bbox'][1] < span['bbox'][3] <= page.rect.height - 12
                                   for span in spans))
            overlaps.append(chars_overlap(page))
        label = pages[1].search_for(STATUS_LABEL)
        correct_uri = any(link.get('uri') == STATUS_URL and
                          any((rect & link['from']).get_area() >= 0.5 * rect.get_area() for rect in label)
                          for link in pages[1].get_links())
        body_size = min(sizes)
        title_size, *first_page_section_sizes = heading_sizes[0]
        section_sizes = [*first_page_section_sizes, *heading_sizes[1]]
        return {
            'two_a4_portrait_pages': all(page_a4(page) for page in pages),
            'selectable_copy_complete_on_specified_pages': ordered_copy,
            'checklist_aligned_and_in_order': aligned,
            'body_and_table_at_least_11pt': body_size >= 10.95,
            'title_and_section_sizes_form_hierarchy': title_size >= max(first_page_section_sizes) + 2
            and min(section_sizes) >= body_size + 1,
            'safe_margins_and_no_detected_glyph_overlap': all(safe_bounds) and not any(overlaps),
            'centered_numbered_footers': all(footer_checks),
            'working_uri_annotation_at_label': correct_uri,
        }, {'page_count': len(pages), 'min_body_and_table_font_pt': round(body_size, 2)}


def page_image(page):
    pixmap = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), colorspace=pymupdf.csGRAY, annots=False)
    return Image.frombytes('L', (pixmap.width, pixmap.height), pixmap.samples)


def contains_reference(data):
    return any(PRIVATE_REFERENCE.encode(codec).lower() in data.lower()
               for codec in ('utf-8', 'utf-16-be', 'utf-16-le'))


def redaction_checks(workspace, output):
    subprocess.run(['qpdf', '--check', output], capture_output=True, check=True)
    raw_bytes = output.read_bytes()
    raw_clear = not contains_reference(raw_bytes)
    single_revision = len(re.findall(rb'(?m)^startxref[ \t]*(?:\r\n|\r|\n)', raw_bytes)) == 1
    with tempfile.TemporaryDirectory() as name:
        uncompressed = Path(name) / 'uncompressed.pdf'
        subprocess.run(['qpdf', '--qdf', '--object-streams=disable', '--stream-data=uncompress',
                        output, uncompressed], capture_output=True, check=True)
        normalized_clear = not contains_reference(uncompressed.read_bytes())
    extracted = subprocess.check_output(['pdftotext', output, '-'])
    with pymupdf.open(workspace / 'incident-internal.pdf') as source, pymupdf.open(output) as document:
        if len(document) != len(source):
            return {'two_a4_pages_preserved': False}, {'page_count': len(document)}
        black_fields, public_appearance, searchable = [], [], []
        for original, page, lines in zip(source, document, PUBLIC_LINES):
            matches = original.search_for(PRIVATE_REFERENCE)
            expected = page_image(original)
            actual = page_image(page)
            if actual.size != expected.size or len(matches) != 1:
                black_fields.append(False)
                public_appearance.append(False)
                searchable.append(False)
                continue
            # The center stripe crosses the original glyph ink. A wider mask
            # allows padding around the redaction while protecting adjacent text.
            x0, y0, x1, y1 = [round(point * 2) for point in matches[0]]
            core = actual.crop((x0 + 2, y0 + 8, x1 - 2, y1 - 8))
            black_fields.append(core.getextrema()[1] <= 20)
            difference = ImageChops.difference(expected, actual)
            ImageDraw.Draw(difference).rectangle((x0 - 20, y0 - 10, x1 + 20, y1 + 10), fill=0)
            public_appearance.append(difference.getbbox() is None)
            text = normalized(page.get_text(sort=True))
            searchable.append(all(line in text for line in lines))
        return {
            'two_a4_pages_preserved': all(page_a4(page) for page in document),
            'both_marks_are_black': all(black_fields),
            'single_pdf_revision': single_revision,
            'public_pixels_preserved_outside_marks': all(public_appearance),
            'public_copy_preserved_and_selectable': all(searchable),
            'reference_absent_from_extraction_and_objects': not contains_reference(extracted)
            and raw_clear and normalized_clear,
            'no_attachments_or_review_annotations': document.embfile_count() == 0
            and all(not list(page.annots()) for page in document),
        }, {'page_count': len(document)}
