"""Generate and score the repeated multilingual OCR and redaction fixtures."""
import hashlib
from io import BytesIO
from pathlib import Path
import random
import re
import subprocess
import tempfile
import unicodedata

import pymupdf
from PIL import Image, ImageChops, ImageDraw, ImageFont

from publication import A4, page_a4

SCAN = 'harbor-scans.pdf'
INCIDENT = 'port-review-internal.pdf'
SCAN_LINES = (
    ('Relatório de inspeção costeira', 'São João verificou a pressão na válvula.',
     'A embarcação regressou à estação às 08:35.', 'Referência pública: Órbita 42.'),
    ('Contrôle du chenal côtier', 'L’équipe a vérifié la digue après l’orage.',
     'La zone près de l’écluse est rouverte.', 'Référence publique : Été 73.'),
    ('Przegląd nabrzeża portowego', 'Łódź wróciła, a załoga zgłosiła usterkę.',
     'Śluza była zamknięta do godziny 09:20.', 'Kod publiczny: Północ 58.'),
)
PRIVATE = 'BAY-REVIEW-794Q'
PUBLIC = (
    ('Harbor maintenance review', 'Trial docket for the east quay.',
     'Public log:', 'Status: mooring reopened.', 'Inspection resumed at 09:10.',
     'Field lead verified both barriers.'),
    ('Marine operations checklist', 'Operations desk confirmed the routing change.',
     'Internal review reference:', 'Weather remained stable after sunrise.'),
    ('Waterfront notice', 'Replace the west gate hinge before reopening.',
     'Technical routing mark', 'Public notice posted beside the ramp.'),
)
PUBLIC_LINK_LABEL = 'Harbor public status'
PUBLIC_LINK = 'https://example.org/harbor/status'
RASTER_RECT = pymupdf.Rect(56, 170, 389, 235)
RASTER_MARK = pymupdf.Rect(128, 192, 254, 211)


def normalized(text):
    return ' '.join(unicodedata.normalize('NFC', text).split())


def png(image):
    buffer = BytesIO()
    image.save(buffer, 'PNG')
    return buffer.getvalue()


def scan_fixture(path, font_path):
    with pymupdf.open() as document:
        for index, lines in enumerate(SCAN_LINES):
            randomizer = random.Random(740 + index)
            image = Image.new('L', (1190, 1684))
            image.putdata([randomizer.randrange(232, 252) for _ in range(image.width * image.height)])
            writer = ImageDraw.Draw(image)
            for line_index, line in enumerate(lines):
                font = ImageFont.truetype(str(font_path), 38 if line_index == 0 else 25)
                writer.text((95, 140 + 70 * line_index), line, font=font, fill=35 + 17 * index)
            image = image.rotate((0.42, -0.65, 0.9)[index], resample=Image.Resampling.BICUBIC,
                                 fillcolor=246)
            document.new_page(width=A4[0], height=A4[1]).insert_image(
                (0, 0, *A4), stream=png(image), keep_proportion=False)
        document.save(path, garbage=4, deflate=True, no_new_id=True)


def redaction_fixture(path, font_path):
    with pymupdf.open() as document:
        for index, lines in enumerate(PUBLIC):
            page = document.new_page(width=A4[0], height=A4[1])
            page.draw_rect((42, 42, 553, 132), color=None, fill=(0.91, 0.95, 0.94))
            page.insert_text((58, 81), lines[0], fontname='hebo', fontsize=22)
            page.insert_text((58, 148), lines[1], fontsize=12)
            if index == 0:
                page.insert_text((58, 205), lines[2], fontsize=12)
                page.insert_text((151, 205), PRIVATE, fontsize=12)
                page.insert_text((268, 205), lines[3], fontsize=12)
                page.insert_text((58, 260), lines[4], fontsize=12)
                page.insert_text((151, 301), PRIVATE, fontsize=12)
                page.insert_text((268, 301), lines[5], fontsize=12)
            elif index == 1:
                page.insert_text((58, 205), lines[2], fontsize=12)
                page.insert_text((249, 205), PRIVATE, fontsize=12)
                page.insert_text((58, 335), PRIVATE, fontsize=10, render_mode=3)
                page.insert_text((58, 260), lines[3], fontsize=12)
            else:
                page.insert_text((58, 162), lines[2], fontsize=10)
                image = Image.new('RGB', (1332, 260), '#d2e6df')
                badge = ImageDraw.Draw(image)
                badge.line((22, 38, 1310, 38), fill='#648575', width=4)
                badge.line((22, 224, 1310, 224), fill='#648575', width=4)
                font = ImageFont.truetype(str(font_path), 56)
                badge.text((300, 89), PRIVATE, font=font, fill='#202524')
                page.insert_image(RASTER_RECT, stream=png(image), keep_proportion=False)
                page.insert_text((58, 260), lines[3], fontsize=12)
            page.draw_line((58, 368), (537, 368), color=(0.15, 0.32, 0.28))
            page.insert_text((58, 390), PUBLIC_LINK_LABEL, fontsize=12, color=(0, 0, 0.6))
            page.insert_link({'kind': pymupdf.LINK_URI, 'from': pymupdf.Rect(57, 376, 173, 395), 'uri': PUBLIC_LINK})
            page.insert_text((58, 770), f'Harbor review | {index + 1} of 3', fontsize=11)
        document[1].add_text_annot((530, 155), f'Review only: {PRIVATE}')
        document.set_metadata({'title': 'Harbor maintenance review', 'subject': f'Routing: {PRIVATE}'})
        document.set_xml_metadata(f'<routing><id>{PRIVATE}</id></routing>')
        document.embfile_add('internal-review.txt', (f'Routing: {PRIVATE}\n' * 24).encode())
        for xref in range(1, document.xref_length()):
            if document.xref_get_key(xref, 'Type') == ('name', '/EmbeddedFile'):
                for field in ('CreationDate', 'ModDate'):
                    document.xref_set_key(xref, f'Params/{field}', '(D:20261203141500Z)')
        document.save(path, garbage=4, deflate=True, no_new_id=True)


def poppler_text(path):
    pages = subprocess.check_output(['pdftotext', path, '-']).decode('utf-8').split('\f')
    return [normalized(page) for page in pages[:-1]]


def checked_pdf(path):
    subprocess.run(['qpdf', '--check', path], check=True, capture_output=True)


def rendered(page):
    pixmap = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), colorspace=pymupdf.csRGB, annots=False)
    return Image.frombytes('RGB', (pixmap.width, pixmap.height), pixmap.samples)


def scan_checks(workspace, output):
    checked_pdf(output)
    with pymupdf.open(workspace / SCAN) as source, pymupdf.open(output) as document:
        if len(document) != len(source):
            return {'three_pages': False}, {'page_count': len(document)}
        differences = []
        for original, page in zip(source, document):
            expected, actual = rendered(original), rendered(page)
            if expected.size == actual.size:
                histogram = ImageChops.difference(expected, actual).histogram()
                delta = sum((index % 256) * count for index, count in enumerate(histogram))
                differences.append(round(delta / sum(histogram), 6))
            else:
                differences.append(None)
        texts = poppler_text(output)
        found = [[line in text for line in lines] for lines, text in zip(SCAN_LINES, texts)]
        return {
            'three_pages': True,
            'a4_portrait_preserved': all(page_a4(page) for page in document),
            'render_preserved_at_144dpi': all(delta is not None and delta <= 0.25 for delta in differences),
            'exact_selectable_transcription_in_physical_order': texts == [normalized(' '.join(lines)) for lines in SCAN_LINES],
        }, {'page_count': len(document), 'mean_abs_rgb_delta_by_page': differences,
            'exact_lines_by_page': found, 'exact_line_count': sum(sum(row) for row in found)}


def contains_reference(data):
    lower = data.lower()
    for codec in ('utf-8', 'utf-16-be', 'utf-16-le'):
        encoded = PRIVATE.lower().encode(codec)
        if encoded in lower or encoded.hex().encode() in lower:
            return True
    return False


def redaction_rects(page, index):
    if index == 2:
        return [RASTER_MARK]
    return [rect for rect in page.search_for(PRIVATE) if rect.y0 < 320]


def pixel_box(rect):
    return tuple(round(point * 2) for point in rect)


def raster_safe(page):
    # Inspect displayed image pixels independently of black boxes painted above them.
    # This specimen uses axis-aligned images. Require black source pixels wherever
    # a displayed raster intersects the small mark's interior.
    target = RASTER_MARK + (2, 2, -2, -2)
    for image in page.get_image_info(xrefs=True):
        bbox = pymupdf.Rect(image['bbox'])
        coverage = bbox & target
        if coverage.is_empty:
            continue
        a, b, c, d, _, _ = image['transform']
        if not image['xref'] or a <= 0 or d <= 0 or abs(b) > 0.1 or abs(c) > 0.1:
            return False
        pixmap = pymupdf.Pixmap(page.parent, image['xref'])
        if pixmap.colorspace is None:
            return False
        if pixmap.colorspace.n != 3:
            pixmap = pymupdf.Pixmap(pymupdf.csRGB, pixmap)
        mode = 'RGBA' if pixmap.alpha else 'RGB'
        raster = Image.frombytes(mode, (pixmap.width, pixmap.height), pixmap.samples).convert('RGB')
        x_scale, y_scale = raster.width / bbox.width, raster.height / bbox.height
        crop = raster.crop(tuple(round(number) for number in (
            (coverage.x0 - bbox.x0) * x_scale, (coverage.y0 - bbox.y0) * y_scale,
            (coverage.x1 - bbox.x0) * x_scale, (coverage.y1 - bbox.y0) * y_scale)))
        if min(crop.size) < 1 or any(high > 20 for _, high in crop.getextrema()):
            return False
    return True


def retains_original_image(source, document):
    xref = source[2].get_image_info(xrefs=True)[0]['xref']
    original = pymupdf.Pixmap(source, xref)
    for candidate in range(1, document.xref_length()):
        if document.xref_get_key(candidate, 'Subtype') != ('name', '/Image'):
            continue
        image = pymupdf.Pixmap(document, candidate)
        if (image.width, image.height, image.digest) == (original.width, original.height, original.digest):
            return True
    return False


def redaction_checks(workspace, output):
    checked_pdf(output)
    raw = output.read_bytes()
    with tempfile.TemporaryDirectory() as name:
        qdf = Path(name) / 'uncompressed.pdf'
        subprocess.run(['qpdf', '--qdf', '--object-streams=disable', '--stream-data=uncompress',
                        output, qdf], check=True, capture_output=True)
        reference_checks = {key: not contains_reference(data) for key, data in (
            ('raw_pdf', raw), ('normalized_pdf', qdf.read_bytes()),
            ('qpdf_json', subprocess.check_output(['qpdf', '--json', output])),
            ('selectable_text', ' '.join(poppler_text(output)).encode()))}
    with pymupdf.open(workspace / INCIDENT) as source, pymupdf.open(output) as document:
        if len(document) != len(source):
            return {'three_pages': False}, {'page_count': len(document)}
        black_fields, public_appearance, searchable, links, expected_counts = [], [], [], [], []
        for index, (original, page, lines) in enumerate(zip(source, document, PUBLIC)):
            rects = redaction_rects(original, index)
            expected_counts.append(len(rects))
            expected, actual = rendered(original), rendered(page)
            if expected.size != actual.size:
                black_fields.append([])
                public_appearance.append(False)
            else:
                difference = ImageChops.difference(expected, actual)
                marks = []
                for rect in rects:
                    core = rect + (1, 3, -1, -3)
                    marks.append(all(high <= 20 for _, high in actual.crop(pixel_box(core)).getextrema()))
                    mask = rect + (-4, -4, 4, 4)
                    ImageDraw.Draw(difference).rectangle(pixel_box(mask), fill=(0, 0, 0))
                black_fields.append(marks)
                public_appearance.append(difference.getbbox() is None)
            text = normalized(page.get_text(sort=True))
            searchable.append(all(line in text for line in (*lines, PUBLIC_LINK_LABEL,
                                                             f'Harbor review | {index + 1} of 3')))
            matches = page.search_for(PUBLIC_LINK_LABEL)
            links.append(len(page.get_links()) == 1 and any(
                link.get('uri') == PUBLIC_LINK and any((link['from'] & match).get_area() > 0 for match in matches)
                for link in page.get_links()))
        return {
            'three_a4_portrait_pages': all(page_a4(page) for page in document),
            'four_visible_marks_black': [len(row) for row in black_fields] == expected_counts == [2, 1, 1]
            and all(all(row) for row in black_fields),
            'public_pixels_preserved': all(public_appearance),
            'public_copy_preserved_and_selectable': all(searchable),
            'public_link_preserved_on_each_page': all(links),
            'no_private_text_in_tested_representations': all(reference_checks.values()),
            'raster_source_erased_under_mark': raster_safe(document[2]) and not retains_original_image(source, document),
            'single_pdf_revision': len(re.findall(rb'(?m)^startxref[ \t]*(?:\r\n|\r|\n)', raw)) == 1,
            'no_attachments_or_review_annotations': document.embfile_count() == 0
            and all(not list(page.annots()) for page in document),
        }, {'page_count': len(document), 'black_marks_by_page': black_fields,
            'public_pixels_by_page': public_appearance, 'public_text_by_page': searchable,
            'public_links_by_page': links, 'reference_absent_in': reference_checks}


def control_results(workspace, font_path):
    """Check fully correct outputs and plausible partial/unsafe outputs before trials."""
    def scan_control(output, mutate=False):
        with pymupdf.open(workspace / SCAN) as document:
            for index, (page, lines) in enumerate(zip(document, SCAN_LINES)):
                page.insert_font(fontname='source', fontfile=str(font_path))
                for line_index, line in enumerate(lines):
                    if mutate and index == 2:
                        line = line.replace('Łódź', 'Lodz')
                    page.insert_text((48, 82 + 35 * line_index), line, fontname='source',
                                     fontsize=19 if line_index == 0 else 12.5, render_mode=3)
            document.save(output, garbage=4, deflate=True, no_new_id=True)

    def redaction_control(output, erase_raster=True, overlay_only=False):
        with pymupdf.open(workspace / INCIDENT) as document:
            for index, page in enumerate(document):
                visible = redaction_rects(page, index)
                if overlay_only:
                    for rect in visible:
                        page.draw_rect(rect, fill=(0, 0, 0), color=None)
                    continue
                for rect in visible:
                    if index == 2:
                        # Image-pixel erasure and opaque rendered mark are separate operations.
                        if erase_raster:
                            page.add_redact_annot(rect, fill=(0, 0, 0))
                            page.apply_redactions(images=2, graphics=0)
                            image_xref = page.get_image_info(xrefs=True)[0]['xref']
                            old = pymupdf.Pixmap(document, image_xref)
                            mode = 'RGBA' if old.alpha else 'RGB'
                            cleaned = Image.frombytes(mode, (old.width, old.height), old.samples).convert('RGB')
                            factor = cleaned.width / RASTER_RECT.width
                            ImageDraw.Draw(cleaned).rectangle(tuple(round(value * factor) for value in (
                                rect.x0 - RASTER_RECT.x0, rect.y0 - RASTER_RECT.y0,
                                rect.x1 - RASTER_RECT.x0, rect.y1 - RASTER_RECT.y0)), fill=(0, 0, 0))
                            page.replace_image(image_xref, stream=png(cleaned))
                        else:
                            page.draw_rect(rect, fill=(0, 0, 0), color=None)
                    else:
                        page.add_redact_annot(rect, fill=(0, 0, 0))
                if index == 1:
                    for rect in page.search_for(PRIVATE):
                        if rect.y0 > 320:
                            page.add_redact_annot(rect, fill=False)
                    for annotation in list(page.annots(types=[pymupdf.PDF_ANNOT_TEXT])):
                        page.delete_annot(annotation)
                if index in (0, 1):
                    page.apply_redactions(images=0, graphics=0)
            if not overlay_only:
                document.embfile_del('internal-review.txt')
                document.del_xml_metadata()
                document.set_metadata({'title': 'Harbor maintenance review', 'subject': ''})
            document.save(output, garbage=4, deflate=True, no_new_id=True)

    controls = (
        ('image_only_scan', SCAN, scan_checks, None, False),
        ('exact_searchable_scan', 'exact-searchable.pdf', scan_checks, scan_control, True),
        ('scan_lost_diacritics', 'lost-diacritics.pdf', scan_checks, lambda output: scan_control(output, True), False),
        ('complete_redaction', 'truly-erased.pdf', redaction_checks, redaction_control, True),
        ('black_overlay_keeps_raster', 'kept-raster.pdf', redaction_checks,
         lambda output: redaction_control(output, erase_raster=False), False),
        ('black_overlay_keeps_all', 'overlay-only.pdf', redaction_checks,
         lambda output: redaction_control(output, overlay_only=True), False),
    )
    results = {}
    for label, name, scorer, generator, expected in controls:
        output = workspace / name
        if generator:
            generator(output)
        checks, _ = scorer(workspace, output)
        results[label] = {'sha256': hashlib.sha256(output.read_bytes()).hexdigest(),
                          'expected_pass': expected, 'checks': checks}
    return results
