"""Run reusable PDF verification commands on known positive and negative documents."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parent
SCRIPT = ROOT.parent / 'scripts' / 'verify_pdf.py'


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
        'compression': ['qpdf', 'pdftoppm', 'pdfinfo', 'pdffonts', 'pdftotext'],
        'redaction': ['qpdf', 'pdftoppm', 'pdftotext', 'pdfimages'],
    }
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
