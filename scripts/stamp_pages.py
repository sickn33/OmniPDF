"""Place pagination, text, or PDF and image artwork on visible pages."""
import argparse
from io import BytesIO
import math
from pathlib import Path
import re
import shutil
import tempfile

try:
    import pikepdf as pdf
except ModuleNotFoundError as error:
    raise SystemExit("Run this helper with a Python environment containing pikepdf. "
                     "Text and Bates modes also need ReportLab.") from error

from compression_candidates import check_rewrite_eligibility


PAGE_LABEL_TEMPLATES = {
    'en': 'Page {page} of {total}',
    'it': 'Pagina {page} di {total}',
}


def selected_pages(selection, count):
    if selection is None:
        return range(1, count + 1)
    result = set()
    for part in selection.split(','):
        match = re.fullmatch(r'(\d+)(?:-(\d+))?', part.strip())
        if not match:
            raise ValueError(f'Invalid physical page range: {part}')
        first = int(match[1])
        last = int(match[2] or first)
        if not 1 <= first <= last <= count:
            raise ValueError(f'Page range outside 1–{count}: {part}')
        result.update(range(first, last + 1))
    return sorted(result)


def visible_transform(page):
    # The PDF viewer clips to the intersection; page boxes can have negative origins.
    crop = list(map(float, page.cropbox))
    media = list(map(float, page.mediabox))
    x0, y0 = max(crop[0], media[0]), max(crop[1], media[1])
    x1, y1 = min(crop[2], media[2]), min(crop[3], media[3])
    unit = float(page.obj.get('/UserUnit', 1))
    if not math.isfinite(unit) or unit <= 0 or x1 <= x0 or y1 <= y0:
        raise ValueError('Invalid visible page box or UserUnit')
    node = page.obj
    while '/Rotate' not in node and '/Parent' in node:
        node = node.Parent
    angle = float(node.get('/Rotate', 0)) % 360
    # Map physical points from the viewer's lower left to default PDF user space.
    frames = {0: (1, 0, 0, 1, x0, y0), 90: (0, 1, -1, 0, x1, y0),
              180: (-1, 0, 0, -1, x1, y1), 270: (0, -1, 1, 0, x0, y1)}
    if angle not in frames:
        raise ValueError(f'Unsupported page rotation: {angle}')
    a, b, c, d, x, y = frames[angle]
    width, height = (x1 - x0) * unit, (y1 - y0) * unit
    if angle in (90, 270):
        width, height = height, width
    return width, height, (a / unit, b / unit, c / unit, d / unit, x, y)


def import_artwork(document, page):
    form = page.as_form_xobject()
    # Use the visible crop even if the artwork defines a different press trim.
    crop, media = list(page.cropbox), list(page.mediabox)
    x0, y0 = max(crop[0], media[0]), max(crop[1], media[1])
    x1, y1 = min(crop[2], media[2]), min(crop[3], media[3])
    if x0 >= x1 or y0 >= y1:
        raise ValueError('Empty stamp artwork crop')
    form.BBox = pdf.Array([x0, y0, x1, y1])
    a, b, c, d, e, f = list(map(float, form.get('/Matrix', [1, 0, 0, 1, 0, 0])))
    corners = [(a*x + c*y + e, b*x + d*y + f)
               for x in map(float, (x0, x1)) for y in map(float, (y0, y1))]
    xs, ys = zip(*corners)
    return document.copy_foreign(form), (min(xs), min(ys), max(xs), max(ys))


def text_artwork(document, labels, size, font_file, color):
    from reportlab import rl_config
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    font_name = 'OmniStamp'
    if font_name not in pdfmetrics.getRegisteredFontNames():
        font_file = font_file or next((Path(p) / 'Vera.ttf' for p in rl_config.TTFSearchPath
                                       if (Path(p) / 'Vera.ttf').is_file()), None)
        if font_file is None:
            raise ValueError('Supply --font-file with an embeddable TrueType font')
        pdfmetrics.registerFont(TTFont(font_name, str(font_file)))
    font = pdfmetrics.getFont(font_name)
    ascent, descent = pdfmetrics.getAscentDescent(font_name, size)
    padding = size * .15
    output = BytesIO()
    drawing = canvas.Canvas(output)
    for label in labels:
        if not label.strip() or any(not c.isprintable() or not font.face.charToGlyph.get(ord(c)) for c in label):
            raise ValueError('Label must be one printable line with glyphs in the selected font')
        width = pdfmetrics.stringWidth(label, font_name, size)
        drawing.setPageSize((width + padding*2, ascent - descent + padding*2))
        drawing.setFont(font_name, size)
        drawing.setFillColorRGB(*color)
        drawing.drawString(padding, padding - descent, label)
        drawing.showPage()
    # Export all labels together so every identifier can share the same embedded font.
    drawing.save()
    output.seek(0)
    with pdf.open(output) as source:
        return [import_artwork(document, page) for page in source.pages]


def image_artwork(document, path):
    from PIL import Image, ImageOps
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    output = BytesIO()
    with Image.open(path) as source:
        if source.format not in ('PNG', 'JPEG') or getattr(source, 'n_frames', 1) != 1:
            raise ValueError('Stamp artwork must be a single-frame PNG or JPEG')
        with ImageOps.exif_transpose(source) as oriented:
            with oriented.convert('RGBA' if source.format == 'PNG' else 'RGB') as pixels:
                # Normalize the intermediate page width independently of source pixel dimensions.
                width, height = 72, 72 * pixels.height / pixels.width
                drawing = canvas.Canvas(output, pagesize=(width, height))
                drawing.drawImage(ImageReader(pixels), 0, 0, width, height, mask='auto')
                drawing.save()
    output.seek(0)
    with pdf.open(output) as source:
        return import_artwork(document, source.pages[0])


def roman(number):
    if not 1 <= number <= 3999:
        raise ValueError('Roman page numbers must be in the range 1–3999')
    glyphs = []
    for magnitude, letters in [(1000, 'M'), (900, 'CM'), (500, 'D'), (400, 'CD'),
                               (100, 'C'), (90, 'XC'), (50, 'L'), (40, 'XL'),
                               (10, 'X'), (9, 'IX'), (5, 'V'), (4, 'IV'), (1, 'I')]:
        count, number = divmod(number, magnitude)
        glyphs.append(letters * count)
    return ''.join(glyphs)


def structure_children(element):
    kids = element.get('/K')
    return list(kids) if isinstance(kids, pdf.Array) else ([] if kids is None else [kids])


def signature_anchor(root, page):
    # Find the last structure item on the page, then the outermost container
    # that can accept a Figure immediately after that item without splitting tags.
    containers = {pdf.Name.Document, pdf.Name.Part, pdf.Name.Art, pdf.Name.Sect, pdf.Name.Div}
    anchor = None
    at_page_end = False

    def visit(element, inherited_page, ancestors):
        nonlocal anchor, at_page_end
        if not element.is_indirect or element.objgen in ancestors:
            raise ValueError('Unable to follow the tagged PDF structure tree')
        inherited_page = element.get('/Pg', inherited_page)
        path = ancestors | {element.objgen}
        has_content = False
        for index, child in enumerate(structure_children(element)):
            if isinstance(child, pdf.Dictionary) and '/S' in child:
                if not visit(child, inherited_page, path):
                    continue
            else:
                content_page = inherited_page
                if isinstance(child, pdf.Dictionary):
                    content_page = child.get('/Pg', content_page)
                    if content_page is None and child.get('/Type') == pdf.Name.OBJR:
                        content_page = child.Obj.get('/P')
                at_page_end = isinstance(content_page, pdf.Dictionary) and content_page.objgen == page.objgen
                if at_page_end:
                    anchor = None
            has_content = True
            if at_page_end and element.get('/S') in containers:
                anchor = element, index + 1
        return has_content

    visit(root, None, set())
    if anchor is None:
        raise ValueError('No unambiguous reading-order position after the selected page content; '
                         'add the signature to the tagged source')
    return anchor


def tagged_signature(document, page, alt):
    root = document.Root.StructTreeRoot
    if not isinstance(root, pdf.Dictionary):
        raise ValueError('Tagged signature requires a valid structure tree')
    tree = root.get('/ParentTree')
    key = page.obj.get('/StructParents')
    if not isinstance(tree, pdf.Dictionary) or not isinstance(key, int):
        raise ValueError('Tagged signature requires a structure parent mapping for the selected page')
    parents = pdf.NumberTree(tree).get(key)
    if not isinstance(parents, pdf.Array):
        raise ValueError('Tagged signature requires a structure parent array for the selected page')
    for operands, _ in pdf.parse_content_stream(page, 'BDC'):
        if len(operands) != 2:
            raise ValueError('Invalid marked-content properties on the selected page')
        properties = operands[1]
        if isinstance(properties, pdf.Name):
            properties = page.resources.get('/Properties', pdf.Dictionary()).get(str(properties))
        if isinstance(properties, pdf.Dictionary) and '/MCID' in properties:
            mcid = properties.MCID
            if not isinstance(mcid, int) or not 0 <= mcid < len(parents) or parents[mcid] is None:
                raise ValueError('An existing page MCID has no structure parent')
    container, index = signature_anchor(root, page)
    figure = document.make_indirect(pdf.Dictionary(Type=pdf.Name.StructElem, S=pdf.Name.Figure,
                                                   P=container, Pg=page.obj, K=len(parents),
                                                   Alt=pdf.String(alt)))
    children = structure_children(container)
    children.insert(index, figure)
    container.K = pdf.Array(children)
    parents.append(figure)
    return figure


def empty_inline_contents(stream):
    return (isinstance(stream, pdf.Stream)
            and stream.get('/Length') == 0
            and set(stream.keys()) <= {'/Length', '/Filter'}
            and stream.get('/Filter') in (None, pdf.Name.FlateDecode)
            and not stream.read_raw_bytes())


def remove_empty_contents(page):
    # Some readers stop at a zero-length Flate stream and never reach the stamp.
    contents = page.obj.get('/Contents')
    if isinstance(contents, pdf.Array):
        kept = [stream for stream in contents if not empty_inline_contents(stream)]
        if len(kept) != len(contents):
            page.obj.Contents = pdf.Array(kept)
    elif empty_inline_contents(contents):
        del page.obj['/Contents']


def place(page, artwork, opacity_state, args, figure=None):
    form, (left, bottom, right, top) = artwork
    width, height, frame = visible_transform(page)
    mark_width, mark_height = right - left, top - bottom
    scale = args.width / mark_width if args.width else 1
    theta = math.radians(args.rotation % 360)
    a, b = scale * math.cos(theta), scale * math.sin(theta)
    corners = [(a*x - b*y, b*x + a*y) for x in (left, right) for y in (bottom, top)]
    xs, ys = zip(*corners)
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    if args.x is not None:
        x, y = args.x, height - args.y - h
        if x + w > width or y < 0:
            raise ValueError('Stamp does not fit at the requested coordinates')
    else:
        if w + 2 * args.inset > width or h + 2 * args.inset > height:
            raise ValueError('Stamp does not fit the visible page at the requested size and inset')
        vertical, horizontal = args.position.split('-') if args.position != 'center' else ('center', 'center')
        x = {'left': args.inset, 'center': (width - w)/2, 'right': width - w - args.inset}[horizontal]
        y = {'bottom': args.inset, 'center': (height - h)/2, 'top': height - h - args.inset}[vertical]
    matrix = pdf.Matrix(*frame)
    placement = pdf.Matrix(a, b, -b, a, x - min(xs), y - min(ys))
    resource = page.add_resource(form, pdf.Name.XObject, prefix='OmniStamp')
    state = b''
    if opacity_state is not None:
        resource_state = page.add_resource(opacity_state, pdf.Name.ExtGState, prefix='OmniOpacity')
        state = bytes(resource_state) + b' gs\n'
    operators = (b'q\n' + state + matrix.encode() + b' cm\n' + placement.encode()
                 + b' cm\n' + bytes(resource) + b' Do\nQ')
    if args.pagination or args.artifact:
        kind = b' << /Type /Pagination >> BDC' if args.pagination else b' BMC'
        operators = b'/Artifact' + kind + b'\n' + operators + b'\nEMC'
    elif figure is not None:
        fa, fb, fc, fd, fx, fy = frame
        corners = [(fa * px + fc * py + fx, fb * px + fd * py + fy)
                   for px in (x, x + w) for py in (y, y + h)]
        xs, ys = zip(*corners)
        figure.A = pdf.Dictionary(O=pdf.Name.Layout, BBox=pdf.Array([min(xs), min(ys), max(xs), max(ys)]))
        operators = f'/Figure << /MCID {figure.K} >> BDC\n'.encode() + operators + b'\nEMC'
    remove_empty_contents(page)
    page.contents_add(b'q\n', prepend=True)
    page.contents_add(b'\nQ\n' + operators + b'\n')


def stamp(args):
    if not math.isfinite(args.inset) or args.inset < 0:
        raise ValueError('Use a finite nonnegative inset')
    if not math.isfinite(args.font_size) or args.font_size <= 0:
        raise ValueError('Use a finite positive font size')
    if args.start < 0 or not 1 <= args.digits <= 32:
        raise ValueError('Use a nonnegative start and 1–32 digits')
    image = args.stamp_image or args.signature_image
    if args.signature_alt is not None and (
            not args.signature_image or not args.signature_alt.strip()
            or not args.signature_alt.isprintable()):
        raise ValueError('--signature-alt requires --signature-image and a nonempty printable description')
    if args.width is not None and (not (args.stamp_pdf or image)
                                   or not math.isfinite(args.width) or args.width <= 0):
        raise ValueError('--width requires artwork and a finite positive width')
    if image and args.width is None:
        raise ValueError('Image artwork requires --width')
    if ((args.x is None) != (args.y is None)
            or any(not math.isfinite(v) or v < 0 for v in (args.x, args.y) if v is not None)):
        raise ValueError('Supply both --x and --y as finite nonnegative coordinates')
    if not math.isfinite(args.rotation) or not math.isfinite(args.opacity) or not 0 < args.opacity <= 1:
        raise ValueError('Use a finite rotation and an opacity greater than 0 and at most 1')
    if (args.skip_cover or args.number_style or args.page_label is not None or args.lang) and not args.paginate:
        raise ValueError('--skip-cover, --number-style, --page-label and --lang require --paginate')
    if args.color and (args.stamp_pdf or image or not re.fullmatch(r'#[\dA-Fa-f]{6}', args.color, re.ASCII)):
        raise ValueError('--color requires text and a color in #RRGGBB format')
    color = tuple(int((args.color or '#000000')[i:i+2], 16) / 255 for i in (1, 3, 5))
    args.pagination = args.paginate or args.bates_prefix is not None
    if args.output.exists() or args.output.is_symlink():
        raise FileExistsError(f'Choose a new output file: {args.output}')
    check_rewrite_eligibility(args.input)
    with pdf.open(args.input) as document:
        tagged = '/StructTreeRoot' in document.Root
        if tagged and not (args.pagination or args.artifact or args.signature_image):
            raise ValueError('For tagged output, add meaningful stamps in the tagged source; '
                             'use --artifact only for decorative artwork')
        selection = selected_pages(args.pages, len(document.pages))
        if args.skip_cover:
            selection = [number for number in selection if number != 1]
        if not selection:
            raise ValueError('No physical pages selected')
        if args.signature_image and (len(selection) != 1 or args.artifact):
            raise ValueError('Select one physical page for a signature appearance and omit --artifact')
        figure = None
        if tagged and args.signature_image:
            if args.signature_alt is None:
                raise ValueError('Supply --signature-alt with an accessible description of the signature')
            figure = tagged_signature(document, document.pages[selection[0] - 1], args.signature_alt.strip())
        elif args.signature_alt is not None:
            raise ValueError('--signature-alt requires a tagged input PDF')
        if args.stamp_pdf:
            with pdf.open(args.stamp_pdf) as source:
                if len(source.pages) != 1:
                    raise ValueError('Stamp artwork must be a single-page PDF')
                artwork = [import_artwork(document, source.pages[0])] * len(selection)
        elif image:
            artwork = [image_artwork(document, image)] * len(selection)
        elif args.text is not None:
            artwork = text_artwork(document, [args.text], args.font_size, args.font_file, color) * len(selection)
        else:
            numbers = range(args.start, args.start + len(selection))
            if args.paginate:
                if args.start < 1:
                    raise ValueError('Page numbering must start at 1 or higher')
                style = {'roman': roman, 'roman-lower': lambda n: roman(n).lower()}.get(args.number_style, str)
                total = style(numbers[-1])
                template = args.page_label if args.page_label is not None else PAGE_LABEL_TEMPLATES[args.lang or 'en']
                if '{page}' not in template:
                    raise ValueError('--page-label must contain {page}')
                labels = (template.replace('{page}', style(number)).replace('{total}', total)
                          for number in numbers)
            else:
                labels = (f'{args.bates_prefix}{number:0{args.digits}d}' for number in numbers)
            artwork = text_artwork(document, labels, args.font_size, args.font_file, color)
        opacity_state = None
        if args.opacity != 1:
            opacity_state = document.make_indirect(
                pdf.Dictionary(Type=pdf.Name.ExtGState, ca=args.opacity, CA=args.opacity))
            groups = {}
            for form, bounds in artwork:
                if form.objgen in groups:
                    continue
                # Blend the complete mark at once, including any transparency in its own artwork.
                group = document.make_stream(b'/Mark Do')
                group.Type = pdf.Name.XObject
                group.Subtype = pdf.Name.Form
                group.BBox = pdf.Array(bounds)
                group.Group = pdf.Dictionary(S=pdf.Name.Transparency, I=True)
                group.Resources = pdf.Dictionary(XObject=pdf.Dictionary(Mark=form))
                groups[form.objgen] = group
            artwork = [(groups[form.objgen], bounds) for form, bounds in artwork]
        for number, art in zip(selection, artwork):
            place(document.pages[number - 1], art, opacity_state, args, figure)

        # Finish and reopen the derivative before publishing it to a fresh destination.
        with tempfile.TemporaryFile() as staging:
            document.save(staging, min_version='1.4' if image or opacity_state is not None else '',
                          compress_streams=False, stream_decode_level=pdf.StreamDecodeLevel.none)
            staging.seek(0)
            with pdf.open(staging) as reopened:
                if len(reopened.pages) != len(document.pages):
                    raise ValueError('Unexpected output page count')
            staging.seek(0)
            destination = args.output.open('xb')
            try:
                with destination:
                    shutil.copyfileobj(staging, destination)
                    destination.flush()
            except BaseException:
                args.output.unlink(missing_ok=True)
                raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path)
    parser.add_argument('output', type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--bates-prefix', help='prefix for sequential identifiers, including an empty prefix')
    mode.add_argument('--text', help='one line of text')
    mode.add_argument('--stamp-pdf', type=Path, help='static single-page artwork')
    mode.add_argument('--stamp-image', type=Path, help='static PNG or JPEG artwork')
    mode.add_argument('--signature-image', type=Path, help='handwritten signature appearance on one page')
    mode.add_argument('--paginate', action='store_true', help='add visible page numbers')
    parser.add_argument('--signature-alt', help='descriptive alternate text for a signature on a tagged PDF')
    parser.add_argument('--lang', choices=PAGE_LABEL_TEMPLATES, help='default pagination label language (default: en)')
    parser.add_argument('--page-label', help='custom pagination text with {page} and optional {total}')
    parser.add_argument('--start', type=int, default=1)
    parser.add_argument('--digits', type=int, default=6)
    parser.add_argument('--pages', help='physical pages, e.g. 2-5,8; numbered in document order')
    parser.add_argument('--position', default='bottom-right', choices=[
        'top-left', 'top-center', 'top-right', 'center', 'bottom-left', 'bottom-center', 'bottom-right'])
    parser.add_argument('--inset', type=float, default=18, help='physical points from visible edge')
    parser.add_argument('--x', type=float, help='distance from the left visible edge in physical points')
    parser.add_argument('--y', type=float, help='distance from the top visible edge in physical points')
    parser.add_argument('--width', type=float, help='artwork width before rotation, in physical points')
    parser.add_argument('--color', help='text color in #RRGGBB format')
    parser.add_argument('--opacity', type=float, default=1, help='stamp opacity from greater than 0 to 1')
    parser.add_argument('--rotation', type=float, default=0, help='counterclockwise rotation in displayed degrees')
    parser.add_argument('--skip-cover', action='store_true', help='exclude physical page 1 from pagination')
    parser.add_argument('--number-style', choices=['decimal', 'roman', 'roman-lower'])
    parser.add_argument('--font-size', type=float, default=10)
    parser.add_argument('--font-file', type=Path)
    parser.add_argument('--artifact', action='store_true', help='mark decorative text/artwork as a PDF artifact')
    args = parser.parse_args()
    try:
        stamp(args)
    except (OSError, ValueError, pdf.PdfError, ImportError) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()
