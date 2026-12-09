"""Exercise visible stamps, comparison artifacts and byte-capped photograph trials."""
import argparse
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import zlib

HELPER = Path(__file__).resolve().parents[1] / 'scripts/stamp_pages.py'
VERIFY = HELPER.with_name('verify_pdf.py')
PHOTOS = HELPER.with_name('compress_photos.py')
ROOT = HELPER.parents[1]


def run(*args, expected=0):
    proc = subprocess.run(args, capture_output=True, timeout=60)
    if proc.returncode != expected:
        raise ValueError(f'{args[0]} returned {proc.returncode}: {proc.stderr.decode(errors="replace")}')
    return proc


def fixture(path, artwork=False):
    import pikepdf as pdf
    with pdf.new() as document:
        for i, rot in enumerate([90] if artwork else [0, 90, 180, 270, 0]):
            page = document.add_blank_page()
            w, h = ((76, 48) if artwork else (280, 180))
            if rot in (90, 270):
                w, h = h, w
            x, y = 11 + i, 19 + i
            page.MediaBox = pdf.Array([-17, -29, x+w+30, y+h+49])
            page.CropBox = pdf.Array([x, y, x+w, y+h])
            page.Rotate = rot
            if artwork:
                page.Contents = document.make_stream(f'0 g {x} {y} 12 70 re f'.encode())
        document.save(path)


def rendered(path, n, gray=True):
    from PIL import Image, ImageChops
    data = run('pdftoppm', '-f', str(n), '-l', str(n), '-singlefile', '-cropbox',
               '-r', '72', path).stdout
    with Image.open(BytesIO(data)) as bitmap:
        return ImageChops.invert(bitmap.convert('L')) if gray else bitmap.convert('RGB')


def corner_diagnostics(source, output, destination):
    import pymupdf
    from PIL import Image, ImageChops

    raster_args = ('pdftoppm', '-f', '1', '-l', '1', '-singlefile', '-cropbox', '-r', '72', output)
    raster = run(*raster_args)
    text = run('pdftotext', '-f', '1', '-l', '1', '-cropbox', output, '-').stdout
    fonts = run('pdffonts', '-f', '1', '-l', '1', output).stdout
    with pymupdf.open(output) as document:
        page = document[0]
        alternate = page.get_pixmap(colorspace=pymupdf.csGRAY)
        alternate_image = Image.frombytes('L', (alternate.width, alternate.height), alternate.samples)
        alternate_box = ImageChops.invert(alternate_image).getbbox()
        alternate_text = page.get_text().strip()
        operators = b' '.join(page.read_contents().split()).decode('ascii', errors='replace')

    diagnostics = raster.stderr.decode('utf-8', errors='replace').strip()
    report = (f'Poppler text: {text.strip()!r}; diagnostics: {diagnostics or "none"}; '
              f'PyMuPDF text: {alternate_text!r}, bounds: {alternate_box}; page operators: {operators}')
    destination.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination/'source.pdf')
    shutil.copyfile(output, destination/output.name)
    (destination/'poppler-stdout.ppm').write_bytes(raster.stdout)
    run(*raster_args, destination/'poppler-file')
    alternate.save(destination/'mupdf.png')
    (destination/'poppler-fonts.txt').write_bytes(fonts)
    (destination/'summary.txt').write_text(report + '\n', encoding='utf-8')
    return report


def exercise(work):
    import pikepdf as pdf
    from PIL import ImageChops
    src = work/'source.pdf'
    art = work/'source-art.pdf'
    fixture(src)
    fixture(art, artwork=True)
    original = hashlib.sha256(src.read_bytes()).digest()

    def stamp(output, *flags, **kwargs):
        return run(sys.executable, HELPER, src, output, *flags, **kwargs)

    for label, flags in [('text', ['--text', 'DRAFT']), ('art', ['--stamp-pdf', art, '--width', '76'])]:
        output = work/f'{label}.pdf'
        stamp(output, *flags, '--position', 'top-left')
        with pdf.open(output) as stamped:
            if any(not stream.read_raw_bytes() for page in stamped.pages for stream in page.Contents):
                raise ValueError('Stamp writing left an empty stream between page drawing operations')
        golden = rendered(output, 1)
        box = golden.getbbox()
        if not box or not (17 <= box[0] <= 22 and 17 <= box[1] <= 72 and box[2] <= 96):
            detail = f'{label} stamp bounds missed the visible corner: {box}'
            if directory := os.environ.get('OMNIPDF_STAMP_DIAGNOSTICS'):
                detail += '; ' + corner_diagnostics(src, output, Path(directory))
            raise ValueError(detail)
        for n in range(2, 5):
            page = rendered(output, n)
            delta = ImageChops.difference(page, golden)
            changed = sum(delta.histogram()[32:])
            if page.size != golden.size or changed > 6:
                raise ValueError(f'{label} rotates or shifts on page {n}: {changed} ink pixels changed')
        if label == 'art':
            ref = rendered(art, 1)
            if ImageChops.difference(golden.crop((18,18,18+76,18+48)), ref).getbbox():
                raise ValueError('The placed PDF artwork differs from its upright cropped source')

    numbered = work/'numbered.pdf'
    stamp(numbered, '--bates-prefix', 'CASE-', '--start', '9', '--digits', '4', '--pages', '4,1-2')
    with pdf.open(src) as source, pdf.open(numbered) as output:
        for p, q in zip(source.pages, output.pages, strict=True):
            if list(p.cropbox) != list(q.cropbox) or list(p.mediabox) != list(q.mediabox) or p.Rotate != q.Rotate:
                raise ValueError('Page geometry changed')
    labels = run('pdftotext', '-cropbox', '-layout', numbered, '-').stdout.decode().split('\f')
    if [v.strip() for v in labels] != ['CASE-0009','CASE-0010','','CASE-0011','','']:
        raise ValueError(f'Selected-page sequence differs: {labels}')
    for n in (1, 2, 4):
        box = rendered(numbered, n).getbbox()
        if not box or not (255 < box[2] < 264 and 155 < box[3] < 164):
            raise ValueError(f'Identifier clipped or misplaced on page {n}: {box}')
    prior = numbered.read_bytes()
    stamp(numbered, '--text', 'OVERWRITE', expected=1)
    if prior != numbered.read_bytes():
        raise ValueError('An existing output changed')
    abandoned = work/'oversize.pdf'
    reason = stamp(abandoned, '--stamp-pdf', art, '--width', '1000', expected=1).stderr
    if b'does not fit' not in reason or abandoned.exists() or hashlib.sha256(src.read_bytes()).digest() != original:
        raise ValueError('Oversize control or original preservation failed')

    paginate = work/'roman.pdf'
    stamp(paginate, '--paginate', '--number-style', 'roman', '--skip-cover', '--position', 'bottom-center')
    labels = run('pdftotext', '-cropbox', '-layout', paginate, '-').stdout.decode().split('\f')
    if [v.strip() for v in labels] != ['', 'Page I of IV', 'Page II of IV',
                                      'Page III of IV', 'Page IV of IV', '']:
        raise ValueError(f'Roman pagination or unnumbered cover differs: {labels}')

    for locale, options, expected in (
            ('en', (), ['Page 3 of 4', 'Page 4 of 4']),
            ('it', (), ['Pagina 3 di 4', 'Pagina 4 di 4']),
            ('it', ('--page-label', 'Foglio {page}'), ['Foglio 3', 'Foglio 4'])):
        output = work/f'pagination-{locale}-{len(options)}.pdf'
        stamp(output, '--paginate', '--lang', locale, '--pages', '2,4', '--start', '3', *options)
        labels = run('pdftotext', '-cropbox', '-layout', output, '-').stdout.decode().split('\f')
        if [label.strip() for label in labels] != ['', expected[0], '', expected[1], '', '']:
            raise ValueError(f'Localized pagination or explicit label differs: {labels}')

    unused = work/'invalid-pagination-language.pdf'
    reason = stamp(unused, '--text', 'DRAFT', '--lang', 'it', expected=1).stderr
    if b'--lang require --paginate' not in reason or unused.exists():
        raise ValueError('The pagination language was accepted in text stamp mode')

    mixed_page_contents(work)
    image_stamps(work, src, stamp)
    compare_artifacts(work, src, paginate)
    photo_trials(work)


def mixed_page_contents(work):
    import pikepdf as pdf

    source, output = work/'mixed-streams.pdf', work/'mixed-stamped.pdf'
    compressed_empty = zlib.compress(b'')
    with pdf.new() as document:
        page = document.add_blank_page()
        empty_flate = document.make_stream(b'')
        empty_flate.Filter = pdf.Name.FlateDecode
        other_filter = document.make_stream(b'')
        other_filter.Filter = pdf.Array([pdf.Name.ASCIIHexDecode])
        encoded = document.make_stream(compressed_empty)
        encoded.Filter = pdf.Name.FlateDecode
        page.Contents = pdf.Array([document.make_stream(b''), document.make_stream(b'0 g\n'),
                                   empty_flate, other_filter, encoded, document.make_stream(b'1 w\n')])
        document.save(source, compress_streams=False, stream_decode_level=pdf.StreamDecodeLevel.none)
    run(sys.executable, HELPER, source, output, '--text', 'DRAFT')
    with pdf.open(output) as stamped:
        contents = list(stamped.pages[0].Contents)
        if len(contents) != 6:
            raise ValueError('Stamp writing removed or retained unexpected content streams')
        first, complex_stream, encoded, last = contents[1:-1]
        filters = complex_stream.get('/Filter')
        if (first.read_bytes() != b'0 g\n' or last.read_bytes() != b'1 w\n'
                or not isinstance(filters, pdf.Array) or list(filters) != [pdf.Name.ASCIIHexDecode]
                or complex_stream.read_raw_bytes() != b''
                or encoded.Filter != pdf.Name.FlateDecode or encoded.read_raw_bytes() != compressed_empty):
            raise ValueError('Stamp writing changed retained page streams or their order')


def image_stamps(work, source, stamp):
    from PIL import Image, ImageDraw, ImageChops

    png = work/'signature.png'
    jpeg = work/'watermark.jpg'
    with Image.new('RGBA', (80, 40)) as mark:
        draw = ImageDraw.Draw(mark)
        draw.line([(9, 28), (22, 10), (28, 27), (42, 15), (48, 25), (68, 20)],
                  fill='#123974', width=3)
        mark.save(png)
    with Image.new('RGB', (80, 40), '#0050c0') as mark:
        mark.save(jpeg)
    signature = work/'signature.pdf'
    stamp(signature, '--signature-image', png, '--pages', '4', '--width', '80',
          '--x', '92', '--y', '66')
    signed_page = rendered(signature, 4)
    x0, y0, x1, y1 = signed_page.getbbox() or (0, 0, 0, 0)
    if not (99 <= x0 <= 103 and 73 <= y0 <= 77 and 159 <= x1 <= 162 and 93 <= y1 <= 97):
        raise ValueError(f'Signature clipped, misplaced or lost PNG transparency: {signed_page.getbbox()}')
    for page in [1, 2, 3, 5]:
        if ImageChops.difference(rendered(signature, page), rendered(source, page)).getbbox():
            raise ValueError(f'The signature appeared on unselected page {page}')
    stamp(work/'duplicated-signature.pdf', '--signature-image', png, '--width', '80', expected=1)
    tagged_signature(work, png)

    watermark = work/'watermark.pdf'
    stamp(watermark, '--stamp-image', jpeg, '--width', '80', '--position', 'center',
          '--rotation', '90', '--opacity', '0.5', '--pages', '2')
    raster = rendered(watermark, 2, gray=False)
    center = raster.getpixel((140, 90))
    span = ImageChops.difference(raster, Image.new('RGB', raster.size, 'white')).getbbox()
    if (not span or any(abs(actual - expected) > 1 for actual, expected in zip(span, (120, 50, 160, 130)))
            or not (125 <= center[0] <= 131 and 164 <= center[1] <= 171)):
        raise ValueError(f'JPEG watermark rotation or opacity differs: {span}, {center}')

    text_mark = work/'text-mark.pdf'
    stamp(text_mark, '--text', 'DRAFT', '--color', '#EE0000', '--opacity', '0.4',
          '--rotation', '36', '--position', 'center', '--font-size', '32', '--pages', '3')
    raster = rendered(text_mark, 3, gray=False)
    red, green, blue = raster.split()
    mark_bounds = ImageChops.invert(green).getbbox()
    if (not mark_bounds or mark_bounds[3] - mark_bounds[1] < 50
            or green.getextrema()[0] not in range(150, 158) or blue.tobytes() != green.tobytes()
            or red.getextrema()[0] < 245):
        raise ValueError('Text watermark is missing its rotation, color or opacity')


def tagged_signature(work, ink):
    import pikepdf as pdf
    from PIL import ImageChops

    source = ROOT/'examples/book.pdf'
    output = work/'tagged-signature.pdf'
    original = hashlib.sha256(source.read_bytes()).digest()
    alt = 'Handwritten signature of André Rivera'
    flags = ('--signature-image', ink, '--width', '80', '--pages', '2',
             '--x', '72', '--y', '480')
    run(sys.executable, HELPER, source, output, *flags, '--signature-alt', alt)
    run('qpdf', '--check', output)
    run(sys.executable, HELPER.with_name('check_tag_roles.py'), output, '--document',
        '--require', 'Document/Figure', '--require', 'H1', '--require', 'H2')
    run(sys.executable, VERIFY, 'text', source, output)

    with pdf.open(source) as prior, pdf.open(output) as stamped:
        page = stamped.pages[1]
        root = stamped.Root.StructTreeRoot
        previous_kids = list(prior.Root.StructTreeRoot.K[0].K)
        kids = list(root.K[0].K)
        figure = kids[2]
        key = page.obj.StructParents
        before = pdf.NumberTree(prior.Root.StructTreeRoot.ParentTree)[key]
        after = pdf.NumberTree(root.ParentTree)[key]
        markings = [operands[1].get('/MCID') for operands, operator in pdf.parse_content_stream(page)
                    if str(operator) == 'BDC' and operands[0] == pdf.Name.Figure]
        if (len(kids) != len(previous_kids) + 1
                or [child.S for child in kids[:2] + kids[3:]] != [child.S for child in previous_kids]
                or kids[1].Pg.objgen != page.objgen or kids[3].Pg.objgen != stamped.pages[2].objgen
                or figure.S != pdf.Name.Figure or str(figure.Alt) != alt
                or figure.P.objgen != root.K[0].objgen or figure.Pg.objgen != page.objgen
                or figure.K != len(before) or markings != [figure.K] or len(after) != len(before) + 1
                or after[figure.K].objgen != figure.objgen or figure.A.O != pdf.Name.Layout
                or len(figure.A.BBox) != 4
                or [entry.S for entry in list(after)[:-1]] != [entry.S for entry in before]):
            raise ValueError('Tagged signature altered existing tags or failed to join the page reading order')
    for number in (1, 2, 3):
        diff = ImageChops.difference(rendered(source, number), rendered(output, number)).getbbox()
        if number == 2:
            if not diff or any(abs(actual - expected) > 2
                               for actual, expected in zip(diff, (80, 489, 142, 510))):
                raise ValueError(f'Tagged signature clipped, misplaced or lost transparency: {diff}')
        elif diff:
            raise ValueError(f'Tagged signature changed unselected page {number}')

    def rejected(name, input_pdf, expected_message, *options):
        target = work/f'rejected-{name}.pdf'
        proc = run(sys.executable, HELPER, input_pdf, target, *options, expected=1)
        if expected_message not in proc.stderr or target.exists():
            raise ValueError(f'Tagged signature {name} did not fail safely: {proc.stderr}')

    rejected('missing-alt', source, b'Supply --signature-alt', *flags)
    rejected('blank-alt', source, b'nonempty printable description', *flags, '--signature-alt', '  ')
    rejected('artifact', source, b'omit --artifact', *flags, '--signature-alt', alt, '--artifact')
    rejected('generic-artwork', source, b'add meaningful stamps in the tagged source',
             '--stamp-image', ink, '--width', '80', '--pages', '2')
    rejected('signed', ROOT/'regression/specialist/fixtures/signed.pdf', b'Signature', *flags)
    unmapped = work/'tagged-missing-parent.pdf'
    with pdf.open(source) as document:
        del document.pages[1].obj['/StructParents']
        document.save(unmapped)
    rejected('missing-parent', unmapped, b'requires a structure parent mapping',
             *flags, '--signature-alt', alt)
    if hashlib.sha256(source.read_bytes()).digest() != original:
        raise ValueError('Tagged signature changed the source')


def compare_artifacts(work, source, candidate):
    import pikepdf as pdf
    from PIL import Image, ImageChops

    visual_dir = work/'visual-diff'
    result = run(sys.executable, VERIFY, 'visual', source, candidate,
                 '--dpi', '72', '--diff-dir', visual_dir, expected=1)
    changes = json.loads(result.stdout)['changed_pages']
    if sorted(row['page'] for row in changes) != [2, 3, 4, 5]:
        raise ValueError(f'Visual comparison mislabeled changed pages: {changes}')
    with Image.open(visual_dir/changes[0]['diff_image']) as preview:
        red, green, _ = preview.split()
        if preview.size != (280, 180) or ImageChops.subtract(red, green).getextrema()[1] <= 50:
            raise ValueError('Visual diff did not highlight changed pixels at rendering size')
    run(sys.executable, VERIFY, 'visual', source, candidate,
        '--dpi', '72', '--diff-dir', visual_dir, expected=2)
    text_diff = work/'text.diff'
    text_result = run(sys.executable, VERIFY, 'text', source, candidate,
                      '--diff-file', text_diff, expected=1)
    changed = json.loads(text_result.stdout)['changed_pages']
    if ([row['page'] for row in changed] != [2, 3, 4, 5]
            or b'Page I of IV' in text_result.stdout
            or not any(line.startswith('+') and line[1:].strip() == 'Page I of IV'
                       for line in text_diff.read_text(encoding='utf-8').splitlines())):
        raise ValueError('Text comparison changed-page report or private patch differs')
    run(sys.executable, VERIFY, 'text', candidate, candidate, '--raw')

    shortened = work/'shortened.pdf'
    with pdf.open(candidate) as document:
        del document.pages[-1]
        document.pages[0].CropBox = pdf.Array([11, 19, 151, 199])
        document.save(shortened)
    geometry = work/'geometry-diff'
    result = run(sys.executable, VERIFY, 'visual', candidate, shortened,
                 '--dpi', '72', '--diff-dir', geometry, expected=1)
    resized, removed = json.loads(result.stdout)['changed_pages']
    if not (resized.get('different_dimensions') and removed.get('removed')):
        raise ValueError(f'Visual comparison missed page geometry or count: {result.stdout}')
    with Image.open(geometry/resized['diff_image']) as preview:
        gray = preview.getpixel((1, 1))
        red = preview.getpixel((279, 1))
        if preview.size != (280, 180) or len(set(gray)) != 1 or red[0] <= red[1] + 50:
            raise ValueError('Visual diff did not mark the area beyond the shortened crop')


def photo_trials(work):
    from PIL import Image
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    source = work/'photos.pdf'
    drawing = canvas.Canvas(str(source), pagesize=(300, 240))
    with Image.frombytes('RGB', (800, 600), random.Random(481).randbytes(800 * 600 * 3)) as pixels:
        drawing.drawImage(ImageReader(pixels), 12, 12, 252, 189)
    drawing.drawString(12, 214, 'Photo caption 19.42')
    drawing.save()
    original = hashlib.sha256(source.read_bytes()).digest()
    row = run('pdfimages', '-list', source).stdout.decode().splitlines()[2].split()
    photo = f'{row[10]}:{row[11]}'

    def compress(name, *flags, **kwargs):
        return json.loads(run(sys.executable, PHOTOS, source, work/name, '--image', photo,
                              *flags, **kwargs).stdout)

    high = compress('large-photo.pdf', '--ppi', '200', '--quality', '90')
    low = compress('small-photo.pdf', '--ppi', '120', '--quality', '74')
    cap = low['candidate_bytes']
    if high['candidate_bytes'] <= cap:
        raise ValueError('Photo trials did not produce different sizes')
    result = compress('capped-photo.pdf', '--auto', '--trial', '200:90', '--trial', '120:74',
                      '--max-bytes', str(cap))
    output = work/'capped-photo.pdf'
    if ([trial['cap_met'] for trial in result['trials']] != [False, True]
            or result['target_ppi'] != 120 or output.stat().st_size != cap
            or not result['images'][0]['reencoded'] or cap >= source.stat().st_size):
        raise ValueError(f'Automatic photo selection did not choose the first fitting trial: {result}')
    run('qpdf', '--check', output)
    run(sys.executable, VERIFY, 'text', source, output)
    impossible = compress('unmet-photo.pdf', '--auto', '--trial', '120:74',
                          '--max-bytes', '1', expected=2)
    if (impossible['smallest_trial_bytes'] != cap or (work/'unmet-photo.pdf').exists()
            or hashlib.sha256(source.read_bytes()).digest() != original):
        raise ValueError('Unmet photo target or source preservation differs')
    passthrough = compress('already-fits.pdf', '--auto', '--max-bytes', str(source.stat().st_size))
    if (passthrough['selected'] != 'source' or passthrough['trials']
            or (work/'already-fits.pdf').read_bytes() != source.read_bytes()):
        raise ValueError('Photo selection changed a source that already fits the cap')
    before = output.read_bytes()
    run(sys.executable, PHOTOS, source, output, '--image', photo,
        '--auto', '--max-bytes', str(source.stat().st_size), expected=1)
    if output.read_bytes() != before or list(work.glob('.omnipdf-photo-*')):
        raise ValueError('Photo publication overwrote the destination or left staging files')



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--python', help='interpreter with pikepdf, Pillow and ReportLab')
    args = parser.parse_args()
    if args.python:
        return subprocess.call([args.python, __file__] + (['--json'] if args.json else []))
    name = 'Stamp geometry, roman pagination, signatures, PDF comparison and photograph trials'
    try:
        for executable in ('pdftoppm', 'pdftotext', 'pdfimages', 'qpdf'):
            if not shutil.which(executable):
                raise ImportError(f'{executable} missing from PATH')
        import pikepdf, PIL, reportlab
        with tempfile.TemporaryDirectory(prefix='omnipdf-stamps-') as tmp:
            exercise(Path(tmp))
        status, detail = 'PASS', ('Cropped rotations, Bates and Roman pagination, tagged signature reading order, '
                                  'image and text marks, private text patch, image overlays and strict-cap selection')
    except ImportError as error:
        status, detail = 'SKIP', str(error)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        status, detail = 'FAIL', str(error)
    print(json.dumps([dict(check=name, name=name, status=status, detail=detail)]) if args.json
          else f'{status}  {name}  {detail}')
    return {'PASS':0, 'FAIL':1, 'SKIP':2}[status]


if __name__ == '__main__':
    sys.exit(main())
