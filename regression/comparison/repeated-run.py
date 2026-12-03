"""Freeze and run the fixed 30-session repeated artifact benchmark."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import itertools
import json
from pathlib import Path
import platform
import random
import subprocess
import sys

import PIL
import pymupdf

import repeated
from run import focused_config, run, sha, skill_manifest, snapshot_skill

HERE = Path(__file__).resolve().parent
PROTOCOL = HERE / 'repeated-protocol.json'
CODE = ('repeated-run.py', 'repeated.py', 'run.py', 'publication.py', '../activation/probe.py')
SCORERS = {'multilingual-ocr': repeated.scan_checks, 'mixed-redaction': repeated.redaction_checks}


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def version(*command):
    result = subprocess.run(command, check=True, capture_output=True, text=True)
    return (result.stdout or result.stderr).splitlines()[0]


def tree_hash(root):
    manifest = json.dumps(skill_manifest(root), sort_keys=True).encode()
    return hashlib.sha256(manifest).hexdigest()


def code_hashes():
    return {name: sha(HERE / name) for name in CODE}


def prepare(arguments, protocol):
    work = arguments.work
    if sha(arguments.font) != protocol['font_sha256']:
        raise SystemExit('Fixture font hash does not match the protocol')
    work.mkdir()
    fixtures = work / 'fixtures'
    fixtures.mkdir()
    repeated.scan_fixture(fixtures / repeated.SCAN, arguments.font)
    repeated.redaction_fixture(fixtures / repeated.INCIDENT, arguments.font)
    controls = repeated.control_results(fixtures, arguments.font)
    if any(all(control['checks'].values()) != control['expected_pass'] for control in controls.values()):
        raise SystemExit('A control verdict did not match the protocol')
    names = [name for name in protocol['conditions'] if name != 'baseline']
    sources = [arguments.omnipdf, arguments.router, arguments.anthropic_pdf, arguments.pdf2md]
    skills = work / 'skills'
    skills.mkdir()
    fingerprints = {}
    for name, source in zip(names, sources, strict=True):
        target = snapshot_skill(source, skills / name)
        fingerprints[name] = {'skill_sha256': sha(target / 'SKILL.md'), 'tree_sha256': tree_hash(target)}
    jobsets = []
    randomizer = random.Random(protocol['schedule_seed'])
    for trial in range(1, protocol['trials_per_cell'] + 1):
        block = [(trial, condition, case) for case, condition in itertools.product(
            protocol['cases'], protocol['conditions'])]
        randomizer.shuffle(block)
        jobsets.extend(block)
    manifest = {
        'prepared_at_utc': datetime.now(timezone.utc).isoformat(),
        'protocol_sha256': sha(PROTOCOL),
        'code_sha256': code_hashes(),
        'inputs_sha256': {filename: sha(fixtures / filename) for filename in (repeated.SCAN, repeated.INCIDENT)},
        'skill_fingerprints': fingerprints,
        'environment': {'platform': f'{platform.system()} {platform.machine()}',
                        'python': platform.python_version(),
                        'pymupdf': pymupdf.__version__,
                        'pillow': PIL.__version__,
                        'codex': version('codex', '--version'),
                        'poppler': version('pdftotext', '-v'),
                        'tesseract': version('tesseract', '--version'),
                        'ocrmypdf': version('ocrmypdf', '--version'),
                        'qpdf': version('qpdf', '--version')},
        'verifier_controls': controls,
        'schedule': jobsets,
    }
    write_json(work / 'frozen.json', manifest)


def run_trials(work, protocol):
    manifest_file = work / 'frozen.json'
    frozen = json.loads(manifest_file.read_text(encoding='utf-8'))
    manifest_sha256 = sha(manifest_file)
    fixtures = work / 'fixtures'
    if frozen['protocol_sha256'] != sha(PROTOCOL) or frozen['code_sha256'] != code_hashes():
        raise SystemExit('Protocol or verifier code changed after preparation')
    if any(sha(fixtures / name) != digest for name, digest in frozen['inputs_sha256'].items()):
        raise SystemExit('Fixture changed after preparation')
    skills = {name: work / 'skills' / name for name in frozen['skill_fingerprints']}
    if any(tree_hash(skills[name]) != digests['tree_sha256']
           for name, digests in frozen['skill_fingerprints'].items()):
        raise SystemExit('Skill snapshot changed after preparation')
    evidence = work / 'evidence'
    evidence.mkdir()
    options = focused_config(set())

    def execute(entry):
        trial, condition, case = entry
        trial_dir = evidence / str(trial)
        row = run((condition, case, protocol['cases'][case]), fixtures, frozen['inputs_sha256'],
                  skills, options, protocol['timeout_seconds'], trial_dir,
                  scorer=SCORERS[case], retain_events=True)
        row['trial'] = trial
        write_json(trial_dir / condition / case / 'score.json', row)
        print(trial, condition, case, row['status'], file=sys.stderr, flush=True)
        return row

    with ThreadPoolExecutor(max_workers=protocol['concurrency']) as pool:
        rows = list(pool.map(execute, frozen['schedule']))
    summary = {}
    for condition in protocol['conditions']:
        summary[condition] = {}
        for case in protocol['cases']:
            group = [row for row in rows if row['condition'] == condition and row['case'] == case]
            summary[condition][case] = {
                'trials': len(group),
                'statuses': dict(Counter(row['status'] for row in group)),
                'observed_selected_skill_reads': sum(condition in row.get('skill_reads', []) for row in group),
                'failed_checks': dict(Counter(check for row in group
                                              for check, ok in row.get('checks', {}).items() if not ok)),
            }
    write_json(work / 'results.json', {'frozen_manifest_sha256': manifest_sha256,
                                       'frozen': frozen,
                                       'model': protocol['model'],
                                       'reasoning_effort': protocol['reasoning_effort'],
                                       'aggregate': summary,
                                       'trials': rows})
    return 2 if any(row['status'] in {'contaminated', 'unavailable'} for row in rows) else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='mode', required=True)
    preparation = modes.add_parser('prepare')
    preparation.add_argument('work', type=Path)
    for name in ('font', 'omnipdf', 'router', 'anthropic-pdf', 'pdf2md'):
        preparation.add_argument(f'--{name}', required=True, type=Path)
    trials = modes.add_parser('run')
    trials.add_argument('work', type=Path)
    args = parser.parse_args()
    protocol = json.loads(PROTOCOL.read_text(encoding='utf-8'))
    if args.mode == 'prepare':
        prepare(args, protocol)
        return 0
    return run_trials(args.work, protocol)


if __name__ == '__main__':
    raise SystemExit(main())
