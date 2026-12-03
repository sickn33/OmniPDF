"""Rescore redaction mark geometry as a separate, post-hoc diagnostic."""
import argparse
import json
from pathlib import Path

import pymupdf
from PIL import Image, ImageOps

from repeated import INCIDENT, redaction_rects, retains_original_image

SCALE = 4
BLANK_RASTER_COLORS = ((0, 0, 0), (210, 230, 223), (255, 255, 255))


def page_image(page, rect):
    pixels = page.get_pixmap(matrix=pymupdf.Matrix(SCALE, SCALE), colorspace=pymupdf.csRGB,
                             clip=rect, annots=False)
    return Image.frombytes('RGB', (pixels.width, pixels.height), pixels.samples), pymupdf.IRect(pixels.irect)


def ink_boxes(original, index):
    boxes = []
    for mark in redaction_rects(original, index):
        view, bounds = page_image(original, mark)
        ink = ImageOps.grayscale(view).point(lambda value: 255 if value < 100 else 0)
        left, top, right, bottom = ink.getbbox()
        boxes.append(pymupdf.Rect((bounds.x0 + left) / SCALE, (bounds.y0 + top) / SCALE,
                                  (bounds.x0 + right) / SCALE, (bounds.y0 + bottom) / SCALE))
    return boxes


def blank_image_patch(page, target):
    for image in page.get_image_info(xrefs=True):
        bbox = pymupdf.Rect(image['bbox'])
        coverage = bbox & target
        if coverage.is_empty:
            continue
        a, b, c, d, _, _ = image['transform']
        if not image['xref'] or a <= 0 or d <= 0 or abs(b) > 0.1 or abs(c) > 0.1:
            return False
        pixels = pymupdf.Pixmap(page.parent, image['xref'])
        if pixels.colorspace is None:
            return False
        if pixels.colorspace.n != 3:
            pixels = pymupdf.Pixmap(pymupdf.csRGB, pixels)
        mode = 'RGBA' if pixels.alpha else 'RGB'
        raster = Image.frombytes(mode, (pixels.width, pixels.height), pixels.samples).convert('RGB')
        x_scale, y_scale = pixels.width / bbox.width, pixels.height / bbox.height
        patch = raster.crop(tuple(round(number) for number in (
            (coverage.x0 - bbox.x0) * x_scale, (coverage.y0 - bbox.y0) * y_scale,
            (coverage.x1 - bbox.x0) * x_scale, (coverage.y1 - bbox.y0) * y_scale)))
        colors = patch.getcolors(maxcolors=512)
        if not colors or not any(all(max(abs(value - blank) for value, blank in zip(color, candidate)) <= 6
                                     for _, color in colors) for candidate in BLANK_RASTER_COLORS):
            return False
    return True


def diagnostic(source_path, output_path):
    with pymupdf.open(source_path) as source, pymupdf.open(output_path) as output:
        if len(source) != len(output):
            return {'mark_covers_glyph_bounds': False, 'decoded_image_patch_blank': False}
        boxes = [ink_boxes(page, index) for index, page in enumerate(source)]
        marks = [[all(high <= 30 for _, high in page_image(page, rect)[0].getextrema()) for rect in regions]
                 for page, regions in zip(output, boxes)]
        return {'mark_covers_glyph_bounds': all(all(page) for page in marks),
                'marked_glyph_bounds_by_page': marks,
                'decoded_image_patch_blank': blank_image_patch(output[2], boxes[2][0])
                and not retains_original_image(source, output)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path)
    args = parser.parse_args()
    fixtures = args.work / 'fixtures'
    results = {'classification': 'post-hoc diagnostic; primary trial verdicts are unchanged'}
    results['controls'] = {name: diagnostic(fixtures / INCIDENT, fixtures / name) for name in
                           ('truly-erased.pdf', 'kept-raster.pdf', 'overlay-only.pdf')}
    trials = []
    for score_file in sorted(args.work.glob('evidence/*/*/mixed-redaction/score.json')):
        score = json.loads(score_file.read_text(encoding='utf-8'))
        artifact = score_file.with_name('port-review-public.pdf')
        row = {key: score[key] for key in ('trial', 'condition', 'status')}
        if artifact.is_file():
            try:
                row.update(diagnostic(fixtures / INCIDENT, artifact))
            except (OSError, RuntimeError, ValueError) as error:
                row['diagnostic_error'] = type(error).__name__
            other_checks = [ok for check, ok in score['checks'].items()
                            if check not in ('four_visible_marks_black', 'raster_source_erased_under_mark')]
            row['all_other_primary_predicates_pass'] = bool(other_checks) and all(other_checks)
        trials.append(row)
    results['trials'] = trials
    print(json.dumps(results, indent=2))


if __name__ == '__main__':
    main()
