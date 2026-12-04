"""Build deterministic OmniPDF runtime, full and regression-kit archives."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import stat
import tempfile
from urllib.parse import unquote, urlsplit
from zipfile import ZIP_STORED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = 'regression/release-files.json'
FIXTURES = 'regression/fixtures-v2.json'
TEXT_TYPES = {'.cjs', '.css', '.csl', '.csv', '.html', '.json', '.lua', '.md', '.py',
              '.tex', '.txt', '.typ', '.typst', '.xml', '.yaml', '.yml', '.bib'}
TEXT_NAMES = {'.gitignore', '.gitattributes', 'LICENSE', 'NOTICE', 'SHA256SUMS'}
MARKDOWN_LINK = re.compile(r'\]\(\s*(?:<([^>\n]+)>|([^\s)]+))')
FENCED_CODE = re.compile(r'(?ms)^ {0,3}(`{3,}|~{3,})[^\n]*\n.*?^ {0,3}\1[ \t]*$')
HOST_PATH = re.compile(rb'(?i)(?:file:' rb'//(?!/absolute/path/to/)|/(?:Users|Volumes|home)/[^\s/]+/|'
                       rb'/private/var' rb'/folders/|[a-z]:[\\/]+Users[\\/]+)')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def public_bytes(relative):
    path = PurePosixPath(relative)
    if (path.as_posix() != relative or path.is_absolute()
            or any(part in ('..', '.') for part in path.parts)
            or re.search(r'[\\:\x00-\x1f]', relative)):
        raise ValueError(f'Unsafe archive path: {relative!r}')
    current = ROOT
    for part in path.parts:
        current /= part
        if current.is_symlink():
            raise ValueError(f'Symbolic link in archive path: {relative}')
    if not stat.S_ISREG(current.stat().st_mode):
        raise ValueError(f'Archive member must be a regular file: {relative}')
    return current.read_bytes()


def check_links(files, allowed_targets):
    for name in sorted(files):
        if not name.endswith('.md'):
            continue
        prose = FENCED_CODE.sub('', files[name].decode('utf-8'))
        for bracketed, bare in MARKDOWN_LINK.findall(prose):
            url = urlsplit(bracketed or bare)
            if url.scheme or url.netloc or not url.path:
                continue
            target = posixpath.normpath(posixpath.join(posixpath.dirname(name), unquote(url.path)))
            if target not in allowed_targets and not any(p.startswith(target + '/') for p in allowed_targets):
                raise ValueError(f'{name}: local link points outside the package: {url.path}')


def load_release(version):
    manifest = json.loads(public_bytes(MANIFEST))
    fixture_hashes = {f'regression/{name}': value for name, value in json.loads(public_bytes(FIXTURES)).items()}
    common = set(manifest['common'])
    runtime = common | set(manifest['runtime'])
    kit = common | set(manifest['kit']) | fixture_hashes.keys()
    hashes = {**manifest['binary_sha256'], **fixture_hashes}
    all_names = runtime | kit
    if not hashes.keys() <= all_names:
        raise ValueError('Digest supplied for a file absent from the release inventory')
    if len({name.casefold() for name in all_names}) != len(all_names):
        raise ValueError('Archive paths conflict on case-insensitive filesystems')
    files = {}
    for name in sorted(all_names):
        data = public_bytes(name)
        suffix = PurePosixPath(name).suffix
        if suffix in TEXT_TYPES or PurePosixPath(name).name in TEXT_NAMES:
            if HOST_PATH.search(data):
                raise ValueError(f'Local-machine path found in release text: {name}')
        elif name not in hashes:
            raise ValueError(f'Binary file missing reviewed SHA-256 digest: {name}')
        if name in hashes and digest(data) != hashes[name]:
            raise ValueError(f'Release file SHA-256 mismatch: {name}')
        files[name] = data
    metadata = files['SKILL.md'].decode('utf-8').split('---', 2)[1]
    if not re.search(rf'^ +version: ["\']?{re.escape(version)}["\']?\s*$', metadata, re.MULTILINE):
        raise ValueError('Requested version does not match SKILL.md metadata')
    runtime_files = {name: files[name] for name in sorted(runtime)}
    check_links(runtime_files, runtime)
    check_links(files, all_names)
    return {'runtime': runtime_files, 'full': files, 'regression-kit': {name: files[name] for name in sorted(kit)}}


def write_zip(destination, files):
    with ZipFile(destination, 'w', compression=ZIP_STORED) as archive:
        for name, data in files.items():
            entry = ZipInfo(f'omnipdf/{name}', date_time=(1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = (stat.S_IFREG | 0o644) << 16
            archive.writestr(entry, data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', required=True, help='version declared in SKILL.md')
    parser.add_argument('--output-dir', required=True, type=Path, help='directory for the archives and SHA256SUMS')
    args = parser.parse_args()
    if not re.fullmatch(r'\d+\.\d+\.\d+(?:-[0-9A-Za-z]+(?:[.-][0-9A-Za-z]+)*)?', args.version):
        parser.error('--version must be a semantic version such as 1.2.0')
    try:
        packages = load_release(args.version)
        args.output_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='.omnipdf-', dir=args.output_dir) as work:
            staged = Path(work)
            sums = []
            for name in sorted(packages):
                archive = staged / f'omnipdf-{args.version}-{name}.zip'
                write_zip(archive, packages[name])
                with archive.open('rb') as stream:
                    sha = hashlib.file_digest(stream, 'sha256').hexdigest()
                sums.append(f'{sha}  {archive.name}\n')
            checksum = staged / 'SHA256SUMS'
            checksum.write_text(''.join(sums), encoding='utf-8', newline='\n')
            for path in sorted(staged.glob('*.zip')):
                path.replace(args.output_dir / path.name)
            checksum.replace(args.output_dir / checksum.name)
    except (OSError, KeyError, ValueError) as error:
        parser.exit(1, f'{error}\n')
    print(''.join(sums), end='')


if __name__ == '__main__':
    main()
