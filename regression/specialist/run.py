#!/usr/bin/env python3
"""Offline specialist regression: exit 0 pass, 1 failure, 2 incomplete."""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent.parent / 'scripts'
FIXTURES = HERE / 'fixtures'

parser = argparse.ArgumentParser(description=__doc__)
for name, default in [('qpdf', os.environ.get('OMNIPDF_QPDF') or 'qpdf'), ('pdfsig', 'pdfsig'),
                      ('pdftoppm', 'pdftoppm'), ('pdftotext', 'pdftotext'), ('node', 'node'),
                      ('python', sys.executable), ('validator', 'verapdf')]:
    parser.add_argument('--' + name, default=default, help='executable path or name')
parser.add_argument('--pyhanko', help='Python executable with pyHanko installed (default: --python)')
parser.add_argument('--pyhanko-path', help='directory containing pyHanko Python modules')
parser.add_argument('--openssl', default='openssl', help='OpenSSL executable')
parser.add_argument('--validator-adapter', action='store_true',
                    help='use adapter interface: PROFILE PDF, prints Compliant: true/false')
parser.add_argument('--chrome', help='Chromium executable for the keyboard check')
parser.add_argument('--node-path', help='NODE_PATH containing Playwright')
parser.add_argument('--json', action='store_true')
args = parser.parse_args()
results = []


def run(cmd, env=None):
    return subprocess.run([str(x) for x in cmd], stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, encoding='utf-8', errors='replace',
                          env={**(os.environ if env is None else env), 'LC_ALL': 'C'}, timeout=60)


def present(executable):
    return bool(executable and (shutil.which(executable) or
                (Path(executable).is_file() and os.access(executable, os.X_OK))))


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def checked(cmd, good=True, contains=None, env=None):
    result = run(cmd, env)
    check((result.returncode == 0) == good,
          f'{cmd[0]} returned {result.returncode}: {result.stdout[-700:]}')
    if contains:
        check(contains in result.stdout, f'expected {contains!r}: {result.stdout[-700:]}')
    return result.stdout


def case(name, deps, fn):
    missing = [name for name, available in deps if not available]
    if missing:
        results.append(dict(name=name, status='skip', detail='missing ' + ', '.join(missing)))
        return
    try:
        detail = fn()
        results.append(dict(name=name, status='pass',
                            detail=detail or 'positive accepted and negative rejected'))
    except Exception as error:
        results.append(dict(name=name, status='fail', detail=str(error)))


def table_oracle(text):
    pages = text.split('\f')
    check(len(pages) >= 3, 'expected two pages')
    expected = [
        (pages[0], r'(?m)^ALPHA[^\S\r\n]+< 2,5[^\S\r\n]+mg/L[^\S\r\n]+0-4\s*$'),
        (pages[0], r'(?m)^BETA[^\S\r\n]+12,0[^\S\r\n]+%[^\S\r\n]+5-10[^\S\r\n]+H\s*$'),
        (pages[0], r'Method note: optical assay\.'),
        (pages[1], r'(?m)^BETA absolute[^\S\r\n]+0,012[^\S\r\n]+10\^9/L[^\S\r\n]+0,010-0,015\s*$'),
        (pages[1], r'(?m)^GAMMA[^\S\r\n]+mmol/L\s*$'),
        (pages[1], r'GAMMA: no result issued\.'),
    ]
    for page, pattern in expected:
        check(re.search(pattern, page) is not None, f'missing or changed table row/note: {pattern}')


def validator(profile, fixture, compliant):
    if args.validator_adapter:
        result = run([args.validator, profile, fixture])
        expected = 'Compliant: ' + str(compliant).lower()
        check((result.returncode == 0) == compliant and expected in result.stdout,
              f'validator adapter returned {result.returncode}: {result.stdout[-700:]}')
        return
    result = subprocess.run([args.validator, '--flavour', profile, '--format', 'xml', str(fixture)],
                            capture_output=True, timeout=60)
    # Some releases signal a completed noncompliant validation with exit code 1.
    allowed_codes = (0,) if compliant else (0, 1)
    check(result.returncode in allowed_codes,
          f'veraPDF execution failed ({result.returncode}): {result.stderr.decode("utf-8", errors="replace")[-700:]}')
    try:
        root = ET.fromstring(result.stdout)
    except ET.ParseError as error:
        raise AssertionError(f'not veraPDF XML: {error}') from error
    reports = [element for element in root.iter() if element.tag.split('}')[-1] == 'validationReport']
    check(len(reports) == 1, 'expected one veraPDF validationReport')
    report = reports[0]
    check(report.get('jobEndStatus', 'normal') == 'normal', 'veraPDF job did not finish normally')
    expected_profile = {'ua1': 'PDF/UA-1', '2b': 'PDF/A-2B'}[profile]
    check(expected_profile in report.get('profileName', '').upper(),
          f'unexpected validator profile: {report.get("profileName")}')
    check(reports[0].get('isCompliant') == str(compliant).lower(),
          f'unexpected validator compliance: {reports[0].attrib}')


with tempfile.TemporaryDirectory(prefix='omnipdf-specialist-') as tmp:
    temp = Path(tmp)
    env = os.environ.copy()
    qpdf_executable = shutil.which(args.qpdf)
    if qpdf_executable:
        args.qpdf = str(Path(qpdf_executable).absolute())
        env['OMNIPDF_QPDF'] = args.qpdf
    if args.node_path:
        env['NODE_PATH'] = args.node_path
    chrome = args.chrome or env.get('CHROME_PATH') or next((path for path in [
        shutil.which('google-chrome'), shutil.which('google-chrome-stable'),
        shutil.which('chromium'), shutil.which('chromium-browser'),
        '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
        '/Applications/Chromium.app/Contents/MacOS/Chromium'] if present(path)), None)
    if chrome:
        env['CHROME_PATH'] = chrome
    qpdf = [('qpdf', present(args.qpdf))]
    python = [('python', present(args.python))]
    pike = present(args.python) and run([args.python, '-c', 'import pikepdf']).returncode == 0

    def form():
        def fields(path):
            output = checked([args.qpdf, '--json', '--json-key=acroform', path])
            return json.loads(output)['acroform']['fields']

        original = fields(FIXTURES / 'form.pdf')
        names = {field['fullname']: field for field in original}
        check(names['Name']['value'] == 'u:Ada Riva' and names['Name']['defaultvalue'] == 'u:',
              'name value/default incorrect')
        check(names['Section']['value'] == 'u:S' and names['Section']['defaultvalue'] == 'u:N',
              'section value/default incorrect')
        check(not names['Name']['fieldflags'] & 1 and not names['Section']['fieldflags'] & 1,
              'fields read-only')
        radio = [field for field in original if field['fullname'] == 'Session']
        check(len(radio) == 2 and all(field['value'] == '/Evening' for field in radio),
              'radio parent value incorrect')
        check({field['annotation']['appearancestate'] for field in radio} == {'/Evening', '/Off'},
              'radio appearance states incorrect')
        source = FIXTURES / 'form.pdf'
        helper = [args.python, SCRIPTS / 'acroform.py']
        inventory = json.loads(checked(helper + ['inspect', source], env=env))
        # Reordering the field tree can change enumeration order across PDF libraries;
        # the logical inventory must survive, independent of physical widget order.
        reordered = temp / 'reordered-form.pdf'
        code = """import pikepdf as p, sys
with p.open(sys.argv[1]) as doc:
    fields = doc.Root.AcroForm.Fields
    doc.Root.AcroForm.Fields = p.Array(reversed(list(fields)))
    doc.save(sys.argv[2])
"""
        checked([args.python, '-c', code, source, reordered])
        reordered_inventory = json.loads(checked(helper + ['inspect', reordered], env=env))
        check(inventory == reordered_inventory, 'inventory depends on field enumeration order')
        source = reordered
        listed = {field['name']: field for field in inventory['fields']}
        check({'export': 'N', 'label': 'North'} in listed['Section']['options'],
              'inspection omitted the export/display pair')

        def render(path):
            result = subprocess.run([args.pdftoppm, '-r', '90', '-singlefile', str(path)],
                                    capture_output=True, timeout=30)
            check(result.returncode == 0 and result.stdout.startswith(b'P6'), 'page did not render')
            return result.stdout

        values_file = temp / 'values.json'
        previous_pixels = render(source)
        for key, value in [('Name', 'Edited title'), ('Section', 'N'), ('Session', 'Morning')]:
            values_file.write_text(json.dumps({key: value}))
            edited = temp / (key + '.pdf')
            checked(helper + ['fill', source, edited, '--values', values_file], env=env)
            pixels = render(edited)
            check(pixels != previous_pixels, f'{key} changed without an updated visible appearance')
            source, previous_pixels = edited, pixels
        visible = checked([args.pdftotext, '-enc', 'UTF-8', '-layout', source, '-'])
        check(all(value in visible for value in ('Edited title', 'North'))
              and all(value not in visible for value in ('Ada Riva', 'South')),
              'expected updated text and display label')
        edited_fields = fields(source)
        by_name = {f['fullname']: f for f in edited_fields}
        for key, value in [('Name', 'u:Edited title'), ('Section', 'u:N'), ('Session', '/Morning')]:
            check(by_name[key]['value'] == value and by_name[key]['defaultvalue'] == names[key]['defaultvalue']
                  and not by_name[key]['fieldflags'] & 1, f'{key} value, editability or reset default changed')
        check({f['annotation']['appearancestate'] for f in edited_fields if f['fullname'] == 'Session'}
              == {'/Morning', '/Off'}, 'radio widgets disagree with selected group value')

        reset = temp / 'reset.pdf'
        values_file.write_text(json.dumps({'Name': listed['Name']['default'], 'Section': listed['Section']['default']}))
        checked(helper + ['fill', source, reset, '--values', values_file], env=env)
        reopened = {f['fullname']: f for f in fields(reset)}
        check(reopened['Name']['value'] == 'u:' and reopened['Section']['value'] == 'u:N',
              'reset to saved defaults did not persist')
        values_file.write_text(json.dumps({'Section': 'invalid export'}))
        rejected = temp / 'rejected-form.pdf'
        checked(helper + ['fill', source, rejected, '--values', values_file], False, 'export', env=env)
        check(not rejected.exists(), 'invalid selection published a PDF')
        return 'real fill, editable typed values, reset defaults, radio states, separate pixel checks and display labels'

    form_api = pike and run([args.python, '-c', 'from pikepdf.form import ExtendedAppearanceStreamGenerator']).returncode == 0
    case('editable form', qpdf + python + [('pikepdf.form', form_api), ('pdftoppm', present(args.pdftoppm)),
                                          ('pdftotext', present(args.pdftotext))], form)

    def signature():
        output = checked([args.pdfsig, FIXTURES / 'signed.pdf'], contains='Signature is Valid.')
        check('Total document signed' in output, 'signature does not cover document')
        raw = (FIXTURES / 'signed.pdf').read_bytes()
        old = b'4163636f756e74'
        check(old in raw, 'mutation marker absent')
        (temp / 'tampered.pdf').write_bytes(raw.replace(old, b'4163636f756e75', 1))
        output = run([args.pdfsig, temp / 'tampered.pdf']).stdout
        check(any(message in output for message in ['Signature is Invalid.',
                  'Signature is invalid', 'Digest Mismatch']), 'tampering not reported invalid: ' + output[-500:])
        return 'whole-document signature valid; modified signed bytes invalid; trust not asserted'

    case('signature integrity', [('pdfsig', present(args.pdfsig))], signature)

    signer_python = args.pyhanko or args.python
    signer_env = env.copy()
    if args.pyhanko_path:
        signer_env['PYTHONPATH'] = args.pyhanko_path
    has_signer = (present(signer_python) and
                  run([signer_python, '-c', 'from pyhanko.sign import signers'], signer_env).returncode == 0)

    def live_signature():
        key = temp / 'disposable-key.pem'
        cert = temp / 'disposable-cert.pem'
        bundle = temp / 'disposable.p12'
        output = temp / 'freshly-signed.pdf'
        checked([args.openssl, 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
                 '-keyout', key, '-out', cert, '-days', '1',
                 '-subj', '/CN=OmniPDF disposable regression signer'])
        checked([args.openssl, 'pkcs12', '-export', '-inkey', key, '-in', cert,
                 '-out', bundle, '-passout', 'pass:synthetic-test'])
        code = """import sys
from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
from pyhanko.sign import signers
signer = signers.SimpleSigner.load_pkcs12(sys.argv[1], passphrase=b'synthetic-test')
if signer is None:
    raise RuntimeError('Could not load disposable signer')
metadata = signers.PdfSignatureMetadata(field_name='DisposableSignature', md_algorithm='sha256')
with open(sys.argv[2], 'rb') as source, open(sys.argv[3], 'wb') as output:
    signers.PdfSigner(metadata, signer).sign_pdf(IncrementalPdfFileWriter(source), output=output)
"""
        checked([signer_python, '-c', code, bundle, FIXTURES / 'table.pdf', output], env=signer_env)
        verification = checked([args.pdfsig, output], contains='Signature is Valid.')
        check('Total document signed' in verification, 'fresh signature lacks full coverage')
        check("Certificate issuer isn't Trusted" in verification or
              'Certificate issuer is unknown' in verification or
              'Certificate is not trusted' in verification,
              'expected untrusted self-signed certificate: ' + verification[-500:])
        return 'fresh self-signed certificate; full coverage and integrity valid, issuer untrusted'

    case('live signature creation', [('OpenSSL', present(args.openssl)),
         ('pyHanko Python runtime', has_signer), ('pdfsig', present(args.pdfsig))], live_signature)

    def encryption():
        encrypted = temp / 'encrypted.pdf'
        helper = [args.python, str(SCRIPTS / 'encrypt_pdf.py'), str(FIXTURES / 'table.pdf')]
        passwords = {'opening': '@öffnen-test', 'owner': '--owner-test'}

        def protect(path, secrets):
            result = subprocess.run([*helper, str(path), '--passwords-stdin'], env=env,
                                    input=json.dumps(secrets), capture_output=True,
                                    encoding='utf-8', timeout=60)
            check(all(value not in result.stdout + result.stderr for value in secrets.values()),
                  'credential leaked to diagnostics')
            return result

        result = protect(encrypted, passwords)
        check(result.returncode == 0, 'encryption helper failed: ' + result.stderr)
        checked([args.qpdf, '--check', encrypted], False, contains='invalid password')
        for role, secret in passwords.items():
            commands = ['--password=' + secret, '--json=2', '--json-key=encrypt', str(encrypted)]
            result = subprocess.run([args.qpdf, '@-'], input=('\n'.join(commands) + '\n').encode('utf-8'),
                                    capture_output=True, timeout=30)
            check(result.returncode == 0, 'authorized credential rejected')
            data = json.loads(result.stdout)['encrypt']
            match = 'userpasswordmatched' if role == 'opening' else 'ownerpasswordmatched'
            check(data[match] and data['parameters']['bits'] == 256
                  and data['parameters']['streammethod'] == 'AESv3', 'wrong role or encryption method')
        checked([args.qpdf, '--password=synthetic-wrong', '--check', encrypted], False, 'invalid password')
        rejected = temp / 'invalid-encrypted.pdf'
        duplicate = {'opening': passwords['owner'], 'owner': passwords['owner']}
        check(protect(rejected, duplicate).returncode != 0 and not rejected.exists(), 'accepted identical credentials')
        previous = encrypted.read_bytes()
        check(protect(encrypted, passwords).returncode != 0 and encrypted.read_bytes() == previous,
              'existing encrypted output was overwritten')
        return 'real protected-input encryption; AES-256 and both roles verified; missing, wrong and identical passwords rejected'

    case('encryption', qpdf + python, encryption)

    def validate_profile(profile, fixture):
        validator(profile, FIXTURES / fixture, True)
        validator(profile, FIXTURES / 'table.pdf', False)

    case('PDF/A-2b profile', [('validator', present(args.validator))],
         lambda: validate_profile('2b', 'pdfa.pdf'))
    case('PDF/UA-1 profile', [('validator', present(args.validator))],
         lambda: validate_profile('ua1', 'ua.pdf'))

    def table():
        text = checked([args.pdftotext, '-enc', 'UTF-8', '-layout', FIXTURES / 'table.pdf', '-'])
        table_oracle(text)
        mutated = re.sub(r'(?m)^(GAMMA)([^\S\r\n]+)(mmol/L)', r'\1   99\2\3', text, count=1)
        check(mutated != text, 'negative mutation was not applied')
        try:
            table_oracle(mutated)
        except AssertionError as error:
            check('GAMMA' in str(error), f'negative rejected for wrong reason: {error}')
        else:
            raise AssertionError('table oracle accepted an invented result')
        return 'both pages, row boundaries, blank result and notes checked; invented result rejected'

    case('table extraction', [('pdftotext', present(args.pdftotext))], table)

    def roles():
        base = [args.python, SCRIPTS / 'check_tag_roles.py', FIXTURES / 'ua.pdf']
        checked(base + ['--require', 'H1', '--require', 'Table/Caption', '--require', 'TH'], env=env)
        checked(base + ['--require', 'NonexistentRole'], False, contains='Missing expected role', env=env)

    case('check_tag_roles', qpdf + python, roles)

    def ids():
        base = [args.python, SCRIPTS / 'check_structure_ids.py']
        checked(base + [FIXTURES / 'ua.pdf'], contains='Verified 2 structure IDs', env=env)
        code = """import pikepdf, sys
p = pikepdf.open(sys.argv[1])
del p.Root.StructTreeRoot.IDTree
p.save(sys.argv[2])
"""
        checked([args.python, '-c', code, FIXTURES / 'ua.pdf', temp / 'missing-index.pdf'])
        checked(base + [temp / 'missing-index.pdf'], False, contains='no ID tree', env=env)
        checked([args.python, SCRIPTS / 'check_tag_roles.py', temp / 'missing-index.pdf',
                 '--require', 'H1'], False, contains='no ID tree', env=env)

    case('check_structure_ids', qpdf + python + [('pikepdf', pike)], ids)

    def keyboard():
        base = [args.node, SCRIPTS / 'check_keyboard_link.cjs', FIXTURES / 'keyboard.pdf']
        checked(base + ['https://example.org/results', '1'], contains='"offline":true', env=env)
        checked(base + ['https://example.org/not-the-link', '1'], False,
                contains='Enter requested https://example.org/results, expected https://example.org/not-the-link', env=env)
        return 'headless offline viewer activates actual link; wrong expected target rejected'

    playwright = present(args.node) and run([args.node, '-e', "require('playwright')"], env).returncode == 0
    case('check_keyboard_link', [('node', present(args.node)), ('Playwright', playwright),
                                 ('Chrome/Chromium', present(chrome))], keyboard)

if args.json:
    print(json.dumps(results, indent=2))
else:
    for result in results:
        print(f"{result['status'].upper():4} {result['name']}: {result['detail']}")
sys.exit(1 if any(result['status'] == 'fail' for result in results)
         else 2 if any(result['status'] == 'skip' for result in results) else 0)
