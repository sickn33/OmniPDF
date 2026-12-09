"""Run reusable PDF verification commands on known positive and negative documents."""

if not __debug__:
    raise SystemExit("Run regressions without -O or PYTHONOPTIMIZE so all checks execute.")
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch


ROOT = Path(__file__).resolve().parent
SCRIPT = ROOT.parent / 'scripts' / 'verify_pdf.py'


def check_page_alignment(operation, source, folder):
    base = folder / (operation + '-base.pdf')
    inserted = folder / (operation + '-inserted.pdf')
    # The synthetic booklet has distinct visual and selectable-text page identifiers.
    pages = [source / 'small.pdf', source / 'a.pdf', source / 'scan.pdf']
    for path, order in ((base, (0, 2)), (inserted, (0, 1, 2))):
        selection = [str(option) for i in order for option in (pages[i], '1')]
        subprocess.run(['qpdf', '--empty', '--pages', *selection, '--', path],
                       capture_output=True, check=True, timeout=30)
    reverse = [(base, inserted, None, 2, 'added'), (inserted, base, 2, None, 'removed')]
    for index, (left, right, source_page, candidate_page, kind) in enumerate(reverse):
        diff = folder / f'{operation}-{index}-diff'
        options = ['--diff-file', diff] if operation == 'text' else ['--diff-dir', diff]
        result = subprocess.run([sys.executable, SCRIPT, operation, left, right, *options],
                                capture_output=True, timeout=30)
        report = json.loads(result.stdout)
        change, = report['changed_pages']
        expected = [{'source_page': 2, 'candidate_page': 3}] if kind == 'added' else [{'source_page': 3, 'candidate_page': 2}]
        assert result.returncode == 1 and report['shifted_pages'] == expected
        assert change['source_page'] == source_page and change['candidate_page'] == candidate_page
        if operation == 'visual':
            assert change[kind] and list(diff.iterdir()) == [diff / change['diff_image']]
        else:
            assert change['status'] == kind
            assert '/dev/null' in diff.read_text(encoding='utf-8')
    return 'Insertion and deletion each localize to page 2 and preserve the matching suffix.'


def raster_edges():
    import verify_pdf

    width, height = 37, 33
    header = f'P6\n{width} {height}\n255\n'.encode()
    original = header + bytes(3 * width * height)
    assert verify_pdf.raster_diff(original, original) == {'changed_pixels': 0, 'failed_tiles': 0}

    def check(values, tolerant, failed):
        # The bottom-right tile is five pixels wide and one pixel high.
        candidate = bytearray(original)
        for i, value in enumerate(values):
            candidate[-15 + 3 * i + i % 3] = value
        assert verify_pdf.raster_diff(original, bytes(candidate), tolerant) == {
            'changed_pixels': sum(value != 0 for value in values), 'failed_tiles': int(failed),
            'failed_tile_bounds_px': [32, 32, 37, 33] if failed else None}

    check([10], True, False)
    check([11], True, True)
    check([1], False, True)
    # A full tile permits ten noticeable pixels. A delta of 12 is below that cutoff.
    for values, failed in (([13] * 10 + [12], False), ([13] * 11, True)):
        candidate = bytearray(original)
        for i, value in enumerate(values):
            candidate[len(header) + 3 * i] = value
        assert verify_pdf.raster_diff(original, bytes(candidate), True) == {
            'changed_pixels': 11, 'failed_tiles': int(failed),
            'failed_tile_bounds_px': [0, 0, 32, 32] if failed else None}
    assert verify_pdf.raster_diff(original, b'P6\n1 1\n255\nabc') == {
        'different_dimensions': True, 'source_pixels': [37, 33], 'candidate_pixels': [1, 1]}


def grouped_regions(reference, folder):
    import verify_pdf

    pdf = folder / 'two-pages.pdf'
    subprocess.run(['qpdf', reference / 'public.pdf', '--pages', '.', '1,1', '--', pdf],
                   capture_output=True, check=True, timeout=30)
    regions = [{'page': page, 'rect': [137, 85, 264, 105], 'fill': fill}
               for page, fill in ((2, '#ffffff'), (1, '#ffffff'), (2, '#000000'), (2, '#ffffff'))]
    with patch.object(verify_pdf, 'render', wraps=verify_pdf.render) as render:
        report = verify_pdf.redaction(pdf, {'targets': ['PRIVATE-042'], 'regions': regions}, 72)
    assert [call.args[1] for call in render.call_args_list] == [2, 1]
    assert report['regions_checked'] == 4 and report['differences'] == [
        f'page {page} visible identifier region {i} was not fully cleared' for i, page in ((1, 2), (2, 1), (4, 2))]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    source = ROOT / 'inputs'
    reference = ROOT / 'reference'
    controls = ROOT / 'controls'
    checks = [
        ('visual exact facsimile', ['visual', source/'scan.pdf', reference/'searchable.pdf'], 0, None),
        ('visual tolerant facsimile', ['visual', source/'scan.pdf', reference/'facsimile-minor-rendering.pdf', '--tolerant'], 0, None),
        ('visual exact finds faint change', ['visual', source/'scan.pdf', reference/'facsimile-minor-rendering.pdf'], 1, 'visible change'),
        ('visual finds erased glyph', ['visual', source/'scan.pdf', controls/'facsimile-erased-glyph.pdf', '--tolerant'], 1, 'visible change'),
        ('compression preserves metadata', ['compression', reference/'standard-metadata-source.pdf', reference/'standard-metadata-source.pdf'], 0, None),
        ('compression detects removed XMP', ['compression', reference/'standard-metadata-source.pdf', controls/'lost-xmp.pdf'], 1, 'XMP metadata'),
        ('compression detects removed Info', ['compression', reference/'standard-metadata-source.pdf', controls/'lost-trailer-info.pdf'], 1, 'standard trailer Info'),
        ('compression enforces byte cap', ['compression', source/'small.pdf', source/'small.pdf', '--max-bytes', '700'], 1, 'exceeds byte limit'),
    ]
    for name, path, status, message in [
            ('clean region', reference/'public.pdf', 0, None),
            ('attachment payload', controls/'hidden-copy.pdf', 1, 'target match in attachment'),
            ('visible raster residue', controls/'visible-identifier-edge.pdf', 1, 'was not fully cleared'),
            ('missing region refuses pass', reference/'public.pdf', 2, None)]:
        checks.append(('redaction '+name, ['redaction', path, '--spec', '-'], status, message))
    spec = {'targets': ['PRIVATE-042'], 'regions': [{'page': 1, 'rect': [137, 85, 264, 105], 'fill': '#000000'}]}
    results = []
    requirements = {
        'visual': ['qpdf', 'pdftoppm'],
        'text': ['qpdf', 'pdftotext'],
        'compression': ['qpdf', 'pdftoppm', 'pdfinfo', 'pdffonts', 'pdftotext'],
        'redaction': ['qpdf', 'pdftoppm', 'pdftotext', 'pdfimages'],
    }
    sys.path.insert(0, str(SCRIPT.parent))
    raster_edges()
    with patch.dict(sys.modules, {'PIL': None}):
        raster_edges()
    results.append({'name': 'raster diff threshold and edge tiles', 'status': 'pass', 'detail': ''})
    if all(shutil.which(exe) for exe in requirements['redaction']):
        with tempfile.TemporaryDirectory() as work:
            grouped_regions(reference, Path(work))
        results.append({'name': 'interleaved redaction regions reuse page renders', 'status': 'pass', 'detail': ''})
    for name, params, expected, message in checks:
        missing = [exe for exe in requirements[params[0]] if shutil.which(exe) is None]
        if missing:
            results.append({'name': name, 'status': 'skip', 'detail': 'missing '+', '.join(missing)})
            continue
        control = {**spec, 'regions': []} if name.endswith('refuses pass') else spec
        result = subprocess.run([sys.executable, SCRIPT, *params], input=json.dumps(control),
                                capture_output=True, text=True, timeout=120)
        output = result.stdout + result.stderr
        ok = result.returncode == expected and (not message or message in output)
        if params[0] == 'redaction':
            ok = ok and 'PRIVATE-042' not in output
        results.append({'name': name, 'status': 'pass' if ok else 'fail',
                        'detail': f'exit {result.returncode}' if ok else output[:900]})
    if all(shutil.which(exe) for exe in requirements['visual']):
        with tempfile.TemporaryDirectory() as work:
            original = source / 'scan.pdf'
            subset = Path(work) / 'subset.pdf'
            build = subprocess.run(['qpdf', original, '--pages', '.', '1', '--', subset],
                                   capture_output=True, timeout=30)
            compare = subprocess.run([sys.executable, SCRIPT, 'visual', original, subset],
                                     capture_output=True, text=True, timeout=120)
            report = json.loads(compare.stdout) if compare.stdout else {}
            ok = (build.returncode == 0 and compare.returncode == 1
                  and any(item.get('page') == 2 and item.get('removed') for item in report.get('changed_pages', [])))
            results.append({'name': 'visual reports removed pages without PNG export', 'status': 'pass' if ok else 'fail',
                            'detail': str(report.get('changed_pages', compare.stderr))[:600]})
    else:
        results.append({'name': 'visual reports removed pages without PNG export', 'status': 'skip',
                        'detail': 'missing qpdf or pdftoppm'})
    for operation in ('visual', 'text'):
        name = f'{operation} aligns middle page insertions and deletions'
        if any(shutil.which(exe) is None for exe in requirements[operation]):
            results.append({'name': name, 'status': 'skip', 'detail': 'missing comparison tools'})
            continue
        try:
            with tempfile.TemporaryDirectory() as work:
                detail = check_page_alignment(operation, source, Path(work))
            results.append({'name': name, 'status': 'pass', 'detail': detail})
        except (AssertionError, KeyError, ValueError, OSError, subprocess.SubprocessError) as error:
            results.append({'name': name, 'status': 'fail', 'detail': f'{type(error).__name__}: {error}'})
    for codec in ('utf-8', 'utf-16-le', 'utf-16-be'):
        name = f'redaction reads {codec} attachment without echoing target'
        missing = [exe for exe in requirements['redaction'] if shutil.which(exe) is None]
        if missing:
            results.append({'name': name, 'status': 'skip', 'detail': 'missing '+', '.join(missing)})
            continue
        target = 'Privé-Δ47'
        payload = target.encode(codec)
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            attachment = folder / 'note.txt'
            attachment.write_bytes(payload)
            pdf = folder / 'with-note.pdf'
            build = subprocess.run(['qpdf', reference/'public.pdf', '--add-attachment', attachment, '--', pdf],
                                   capture_output=True, timeout=30)
            specification = {**spec, 'targets': [target],
                             'reviewed_attachment_sha256': [hashlib.sha256(payload).hexdigest()]}
            run = subprocess.run([sys.executable, SCRIPT, 'redaction', pdf, '--spec', '-'],
                                 input=json.dumps(specification), capture_output=True, text=True, timeout=120)
            output = run.stdout + run.stderr
            ok = build.returncode == 0 and run.returncode == 1 and 'target match in attachment' in output
            ok = ok and target not in output and 'residual attachment' not in output
            results.append({'name': name, 'status': 'pass' if ok else 'fail',
                            'detail': f'build {build.returncode}, check {run.returncode}'})
    if args.json:
        print(json.dumps(results, indent=2))
    else:
        for row in results:
            print(row['status'].upper(), row['name'], row['detail'])
    return 1 if any(r['status'] == 'fail' for r in results) else 2 if any(r['status'] == 'skip' for r in results) else 0


if __name__ == '__main__':
    sys.exit(main())
