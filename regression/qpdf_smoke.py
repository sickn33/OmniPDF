"""Exercise native qpdf page assembly on paths with spaces and accents."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from smoke import ORIGINAL, create, inspect, require


def round_trip(qpdf, pymupdf, reader, work):
    source = work / 'édition source.pdf'
    reordered = work / 'second page first.pdf'
    rotated = work / 'résultat pivoté.pdf'
    create(pymupdf, source)
    original_bytes = source.read_bytes()
    commands = [
        ('--empty', '--pages', source, '2,1', '--', reordered),
        (reordered, rotated, '--rotate=+90:1'),
        ('--check', rotated),
    ]
    for args in commands:
        result = subprocess.run([qpdf, *args], capture_output=True, timeout=30)
        if result.returncode:
            diagnostics = (result.stdout + result.stderr).decode('utf-8', errors='replace').strip()
            raise RuntimeError(f'qpdf returned {result.returncode}: {diagnostics}')
    require(source.read_bytes() == original_bytes, 'The original PDF changed')
    require([page['rotation_degrees'] for page in inspect(rotated)] == [90, 0],
            'Inventory did not find the requested selective rotation')
    with rotated.open('rb') as stream:
        pages = reader(stream, strict=True).pages
        require([page.rotation for page in pages] == [90, 0], 'Independent rotation check failed')
        require([' '.join(page.extract_text().split()) for page in pages] == list(reversed(ORIGINAL)),
                'Independent extraction did not find the exact reordered text')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    outcome = {'name': 'native qpdf page reorder, selective rotation and validation'}
    qpdf = shutil.which('qpdf')
    try:
        import pymupdf
        from pypdf import PdfReader
    except ModuleNotFoundError as error:
        if error.name not in {'pymupdf', 'pypdf'}:
            raise
        outcome.update(status='skip', detail=f'Missing Python package: {error.name}')
    else:
        if qpdf is None:
            outcome.update(status='skip', detail='qpdf is required')
        else:
            try:
                with tempfile.TemporaryDirectory(prefix='omnipdf qpdf é ') as tmp:
                    round_trip(qpdf, pymupdf, PdfReader, Path(tmp))
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
                outcome.update(status='fail', detail=f'{type(error).__name__}: {error}')
            else:
                outcome.update(status='pass', detail='qpdf --check and both readers verified the result')
    if args.json:
        print(json.dumps([outcome], indent=2))
    else:
        print(f"{outcome['status'].upper()} {outcome['name']}  {outcome['detail']}")
    return {'pass': 0, 'fail': 1, 'skip': 2}[outcome['status']]


if __name__ == '__main__':
    sys.exit(main())
