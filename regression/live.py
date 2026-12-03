"""Offline production checks for OCR, OpenDataLoader and mathematical typesetting."""
import argparse
import html
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata

ROOT = Path(__file__).resolve().parent
SKILL = ROOT.parent


class MissingTool(Exception):
    pass


def executable(name):
    target = shutil.which(name)
    if not target:
        raise MissingTool(f'{name} is unavailable')
    return target


def invoke(*args, cwd=None, env=None):
    process = subprocess.run([str(x) for x in args], cwd=cwd, capture_output=True,
                             env={**os.environ, 'LC_ALL': 'C', **(env or {})}, timeout=120)
    if process.returncode:
        output = b'\n'.join(part[-800:] for part in (process.stdout, process.stderr) if part)
        output = output.decode('utf-8', errors='replace').strip()
        raise RuntimeError(f'{Path(args[0]).name} exited {process.returncode}: {output}')
    return process.stdout


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def check_ocr_pages(content):
    pages = [page.strip() for page in content.split('\f') if page.strip()]
    require(pages == ['A record 1', 'A record 2'], 'page labels, order or OCR text differ')


def test_ocr(work, args):
    gs = executable('gs')
    ocr = executable('ocrmypdf')
    tesseract = executable('tesseract')
    text = executable(args.pdftotext)
    render = executable('pdftoppm')
    available = invoke(tesseract, '--list-langs').decode().splitlines()
    if 'eng' not in available:
        raise MissingTool('Tesseract English trained data (eng) unavailable')
    scan = work / 'scan.pdf'
    result = work / 'searchable.pdf'
    invoke(gs, '-q', '-dSAFER', '-dBATCH', '-dNOPAUSE', '-sDEVICE=pdfimage8',
           '-r300', f'-sOutputFile={scan}', ROOT / 'inputs/a.pdf')
    before = invoke(text, '-enc', 'UTF-8', scan, '-').decode('utf-8')
    require(not before.strip(), 'scan fixture unexpectedly has a text layer')
    try:
        check_ocr_pages(before)
    except ValueError:
        pass
    else:
        raise ValueError('OCR oracle accepted the unprocessed scan')
    invoke(ocr, '--output-type', 'pdf', '--optimize', '0', '-l', 'eng',
           '--tesseract-pagesegmode', '6', scan, result)
    check_ocr_pages(invoke(text, '-enc', 'UTF-8', '-layout', result, '-').decode('utf-8'))
    for page in ('1', '2'):
        flags = ('-f', page, '-l', page, '-r', '120', '-singlefile')
        require(invoke(render, *flags, scan) == invoke(render, *flags, result),
                f'page {page} changed under the 120 dpi render')
    return 'OCRmyPDF/Tesseract populated both raster-only pages; search, order and pixels verified'


ROWS = {
    1: ['ALPHA < 2,5 mg/L 0-4', 'BETA 12,0 % 5-10 H', 'Method note: optical assay.'],
    2: ['BETA absolute 0,012 10^9/L 0,010-0,015', 'GAMMA mmol/L', 'GAMMA: no result issued.'],
}


def check_extracted_rows(document, markdown):
    require(document['number of pages'] == 2, 'expected exactly two source pages')
    # The fixture has sparse unruled rows; this check tests line content and page provenance.
    for number, expected in ROWS.items():
        lines = []
        for record in document['kids']:
            if record.get('page number') == number and 'content' in record:
                bbox = record.get('bounding box', [])
                require(len(bbox) == 4 and bbox[2] > bbox[0] and bbox[3] > bbox[1],
                        f'missing or empty bounding box on page {number}')
                lines.append(' '.join(record['content'].split()))
        for row in expected:
            require(row in lines, f'page {number} is missing the exact row {row!r}')
            require(row in markdown, f'Markdown lost {row!r}')


def test_dataloader(work, args):
    tool = executable(args.opendataloader)
    executable('java')
    invoke(tool, ROOT / 'specialist/fixtures/table.pdf', '-o', work, '-f', 'json,markdown',
           '--table-method', 'cluster', '--image-output', 'off', cwd=work)
    data = json.loads((work / 'table.json').read_text(encoding='utf-8'))
    markdown = html.unescape((work / 'table.md').read_text(encoding='utf-8'))
    check_extracted_rows(data, markdown)
    edited = dict(data, kids=[k for k in data['kids'] if k.get('content') != 'GAMMA mmol/L'])
    try:
        check_extracted_rows(edited, markdown)
    except ValueError as error:
        require('GAMMA mmol/L' in str(error), f'wrong rejection for dropped row: {error}')
    else:
        raise ValueError('extraction oracle accepted a dropped record')
    return 'OpenDataLoader JSON and Markdown preserve two pages, four records, notes and coordinates'


def math_properties(text):
    normalized = ''.join(unicodedata.normalize('NFKC', text).split())
    require('Solvingaquadraticequation' in normalized, 'handout heading missing')
    require('substitutionin(1)' in normalized and '??' not in normalized,
            'equation reference missing or unresolved')
    require('√' in normalized and '{2,3}' in normalized, 'radical or root pair missing')


def tex_engine(args):
    if args.tex:
        engine = executable(args.tex)
    else:
        engine = next((path for name in ('tectonic', 'lualatex', 'xelatex', 'pdflatex')
                       if (path := shutil.which(name))), None)
        if not engine:
            raise MissingTool('no TeX engine on PATH (use --tex for a local executable)')
    stem = Path(engine).stem.lower()
    if stem not in ('tectonic', 'xelatex', 'lualatex', 'pdflatex'):
        raise ValueError(f'unsupported TeX engine {stem}')
    return engine, stem


def compile_tex(engine, stem, source):
    if stem == 'tectonic':
        invoke(engine, '-X', 'compile', '--only-cached', '--untrusted', source.name, cwd=source.parent)
    else:
        for _ in range(2):
            invoke(engine, '-no-shell-escape', '-interaction=nonstopmode',
                   '-halt-on-error', source.name, cwd=source.parent)
    return source.with_suffix('.pdf')


def test_tex(work, args):
    text = executable(args.pdftotext)
    engine, stem = tex_engine(args)
    source = (SKILL / 'assets/math-handout.tex').read_text(encoding='utf-8')
    results = []
    for case, content in [('original', source), ('changed', source.replace(r'\{2,3\}', r'\{2,8\}'))]:
        directory = work / case
        directory.mkdir()
        (directory / 'handout.tex').write_text(content, encoding='utf-8')
        pdf = compile_tex(engine, stem, directory / 'handout.tex')
        result = invoke(text, '-enc', 'UTF-8', '-layout', pdf, '-').decode('utf-8')
        results.append(result)
    math_properties(results[0])
    try:
        math_properties(results[1])
    except ValueError as error:
        require('root pair' in str(error), f'wrong rejection for changed roots: {error}')
    else:
        raise ValueError('math oracle accepted the changed root pair')
    return f'{stem} compiled the handout twice; heading, resolved reference, radical and changed roots checked'


def test_preprint(work, args):
    engine, stem = tex_engine(args)
    text = executable(args.pdftotext)
    template = (SKILL / 'assets/scientific-preprint.tex').read_text(encoding='utf-8')
    fields = {
        'TITLE': 'A synthetic calibration study',
        'DATE': '3 December 2026',
        'ABSTRACT': 'Synthetic observations demonstrate an exact residual for one calibration rule.',
        'INTRODUCTION': r'The calculation below follows the synthetic specification in \cite{source}.',
        'CONTRIBUTIONLABEL': 'An explicit calculation',
        'CONTRIBUTION': 'The source records every number needed to check the result.',
        'FORMULATIONHEADING': 'Signal model',
        'FORMULATION': r'\begin{equation}\label{eq:error} e=x-r.\end{equation}',
        'STUDYHEADING': 'Synthetic study',
        'METHODHEADING': 'Method',
        'METHOD': 'Use a measured value of 4 and a reference of 3.',
        'RESULTSHEADING': 'Result',
        'RESULTS': r'Substitution in \eqref{eq:error} gives an error of 1 in the unit of measurement.',
        'LIMITATIONS': 'This synthetic example checks an elementary calculation.',
        'REPRODUCTION': 'Subtract 3 from 4 using integer arithmetic.',
        'DISCLOSURE': 'The example uses synthetic data.',
        'REFERENCE': 'Synthetic source specification.',
    }
    manuscript = re.sub(r'@@([A-Z_]+)@@', lambda marker: fields.get(marker[1], marker[0]), template)
    def render_case(name, content):
        source = work / f'{name}.tex'
        source.write_text(content, encoding='utf-8')
        if stem != 'tectonic':
            return compile_tex(engine, stem, source)
        pdf = work / f'{name}.pdf'
        extra = ('--quality', 'publication', '--anonymous') if name == 'preprint' else ()
        invoke(sys.executable, SKILL / 'scripts/typeset.py', source, pdf, '--expect-pages', '1', *extra,
               env={'OMNIPDF_TECTONIC': engine})
        return pdf

    pdf = render_case('preprint', manuscript)
    if stem == 'tectonic':
        report = json.loads(pdf.with_suffix('.qa.json').read_text(encoding='utf-8'))
        require(report['status'] == 'ready-for-visual-review', 'Preprint verification did not finish')
        missing = work / 'preprint-unresolved.tex'
        missing.write_text(manuscript.replace(r'\eqref{eq:error}', r'\eqref{unresolved}'), encoding='utf-8')
        rejected = missing.with_suffix('.pdf')
        result = subprocess.run([sys.executable, SKILL / 'scripts/typeset.py', missing, rejected,
                                 '--quality', 'publication'], capture_output=True, timeout=90,
                                env={**os.environ, 'OMNIPDF_TECTONIC': engine})
        require(result.returncode == 1 and not rejected.exists() and b'unresolved citation or reference' in result.stderr,
                f'Unresolved equation failed without the expected diagnostic: {result.stderr!r}')
    checker = SKILL / 'scripts/check_layout.py'
    command = [sys.executable, str(checker), str(pdf), '--profile', 'latex-preprint', '--anonymous', '--strict']
    invoke(*command)
    selectable = invoke(text, '-enc', 'UTF-8', '-layout', pdf, '-').decode('utf-8')
    require('??' not in selectable and 'Substitution in (1)' in selectable,
            'Equation reference is unresolved')
    normalized = " ".join(unicodedata.normalize("NFKC", selectable).split())
    require('[1] Synthetic source specification.' in normalized, 'Numbered reference is missing')

    negative = manuscript.replace(fields['REPRODUCTION'], '@@REPRODUCTION@@')
    negative = negative.replace(r'\newcommand{\PaperAuthor}{}', r'\newcommand{\PaperAuthor}{Synthetic author}')
    command[2] = str(render_case('preprint-negative', negative))
    result = subprocess.run([*command, '--json'], capture_output=True, timeout=60, encoding='utf-8')
    findings = {entry['code'] for entry in json.loads(result.stdout)['findings']}
    require(result.returncode == 1 and {'preprint-author-metadata', 'preprint-unfilled-field'} <= findings,
            'Preprint check accepted an author or an unfilled field in the anonymous copy')
    return f'{stem} compiled the anonymous LaTeX template and rejected metadata and placeholder defects'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--pdftotext', default='pdftotext')
    parser.add_argument('--opendataloader', default='opendataloader-pdf')
    parser.add_argument('--tex', help='tectonic, lualatex, xelatex or pdflatex executable')
    parser.add_argument('--only-preprint', action='store_true', help='exercise only the scientific preprint')
    args = parser.parse_args()
    rows = []
    checks = [('LaTeX scientific preprint', test_preprint)]
    if not args.only_preprint:
        checks = [('OCR on raster pages', test_ocr), ('OpenDataLoader', test_dataloader),
                  ('TeX equation handout', test_tex), *checks]
    for name, function in checks:
        try:
            with tempfile.TemporaryDirectory(prefix='omnipdf-live-') as tmp:
                detail = function(Path(tmp), args)
            status = 'pass'
        except MissingTool as error:
            status, detail = 'skip', str(error)
        except (OSError, RuntimeError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
            status, detail = 'fail', str(error)
        rows.append(dict(name=name, status=status, detail=detail))
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        for row in rows:
            print(f"{row['status'].upper()} {row['name']}: {row['detail']}")
    if any(row['status'] == 'fail' for row in rows):
        return 1
    return 2 if any(row['status'] == 'skip' for row in rows) else 0


if __name__ == '__main__':
    sys.exit(main())
