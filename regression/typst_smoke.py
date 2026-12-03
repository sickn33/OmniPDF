"""Compile the bundled scientific article with native Typst and bundled fonts."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from smoke import require

ROOT = Path(__file__).resolve().parents[1]
TITLE = 'Estimating drift in estuary loggers'


def compile_article(typst, pymupdf, reader, output):
    result = subprocess.run([
        typst, 'compile', '--root', ROOT, '--font-path', ROOT / 'assets/fonts',
        '--ignore-system-fonts', '--ignore-embedded-fonts',
        ROOT / 'examples/scientific-article.typ', output,
    ], capture_output=True, encoding='utf-8', errors='replace', timeout=60)
    if result.returncode:
        raise RuntimeError(f'Typst returned {result.returncode}: {result.stderr.strip()}')
    with output.open('rb') as stream:
        pdf = reader(stream, strict=True)
        require(len(pdf.pages) == 1, 'Expected one page')
        require(pdf.metadata is not None and pdf.metadata.title == TITLE, 'Unexpected metadata title')
        page = pdf.pages[0]
        text = ' '.join(page.extract_text().split())
        require(all(marker in text for marker in (TITLE, 'Equation 1', '0.07 units.')),
                'The article title, equation reference or result is missing from extracted text')
        require(abs(page.mediabox.width - 595.28) < 1 and abs(page.mediabox.height - 841.89) < 1,
                'Expected A4 portrait geometry')
    with pymupdf.open(output) as pdf:
        math_fonts = [xref for xref, _, _, name, *_ in pdf[0].get_fonts() if 'STIXTwoMath' in name]
        require(any(pdf.extract_font(xref)[3] for xref in math_fonts), 'STIX Two Math is missing or unembedded')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    row = {'name': 'native Typst compilation and independent article inspection'}
    typst = shutil.which(os.environ.get('OMNIPDF_TYPST', 'typst'))
    try:
        import pymupdf
        from pypdf import PdfReader
    except ModuleNotFoundError as error:
        if error.name not in {'pymupdf', 'pypdf'}:
            raise
        row.update(status='skip', detail=f'Missing Python package: {error.name}')
    else:
        if typst is None:
            row.update(status='skip', detail='typst is required')
        else:
            try:
                with tempfile.TemporaryDirectory(prefix='omnipdf typst é ') as temp:
                    compile_article(typst, pymupdf, PdfReader, Path(temp) / 'article.pdf')
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
                row.update(status='fail', detail=f'{type(error).__name__}: {error}')
            else:
                row.update(status='pass', detail='One A4 page, matching titles and text, and embedded STIX Two Math')
    if args.json:
        print(json.dumps([row], indent=2))
    else:
        print(f"{row['status'].upper()} {row['name']}  {row['detail']}")
    return {'pass': 0, 'fail': 1, 'skip': 2}[row['status']]


if __name__ == '__main__':
    sys.exit(main())
