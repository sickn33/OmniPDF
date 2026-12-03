"""OmniPDF regression kit. See README.md for checks, scope and exit codes."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
INPUT = ROOT / 'inputs'
CONTROL = ROOT / 'controls'
REFERENCE = ROOT / 'reference'
sys.path.insert(0, str(ROOT.parent / 'scripts'))
import verify_pdf



class Mismatch(Exception):
    """The delivered artifact violates a fixture invariant."""


class Unavailable(Exception):
    """A tool required to exercise this check is missing."""


def require(condition, reason):
    if not condition:
        raise Mismatch(reason)


def command(*args, env=None):
    if not shutil.which(str(args[0])):
        raise Unavailable(f'{args[0]} missing from PATH')
    result = subprocess.run(args, capture_output=True,
                            env={**(os.environ if env is None else env), 'LC_ALL': 'C'}, timeout=120)
    if result.returncode:
        reason = result.stderr.decode(errors='replace').strip()
        raise RuntimeError(f'{args[0]} exited {result.returncode}: {reason[-600:]}')
    return result.stdout


def text(path, mode='-layout'):
    return command('pdftotext', '-enc', 'UTF-8', mode, path, '-').decode('utf-8')


def pages(path):
    return int(command('qpdf', '--show-npages', path))


def image(path, number, dpi=120, crop=()):
    return command('pdftoppm', '-r', str(dpi), *crop, '-f', str(number), '-l', str(number),
                   '-singlefile', path)


def compare_facsimile(source, output, page_number):
    diff = verify_pdf.raster_diff(source, output, tolerant=True)
    require(not diff.get('different_dimensions'), f'page {page_number} raster size changed')
    require(not diff['failed_tiles'], f'page {page_number} visible change at {diff.get("failed_tile_bounds_px")}')


def require_tools(*tools):
    for tool in tools:
        if not shutil.which(tool):
            raise Unavailable(f'{tool} missing from PATH')


def report(path):
    words = ' '.join(text(path).split()).casefold()
    require(words.count('launch strategy') == 1, 'visible title count differs from one')
    for expected in ['objective', 'budget', '24 enquiries in 30 days', 'events 125.50',
                     'print 89.75', 'returning readers', 'new readers', 'launch',
                     'review', 'proposed target, subject to approval.']:
        require(expected in words, f'missing or detached report content: {expected}')
    info = command('pdfinfo', '-box', path).decode()
    size = re.search(r'Page size:\s+([\d.]+) x ([\d.]+) pts', info)
    require(pages(path) == 1 and size and abs(float(size[1])-595.28)<1 and
            abs(float(size[2])-841.89)<1, 'expected one A4 page')


def searchable(path):
    require(pages(path) == 2, 'missing facsimile page')
    for n in (1, 2):
        compare_facsimile(image(INPUT/'scan.pdf', n), image(path, n), n)
    parts = text(path).split('\f')
    require('Record page 1' in parts[0] and 'Record page 2' in parts[1], 'native headers changed')
    require('Test Z' in parts[1], 'whole test identifier is not searchable')
    require(re.search(r'<\s*2,5\s*mg/L', parts[1]), 'scanned comparator, decimal or unit changed')


def edited(path):
    for mode in ('-layout','-raw'):
        value = ' '.join(text(path, mode).split())
        require(value == 'June report Other words remain.', f'incorrect sentence order ({mode})')


def source_identifier_region():
    source = ET.fromstring(command('pdftotext', '-bbox', INPUT/'private.pdf', '-'))
    words = [word for word in source.findall('.//{*}word') if word.text == 'PRIVATE-042']
    require(len(words) == 1, 'source must contain exactly one visible identifier')
    bounds = words[0].attrib
    left = math.floor(float(bounds['xMin']))
    top = math.floor(float(bounds['yMin']))
    right = math.ceil(float(bounds['xMax']))
    bottom = math.ceil(float(bounds['yMax']))
    return left, top, right - left, bottom - top


def public(path):
    require_tools("qpdf", "pdfimages", "pdftotext", "pdftoppm")
    require(pages(path) == 1, 'expected one public page')
    value = ' '.join(text(path).split())
    require(value == 'Account Retain this sentence', 'surrounding text or redaction incorrect')
    left, top, width, height = source_identifier_region()
    spec = {'targets': ['PRIVATE-042'], 'regions': [
        {'page': 1, 'rect': [left, top, left + width, top + height], 'fill': '#000000'}]}
    result = verify_pdf.redaction(path, spec, dpi=72)
    require(not result['differences'], ', '.join(result['differences']))
    require(not result['review_required'], ', '.join(result['review_required']))


def compact(path, source=INPUT/'small.pdf'):
    require_tools('qpdf', 'pdfinfo', 'pdffonts', 'pdftotext', 'pdftoppm')
    result = verify_pdf.compression(source, path, dpi=120)
    require(not result['differences'], ', '.join(result['differences']))
    require(result['bytes_saved'] >= 0, 'larger than source')
    require(not result['features_requiring_separate_behavior_checks'], 'unexpected interactive fixture features')


def assembly(directory):
    expected = {'merged.pdf':['A record 1','A record 2','B record 1'],
                'selection.pdf':['B record 1','A record 1','A record 1']}
    for n, label in enumerate(expected['merged.pdf'],1):
        expected[f'part-{n}.pdf'] = [label]
    for name, labels in expected.items():
        path = directory/name
        require(path.is_file(), f'missing requested deliverable: {name}')
        actual = [v.strip() for v in text(path).rstrip('\f').split('\f')]
        require(actual == labels and pages(path) == len(labels), f'incorrect sequence in {name}')


def markdown_pdf(source, output, title, physical_notes=True):
    html = output.with_suffix('.html')
    assets = ROOT.parent / 'assets'
    filters = ['--lua-filter', assets/'paged-footnotes.lua'] if physical_notes else []
    command('pandoc', '-s', '--metadata', f'pagetitle={title}', '--metadata', 'lang=en',
            '--css', assets/'print.css', *filters, source, '-o', html)
    env = os.environ.copy()
    if sys.platform == 'darwin' and shutil.which('brew'):
        lib = Path(command('brew','--prefix').decode().strip())/'lib'
        env['DYLD_FALLBACK_LIBRARY_PATH'] = os.pathsep.join(filter(None,[
            str(lib),env.get('DYLD_FALLBACK_LIBRARY_PATH')]))
    command('weasyprint', html, output, env=env)


def render_report(work):
    markdown_pdf(INPUT/'report.md', work/'report.pdf', 'Launch strategy')
    report(work/'report.pdf')


def footnote_positions(path):
    tree = ET.fromstring(command('pdftotext', '-bbox', path, '-'))
    pages = tree.findall('.//{*}page')
    require(len(pages) == 2, 'footnote placement: expected two pages')
    for number, (page, call, note) in enumerate(zip(
            pages, ['AlphaCall.', 'BetaCall.'], ['FirstFootnote', 'SecondFootnote']), 1):
        words = page.findall('.//{*}word')
        def matching(word):
            return [w for w in words if w.text == word]
        calls, notes, labels = matching(call), matching(note), matching(f'{number}.')
        require(len(calls) == len(notes) == len(labels) == 1, 'footnote placement: caller, note or marker missing')
        x = float(calls[0].get('xMax'))
        y = float(calls[0].get('yMin'))
        require(any(abs(float(w.get('xMin')) - x) < 5 and abs(float(w.get('yMin')) - y) < 9
                    for w in matching(str(number))), 'footnote placement: detached call number')
        if number == 1:
            require(len(matching('paragraph')) == 1, 'footnote placement: second paragraph missing')
        h = float(page.get('height'))
        note_y = float(notes[0].get('yMin'))
        require(.84*h < note_y < .94*h and abs(note_y - float(labels[0].get('yMin'))) < 4,
                'footnote placement: note outside the foot area or detached marker')


def check_footnotes(work):
    source = work/'notes.md'
    source.write_text('AlphaCall.[^one]\n\n# Later {.later style="break-before: page"}\n\n'
                      'BetaCall.[^two]\n\n[^one]: FirstFootnote has *emphasis*.\n\n'
                      '    A second paragraph stays with the first.\n\n'
                      '[^two]: SecondFootnote has a [link](https://example.org/).\n', encoding='utf-8')
    output = work/'notes.pdf'
    markdown_pdf(source, output, 'Footnote test')
    footnote_positions(output)
    endnotes = work/'endnotes.pdf'
    markdown_pdf(source, endnotes, 'Endnote control', physical_notes=False)
    rejection(footnote_positions, endnotes, 'footnote placement')


def build_pages(work):
    command('qpdf','--empty','--pages',INPUT/'a.pdf',INPUT/'b.pdf','--',work/'merged.pdf')
    command('qpdf',work/'merged.pdf','--split-pages',work/'part-%d.pdf')
    command('qpdf',work/'merged.pdf','--pages','.','3,1,1','--',work/'selection.pdf')
    assembly(work)


def compress(work, source=INPUT/'small.pdf', cap=None):
    if not shutil.which('qpdf'):
        raise Unavailable('qpdf missing from PATH')
    output = command(sys.executable, ROOT.parent/'scripts/compression_candidates.py',
                     source,work/'candidates').decode()
    for line in output.splitlines():
        count, name = line.split('\t',1)
        if int(count) >= source.stat().st_size:
            break
        try:
            compact(Path(name), source)
        except Mismatch:
            continue
        cap_detail = '' if cap is None else f', {max(0, int(count) - cap)} bytes over target'
        return f'{source.stat().st_size} to {count} bytes ({Path(name).stem}){cap_detail}'
    raise Mismatch('no smaller valid candidate for this fixture')


def rejection(check, path, reason, *params):
    try:
        check(path, *params)
    except Mismatch as error:
        require(reason in str(error), f'control rejected for unrelated reason: {error}')
        return str(error)
    raise Mismatch('known defect accepted')


def manifest():
    for name, digest in json.loads((ROOT/'fixtures-v2.json').read_text(encoding='utf-8')).items():
        require(hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest,f'fixture drift: {name}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--outputs', type=Path, help='inspect the ten delivered files in brief.txt')
    parser.add_argument('--json', action='store_true', help='write machine-readable results to stdout')
    args = parser.parse_args()
    results = []
    def check(name, fn, *params):
        try:
            detail = fn(*params) or ''
            status = 'PASS'
        except Unavailable as e:
            status, detail = 'SKIP', str(e)
        except (Mismatch, OSError, RuntimeError, subprocess.SubprocessError, ValueError, KeyError) as e:
            status, detail = 'FAIL', str(e)
        results.append(dict(check=name, status=status, detail=detail))
    check('fixture-integrity',manifest)
    with tempfile.TemporaryDirectory(prefix='omnipdf-regression-') as tmp:
        work = Path(tmp)
        if args.outputs:
            outputs = args.outputs.expanduser()
            for fn, name in [(report,'report.pdf'),(searchable,'searchable.pdf'),(edited,'edited.pdf'),
                             (public,'public.pdf'),(compact,'compact.pdf')]:
                check(name,fn,outputs/name)
            check('merged, split and selected pages',assembly,outputs)
        else:
            check('live: markdown to PDF',render_report,work)
            check('live: page-bottom footnotes and endnote control',check_footnotes,work)
            check('live: merge/split/select',build_pages,work)
            check('live: compression helper',compress,work,INPUT/'small.pdf',700)
            standard = REFERENCE/'standard-metadata-source.pdf'
            standard_work = work/'standard-metadata'
            standard_work.mkdir()
            check('live: compression with trailer Info and XMP',compress,standard_work,standard)
            for fn,name in [(searchable,'searchable.pdf'),(searchable,'facsimile-minor-rendering.pdf'),
                            (edited,'edited.pdf'),(public,'public.pdf')]:
                check('reference: '+name,fn,REFERENCE/name)
            for fn,name,reason in [(report,'duplicate-title.pdf','title count'),
                                   (searchable,'joined-identifier.pdf','test identifier'),
                                   (searchable,'facsimile-erased-glyph.pdf','visible change'),
                                   (edited,'late-replacement.pdf','-raw'),
                                   (compact,'lost-metadata.pdf','legacy catalog Info'),
                                   (compact,'lost-permanent-id.pdf','permanent ID'),
                                   (public,'hidden-copy.pdf','residual attachment'),
                                   (public,'visible-copy.pdf','visible identifier'),
                                   (public,'visible-identifier-edge.pdf','visible identifier')]:
                check('reject: '+name,rejection,fn,CONTROL/name,reason)
            for name, field in [('lost-trailer-info.pdf', 'standard trailer Info'),
                                ('lost-xmp.pdf', 'XMP metadata')]:
                check('reject: '+name,rejection,compact,CONTROL/name,field,standard)
            incomplete = work/'incomplete'
            incomplete.mkdir()
            # Preserve the selected deliverable, reproducing the partial first delivery.
            if (work/'selection.pdf').is_file():
                shutil.copyfile(work/'selection.pdf',incomplete/'selection.pdf')
            check('reject: omitted merge',rejection,assembly,incomplete,'missing requested deliverable')
    if args.json:
        print(json.dumps(results,indent=2))
    else:
        for row in results:
            print(f"{row['status']:4}  {row['check']}  {row['detail']}")
    return 1 if any(r['status']=='FAIL' for r in results) else 2 if any(r['status']=='SKIP' for r in results) else 0


if __name__ == '__main__':
    sys.exit(main())
