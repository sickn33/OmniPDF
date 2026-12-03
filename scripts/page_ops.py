"""Insert a blank, crop a visible page, impose A4 sheets or flatten appearances."""
import argparse
import math
from pathlib import Path
import sys
import tempfile

import pymupdf as pdf

from publish_pdf import publish_new
from rewrite_pdf import check_rewrite_eligibility


def booklet_order(count):
    """Return successive front/back sides for a left-bound, short-edge duplex booklet."""
    padded = ((count + 3) // 4) * 4
    for sheet in range(padded // 4):
        yield (padded - 1 - 2 * sheet, 2 * sheet)
        yield (2 * sheet + 1, padded - 2 - 2 * sheet)


def impose(source, mode):
    a4 = pdf.paper_rect('a4')
    columns, rows = {'a4': (1, 1), '2-up': (2, 1), '4-up': (2, 2), 'booklet': (2, 1)}[mode]
    if columns == 2 and rows == 1:
        a4 = pdf.Rect(0, 0, a4.height, a4.width)
    capacity = rows * columns
    sides = (booklet_order(len(source)) if mode == 'booklet' else
             (range(start, start + capacity) for start in range(0, len(source), capacity)))
    width, height = a4.width / columns, a4.height / rows
    result = pdf.open()
    for side in sides:
        page = result.new_page(width=a4.width, height=a4.height)
        for slot, index in enumerate(side):
            if index >= len(source):
                continue
            original = source[index]
            if not original.get_contents():
                continue
            left, top = (slot % columns) * width, (slot // columns) * height
            # Place the unrotated crop as a form, then rotate it within the cell.
            # Importing a cropped, rotated page directly can displace its artwork.
            rotation = original.rotation
            original.set_rotation(0)
            try:
                page.show_pdf_page(pdf.Rect(left, top, left + width, top + height), source, index,
                                   rotate=-rotation)
            finally:
                original.set_rotation(rotation)
    return result


def perform(args):
    with pdf.open(args.source) as source:
        if not source.is_pdf or source.needs_pass:
            raise ValueError('Supply an unlocked PDF')
        check_rewrite_eligibility(args.source)
        if args.operation == 'impose':
            with impose(source, args.mode) as result:
                data = result.tobytes(garbage=4, deflate=True)
        else:
            if args.operation == 'blank':
                if not 1 <= args.before <= len(source) + 1:
                    raise ValueError('Blank position must be within the document or one after its last page')
                size = pdf.paper_rect('a4')
                source.new_page(args.before - 1, width=size.width, height=size.height)
            elif args.operation == 'crop':
                if not 1 <= args.page <= len(source):
                    raise ValueError('Unknown physical page')
                page = source[args.page - 1]
                requested = pdf.Rect(args.rect)
                if (not all(math.isfinite(coord) for coord in requested) or requested.is_empty
                        or requested not in page.rect):
                    raise ValueError('Crop must be inside the rotated visible page')
                relative = requested * page.derotation_matrix
                offset = page.cropbox_position
                page.set_cropbox(relative + (offset.x, offset.y, offset.x, offset.y))
            else:
                source.bake(annots=True, widgets=True)
            data = source.tobytes(garbage=4, deflate=True)
        with tempfile.TemporaryDirectory(prefix='omnipdf-edit-') as scratch:
            candidate = Path(scratch) / 'candidate.pdf'
            candidate.write_bytes(data)
            publish_new(candidate, args.output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='operation', required=True)
    for operation in ('blank', 'crop', 'impose', 'flatten'):
        sub = modes.add_parser(operation)
        sub.add_argument('source', type=Path)
        sub.add_argument('output', type=Path)
        if operation == 'blank':
            sub.add_argument('--before', type=int, required=True, help='one-based output position')
        elif operation == 'crop':
            sub.add_argument('--page', type=int, required=True)
            sub.add_argument('--rect', type=float, nargs=4, required=True,
                             help='left top right bottom in points on the rotated visible page')
        elif operation == 'impose':
            sub.add_argument('mode', choices=('a4', '2-up', '4-up', 'booklet'))
    args = parser.parse_args()
    try:
        perform(args)
        return 0
    except (OSError, RuntimeError, TypeError, ValueError) as error:
        print(f'Page operation incomplete: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
