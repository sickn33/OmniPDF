"""Local checks for visual and textual differences, compression fidelity and redaction evidence."""
import argparse
import difflib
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

from qpdf_json import qpdf_executable, read_qpdf_json


def command(*args, output=None):
    """Keep document text out of diagnostics, including external-tool stderr."""
    tool, *options = args
    if tool == 'qpdf':
        options = [qpdf_executable(), *options]
    elif tool == 'pdftotext':
        options = [tool, '-enc', 'UTF-8', *options]
    else:
        options = args
    result = subprocess.run(options, stdout=output or subprocess.PIPE, stderr=subprocess.PIPE,
                            env={**os.environ, 'LC_ALL': 'C'}, timeout=120)
    if result.returncode:
        raise ValueError(f'{args[0]} returned {result.returncode}; inspect the input locally')
    return result.stdout


def pages(path):
    count = int(command('qpdf', '--show-npages', path))
    if count < 1:
        raise ValueError('Expected at least one PDF page')
    return count


def render(path, number, dpi, cropbox=True):
    box = ['-cropbox'] if cropbox else []
    return command('pdftoppm', *box, '-r', str(dpi), '-f', str(number), '-l', str(number),
                   '-singlefile', path)


def parse_ppm(raw):
    header = re.match(rb'P6\s+(\d+)\s+(\d+)\s+255[ \t]*\r?\n', raw)
    if header is None:
        raise ValueError('Unexpected Poppler raster format')
    width, height = map(int, header.groups())
    pixels = memoryview(raw)[header.end():]
    if len(pixels) != width * height * 3:
        raise ValueError('Incomplete Poppler raster')
    return width, height, pixels


def raster_diff(original, candidate, tolerant=False):
    """Locate unequal raster tiles. Coordinates are upper-left rendered pixels."""
    if original == candidate:
        return {'changed_pixels': 0, 'failed_tiles': 0}
    width, height, before = parse_ppm(original)
    new_width, new_height, after = parse_ppm(candidate)
    if (width, height) != (new_width, new_height):
        return {'source_pixels': [width, height], 'candidate_pixels': [new_width, new_height],
                'different_dimensions': True}
    tile = 32
    changed = failed = 0
    bounds = None
    for top in range(0, height, tile):
        bottom = min(top + tile, height)
        for left in range(0, width, tile):
            right = min(left + tile, width)
            area = (right - left) * (bottom - top)
            total = noticeable = 0
            for y in range(top, bottom):
                start, end = (y * width + left) * 3, (y * width + right) * 3
                a, b = before[start:end], after[start:end]
                if a == b:
                    continue
                for i in range(0, len(a), 3):
                    delta = max(abs(a[i] - b[i]), abs(a[i + 1] - b[i + 1]), abs(a[i + 2] - b[i + 2]))
                    changed += delta > 0
                    total += delta
                    noticeable += delta > 12
            significant = total > 2 * area or noticeable > max(1, area // 100)
            if significant or (total and not tolerant):
                failed += 1
                if bounds is None:
                    bounds = [left, top, right, bottom]
                else:
                    bounds = [min(bounds[0], left), min(bounds[1], top),
                              max(bounds[2], right), max(bounds[3], bottom)]
    return {'changed_pixels': changed, 'failed_tiles': failed, 'failed_tile_bounds_px': bounds}


def diff_png(original, candidate, destination):
    from PIL import Image, ImageChops, ImageOps

    def bitmap(raw):
        if raw is None:
            return Image.new('RGB', (0, 0))
        width, height, pixels = parse_ppm(raw)
        return Image.frombytes('RGB', (width, height), bytes(pixels))

    before, after = bitmap(original), bitmap(candidate)
    size = max(before.width, after.width), max(before.height, after.height)
    common = min(before.width, after.width), min(before.height, after.height)
    # Tint differences in the after image. Retain the source where the candidate ends.
    preview = Image.new('RGB', size, 'white')
    mask = Image.new('L', size)
    for image in (before, after):
        if image.width:
            preview.paste(image, (0, 0))
            mask.paste(255, (0, 0, image.width, image.height))
    if min(common):
        box = (0, 0, *common)
        delta = ImageChops.difference(before.crop(box), after.crop(box))
        red, green, blue = delta.split()
        unequal = ImageChops.lighter(ImageChops.lighter(red, green), blue).point([0] + [255] * 255)
        mask.paste(unequal, (0, 0))
    grayscale = ImageOps.grayscale(preview).convert('RGB')
    tint = Image.blend(grayscale, Image.new('RGB', size, '#ff1560'), 0.72)
    Image.composite(tint, grayscale, mask).save(destination, 'PNG')


def visual(source, candidate, dpi, tolerant=False, cropbox=True, diff_dir=None):
    before, after = pages(source), pages(candidate)
    issues = [] if before == after else ['page count changed']
    changes = []
    limit = max(before, after) if diff_dir is not None else min(before, after)
    for page in range(1, limit + 1):
        left = render(source, page, dpi, cropbox) if page <= before else None
        right = render(candidate, page, dpi, cropbox) if page <= after else None
        if left is None or right is None:
            diff = {'added': True} if left is None else {'removed': True}
        else:
            diff = raster_diff(left, right, tolerant)
        if diff.get('changed_pixels') == 0:
            continue
        if diff_dir is not None:
            name = f'page-{page:04d}.png'
            diff_png(left, right, diff_dir / name)
            diff['diff_image'] = name
        changes.append({'page': page, **diff})
        if diff.get('failed_tiles') or diff.get('different_dimensions'):
            issues.append(f'page {page} visible change')
    return {'differences': issues, 'page_counts': [before, after], 'dpi': dpi,
            'box': 'CropBox' if cropbox else 'MediaBox', 'tolerant': tolerant, 'changed_pages': changes}


def compare_text(source, candidate, raw=False, diff_file=None):
    def extract(path):
        count = pages(path)
        mode = '-raw' if raw else '-layout'
        chunks = command('pdftotext', '-cropbox', '-eol', 'unix', mode, path, '-').decode('utf-8').split('\f')
        if len(chunks) != count + 1 or chunks[-1]:
            raise ValueError('Poppler returned unexpected physical page breaks')
        return chunks[:-1]

    before, after = extract(source), extract(candidate)
    issues = [] if len(before) == len(after) else ['page count changed']
    changes, patches = [], []
    for index in range(max(len(before), len(after))):
        left = before[index] if index < len(before) else None
        right = after[index] if index < len(after) else None
        if left == right:
            continue
        number = index + 1
        status = 'added' if left is None else 'removed' if right is None else 'changed'
        changes.append({'page': number, 'status': status})
        issues.append(f'page {number} text {status}')
        if diff_file is not None:
            patches.extend(difflib.unified_diff(
                (left or '').splitlines(keepends=True), (right or '').splitlines(keepends=True),
                fromfile=f'source/page-{number}' if left is not None else '/dev/null',
                tofile=f'candidate/page-{number}' if right is not None else '/dev/null'))
    if diff_file is not None:
        output = diff_file.open('x', encoding='utf-8', newline='\n')
        try:
            with output:
                for line in patches:
                    output.write(line)
                    if not line.endswith('\n'):
                        output.write('\n\\ No newline at end of file\n')
        except BaseException:
            diff_file.unlink(missing_ok=True)
            raise
    return {'differences': issues, 'page_counts': [len(before), len(after)],
            'order': 'stream' if raw else 'layout', 'changed_pages': changes}


def stream_data(path, reference):
    match = re.fullmatch(r'(\d+) (\d+) R', reference)
    if not match:
        raise ValueError('Invalid PDF stream reference')
    return command('qpdf', f'--show-object={match[1]},{match[2]}', '--filtered-stream-data', path)


def document_info(path, inventory=None):
    objects = (inventory or read_qpdf_json(path, 'qpdf'))['qpdf'][1]
    trailer = objects['trailer']['value']
    root = objects['obj:' + trailer['/Root']]['value']

    def resolve(value, ancestors=()):
        if isinstance(value, str) and re.fullmatch(r'\d+ \d+ R', value):
            if value in ancestors:
                raise ValueError('Cyclic document information reference')
            return resolve(objects['obj:' + value]['value'], ancestors + (value,))
        if isinstance(value, dict):
            return {key: resolve(item, ancestors) for key, item in value.items()}
        if isinstance(value, list):
            return [resolve(item, ancestors) for item in value]
        return value

    xmp = None
    if '/Metadata' in root:
        ref = root['/Metadata']
        stream = objects['obj:' + ref]['stream']['dict']
        if stream.get('/Subtype') != '/XML':
            raise ValueError('Unexpected metadata stream type')
        xmp = stream_data(path, ref)
    return {'legacy catalog Info': resolve(root.get('/Info')), 'standard trailer Info': resolve(trailer.get('/Info')),
            'XMP metadata': xmp, 'permanent ID': next(iter(trailer.get('/ID', [])), None)}


def pdf_details(path, count):
    page_info = command('pdfinfo', '-f', '1', '-l', str(count), '-box', path).splitlines()
    boxes = [row for row in page_info if re.match(rb'^Page\s+\d+ (?:rot|\w+Box):', row)]
    if len(boxes) != 6 * count:
        raise ValueError('Incomplete page rotation/box information')
    fonts = command('pdffonts', path).splitlines()[2:]
    return {'page boxes and rotations': boxes,
            'font type, encoding or mapping': sorted(re.sub(rb'\s+\d+\s+\d+\s*$', b'', row) for row in fonts),
            'selectable text in layout order': command('pdftotext', '-layout', path, '-'),
            'selectable text in stream order': command('pdftotext', '-raw', path, '-')}


def compression(source, candidate, dpi):
    # Compare media pixels as well as crop coordinates; ink outside the trim can matter in print.
    result = visual(source, candidate, dpi, cropbox=False)
    inventories = [read_qpdf_json(p, 'qpdf', 'attachments', 'acroform') for p in (source, candidate)]
    values = []
    reviews = set()
    for path, inventory, count in zip((source, candidate), inventories, result['page_counts']):
        snapshot = document_info(path, inventory)
        snapshot.update(pdf_details(path, count))
        attachments = inventory['attachments']
        snapshot['attachment names and payloads'] = {
            key: hashlib.sha256(stream_data(path, attachment['preferredcontents'])).hexdigest()
            for key, attachment in attachments.items()
        }
        objects = inventory['qpdf'][1]
        trailer = objects['trailer']['value']
        catalog = objects['obj:' + trailer['/Root']]['value']
        snapshot['catalog keys'] = sorted(catalog)
        features = {'/AcroForm', '/StructTreeRoot', '/Names', '/Outlines', '/OCProperties',
                    '/OpenAction', '/AA', '/PageLabels', '/OutputIntents', '/Perms'}
        reviews.update(features.intersection(catalog))
        for obj in objects.values():
            value = obj.get('value', {})
            if isinstance(value, dict) and value.get('/Annots'):
                reviews.add('/Annots')
        values.append(snapshot)
    for name in values[0]:
        if values[0][name] != values[1][name]:
            result['differences'].append(f'{name} lost or changed')
    source_bytes, candidate_bytes = source.stat().st_size, candidate.stat().st_size
    result.update(source_bytes=source_bytes, candidate_bytes=candidate_bytes,
                  bytes_saved=source_bytes - candidate_bytes,
                  features_requiring_separate_behavior_checks=sorted(reviews))
    return result


def target_in(payload, targets):
    """Literal UTF-8/UTF-16 and PDF hex spellings. Callers report only ordinal IDs."""
    found = set()
    lower = payload.lower()
    for index, target in enumerate(targets, 1):
        for codec in ('utf-8', 'utf-16-le', 'utf-16-be'):
            needle = target.encode(codec)
            if needle in payload or needle.hex().encode() in lower:
                found.add(index)
                break
    return found


def search_stream(stream, targets):
    overlap = max(len(word.encode(enc)) * 2 for word in targets
                  for enc in ('utf-8', 'utf-16-le', 'utf-16-be'))
    tail = b''
    found = set()
    while True:
        block = stream.read(1024 * 1024)
        if not block:
            return found
        data = tail + block
        found.update(target_in(data, targets))
        tail = data[-overlap:]


def region_check(pdf, page, region, dpi):
    """Region uses points measured on the rotated, visible CropBox from top-left."""
    width, height, pixels = parse_ppm(render(pdf, page, dpi))
    bounds = region['rect']
    if not isinstance(bounds, list) or len(bounds) != 4 or not all(
            isinstance(v, (int, float)) and math.isfinite(v) for v in bounds):
        raise ValueError('Region rect must contain four finite point coordinates')
    x0, y0, x1, y1 = bounds
    if not (0 <= x0 < x1 and 0 <= y0 < y1):
        raise ValueError('Invalid region bounds')
    scale = dpi / 72
    left, top = math.floor(x0 * scale), math.floor(y0 * scale)
    right, bottom = math.ceil(x1 * scale), math.ceil(y1 * scale)
    if right > width or bottom > height:
        raise ValueError('Region extends outside the rendered page')
    color = region['fill']
    if not isinstance(color, str) or not re.fullmatch(r'#[0-9A-Fa-f]{6}', color):
        raise ValueError('Expected a reviewed region fill color such as #000000')
    rgb = bytes.fromhex(color[1:])
    for y in range(top, bottom):
        row = pixels[(y * width + left) * 3:(y * width + right) * 3]
        if row == rgb * (right - left):
            continue
        return False
    return True


def redaction(pdf, spec, dpi):
    targets, regions = spec['targets'], spec['regions']
    if not isinstance(targets, list) or not targets or not all(isinstance(t, str) and t.strip() for t in targets):
        raise ValueError('Supply nonempty target strings in the private control file')
    if not isinstance(regions, list) or not regions:
        raise ValueError('Supply reviewed physical page regions')
    inventory = read_qpdf_json(pdf, 'qpdf', 'attachments')
    objects = inventory['qpdf'][1]
    review = []
    if '/Prev' in objects['trailer']['value']:
        review.append('revision history or linearized cross-reference needs independent inspection')
    evidence = {}
    with pdf.open('rb') as raw:
        evidence['original file bytes'] = sorted(search_stream(raw, targets))
    # Inspect actual string values, including escaped metadata and annotation text.
    pending = list(objects.values())
    dictionary_hits = set()
    attachments = {entry['preferredcontents'] for entry in inventory['attachments'].values()}
    has_image_streams = False
    for key, obj in objects.items():
        descriptor = obj.get('stream', {}).get('dict', {})
        if descriptor.get('/Subtype') == '/Image':
            has_image_streams = True
        if descriptor.get('/Type') == '/EmbeddedFile':
            attachments.add(key.removeprefix('obj:'))
    while pending:
        value = pending.pop()
        if isinstance(value, dict):
            pending.extend(value.keys())
            pending.extend(value.values())
            embedded = value.get('/EF')
            if isinstance(embedded, str):
                embedded = objects['obj:' + embedded]['value']
            if embedded is not None:
                if not isinstance(embedded, dict):
                    raise ValueError('Malformed embedded file dictionary')
                attachments.update(embedded.values())
        elif isinstance(value, list):
            pending.extend(value)
        elif isinstance(value, str):
            if value.startswith('b:'):
                dictionary_hits.update(target_in(bytes.fromhex(value[2:]), targets))
            else:
                dictionary_hits.update(target_in(value.encode(), targets))
    evidence['object dictionaries and metadata'] = sorted(dictionary_hits)
    for mode in ('-raw', '-layout'):
        extracted = command('pdftotext', mode, pdf, '-')
        normalized = ' '.join(extracted.decode('utf-8').split())
        hits = target_in(extracted, targets)
        hits.update(i for i, t in enumerate(targets, 1) if ' '.join(t.split()) in normalized)
        evidence[f'extracted text {mode}'] = sorted(hits)
    with tempfile.TemporaryFile() as qdf:
        command('qpdf', '--qdf', '--preserve-unreferenced', '--object-streams=disable', '--decode-level=all',
                '--stream-data=uncompress', pdf, '-', output=qdf)
        qdf.seek(0)
        evidence['decoded PDF objects and streams'] = sorted(search_stream(qdf, targets))
    allowed = spec.get('reviewed_attachment_sha256', [])
    if not isinstance(allowed, list) or not all(isinstance(h, str) and re.fullmatch('[a-f0-9]{64}', h) for h in allowed):
        raise ValueError('Expected lowercase SHA-256 digests of independently reviewed attachments')
    differences = []
    for index, reference in enumerate(sorted(attachments), 1):
        payload = stream_data(pdf, reference)
        evidence[f'attachment {index}'] = sorted(target_in(payload, targets))
        if hashlib.sha256(payload).hexdigest() not in allowed:
            differences.append(f'residual attachment {index} requires explicit content review')
    count = pages(pdf)
    for i, region in enumerate(regions, 1):
        page = region['page']
        if type(page) is not int or not 1 <= page <= count:
            raise ValueError('Unknown physical page in reviewed regions')
        if not region_check(pdf, page, region, dpi):
            differences.append(f'page {page} visible identifier region {i} was not fully cleared')
    for channel, hits in evidence.items():
        if hits:
            differences.append(f'target match in {channel}')
    images = command('pdfimages', '-list', pdf).splitlines()[2:]
    if images or has_image_streams:
        review.append('embedded image pixels require independent extraction, visual review and applicable OCR')
    return {'differences': differences, 'matching_target_numbers_by_channel': evidence,
            'regions_checked': len(regions), 'images_listed': len(images), 'review_required': review}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='operation', required=True)
    for name in ('visual', 'text', 'compression', 'redaction'):
        sub = modes.add_parser(name)
        if name == 'redaction':
            sub.add_argument('pdf', type=Path)
            sub.add_argument('--spec', required=True, help='private UTF-8 JSON path, or - for stdin')
        else:
            sub.add_argument('source', type=Path)
            sub.add_argument('candidate', type=Path)
        if name != 'text':
            sub.add_argument('--dpi', type=int, default=120 if name != 'redaction' else 72)
        if name == 'visual':
            sub.add_argument('--tolerant', action='store_true', help='use the documented tile tolerance')
            sub.add_argument('--diff-dir', type=Path, help='new directory for highlighted PNG images')
        if name == 'text':
            sub.add_argument('--raw', action='store_true', help='compare extracted text in stream order')
            sub.add_argument('--diff-file', type=Path, help='new file for the UTF-8 unified text diff')
        if name == 'compression':
            sub.add_argument('--max-bytes', type=int, help='also enforce this size limit')
    args = parser.parse_args()
    try:
        if args.operation != 'text' and not 1 <= args.dpi <= 600:
            raise ValueError('Choose a resolution from 1 to 600 dpi')
        if args.operation == 'redaction':
            if args.spec == '-':
                spec = json.load(sys.stdin)
            else:
                with Path(args.spec).open(encoding='utf-8') as file:
                    spec = json.load(file)
            result = redaction(args.pdf.resolve(), spec, args.dpi)
        elif args.operation == 'visual':
            if args.diff_dir is not None:
                # Stage all renders before creating the requested directory.
                with tempfile.TemporaryDirectory(prefix='omnipdf-visual-') as tmp:
                    workspace = Path(tmp)
                    result = visual(args.source.resolve(), args.candidate.resolve(), args.dpi,
                                    args.tolerant, diff_dir=workspace)
                    args.diff_dir.mkdir()
                    written = []
                    try:
                        for artifact in workspace.iterdir():
                            target = args.diff_dir / artifact.name
                            with artifact.open('rb') as ready, target.open('xb') as output:
                                written.append(target)
                                shutil.copyfileobj(ready, output)
                    except BaseException:
                        for target in written:
                            target.unlink(missing_ok=True)
                        if not any(args.diff_dir.iterdir()):
                            args.diff_dir.rmdir()
                        raise
            else:
                result = visual(args.source.resolve(), args.candidate.resolve(), args.dpi, args.tolerant)
        elif args.operation == 'text':
            result = compare_text(args.source.resolve(), args.candidate.resolve(), args.raw, args.diff_file)
        else:
            if args.max_bytes is not None and args.max_bytes < 0:
                raise ValueError('A byte limit must be nonnegative')
            result = compression(args.source.resolve(), args.candidate.resolve(), args.dpi)
            if args.max_bytes is not None and result['candidate_bytes'] > args.max_bytes:
                result['differences'].append('candidate exceeds byte limit')
        print(json.dumps(result, indent=2))
        if result['differences']:
            return 1
        if result.get('review_required') or result.get('features_requiring_separate_behavior_checks'):
            return 2
        return 0
    except (OSError, RuntimeError, TypeError, ValueError, KeyError, ImportError,
            subprocess.SubprocessError) as error:
        # Keep user-supplied target strings, filenames of attachments and page text out of logs.
        if args.operation == 'redaction':
            print(f'Redaction check incomplete ({type(error).__name__}); verify tool availability, '
                  'PDF readability, page numbers and private JSON specification.', file=sys.stderr)
        else:
            print(f'Check incomplete: {error}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
