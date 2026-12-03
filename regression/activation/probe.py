"""Opt-in model-based skill discovery probes; no explicit skill invocation."""
import argparse
import concurrent.futures
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
SKILL = HERE.parents[1]
READ_SCRIPT = re.compile(
    r'(?:\bcat\b|\bsed\b|\bhead\b|\bGet-Content\b|read_text\(|\bread_file\b).*?omnipdf[/\\]SKILL\.md',
    re.S | re.I,
)


def focused_config(keep=None):
    # Disable unrelated skill names for these processes only.
    if keep is None:
        keep = {'omnipdf', 'docx', 'pdf2md', 'pdf-conversion-router', 'scientific-paper-pdf',
                'imagegen', 'spreadsheet'}
    names = set()
    for folder in (Path.home()/'.codex/skills', Path.home()/'.agents/skills',
                   Path.home()/'.codex/plugins/cache'):
        for file in folder.rglob('SKILL.md'):
            try:
                content = file.read_text(encoding='utf-8', errors='replace').split('---', 2)
            except OSError:
                continue
            if len(content) != 3:
                continue
            match = re.search(r'^name:\s*(.+?)\s*$', content[1], re.M)
            if match:
                names.add(match[1].strip().strip('"\''))
    selectors = ['{name=' + json.dumps(name) + ',enabled=false}' for name in sorted(names - keep)]
    return ['-c', 'skills.config=[' + ','.join(selectors) + ']', '-c', 'skills.max_context_tokens=10000']


def evaluate(case, directory, options, timeout):
    cmd = ['codex', 'exec', '--ephemeral', '--ignore-user-config', '--skip-git-repo-check',
           '--json', '-m', 'gpt-6.2-sol', '-c', 'model_reasoning_effort="medium"',
           '-s', 'read-only', '-C', str(directory), *options, case['prompt']]
    try:
        process = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
        events = [json.loads(line) for line in process.stdout.splitlines() if line.strip()]
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        return {'id': case['id'], 'status': 'unavailable', 'reason': type(error).__name__}
    items = [e['item'] for e in events if 'item' in e]
    finished = any(e.get('type') == 'turn.completed' for e in events)
    if process.returncode or not finished or not any(i.get('type') == 'agent_message' for i in items):
        return {'id': case['id'], 'status': 'unavailable', 'reason': 'Codex did not complete'}
    read = any(READ_SCRIPT.search(i.get('command', '')) for i in items if i.get('exit_code') == 0)
    truncated = any('skills context budget' in i.get('message', '').lower() for i in items)
    return {'id': case['id'], 'expected_selection': case['use_skill'], 'observed_skill_read': read,
            'catalog_truncated': truncated, 'status': 'pass' if read == case['use_skill'] else 'fail'}


def evaluate_opencode(case, directory, timeout):
    cmd = ['opencode', 'run', '--model', 'opencode/deepseek-v4.1-flash-free',
           '--format', 'json', '--archived', '--standalone', case['prompt']]
    try:
        process = subprocess.run(cmd, cwd=directory, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
        events = [json.loads(line) for line in process.stdout.splitlines() if line.startswith('{')]
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        return {'id': case['id'], 'status': 'unavailable', 'reason': type(error).__name__}
    if process.returncode or not any(e.get('type') == 'text' for e in events):
        return {'id': case['id'], 'status': 'unavailable', 'reason': 'OpenCode did not complete'}
    controls = []
    for event in events:
        if event.get('type') != 'tool_use':
            continue
        part = event['part']
        state = part.get('state', {})
        if state.get('status') != 'completed':
            continue
        args = state.get('input', {})
        if part.get('tool') == 'skill' and (args.get('id') or args.get('name')) == 'omnipdf':
            controls.append('skill(omnipdf)')
        if part.get('tool') == 'read' and str(args.get('path', '')).endswith('/omnipdf/SKILL.md'):
            controls.append('read(omnipdf/SKILL.md)')
    read = bool(controls)
    return {'id': case['id'], 'expected_selection': case['use_skill'], 'observed_skill_read': read,
            'evidence': sorted(set(controls)), 'status': 'pass' if read == case['use_skill'] else 'fail'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', choices=('codex', 'opencode'), default='codex')
    parser.add_argument('--catalog', choices=('installed', 'focused'), default='installed')
    parser.add_argument('--case', action='append', help='run only the named case (repeatable)')
    parser.add_argument('--jobs', type=int, default=1)
    parser.add_argument('--timeout', type=int, default=180)
    args = parser.parse_args()
    cases = json.loads((HERE/'cases.json').read_text(encoding='utf-8'))
    if args.jobs < 1 or args.timeout < 1:
        parser.error('jobs and timeout must be positive')
    if args.host == 'opencode' and args.catalog != 'installed':
        parser.error('OpenCode currently supports only the installed catalog')
    if args.case:
        if set(args.case) - {case['id'] for case in cases}:
            parser.error('unknown case ID')
        cases = [case for case in cases if case['id'] in args.case]
    options = focused_config() if args.catalog == 'focused' else []
    with tempfile.TemporaryDirectory(prefix='omnipdf-routing-') as tmp:
        directory = Path(tmp)
        local = directory/'.agents/skills/omnipdf'
        local.mkdir(parents=True)
        for name in ['SKILL.md','references','scripts','assets','agents']:
            source = SKILL/name
            if source.is_dir():
                shutil.copytree(source, local/name, ignore=shutil.ignore_patterns('__pycache__'))
            else:
                shutil.copyfile(source,local/name)
        shutil.copyfile(HERE.parent/'inputs/a.pdf', directory/'issue.pdf')
        if args.host == 'opencode':
            config = {'plugin': [], 'mcp': {}, 'permission': {
                name: 'deny' for name in ('edit', 'bash', 'external_directory', 'webfetch', 'websearch', 'task')}}
            (directory/'opencode.json').write_text(json.dumps(config), encoding='utf-8')
            def inspect(case):
                return evaluate_opencode(case, directory, args.timeout)
        else:
            def inspect(case):
                return evaluate(case, directory, options, args.timeout)
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
            rows = list(pool.map(inspect, cases))
    print(json.dumps({'host': args.host, 'catalog': args.catalog, 'cases': rows}, indent=2))
    if any(row['status']=='unavailable' for row in rows):
        return 2
    return int(any(row['status']=='fail' for row in rows))


if __name__ == '__main__':
    raise SystemExit(main())
