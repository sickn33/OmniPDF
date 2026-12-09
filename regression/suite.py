"""Run OmniPDF's local regression groups with one result schema and exit status."""

if not __debug__:
    raise SystemExit("Run regressions without -O or PYTHONOPTIMIZE so all checks execute.")

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
# Each command stays independently usable. Empty option tuples mean no overrides are needed.
GROUPS = {
    'smoke': ('smoke.py', ()),
    'doctor': ('doctor.py', ()),
    'qpdf-smoke': ('qpdf_smoke.py', ()),
    'typst-smoke': ('typst_smoke.py', ()),
    'typeset-profiles': ('typeset_profiles.py', ()),
    'authoring-integrity': ('authoring_integrity.py', ()),
    'table-fidelity': ('table_fidelity.py', ()),
    'native-publication': ('native_publication.py', ()),
    'table-exports': ('export_tables.py', ()),
    'branded-authoring': ('branded_authoring.py', ()),
    'authoring-extensions': ('authoring_extensions.py', ()),
    'long-documents': ('long_documents.py', ('tex',)),
    'delivery': ('delivery.py', ()),
    'general': ('run.py', ('outputs',)),
    'incremental': ('incremental.py', ()),
    'specialist': ('specialist/run.py', ('python', 'qpdf', 'pdfsig', 'pdftoppm', 'pdftotext', 'node', 'openssl',
                                         'pyhanko', 'pyhanko_path', 'validator', 'validator_adapter',
                                         'chrome', 'node_path')),
    'live': ('live.py', ('pdftotext', 'opendataloader', 'tex')),
    'inventory': ('inventory.py', ()),
    'tagged': ('tagged.py', ()),
    'stamps': ('stamps.py', ('python',)),
    'verifiers': ('verifiers.py', ()),
    'publication': ('publication.py', ('python', 'validator', 'validator_adapter')),
    'operations': ('operations.py', ('python', 'node_path', 'chrome')),
    'layout': ('layout.py', ()),
}


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--group', action='append', choices=GROUPS, help='select a group; repeat for several')
    parser.add_argument('--jobs', type=int, help='maximum concurrent groups (default: up to 4)')
    parser.add_argument('--json', action='store_true', help='emit {counts, results}')
    parser.add_argument('--outputs', type=Path, help='inspect general benchmark outputs; defaults to general group')
    parser.add_argument('--python', help='Python with optional PDF libraries; default: this interpreter')
    parser.add_argument('--pyhanko', help='Python with pyHanko')
    parser.add_argument('--pyhanko-path', help='pyHanko module directory')
    parser.add_argument('--validator', help='veraPDF executable or explicitly selected adapter')
    parser.add_argument('--validator-adapter', action='store_true', help='validator accepts PROFILE PDF')
    parser.add_argument('--node-path', help='Node module directory containing Playwright')
    parser.add_argument('--chrome', help='Chrome or Chromium executable')
    for exe in ('qpdf', 'pdfsig', 'pdftoppm', 'pdftotext', 'node', 'openssl', 'opendataloader', 'tex'):
        parser.add_argument('--' + exe, help=f'{exe} executable override in supporting groups')
    args = parser.parse_args()
    if args.jobs is not None and args.jobs < 1:
        parser.error('--jobs must be at least 1')
    if args.outputs and args.group and 'general' not in args.group:
        parser.error('--outputs requires the general group')
    return args


def exit_code(statuses):
    if 'fail' in statuses:
        return 1
    return 2 if 'skip' in statuses else 0


def run_group(group, args):
    relative, options = GROUPS[group]
    # These groups run a PDF helper with the selected inspection runtime.
    uses_pdf_libraries = group in ('smoke', 'qpdf-smoke', 'typst-smoke', 'typeset-profiles', 'authoring-integrity', 'branded-authoring', 'authoring-extensions',
                                   'table-fidelity', 'native-publication', 'table-exports',
                                   'tagged', 'inventory', 'layout', 'live', 'long-documents', 'delivery')
    python = args.python if uses_pdf_libraries and args.python else sys.executable
    command = [python, str(ROOT / relative), '--json']
    for name in options:
        value = getattr(args, name)
        if value is not None and value is not False:
            command.append('--' + name.replace('_', '-'))
            if value is not True:
                command.append(str(value))
    try:
        completed = subprocess.run(command, capture_output=True, encoding='utf-8', errors='replace',
                                   env={**os.environ, 'PYTHONIOENCODING': 'utf-8'}, timeout=600)
        raw_rows = json.loads(completed.stdout)
        if not isinstance(raw_rows, list) or not raw_rows:
            raise ValueError('runner returned no check records')
        rows = []
        for raw in raw_rows:
            name = raw.get('name') or raw.get('check')
            status = raw['status'].lower()
            if not isinstance(name, str) or status not in ('pass', 'fail', 'skip'):
                raise ValueError(f'invalid check record: {raw!r}')
            rows.append(dict(group=group, name=name, status=status, detail=str(raw.get('detail', ''))))
        if completed.returncode != exit_code([row['status'] for row in rows]):
            raise ValueError(f'exit status {completed.returncode} disagrees with reported checks')
        return rows
    except (OSError, ValueError, TypeError, KeyError, AttributeError, subprocess.SubprocessError) as error:
        detail = str(error)
        if isinstance(error, json.JSONDecodeError):
            detail += ': ' + (completed.stderr or completed.stdout)[-1400:].strip()
        return [dict(group=group, name='runner', status='fail', detail=detail)]


def git_metadata():
    try:
        commit = subprocess.check_output(['git', 'rev-parse', '--verify', 'HEAD'], cwd=ROOT,
                                         stderr=subprocess.DEVNULL, text=True).strip()
        status = subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT,
                                         stderr=subprocess.DEVNULL, text=True)
    except (OSError, subprocess.CalledProcessError):
        return {}
    return dict(git_commit=commit, git_dirty=bool(status))


def main():
    args = arguments()
    selected = args.group or (['general'] if args.outputs else list(GROUPS))
    groups = list(dict.fromkeys(selected))
    jobs = args.jobs or (min(4, os.cpu_count() or 1) if len(groups) > 1 else 1)
    metadata = git_metadata() if args.json else {}
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        rows = [row for batch in pool.map(partial(run_group, args=args), groups) for row in batch]
    totals = Counter(row['status'] for row in rows)
    counts = {key: totals[key] for key in ('pass', 'fail', 'skip')}
    counts['total'] = len(rows)
    if args.json:
        print(json.dumps(dict(counts=counts, results=rows, **metadata), indent=2))
    else:
        for row in rows:
            print(f"{row['status'].upper():4} {row['group']}/{row['name']}  {row['detail']}")
        print(f"{counts['pass']} passed, {counts['fail']} failed, {counts['skip']} skipped")
    return exit_code(totals)


if __name__ == '__main__':
    sys.exit(main())
