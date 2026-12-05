"""Render physical PDF pages with a coordinate grid for placing artwork and fields."""
import argparse
import json
import math
from pathlib import Path
import tempfile

import pymupdf as pdf
from PIL import Image, ImageDraw, ImageFont

from publish_pdf import publish_new
from stamp_pages import selected_pages, visible_transform


def grid_image(page, width, height, dpi, step):
    scale = dpi / 72
    columns, rows = math.ceil(width / step), math.ceil(height / step)
    if max(columns, rows) > 250 or math.ceil(width * scale) * math.ceil(height * scale) > 40_000_000:
        raise ValueError('Reduce the preview DPI or increase the grid step for this page.')
    bitmap = page.get_pixmap(dpi=dpi, colorspace=pdf.csRGB, alpha=False)
    if (abs(bitmap.width - width * scale) > 1.01
            or abs(bitmap.height - height * scale) > 1.01):
        raise ValueError('The renderer did not match the displayed page geometry.')
    font = ImageFont.load_default(size=13)
    gutter = max(45, math.ceil(font.getlength(f'{height:g}')) + 15)
    left, top = gutter, 32
    preview = Image.new('RGB', (bitmap.width + left + 22, bitmap.height + top + 22), 'white')
    preview.paste(Image.frombytes('RGB', (bitmap.width, bitmap.height), bitmap.samples), (left, top))
    draw = ImageDraw.Draw(preview, 'RGBA')
    ink, grid = (16, 68, 109, 255), (26, 108, 183, 105)
    right, bottom = left + bitmap.width - 1, top + bitmap.height - 1
    label_every = max(1, math.ceil((font.getlength(f'{max(width, height):g}') + 12) / (step * scale)))
    for column in range(columns):
        x = min(right, left + round(column * step * scale))
        draw.line((x, top, x, bottom), fill=grid)
        if column % label_every == 0:
            draw.text((x, top - 7), f'{column * step:g}', font=font, anchor='mb', fill=ink)
    for row in range(rows):
        y = min(bottom, top + round(row * step * scale))
        draw.line((left, y, right, y), fill=grid)
        if row % label_every == 0:
            draw.text((left - 7, y), f'{row * step:g}', font=font, anchor='rm', fill=ink)
    draw.rectangle((left, top, right, bottom), outline=ink)
    draw.text((left, bottom + 5), f'{width:g} x {height:g} pt', font=font, fill=ink)
    return preview


def preview(args):
    import pikepdf

    if not math.isfinite(args.step) or args.step <= 0 or not 36 <= args.dpi <= 600:
        raise ValueError('Use a positive grid step in points and a resolution from 36 to 600 dpi.')
    if args.output.exists() or args.output.is_symlink():
        raise FileExistsError('Choose a new preview directory.')
    with pikepdf.open(args.pdf) as geometry, pdf.open(args.pdf) as display:
        if not display.is_pdf or display.needs_pass or len(display) != len(geometry.pages):
            raise ValueError('Supply an unlocked PDF.')
        selection = selected_pages(args.pages, len(display))
        if not selection:
            raise ValueError('Select at least one physical page.')
        with tempfile.TemporaryDirectory(prefix='omnipdf-grid-') as staged:
            report = []
            for number in selection:
                width, height, _ = visible_transform(geometry.pages[number - 1])
                image = grid_image(display[number - 1], width, height, args.dpi, args.step)
                name = f'page-{number:04d}.png'
                image.save(Path(staged) / name, 'PNG')
                report.append({'page': number, 'width_pt': width, 'height_pt': height, 'preview': name})
            args.output.mkdir()
            published = []
            try:
                for item in report:
                    name = item['preview']
                    publish_new(Path(staged) / name, args.output / name)
                    published.append(args.output / name)
            except BaseException:
                for path in published:
                    path.unlink(missing_ok=True)
                if not any(args.output.iterdir()):
                    args.output.rmdir()
                raise
    return {'origin': 'top-left of displayed CropBox', 'units': 'points',
            'step': args.step, 'dpi': args.dpi, 'pages': report}


def main():
    import pikepdf

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pdf', type=Path)
    parser.add_argument('output', type=Path, help='new directory for PNG previews')
    parser.add_argument('--pages', required=True, help='physical page range, e.g. 3 or 2-4,9')
    parser.add_argument('--step', type=float, default=36, help='grid spacing in points')
    parser.add_argument('--dpi', type=int, default=144)
    args = parser.parse_args()
    try:
        print(json.dumps(preview(args), indent=2))
    except (OSError, ValueError, RuntimeError, OverflowError, pikepdf.PdfError) as error:
        parser.exit(1, f'Grid preview: {error}\n')


if __name__ == '__main__':
    main()
