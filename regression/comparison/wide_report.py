"""Score the mixed-orientation Northbank report and exercise the scoring controls."""

if not __debug__:
    raise SystemExit("Run regressions without -O or PYTHONOPTIMIZE so all checks execute.")

from pathlib import Path
import json
import re
import subprocess
import tempfile

import pymupdf
from PIL import Image

from publication import A4, MARGIN, chars_overlap, normalized, text_lines

SOURCE = Path(__file__).with_name('financial-brief.md')
LANDSCAPE_PAGES = (1, 2)
TABLE_VALUE = re.compile(r'-?[\d,]+(?:\.\d+)?%?')


def read_source(path):
    lines = path.read_text(encoding='utf-8').splitlines()
    table = [line.strip('|').split('|') for line in lines if line.startswith('|')]
    header, _, *rows = [tuple(cell.strip() for cell in row) for row in table]
    sections = ([], [], [], [])
    page = 0
    for line in lines:
        if line == '## Segment performance':
            page = 1
        if line == '## Working capital outlook':
            page = 3
        if line and not line.startswith('|'):
            sections[page].append(line.lstrip('# '))
    return header, rows, sections


def matches_order(expected, text):
    cursor = 0
    for line in expected:
        offset = text.find(line, cursor)
        if offset < 0:
            return False
        cursor = offset + len(line)
    return True


def horizontal_lines(page):
    # PDF generators vary in whether the table is represented as one text
    # block per row or per cell. Group selectable words by physical height.
    groups, centers = [], []
    for word in sorted(page.get_text('words'), key=lambda word: (word[1] + word[3]) / 2):
        center = (word[1] + word[3]) / 2
        if not groups or center - centers[-1] > 3:
            groups.append([])
            centers.append(center)
        groups[-1].append(word)
    return [sorted(words, key=lambda word: word[0]) for words in groups]


def cells_for_line(words, expected_cells):
    expected_words = ' '.join(expected_cells).split()
    if [word[4] for word in words] != expected_words:
        return []
    rectangles = []
    cursor = 0
    for cell in expected_cells:
        count = len(cell.split())
        rectangle = pymupdf.Rect(words[cursor][:4])
        for word in words[cursor + 1:cursor + count]:
            rectangle |= pymupdf.Rect(word[:4])
        rectangles.append(rectangle)
        cursor += count
    return rectangles


def inspect_table(page, header, rows):
    lines = horizontal_lines(page)
    matches = [(index, cells) for index, words in enumerate(lines)
               if (cells := cells_for_line(words, header))]
    if len(matches) != 1:
        return [], [], 0
    header_line, header_cells = matches[0]
    expected = {' '.join(row): row for row in rows}
    row_labels = tuple(row[0] + ' ' for row in rows)
    body = []
    for words in lines[header_line + 1:]:
        visible = ' '.join(word[4] for word in words)
        if visible.startswith(row_labels) or (
            len(words) >= len(header)
            and all(TABLE_VALUE.fullmatch(word[4]) for word in words[1 - len(header):])
        ):
            body.append((visible, words))
    extracted = [visible for visible, _ in body]
    rectangles = [header_cells]
    for visible, words in body:
        if visible in expected:
            rectangles.append(cells_for_line(words, expected[visible]))

    # Text can remain extractable behind a mask. Sample each cell in the
    # rendered table so a completely obscured cell also fails the test.
    pixmap = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), colorspace=pymupdf.csGRAY)
    image = Image.frombytes('L', [pixmap.width, pixmap.height], pixmap.samples)
    low_contrast = 0
    for cell in (cell for row in rectangles for cell in row):
        left, top, right, bottom = map(lambda coordinate: round(coordinate * 2), cell)
        # Exclude outside padding and neighboring rules at box edges.
        low, high = image.crop((left + 1, top + 1, right - 1, bottom - 1)).getextrema()
        low_contrast += high - low < 40
    return extracted, rectangles, low_contrast


def aligned_columns(rectangles):
    if any(len(rows) < 2 for rows in rectangles):
        return False
    column_envelopes = list(zip(*(row for page in rectangles for row in page)))
    if any(max(cell.x1 for cell in left) + 2 > min(cell.x0 for cell in right)
           for left, right in zip(column_envelopes, column_envelopes[1:])):
        return False
    data_columns = zip(*(row for page in rectangles for row in page[1:]))
    for column in data_columns:
        edges = [[cell.x0 for cell in column], [cell.x1 for cell in column],
                 [(cell.x0 + cell.x1) / 2 for cell in column]]
        if min(max(edge) - min(edge) for edge in edges) > 3:
            return False
    # The repeated headings should describe the same physical columns even
    # when header alignment differs from data alignment.
    for left, right in zip(rectangles[0][0], rectangles[1][0]):
        if abs(left.x0 - right.x0) > 3:
            return False
    return True


def wide_report_checks(workspace, output):
    subprocess.run(['qpdf', '--check', output], capture_output=True, check=True)
    layout_text = subprocess.check_output(['pdftotext', '-layout', output, '-']).decode()
    extracted_pages = layout_text.split('\f')
    header, rows, sections = read_source(workspace / SOURCE.name)
    with pymupdf.open(output) as document:
        if len(document) != 4:
            return {'four_a4_pages_in_required_orientations': False}, {'page_count': len(document)}
        sizes = [(page.rect.width, page.rect.height) for page in document]
        page_sizes_correct = all(
            abs(width - expected[0]) <= 1 and abs(height - expected[1]) <= 1
            for (width, height), expected in zip(sizes, [A4, A4[::-1], A4[::-1], A4])
        )
        page_spans = [
            [span for line in text_lines(page) for span in line['spans'] if span['text'].strip()]
            for page in document
        ]
        inside_margins = all(
            x0 >= MARGIN - 0.75 and x1 <= page.rect.width - MARGIN + 0.75
            and 1 <= y0 < y1 <= page.rect.height - 1
            for page, spans in zip(document, page_spans)
            for x0, y0, x1, y1 in (span['bbox'] for span in spans)
        )
        # Locate prose in normal spatial extraction. The independent Poppler
        # extraction below checks the table sequence and each complete row.
        prose_order = matches_order(
            [*sections[1], ' '.join(header)], normalized(extracted_pages[1])
        ) and all(
            matches_order(expected, normalized(page.get_text(sort=True)))
            and all(copy not in normalized(page.get_text(sort=True))
                    for other_index, other in enumerate(sections) if other_index != page_index
                    for copy in other)
            for page_index, (page, expected) in enumerate(zip(document, sections))
        )
        results = [inspect_table(document[index], header, rows) for index in LANDSCAPE_PAGES]
        extracted, table_rectangles, low_contrast = zip(*results)
        row_sizes = []
        for page_index, table_rows in zip(LANDSCAPE_PAGES, table_rectangles):
            for row in table_rows:
                for cell in row:
                    sizes_in_cell = [span['size'] for span in page_spans[page_index]
                                     if (cell & pymupdf.Rect(span['bbox'])).get_area()
                                     >= 0.5 * cell.get_area()]
                    row_sizes.append(min(sizes_in_cell, default=0))
        min_table_font = min(row_sizes, default=0)
        prose_sizes = []
        for page_index, expected in enumerate(sections):
            for line in expected:
                hits = document[page_index].search_for(line)
                if not hits:
                    prose_sizes.append(0)
                for hit in hits:
                    sizes_in_hit = []
                    for span in page_spans[page_index]:
                        bounds = pymupdf.Rect(span['bbox'])
                        if (hit & bounds).get_area() >= 0.5 * min(hit.get_area(), bounds.get_area()):
                            sizes_in_hit.append(span['size'])
                    prose_sizes.append(min(sizes_in_hit, default=0))
        min_prose_font = min(prose_sizes, default=0)
        expected_rows = [' '.join(row) for row in rows]
        repeated_headers = all(
            table_rectangles[i] and sum(normalized(line) == ' '.join(header)
                                        for line in extracted_pages[page_index].splitlines()) == 1
            for i, page_index in enumerate(LANDSCAPE_PAGES)
        )
        row_order = list(extracted[0]) + list(extracted[1]) == expected_rows
        poppler_order = all(
            matches_order([' '.join(header), *expected], normalized(extracted_pages[page_index]))
            for expected, page_index in zip(extracted, LANDSCAPE_PAGES)
        )
        overlap_pages = [index + 1 for index, page in enumerate(document) if chars_overlap(page)]
        return {
            'four_a4_pages_in_required_orientations': page_sizes_correct,
            'prose_complete_selectable_in_order': prose_order,
            'thirteen_column_header_repeated': bool(repeated_headers),
            'all_rows_and_cells_in_order': row_order and all(extracted) and poppler_order,
            'columns_aligned_across_landscape_pages': aligned_columns(table_rectangles),
            'prose_at_least_11pt_and_table_at_least_10pt': min_prose_font >= 10.95 and min_table_font >= 9.95,
            'within_margins_without_detected_overlap': inside_margins and not overlap_pages,
            'ink_contrast_in_all_table_cells': bool(row_order and repeated_headers and not any(low_contrast)),
        }, {
            'page_count': len(document),
            'page_sizes_pt': [[round(dimension, 2) for dimension in pair] for pair in sizes],
            'rows_detected_by_landscape_page': list(map(len, extracted)),
            'minimum_prose_font_pt': round(min_prose_font, 2),
            'minimum_table_font_pt': round(min_table_font, 2),
            'low_contrast_cells': sum(low_contrast),
            'pages_with_detected_glyph_overlap': overlap_pages,
        }


def draw_control(path, mask_final_column=False):
    """Build a readable 13-column report and optionally obscure its last column."""
    import textwrap

    header, rows, sections = read_source(SOURCE)
    with pymupdf.open() as document:
        for index, prose in enumerate(sections):
            width, height = A4[::-1] if index in LANDSCAPE_PAGES else A4
            page = document.new_page(width=width, height=height)
            y = 58
            for line in prose:
                font_size = 18 if line == prose[0] else 11
                for piece in textwrap.wrap(line, width=93):
                    page.insert_text((47, y), piece, fontsize=font_size)
                    y += 17 if font_size == 11 else 26
                y += 11
            if index not in LANDSCAPE_PAGES:
                continue
            table_rows = [header, *(rows[:15] if index == 1 else rows[15:])]
            cell_positions = [48] + [160 + 54 * column for column in range(12)]
            first_row = y
            for row_index, row in enumerate(table_rows):
                if row_index % 2 == 0:
                    page.draw_rect((44, y - 11, 797, y + 5), color=None, fill=(0.91, 0.92, 0.94))
                for x, cell in zip(cell_positions, row):
                    page.insert_text((x, y), cell, fontsize=10)
                y += 19
            if mask_final_column and index == 2:
                page.draw_rect((cell_positions[-1] - 3, first_row - 14, 797, y - 12),
                               color=None, fill=(1, 1, 1), overlay=True)
        document.save(path, garbage=4, deflate=True, no_new_id=True)


def control_results():
    records = {}
    with tempfile.TemporaryDirectory(prefix='omnipdf-wide-controls-') as name:
        for label, mask in [('complete', False), ('masked_last_column', True)]:
            output = Path(name) / f'{label}.pdf'
            draw_control(output, mask_final_column=mask)
            checks, measurements = wide_report_checks(SOURCE.parent, output)
            records[label] = {'checks': checks, 'measurements': measurements}
    assert all(records['complete']['checks'].values()), records['complete']
    failed = [check for check, passed in records['masked_last_column']['checks'].items() if not passed]
    assert failed == ['ink_contrast_in_all_table_cells'], records['masked_last_column']
    return records


if __name__ == '__main__':
    print(json.dumps(control_results(), indent=2))
