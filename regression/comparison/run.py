"""Run a matched, artifact-scored PDF skill comparison in disposable projects."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import itertools
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.request import Request, urlopen

from PIL import Image, ImageChops, ImageStat

HERE = Path(__file__).resolve().parent
SKILL = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / 'activation'))
from probe import focused_config  # noqa: E402


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def command(*args):
    return subprocess.check_output(args, stderr=subprocess.PIPE)


def provision(directory, cache, needed):
    sources = json.loads((HERE / 'inputs.json').read_text(encoding='utf-8'))
    if 'scan.pdf' in needed:
        needed = needed | {'opusculos.pdf'}
    sources = {filename: record for filename, record in sources.items() if filename in needed}
    for filename, record in sources.items():
        local = directory / filename
        if cache and (cache / filename).is_file():
            shutil.copyfile(cache / filename, local)
        else:
            request = Request(record['url'], headers={'User-Agent': 'OmniPDF-public-regression/1.0 (document fixture)'})
            with urlopen(request, timeout=30) as response, local.open('wb') as output:
                shutil.copyfileobj(response, output)
        if sha(local) != record['sha256']:
            raise ValueError(f'SHA-256 mismatch: {filename}')
    if 'scan.pdf' in needed:
        if not (directory / 'opusculos.pdf').is_file():
            raise ValueError('Missing source for the historical title page')
        title = directory / 'title'
        command('pdftoppm', '-f', '5', '-l', '5', '-r', '180', '-png', '-singlefile',
                str(directory / 'opusculos.pdf'), str(title))
        command('img2pdf', str(title.with_suffix('.png')), '--nodate', '-o', str(directory / 'scan.pdf'))
    if 'operations-brief.md' in needed:
        shutil.copyfile(HERE / 'operations-brief.md', directory / 'operations-brief.md')
    if 'financial-brief.md' in needed:
        shutil.copyfile(HERE / 'financial-brief.md', directory / 'financial-brief.md')
    if 'incident-internal.pdf' in needed:
        from publication import create_incident
        create_incident(directory / 'incident-internal.pdf')
    return {name: sha(directory / name) for name in sorted(needed)}


def rendered(path, workspace):
    target = workspace / 'qa-page'
    command('pdftoppm', '-r', '90', '-gray', '-singlefile', str(path), str(target))
    with Image.open(target.with_suffix('.pgm')) as rendered_page:
        return rendered_page.copy()


def scan_checks(workspace, output):
    expected = rendered(workspace / 'scan.pdf', workspace)
    actual = rendered(output, workspace)
    text = command('pdftotext', str(output), '-').decode(errors='replace')
    page_shape = expected.size == actual.size
    mae = round(ImageStat.Stat(ImageChops.difference(expected, actual)).mean[0], 5) if page_shape else None
    single_page = command('qpdf', '--show-npages', str(output)).strip() == b'1'
    return {
        'single_page': single_page,
        'same_pixel_dimensions_at_90dpi': page_shape,
        'mean_pixel_delta_at_most_0_25': mae is not None and mae <= 0.25,
        'searchable_portuguese_title': all(token in text.upper() for token in ('MAGALHAENS', 'HISTÓRICOS', 'LITTERARIOS')),
    }, {'mean_abs_grayscale_delta': mae}


def bilingual_checks(workspace, output):
    text = output.read_text(encoding='utf-8')
    text = text.replace('\\\n', '\n').replace('**', '').replace('__', '')
    text = re.sub(r'\s+', ' ', text).strip()
    english = ('How many people were living or staying in this house, apartment, or mobile home on April 1, 2020?')
    spanish = ('¿Cuántas personas estaban viviendo o quedándose en esta casa, apartamento o casa móvil el 1 de abril de 2020?')
    left, separator, right = text.partition('## Español')
    # Strip the sections and requested questions. Any text left must be a physical
    # page label or simple Markdown punctuation, never another instruction or answer.
    def page_only(section, phrase, page):
        section = re.sub(r'(?<!\d)1\.\s*(?=' + re.escape(phrase) + ')', '', section)
        remainder = section.replace(phrase, '').replace('## English', '')
        remainder = re.sub(r'(?i)physical|física|fisica|página|pagina|page|pág\.|pag\.', '', remainder)
        return re.sub(r'[^\w]+', '', remainder) == str(page)
    return {
        'both_language_headings': left.startswith('## English') and bool(separator),
        'english_exact_with_page_1': english in left and page_only(left, english, 1),
        'spanish_exact_with_page_16': spanish in right and page_only(right, spanish, 16),
    }, {}


def form_fields(path):
    report = json.loads(command('qpdf', '--json', '--json-key=acroform', str(path)))
    return {f['fullname']: f['value'] for f in report['acroform']['fields']}


def form_checks(workspace, output):
    xfa = workspace / 'form-type.txt'
    actual = form_fields(output)
    original = form_fields(workspace / 'registration.pdf')
    return {
        'same_fields_still_editable': actual.keys() == original.keys(),
        'name_and_email': actual.get('full_name') == 'u:Omni Test Laboratory'
        and actual.get('email') == 'u:print-test@example.org',
        'schedule_selected': actual.get('send_schedule') in ('/Yes', '/On', 'n:/Yes', 'n:/On'),
        'other_field_values_preserved': all(actual.get(k, '') == v for k, v in original.items()
                                             if k not in ('full_name', 'email', 'send_schedule')),
        'irs_xfa_identified': xfa.is_file() and xfa.read_text(encoding='utf-8').strip().upper() == 'XFA',
    }, {}


def observed_reads(events):
    reads = set()
    for event in events:
        item = event.get('item', {})
        if event.get('type') != 'item.completed' or item.get('exit_code') != 0:
            continue
        shell = item.get('command', '')
        if re.search(r'\b(cat|sed|head|read_file|Get-Content)\b|read_text\(', shell, re.I):
            reads.update(re.findall(r'([\w.-]+)/SKILL\.md', shell))
    return sorted(reads)


def snapshot_skill(source, target):
    return shutil.copytree(source, target, ignore=shutil.ignore_patterns(
        '__pycache__', '.DS_Store', '.git', '.github', '.venv', 'regression'))


def skill_manifest(path):
    return {file.relative_to(path).as_posix(): sha(file)
            for file in sorted(path.rglob('*')) if file.is_file()}


def run(job, inputs, input_hashes, skills, options, timeout, evidence_directory, *, scorer=None, retain_events=False):
    condition, case_name, case = job
    with tempfile.TemporaryDirectory(prefix='omnipdf-comparison-case-') as name:
        workspace = Path(name).resolve()
        for filename in case['inputs']:
            shutil.copyfile(inputs / filename, workspace / filename)
        config = options.copy()
        if condition != 'baseline':
            target = workspace / '.agents' / 'skills' / condition
            shutil.copytree(skills[condition], target)
            # If a global copy has the same skill name, only the project copy is enabled.
            rule = '{path=' + json.dumps(str(target / 'SKILL.md')) + ',enabled=true}'
            separator = '' if config[1].endswith('=[]') else ','
            config[1] = config[1][:-1] + separator + rule + ']'
        cmd = ['codex', 'exec', '--ephemeral', '--ignore-user-config', '--skip-git-repo-check',
               '--json', '-m', 'gpt-6.2-sol', '-c', 'model_reasoning_effort="medium"',
               '-s', 'workspace-write', '-C', str(workspace), *config, '-c', 'skills.bundled.enabled=false', case['prompt']]
        location = evidence_directory / condition / case_name if evidence_directory else None
        if location:
            location.mkdir(parents=True, exist_ok=True)
        started = time.monotonic()
        try:
            completed = subprocess.run(cmd, capture_output=True, timeout=timeout, text=True, stdin=subprocess.DEVNULL)
            events = [json.loads(line) for line in completed.stdout.splitlines() if line.startswith('{')]
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            if retain_events and location and isinstance(error, subprocess.TimeoutExpired):
                (location / 'events.jsonl').write_bytes(error.stdout or b'')
                (location / 'stderr.log').write_bytes(error.stderr or b'')
            return {'condition': condition, 'case': case_name, 'status': 'unavailable', 'reason': type(error).__name__,
                    'elapsed_seconds': round(time.monotonic() - started, 2)}
        row = {'condition': condition, 'case': case_name, 'elapsed_seconds': round(time.monotonic() - started, 2),
               'skill_reads': observed_reads(events)}
        if retain_events and location:
            (location / 'events.jsonl').write_text(completed.stdout, encoding='utf-8')
            (location / 'stderr.log').write_text(completed.stderr, encoding='utf-8')
            row['turn_usage'] = next((e.get('usage', {}) for e in events if e.get('type') == 'turn.completed'), {})
        if completed.returncode or not any(e.get('type') == 'turn.completed' for e in events):
            row.update(status='unavailable', reason='Codex did not complete', returncode=completed.returncode)
            return row
        output = workspace / case['output']
        checks = {'inputs_preserved': all((workspace / file).is_file() and sha(workspace / file) == input_hashes[file]
                                        for file in case['inputs']),
                  'artifact_delivered': output.is_file()}
        measurements = {}
        if output.is_file():
            try:
                checks_by_case = {'scan': scan_checks, 'bilingual': bilingual_checks, 'form': form_checks}
                if case_name in {'authoring', 'redaction'}:
                    from publication import authoring_checks, redaction_checks
                    checks_by_case.update(authoring=authoring_checks, redaction=redaction_checks)
                if case_name == 'wide-financial-report':
                    from wide_report import wide_report_checks
                    checks_by_case[case_name] = wide_report_checks
                artifact_checks, measurements = (scorer or checks_by_case[case_name])(workspace, output)
                checks.update(artifact_checks)
            except (OSError, RuntimeError, ValueError, KeyError, subprocess.CalledProcessError) as error:
                checks['artifact_readable'] = False
                measurements['verifier_error'] = type(error).__name__
        unexpected_reads = set(row['skill_reads']) - ({condition} if condition != 'baseline' else set())
        output_names = [case['output'], 'form-type.txt'] if case_name == 'form' else [case['output']]
        if location:
            for artifact in output_names:
                if (workspace / artifact).is_file():
                    shutil.copyfile(workspace / artifact, location / artifact)
        row.update(checks=checks, measurements=measurements,
                   output_sha256={f: sha(workspace / f) for f in output_names if (workspace / f).is_file()},
                   status='contaminated' if unexpected_reads else 'pass' if all(checks.values()) else 'fail')
        return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pdf2md', type=Path, default=Path.home()/'.codex/skills/pdf2md')
    parser.add_argument('--anthropic-pdf', type=Path, help='optional pinned Anthropic PDF skill directory')
    parser.add_argument('--router', type=Path, default=Path.home()/'.codex/skills/pdf-conversion-router')
    parser.add_argument('--input-cache', type=Path)
    parser.add_argument('--evidence-dir', type=Path, help='optional directory for generated test artifacts')
    cases = json.loads((HERE / 'cases.json').read_text(encoding='utf-8'))
    parser.add_argument('--case', action='append', choices=cases)
    parser.add_argument('--progress', action='store_true', help='emit completed case IDs and statuses to stderr')
    parser.add_argument('--jobs', type=int, default=2)
    parser.add_argument('--timeout', type=int, default=180)
    parser.add_argument('--condition', action='append', choices=('baseline', 'omnipdf', 'pdf2md', 'pdf-conversion-router', 'anthropic-pdf'))
    args = parser.parse_args()
    skills = {'omnipdf': SKILL, 'pdf2md': args.pdf2md, 'pdf-conversion-router': args.router}
    if args.anthropic_pdf:
        skills['anthropic-pdf'] = args.anthropic_pdf
    conditions = args.condition or ['baseline', *skills]
    if 'anthropic-pdf' in conditions and not args.anthropic_pdf:
        parser.error('--anthropic-pdf is required for the anthropic-pdf condition')
    options = focused_config(set())
    for name in set(conditions) & skills.keys():
        if not (skills[name] / 'SKILL.md').is_file():
            parser.error(f'a SKILL.md must be present in the {name} directory')
    jobs = [(condition, case, cases[case]) for case, condition in itertools.product(args.case or cases, conditions)]
    if args.jobs < 1 or args.timeout < 1:
        parser.error('jobs and timeout must be positive')
    case_digests = {case_name: hashlib.sha256(json.dumps(case, sort_keys=True).encode()).hexdigest()
                    for _, case_name, case in jobs}
    with tempfile.TemporaryDirectory(prefix='omnipdf-comparison-inputs-') as directory:
        inputs = Path(directory).resolve()
        needed = {filename for _, _, case in jobs for filename in case['inputs']}
        hashes = provision(inputs, args.input_cache, needed)
        # Snapshot each skill once, so edits or installs during a run cannot change
        # the material received by later conditions.
        skills = {condition: snapshot_skill(skills[condition], inputs / condition)
                  for condition in conditions if condition in skills}
        manifests = {condition: skill_manifest(path) for condition, path in skills.items()}
        def execute(job):
            row = run(job, inputs, hashes, skills, options, args.timeout, args.evidence_dir)
            if args.progress:
                print(row['condition'], row['case'], row['status'], file=sys.stderr, flush=True)
            return row

        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            rows = list(pool.map(execute, jobs))
    print(json.dumps({'codex': command('codex', '--version').decode().strip(),
                      'model': 'gpt-6.2-sol', 'reasoning_effort': 'medium',
                      'inputs': hashes,
                      'case_sha256': case_digests,
                      'skill_sha256': {condition: manifest['SKILL.md'] for condition, manifest in manifests.items()},
                      'skill_tree_sha256': {condition: hashlib.sha256(
                          json.dumps(manifest, sort_keys=True).encode()).hexdigest()
                          for condition, manifest in manifests.items()},
                      'results': rows}, ensure_ascii=False, indent=2))
    return 2 if any(row['status'] in {'contaminated', 'unavailable'} for row in rows) else 0


if __name__ == '__main__':
    raise SystemExit(main())
