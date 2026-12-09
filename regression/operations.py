"""Exercise page transforms, outline merge, redaction, web capture and local edits."""

if not __debug__:
    raise SystemExit("Run regressions without -O or PYTHONOPTIMIZE so all checks execute.")

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from threading import Thread

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'


def command(*args, expected=0, **kwargs):
    run = subprocess.run([str(arg) for arg in args], capture_output=True, timeout=100, **kwargs)
    if run.returncode != expected:
        raise AssertionError(f'{Path(str(args[0])).name} exit {run.returncode}: '
                             f'{(run.stderr or run.stdout)[-500:].decode(errors="replace")}')
    return run.stdout


def check(name, run, dependencies=()):
    missing = [tool for tool in dependencies if not shutil.which(tool)]
    if missing:
        return dict(name=name, status='skip', detail='Missing ' + ', '.join(missing))
    try:
        detail = run()
    except Exception as error:
        return dict(name=name, status='fail', detail=f'{type(error).__name__}: {error}')
    return dict(name=name, status='pass', detail=detail)


def fresh_text(path, names):
    with fitz.open() as document:
        for index, name in enumerate(names):
            page = document.new_page(width=400, height=500)
            page.insert_text((60, 75), name, color=(0.9, 0.1, 0.2))
            if index == 0:
                page.insert_text((60, 455), 'FAR-MARGIN')
        document.save(path)


def section_titles(pdf):
    def describe(items):
        return [(item.title, describe(item.children), item.is_closed) for item in items]
    with pdf.open_outline() as outline:
        return describe(outline.root)


def outline_test(folder):
    one, two, final = (folder / f'{label}.pdf' for label in ('one', 'two', 'merged'))
    for path, tag in ((one, 'ALPHA'), (two, 'BETA')):
        base = path.with_suffix('.base.pdf')
        fresh_text(base, [tag + '-1', tag + '-2'])
        with pikepdf.Pdf.open(base) as pdf:
            node = pikepdf.OutlineItem(tag, 0, 'Fit')
            node.is_closed = True
            same_name = pikepdf.NameTree.new(pdf)
            same_name['shared-name'] = pikepdf.Array([pdf.pages[1].obj, pikepdf.Name.FitH, 321])
            pdf.Root.Names = pikepdf.Dictionary(Dests=same_name.obj)
            node.children.append(pikepdf.OutlineItem('Named child', pikepdf.String('shared-name')))
            external = pikepdf.OutlineItem('External', action=pikepdf.Dictionary(
                S=pikepdf.Name.URI, URI=pikepdf.String('https://example.test/')))
            with pdf.open_outline() as outline:
                outline.root.extend([node, external])
            pdf.save(path)
    command(sys.executable, SCRIPTS / 'merge_outlines.py', final, one, two)
    command('qpdf', '--check', final)
    with pikepdf.Pdf.open(final) as result:
        with result.open_outline() as outline:
            assert len(outline.root) == 4
            for index in range(2):
                anchor, external = outline.root[index * 2:index * 2 + 2]
                assert anchor.title == ('ALPHA', 'BETA')[index] and anchor.is_closed
                assert anchor.destination[0].objgen == result.pages[index * 2].obj.objgen
                child, = anchor.children
                assert child.title == 'Named child'
                assert child.destination[0].objgen == result.pages[index * 2 + 1].obj.objgen
                assert list(child.destination)[1:] == [pikepdf.Name.FitH, 321]
                assert str(external.action.URI) == 'https://example.test/'
    assert b'BETA-1' in command('pdftotext', '-f', '3', '-l', '3', final, '-')
    return 'All six entries, nested structure, collapse state, colliding names, fit mode and external URIs survived'


def selection_test(folder):
    source, insert, combined, selected = (folder / f'{label}.pdf' for label in ('assembly', 'insert',
                                                                              'combined', 'subset'))
    fresh_text(source, ['KEEP-ALFA', 'DELETE-MIDDLE', 'KEEP-BETA'])
    fresh_text(insert, ['INSERT-HERE'])
    command('qpdf', source, '--pages', '.', '1-2', insert, '1', '.', '3', '--', combined)
    command('qpdf', combined, '--pages', '.', '1,3-4', '--', selected)
    command('qpdf', '--check', selected)
    output = command('pdftotext', selected, '-').decode().split('\f')
    assert all(anchor in page for anchor, page in zip(('KEEP-ALFA', 'INSERT-HERE', 'KEEP-BETA'), output))
    assert len(output) == 4 and 'DELETE-MIDDLE' not in ''.join(output)
    return 'Inserted a source page at the specified join and removed the selected original page'

def page_test(folder):
    source = folder / 'pages.pdf'
    fresh_text(source, ['PAGE-ALFA', 'PAGE-BETA', 'PAGE-GAMMA', 'PAGE-DELTA', 'PAGE-ECHO'])

    def pages(operation, *flags):
        target = folder / (str(flags[-1]).replace(' ', '') + '.pdf')
        command(sys.executable, SCRIPTS / 'page_ops.py', operation, source, target, *flags)
        command('qpdf', '--check', target)
        return fitz.open(target)

    with pages('blank', '--before', '2') as result:
        assert len(result) == 6 and not result[1].get_contents() and 'PAGE-BETA' in result[2].get_text()
    with pages('crop', '--page', '1', '--rect', '30', '40', '350', '140') as result:
        assert result[0].rect == fitz.Rect(0, 0, 320, 100)
        assert result[0].mediabox == fitz.Rect(0, 0, 400, 500)
        assert 'PAGE-ALFA' in result[0].get_text() and 'FAR-MARGIN' not in result[0].get_text()
    for mode, count, size in (('a4', 5, (595, 842)), ('2-up', 3, (842, 595)),
                              ('4-up', 2, (595, 842)), ('booklet', 4, (842, 595))):
        with pages('impose', mode) as result:
            assert len(result) == count and (result[0].rect.width, result[0].rect.height) == size
            extracted = [page.get_text() for page in result]
            assert sum(item.count('PAGE-') for item in extracted) == 5
            if mode == 'booklet':
                order = [['ALFA'], ['BETA'], ['GAMMA'], ['DELTA', 'ECHO']]
                for page, anchors in zip(result, order):
                    for anchor in anchors:
                        hit, = page.search_for('PAGE-' + anchor)
                        assert (hit.x0 < page.rect.width / 2) == (anchor in ('BETA', 'DELTA'))
            if mode == '4-up':
                result_hits = [result[0].search_for('PAGE-' + suffix)[0]
                               for suffix in ('ALFA', 'BETA', 'GAMMA', 'DELTA')]
                assert result_hits[0].y0 < result_hits[2].y0 and result_hits[0].x0 < result_hits[1].x0
    rotated, resized, cropped = (folder / f'{label}.pdf' for label in ('rotated', 'resized', 'crop-rotated'))
    with fitz.open() as document:
        page = document.new_page(width=400, height=500)
        page.insert_text((100, 120), 'ROTATED-ONE')
        page.insert_text((100, 200), 'ROTATED-TWO')
        page.set_cropbox(fitz.Rect(20, 30, 340, 380))
        page.set_rotation(90)
        document.save(rotated)
    command(sys.executable, SCRIPTS / 'page_ops.py', 'impose', rotated, resized, 'a4')
    command(sys.executable, SCRIPTS / 'page_ops.py', 'crop', rotated, cropped,
            '--page', '1', '--rect', '230', '25', '300', '245')
    with fitz.open(resized) as result:
        first, = result[0].search_for('ROTATED-ONE')
        second, = result[0].search_for('ROTATED-TWO')
        assert first.x0 > second.x0 and first.y0 == second.y0 and first.width < first.height
    with fitz.open(cropped) as result:
        assert result[0].rect == fitz.Rect(0, 0, 70, 220) and result[0].rotation == 90
        assert 'ROTATED-ONE' in result[0].get_text() and 'ROTATED-TWO' not in result[0].get_text()
    scaled, scaled_crop = folder / 'scaled.pdf', folder / 'scaled-crop.pdf'
    with fitz.open(rotated) as document:
        document.xref_set_key(document[0].xref, 'UserUnit', '2')
        document.save(scaled)
    command(sys.executable, SCRIPTS / 'page_ops.py', 'crop', scaled, scaled_crop,
            '--page', '1', '--rect', '460', '50', '600', '490')
    with fitz.open(scaled_crop) as result:
        assert result[0].cropbox == fitz.Rect(45, 80, 265, 150)
        assert result[0].rect == fitz.Rect(0, 0, 140, 440)
    return 'Blank position, visible crop and A4 dimensions on normal and rotated pages, 2-up/4-up cell positions and booklet pagination checked'


def display_test(folder):
    source, flat, gray = (folder / f'{label}.pdf' for label in ('widget', 'flat', 'gray'))
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((60, 75), 'Colored glyphs', color=(1, 0, 0))
        page.draw_rect((60, 80, 100, 120), color=(1, 0, 0), fill=(1, 0, 0))
        widget = fitz.Widget()
        widget.field_name = 'Quantity'
        widget.field_type = fitz.PDF_WIDGET_TYPE_TEXT
        widget.field_value = '42 WIDGET'
        widget.rect = fitz.Rect(60, 150, 200, 190)
        page.add_widget(widget)
        page.add_freetext_annot((60, 200, 240, 240), '42 ANNOTATION')
        doc.save(source)
    command(sys.executable, SCRIPTS / 'page_ops.py', 'flatten', source, flat)
    with fitz.open(flat) as doc:
        page = doc[0]
        assert not list(page.widgets()) and not list(page.annots())
        assert '42 WIDGET' in page.get_text() and '42 ANNOTATION' in page.get_text()
    for label, path in (('before', source), ('after', flat)):
        command('pdftoppm', '-r', '72', '-singlefile', path, folder / label)
    assert (folder / 'before.ppm').read_bytes() == (folder / 'after.ppm').read_bytes()
    command('gs', '-sDEVICE=pdfwrite', '-dBATCH', '-dNOPAUSE', '-dSAFER',
            '-sColorConversionStrategy=Gray', f'-sOutputFile={gray}', flat)
    assert b'Colored glyphs' in command('pdftotext', gray, '-')
    with fitz.open(gray) as doc:
        pix = doc[0].get_pixmap()
        red, green, blue = pix.pixel(80, 100)
        assert red == green == blue and red < 255
    return 'Flattened appearances match Poppler render; grayscale rendered patch is neutral and text survives'


def guarded_rewrites(folder):
    signed = ROOT / 'regression/specialist/fixtures/signed.pdf'
    before = signed.read_bytes()
    blocked = folder / 'blocked-rewrite.pdf'
    target = folder / 'rewrite-control.pdf'
    fresh_text(target, ['Source'])
    commands = [
        ['page_ops.py', 'blank', signed, blocked, '--before', '2'],
        ['page_ops.py', 'flatten', signed, blocked],
        ['merge_outlines.py', blocked, target, signed],
        ['edit_pdf.py', 'text', signed, blocked, '--page', '1',
         '--old', 'old', '--new', 'new', '--font', 'helv', '--max-width', '100'],
    ]
    for helper, *arguments in commands:
        result = subprocess.run([sys.executable, SCRIPTS / helper, *arguments],
                                capture_output=True, timeout=30)
        assert result.returncode == 1 and b'Signature' in result.stderr and not blocked.exists(), result.stderr
    assert signed.read_bytes() == before
    return 'Signed inputs were rejected before page insertion, flattening, outline merge and span editing'


def signed_redaction_derivative(folder):
    source = ROOT / 'regression/specialist/fixtures/signed.pdf'
    original = source.read_bytes()
    target = folder / 'unsigned-redaction-derivative.pdf'
    with fitz.open(source) as document:
        region, = document[0].search_for('PRIVATE-042')
    spec = {'targets': ['PRIVATE-042'], 'regions': [{'page': 1, 'rect': list(region + (-1, -1, 1, 1)),
                                                    'fill': '#000000'}]}
    report = json.loads(command(sys.executable, SCRIPTS / 'redact_pdf.py', source, target,
                                '--spec', '-', input=json.dumps(spec).encode()))
    assert report['signature_status'] == 'unsigned-derivative' and not report['differences']
    eligibility, = json.loads(command(sys.executable, SCRIPTS / 'rewrite_pdf.py', target, '--json'))
    assert eligibility['signature_status'] == 'unsigned' and source.read_bytes() == original
    with fitz.open(target) as document:
        assert 'Retain this sentence' in document[0].get_text()
    return 'Verified an explicitly unsigned redaction derivative while preserving the original signed bytes'


def text_layer_and_links(folder):
    uri = 'https://example.test/guide'
    outputs = {}
    cases = ('visible', 'linked', 'ocr', 'mixed', 'structured-link', 'tagged-paragraph',
             'tagged-actual-text', 'translucent', 'overpainted', 'image-covered', 'background')
    for case in cases:
        source, edited = (folder / f'{case}-{suffix}.pdf' for suffix in ('source', 'edited'))
        with fitz.open() as document:
            page = document.new_page()
            if case in {'ocr', 'mixed'}:
                # Put the original caption in the page raster, then add an invisible text layer.
                with fitz.open() as artwork:
                    painted = artwork.new_page()
                    painted.insert_text((72, 90), 'Scan caption')
                    image = painted.get_pixmap()
                    page.insert_image(page.rect, pixmap=image)
                page.insert_text((72, 90), 'Scan caption', render_mode=3)
            if case == 'background':
                page.draw_rect(fitz.Rect(65, 130, 170, 150), fill=(.8, .8, .8), color=None)
            if case != 'ocr':
                page.insert_text((72, 145), 'Old label', fill_opacity=.2 if case == 'translucent' else 1)
            if case == 'overpainted':
                page.draw_rect(fitz.Rect(65, 130, 170, 150), fill=(1, 1, 1), color=None)
            if case == 'image-covered':
                image = fitz.Pixmap(fitz.csRGB, 2, 2, b'\xff' * 12, False)
                page.insert_image(fitz.Rect(65, 130, 170, 150), pixmap=image)
            if case in {'linked', 'structured-link'}:
                box, = page.search_for('Old label')
                page.insert_link({'kind': fitz.LINK_URI, 'from': box, 'uri': uri})
            if case in {'structured-link', 'tagged-paragraph', 'tagged-actual-text'}:
                root, paragraph = (document.get_new_xref() for _ in range(2))
                document.update_object(root, f'<</Type/StructTreeRoot /K [{paragraph} 0 R] '
                                       f'/ParentTree <</Nums [0 [{paragraph} 0 R]]>>>>')
                document.update_object(paragraph, f'<</Type/StructElem /S/P /P {root} 0 R /Pg {page.xref} 0 R /K 0>>')
                if case == 'tagged-actual-text':
                    document.xref_set_key(paragraph, 'ActualText', '(Old label)')
                document.xref_set_key(document.pdf_catalog(), 'StructTreeRoot', f'{root} 0 R')
                document.xref_set_key(page.xref, 'StructParents', '0')
                stream, = page.get_contents()
                document.update_stream(stream, b'/P <</MCID 0>> BDC\n' + document.xref_stream(stream) + b'\nEMC')
            document.save(source)
        old = 'Scan caption' if case == 'ocr' else 'Old label'
        result = subprocess.run([sys.executable, SCRIPTS / 'edit_pdf.py', 'text', source, edited, '--page', '1',
                                 '--old', old, '--new', 'Longer label', '--font', 'helv', '--max-width', '100'],
                                capture_output=True, timeout=30)
        outputs[case] = edited
        diagnostics = {'ocr': b'invisible text', 'structured-link': b'tagged link geometry',
                       'tagged-actual-text': b'tagged PDF structure', 'overpainted': b'Later painted content',
                       'image-covered': b'Later painted content'}
        if case in diagnostics:
            diagnostic = diagnostics[case]
            assert result.returncode == 1 and diagnostic in result.stderr and not edited.exists(), result.stderr
        else:
            assert result.returncode == 0, result.stderr
    with fitz.open(outputs['linked']) as document:
        page = document[0]
        link, = page.get_links()
        text, = page.search_for('Longer label')
        assert link['uri'] == uri and all(abs(a - b) < .02 for a, b in zip(link['from'], text))
    with fitz.open(outputs['mixed']) as document:
        traces = document[0].get_texttrace()
        assert [trace['type'] for trace in traces] == [3, 0] and 'Scan caption' in document[0].get_text()
    with fitz.open(outputs['translucent']) as document:
        trace, = document[0].get_texttrace()
        assert abs(trace['opacity'] - .2) < .001 and 'Longer label' in document[0].get_text()
    with pikepdf.open(outputs['tagged-paragraph']) as document:
        page = document.pages[0]
        root = document.Root.StructTreeRoot
        owner = root.ParentTree.Nums[1][0]
        assert owner.S == pikepdf.Name.P and owner.Pg.objgen == page.obj.objgen and owner.K == 0
        assert root.K[0].objgen == owner.objgen
        operations = pikepdf.parse_content_stream(page)
        assert [str(item.operator) for item in operations if str(item.operator) in ('BDC', 'Tj', 'EMC')] == ['BDC', 'Tj', 'EMC']
    return 'Preserved URI, opacity and paragraph markup. Refused invisible OCR, overpaint and unsupported tagged semantics.'


def tagged_gallery_edit(folder):
    source = ROOT / 'examples' / 'report.pdf'
    edited = folder / 'edited-gallery.pdf'
    before = source.read_bytes()
    command(sys.executable, SCRIPTS / 'edit_pdf.py', 'text', source, edited, '--page', '1',
            '--old', 'Harbor monitoring pilot', '--new', 'Harbor pilot', '--max-width', '540')
    command('qpdf', '--check', edited)
    with fitz.open(edited) as doc:
        assert 'Harbor pilot' in doc[0].get_text() and 'Harbor monitoring pilot' not in doc[0].get_text()
    assert source.read_bytes() == before and b'Tagged:          yes' in command('pdfinfo', edited)
    return 'Reopened the modified heading with its original embedded font and tag tree.'


def grid_preview(folder):
    from PIL import Image

    source, output = folder / 'grid-source.pdf', folder / 'grid'
    with pikepdf.new() as document:
        document.add_blank_page()
        page = document.add_blank_page(page_size=(360, 480))
        page.obj.CropBox = pikepdf.Array([20, 40, 260, 440])
        page.obj.Rotate = 90
        page.obj.UserUnit = 2
        document.save(source)
    original = source.read_bytes()
    helper = (sys.executable, SCRIPTS / 'preview_grid.py', source)
    report = json.loads(command(*helper, output, '--pages', '2', '--step', '72', '--dpi', '72'))
    assert report['pages'] == [{'page': 2, 'width_pt': 800, 'height_pt': 480, 'preview': 'page-0002.png'}]
    with Image.open(output / 'page-0002.png') as image:
        assert image.width > 800 and image.height > 480
        line = image.getpixel((45 + 72, 32 + 73))
        assert line[2] > line[0] and image.getpixel((45 + 73, 32 + 73)) == (255, 255, 255)
    assert len(list(output.iterdir())) == 1 and source.read_bytes() == original
    command(*helper, output, '--pages', '2', expected=1)
    return 'Rotated, cropped UserUnit page aligned to a 72-point pixel grid at 72 DPI.'


def redaction_test(folder):
    plain, redacted, blocked = (folder / f'{label}.pdf' for label in ('private', 'clean', 'blocked'))
    spec = {'targets': ['SECRET-729'], 'regions': [{'page': 1, 'rect': [50, 50, 200, 90], 'fill': '#000000'}]}
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((60, 75), 'SECRET-729')
        page.insert_text((60, 125), 'PUBLIC-413')
        doc.set_metadata({'author': 'SECRET-729'})
        doc.embfile_add('private.txt', b'SECRET-729')
        doc.save(plain)
    before = hashlib.sha256(plain.read_bytes()).digest()
    helper = [sys.executable, SCRIPTS / 'redact_pdf.py', plain]
    report = json.loads(command(*helper, redacted, '--spec', '-', input=json.dumps(spec).encode()))
    assert not report['differences'] and not report['review_required']
    assert report['regions_checked'] == 1
    assert b'PUBLIC-413' in command('pdftotext', redacted, '-')
    spec['regions'][0]['rect'] = [50, 215, 200, 245]
    report = json.loads(command(*helper, blocked, '--spec', '-', input=json.dumps(spec).encode(), expected=1))
    assert report['differences'] and not blocked.exists()
    assert hashlib.sha256(plain.read_bytes()).digest() == before
    raster, review = (folder / f'{label}.pdf' for label in ('redaction-image', 'redaction-review'))
    with fitz.open() as doc:
        page = doc.new_page(width=400, height=500)
        page.insert_text((100, 120), 'ROTATE-SECRET-727')
        page.insert_text((100, 200), 'PUBLIC-003')
        image = fitz.Pixmap(fitz.csRGB, 2, 2, bytes([40, 100, 210]) * 4, False)
        page.insert_image(fitz.Rect(220, 65, 260, 100), pixmap=image)
        page.set_cropbox(fitz.Rect(20, 30, 340, 380))
        page.set_rotation(90)
        region, = page.search_for('ROTATE-SECRET-727')
        displayed = region * page.rotation_matrix
        coords = [int(displayed.x0) - 2, int(displayed.y0) - 2,
                  int(displayed.x1) + 2, int(displayed.y1) + 2]
        doc.save(raster)
    spec = {'targets': ['ROTATE-SECRET-727'],
            'regions': [{'page': 1, 'rect': coords, 'fill': '#000000'}]}
    helper = [sys.executable, SCRIPTS / 'redact_pdf.py', raster, review, '--spec', '-']
    spec_bytes = json.dumps(spec).encode()
    report = json.loads(command(*helper, input=spec_bytes, expected=2))
    assert not report['differences'] and report['review_required'] and not review.exists()
    command(*helper, '--keep-review-candidate', input=spec_bytes, expected=2)
    assert b'PUBLIC-003' in command('pdftotext', review, '-')
    return 'Removal and wrong-region rejection verified; rotated CropBox passed pixel check and image review stayed pending'


def redaction_diagnostics_test(folder):
    source, output, invalid, corrupt, locked = (folder / f'{label}.pdf' for label in
                                              ('diagnostics-source', 'diagnostics-output',
                                               'nonexistent', 'corrupt', 'diagnostics-locked'))
    private = b'PRIVATE-REDACTION-TARGET'
    password = b'PRIVATE-FIXTURE-PASSWORD'
    fresh_text(source, [private.decode()])
    corrupt.write_bytes(private)
    with fitz.open(source) as document:
        document.save(locked, encryption=fitz.PDF_ENCRYPT_AES_256,
                      user_pw=password.decode(), owner_pw='owner test only')
    spec = {'targets': [private.decode()],
            'regions': [{'page': 1, 'rect': [50, 50, 300, 90], 'fill': '#000000'}]}
    payload = json.dumps(spec).encode()
    invalid_page = json.dumps({**spec, 'regions': [{'page': 2, 'rect': [50, 50, 300, 90],
                                                   'fill': '#000000'}]}).encode()
    malformed = b'{"targets": ["' + private + b'"], "regions": }'
    cli = [sys.executable, SCRIPTS / 'redact_pdf.py']
    verifier = [sys.executable, SCRIPTS / 'verify_pdf.py', 'redaction']
    for args, data, expected, env in (
        ([*cli, source, output, '--spec', '-'], malformed, b'valid UTF-8 JSON', None),
        ([*cli, source, output, '--spec', '-'], invalid_page, b'physical page outside the PDF', None),
        ([*cli, invalid, output, '--spec', '-'], payload, b'readable source PDF', None),
        ([*cli, corrupt, output, '--spec', '-'], payload, b'could not open the source', None),
        ([*cli, locked, output, '--spec', '-'], payload, b'source requires a password', None),
        ([*cli, source, output, '--spec', '-'], payload, b'Cannot run qpdf',
         {**os.environ, 'OMNIPDF_QPDF': str(folder / 'missing-qpdf')}),
        ([*verifier, source, '--spec', '-'], malformed, b'valid UTF-8 JSON', None),
        ([*verifier, invalid, '--spec', '-'], payload, b'readable PDF file', None),
    ):
        result = subprocess.run([str(arg) for arg in args], capture_output=True, input=data, timeout=30, env=env)
        assert result.returncode == 2 and expected in result.stderr
        assert not result.stdout and all(secret not in result.stderr for secret in (private, password, b'Traceback'))
        assert not output.exists()
    output.write_bytes(b'preserve this file')
    result = subprocess.run([str(arg) for arg in (*cli, source, output, '--spec', '-')],
                            capture_output=True, input=payload, timeout=30)
    assert result.returncode == 2 and b'destination already exists' in result.stderr
    assert output.read_bytes() == b'preserve this file'
    return 'Invalid maps, files, missing qpdf and existing destinations produced actionable private diagnostics'


def password_test(folder):
    source, locked, unlocked = (folder / f'{label}.pdf' for label in ('open', 'locked', 'unlocked'))
    fresh_text(source, ['PASSWORD CHECK'])
    opening, owner = 'fixture open only', 'fixture owner only'
    passwords = json.dumps({'opening': opening, 'owner': owner}).encode()
    command(sys.executable, SCRIPTS / 'encrypt_pdf.py', source, locked, '--passwords-stdin', input=passwords)
    command('qpdf', '--password-file=-', '--decrypt', locked, unlocked, input=f'{opening}\n'.encode())
    assert b'File is not encrypted' in command('qpdf', '--show-encryption', unlocked)
    assert command('pdftotext', source, '-') == command('pdftotext', unlocked, '-')
    return 'Supplied opening password via stdin, encryption removed and extracted text matched source'


def editing_test(folder):
    source, edited, featured = (folder / f'{label}.pdf' for label in ('edit', 'edited', 'featured'))
    text_output = folder / 'text-edited.pdf'
    image_file = folder / 'replacement.png'
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((60, 75), 'Neighbor stays first')
        page.insert_text((60, 115), 'OLD TOKEN', color=(0.9, 0.1, 0.2))
        red = fitz.Pixmap(fitz.csRGB, 2, 2, bytes([255, 0, 0]) * 4, False)
        blue = fitz.Pixmap(fitz.csRGB, 2, 2, bytes([0, 0, 255]) * 4, False)
        page.insert_image(fitz.Rect(80, 140, 180, 240), pixmap=red)
        blue.save(image_file)
        doc.save(source)
    edit = [sys.executable, SCRIPTS / 'edit_pdf.py']
    command(*edit, 'text', source, text_output, '--page', '1',
            '--old', 'OLD TOKEN', '--new', 'NEW TOKEN', '--font', 'helv', '--max-width', '200')
    with fitz.open(text_output) as doc:
        assert doc[0].get_text().splitlines() == ['Neighbor stays first', 'NEW TOKEN']
        xref = doc[0].get_images()[0][0]
    command(*edit, 'image', text_output, edited, '--page', '1', '--xref', xref, '--file', image_file)
    rejected = folder / 'bad-text-order.pdf'
    command(*edit, 'text', source, rejected, '--page', '1',
            '--old', 'Neighbor stays first', '--new', 'Still first', '--font', 'helv', '--max-width', '200', expected=1)
    assert not rejected.exists()
    crowded, collision = folder / 'crowded.pdf', folder / 'collision.pdf'
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((60, 75), 'Adjacent line', fontsize=10)
        page.insert_text((60, 99), 'OLD', fontname='cour', fontsize=20)
        doc.save(crowded)
    failure = subprocess.run([*edit, 'text', crowded, collision, '--page', '1', '--old', 'OLD',
                              '--new', 'ÉTÉ', '--font', 'helv', '--max-width', '100'],
                             capture_output=True, timeout=30)
    assert failure.returncode == 1 and b'overlaps another text span' in failure.stderr, failure.stderr
    assert not collision.exists()
    for x, page_width in ((2, 100), (85, 100)):
        source_edge = folder / f'edge-{x}.pdf'
        with fitz.open() as doc:
            page = doc.new_page(width=page_width, height=140)
            page.insert_text((x, 75), 'I', fontsize=40)
            doc.save(source_edge)
        failure = subprocess.run([*edit, 'text', source_edge, collision, '--page', '1',
                                  '--old', 'I', '--new', 'f', '--font', 'tiit', '--max-width', '100'],
                                 capture_output=True, timeout=30)
        assert failure.returncode == 1 and b'visible page' in failure.stderr, failure.stderr
        assert not collision.exists()
    with fitz.open(edited) as doc:
        assert doc[0].get_pixmap().pixel(110, 170) == (0, 0, 255)
        assert 'NEW TOKEN' in doc[0].get_text() and 'OLD TOKEN' not in doc[0].get_text()
    with pikepdf.Pdf.open(edited) as doc:
        with doc.open_metadata(set_pikepdf_as_editor=False) as metadata:
            metadata['dc:title'] = 'Release title'
        with doc.open_outline() as outline:
            outline.root.append(pikepdf.OutlineItem('Result', 0))
        doc.attachments['notes.txt'] = b'attachment fixture'
        doc.save(featured)
    with pikepdf.Pdf.open(featured) as doc:
        assert str(doc.docinfo['/Title']) == 'Release title'
        with doc.open_metadata() as metadata:
            assert metadata['dc:title'] == 'Release title'
        assert section_titles(doc) == [('Result', [], False)]
        assert doc.attachments['notes.txt'].get_file().read_bytes() == b'attachment fixture'
    return 'Localized replacement visible, image pixels changed, title round-tripped in Info/XMP and attachment bytes preserved'


def web_test(folder, env):
    html, pdf = folder / 'test.html', folder / 'web.pdf'
    html.write_text('''<!doctype html><meta charset="utf-8"><style>
    @page { size: 130mm 160mm; margin: 15mm; }
    @media print { h1 {background: rgb(255,215,0)} }
    </style><h1>OmniPDF local print</h1>
    <a href="https://example.test/print">Example link</a>
    <script>setTimeout(() => {
      const h = document.createElement('p'); h.id = 'ready'; h.textContent = 'Async content ready';
      document.body.append(h);
    }, 100)</script>''', encoding='utf-8')
    data = json.loads(command('node', SCRIPTS / 'web_to_pdf.cjs', html, pdf, '--ready-selector', '#ready', env=env))
    command('qpdf', '--check', pdf)
    assert b'Async content ready' in command('pdftotext', pdf, '-')
    with fitz.open(pdf) as doc:
        assert len(doc) == 1
        assert doc.xref_get_key(doc.pdf_catalog(), "StructTreeRoot")[0] == "xref"
        assert any(entry[1] == "OmniPDF local print" and entry[2] == 1 for entry in doc.get_toc())
        page = doc[0]
        assert abs(page.rect.width - 130 * 72 / 25.4) < 1 and abs(page.rect.height - 160 * 72 / 25.4) < 1
        assert 'https://example.test/print' in {link.get('uri') for link in page.get_links()}
        rendered = page.get_pixmap()
        assert sum(1 for left, green, blue in zip(rendered.samples[0::3], rendered.samples[1::3],
                                                   rendered.samples[2::3])
                   if left > 245 and 180 < green < 245 and blue < 35) > 500

    class QuietHandler(SimpleHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

    http_pdf = folder / 'http.pdf'
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(QuietHandler, directory=folder)) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            url = f'http://127.0.0.1:{server.server_port}/{html.name}'
            command('node', SCRIPTS / 'web_to_pdf.cjs', url, http_pdf,
                    '--ready-selector', '#ready', env=env)
        finally:
            server.shutdown()
            worker.join()
    assert command('pdftotext', pdf, '-') == command('pdftotext', http_pdf, '-')
    result = subprocess.run(['node', str(SCRIPTS / 'web_to_pdf.cjs'), str(html), str(pdf)],
                            env=env, capture_output=True, timeout=100)
    assert result.returncode and b'EEXIST' in result.stderr
    return f'Chromium {data["reader"]}; local and loopback HTTP capture matched; print styling, CSS page size and link checked'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--python', help='Python with PyMuPDF and pikepdf')
    parser.add_argument('--node-path', help='directory containing Playwright')
    parser.add_argument('--chrome', help='Chrome or Chromium executable')
    args = parser.parse_args()
    if args.python and os.path.abspath(args.python) != os.path.abspath(sys.executable):
        child = [args.python, str(Path(__file__))]
        for flag, value in (('--node-path', args.node_path), ('--chrome', args.chrome)):
            if value:
                child.extend([flag, value])
        if args.json:
            child.append('--json')
        return subprocess.call(child)

    global fitz, pikepdf
    try:
        import pymupdf as fitz
        import pikepdf
    except ImportError as error:
        rows = [dict(name='PDF editing runtime', status='skip', detail=str(error))]
    else:
        env = os.environ.copy()
        if args.node_path:
            env['NODE_PATH'] = args.node_path
        if args.chrome:
            env['CHROME_PATH'] = args.chrome
        with tempfile.TemporaryDirectory(prefix='omnipdf-operations-') as name:
            folder = Path(name)
            rows = [
                check('insertion and deletion', lambda: selection_test(folder), ('qpdf', 'pdftotext')),
                check('outline merge', lambda: outline_test(folder), ('qpdf', 'pdftotext')),
                check('blank, crop and imposition', lambda: page_test(folder), ('qpdf',)),
                check('flatten and grayscale', lambda: display_test(folder), ('gs', 'pdftotext', 'pdftoppm')),
                check('permanent redaction', lambda: redaction_test(folder), ('qpdf', 'pdftotext', 'pdfimages', 'pdfinfo', 'pdftoppm')),
                check('private redaction diagnostics', lambda: redaction_diagnostics_test(folder)),
                check('authorized password removal', lambda: password_test(folder), ('qpdf', 'pdftotext')),
                check('text, image and document objects', lambda: editing_test(folder), ('qpdf',)),
                check('preflight for signed rewrites', lambda: guarded_rewrites(folder), ('qpdf',)),
                check('unsigned redaction derivative from a signed source', lambda: signed_redaction_derivative(folder),
                      ('qpdf', 'pdftotext', 'pdfimages', 'pdfinfo', 'pdftoppm')),
                check('native, OCR and linked text', lambda: text_layer_and_links(folder), ('qpdf',)),
                check('tagged embedded font edit', lambda: tagged_gallery_edit(folder), ('qpdf', 'pdfinfo')),
                check('displayed coordinate grid', lambda: grid_preview(folder)),
            ]
            if shutil.which('node') and subprocess.run(
                ['node', '-e', 'require("playwright")'], capture_output=True, env=env, timeout=15
            ).returncode == 0:
                rows.append(check('web capture', lambda: web_test(folder, env), ('qpdf', 'pdftotext')))
            else:
                rows.append(dict(name='web capture', status='skip', detail='Missing Node or Playwright'))
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        for row in rows:
            print(f'{row["status"].upper()} {row["name"]}: {row["detail"]}')
    return 1 if any(row['status'] == 'fail' for row in rows) else 2 if any(row['status'] == 'skip' for row in rows) else 0


if __name__ == '__main__':
    sys.exit(main())
