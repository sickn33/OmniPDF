"""Flag common layout defects in a freshly typeset PDF."""
import argparse
from bisect import bisect_left, bisect_right
from itertools import accumulate
from collections import Counter, defaultdict
from dataclasses import dataclass
import json
import math
from pathlib import Path
import re
from statistics import median
import subprocess
import sys
import unicodedata

from authoring_config import MM, PAPER_POINTS as PAPER_SIZES, paper_points
from rendered_text import rendered_text_findings
from table_geometry import table_geometry_findings
from tool_runtime import executable_path


# Displayed trim and top, right, bottom, left body margins, in points.
# These mirror assets/print.css, assets/book.css, assets/typeset-profiles.css
# and assets/omnipdf.typst. The native examples have two distinct frames.
REPORT_MARGINS = (22 * MM, 24 * MM, 23 * MM, 24 * MM)
PROFILES = {
    "report": (PAPER_SIZES["a4"], REPORT_MARGINS),
    "book": (PAPER_SIZES["a5"], (19 * MM, 16 * MM, 22 * MM, 22 * MM)),
    "letter": (PAPER_SIZES["a4"], (25 * MM, 25 * MM, 28 * MM, 25 * MM)),
    "thesis": (PAPER_SIZES["letter"], (72, 72, 72, 72)),
    "scientific-article": (PAPER_SIZES["a4"], (20 * MM, 18 * MM, 20 * MM, 18 * MM)),
    "latex-preprint": (PAPER_SIZES["a4"], (20 * MM, 22 * MM, 21 * MM, 22 * MM)),
    "manual": (PAPER_SIZES["a4"], (22 * MM, 21 * MM, 23 * MM, 21 * MM)),
    "contract": (PAPER_SIZES["a4"], (22 * MM, 21 * MM, 23 * MM, 21 * MM)),
    "cv": (PAPER_SIZES["a4"], (18 * MM, 19 * MM, 18 * MM, 19 * MM)),
    "invoice": (PAPER_SIZES["a4"], (19 * MM, 20 * MM, 19 * MM, 20 * MM)),
    "slides": ((864, 486), (46.8, 57.6, 46.8, 57.6)),
    "poster": ((420 * MM, 594 * MM), (22 * MM,) * 4),
    "large-print": (PAPER_SIZES["a4"], (23 * MM, 25 * MM, 23 * MM, 25 * MM)),
}
GALLERY_FRAMES = {
    "report": (PAPER_SIZES["a4"], (22 * MM, 21 * MM, 23 * MM, 21 * MM)),
    "book": ((432, 648), (18 * MM, 18 * MM, 20 * MM, 23 * MM)),
}
FIXED_PAPER = {"slides", "latex-preprint"}
DISPLAY_PROFILES = {"slides", "poster"}
PREPRINT_FONT = re.compile(r"(?:lm(?:roman|sans|mono|math)|latinmodern|msam|msbm|eufm)")
TEMPLATE_FIELD = re.compile(r"@@[A-Z_]+@@")
FONT_COLUMNS = re.compile(
    r"(.+?)\s+((?:CID )?(?:Type [013]C?|TrueType)(?: \(OT\))?|unknown)\s+"
    r"(.+?)\s+(yes|no)\s+(yes|no)\s+(yes|no)\s+(\d+)\s+(\d+)\s*$", re.I
)
TEX = re.compile(
    r"(?<!\\)\$\$|\\[()[\]]|"
    r"\\(?:begin|end|frac|dfrac|tfrac|sqrt|sum|prod|int|lim|infty|"
    r"alpha|beta|gamma|delta|lambda|mu|pi|sigma|theta|phi|omega|"
    r"mathbf|mathrm|text|operatorname|left|right|cdot|times|pm|leq|geq|neq)\b"
)
INLINE_MATH = re.compile(r"(?<![\\$])\$(?![\s$])([^$\n]{1,140}?)(?<!\s)\$(?!\$)")
FOLIO = re.compile(r"\s*[-–—]?\s*(?:\d+|[ivxlcdm]+)\s*[-–—]?\s*", re.I)
FONT_DIR = Path(__file__).resolve().parents[1] / "assets" / "fonts"
SENTENCE_END = re.compile(r"""[.!?…]["'”’»)]*$""")


@dataclass
class Line:
    text: str
    bounds: object
    center_y: float
    size: float
    bold: bool
    area: str
    face: str
    italic: bool
    left_to_right: bool


class VerticalIntervals:
    """Find overlapping vertical intervals and return their original indices."""

    def __init__(self, intervals):
        ordered = sorted((start, end, index) for index, (start, end) in enumerate(intervals))
        self.starts = [start for start, _, _ in ordered]
        self.max_ends = list(accumulate((end for _, end, _ in ordered), max))
        self.ordered = ordered

    def overlaps(self, top, bottom):
        first = bisect_right(self.max_ends, top)
        last = bisect_left(self.starts, bottom)
        return sorted(index for _, end, index in self.ordered[first:last] if end > top)


def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).split())


def font_key(name):
    name = re.sub(r"-Identity-[HV]$", "", name, flags=re.I)
    return re.sub(r"[^a-z0-9]", "", name.casefold())


def bundled_font_names():
    names = set()
    for path in FONT_DIR.iterdir():
        if path.suffix not in {".otf", ".ttf"}:
            continue
        family, _, style = path.stem.partition("-")
        # Typst uses PostScript names, while WeasyPrint can expose a Pango
        # family and style description such as Source-Serif-4-Bold-Italic.
        names.add(font_key(path.stem))
        if path.stem == "IBMPlexSans-SemiBold":
            names.add("ibmplexsanssmbld")  # Upstream PostScript name.
        if family == "BarlowCondensed":
            # Pango can report the width separately from the family name.
            names.add(font_key(f"{family}-{style}-Condensed"))
            if style == "Regular":
                names.add(font_key(f"{family}-Condensed"))
        if style == "Regular":
            names.add(font_key(family))
        elif style in {"It", "BoldIt"}:
            names.add(font_key(family + style.replace("It", "Italic")))
    return names


def raw_math(text):
    if TEX.search(text):
        return True
    for match in INLINE_MATH.finditer(text):
        value = match[1]
        # An opening price followed by another price is common in English.
        if re.fullmatch(r"[A-Za-z]", value) or re.search(r"[\\^_=<>+*/]|\s[-−]\s", value):
            return True
    return False


def font_inventory(path):
    executable = executable_path("pdffonts")
    if not executable:
        raise RuntimeError("Poppler pdffonts is required for the font check.")
    result = subprocess.run([executable, str(path.resolve())], capture_output=True,
                            encoding="utf-8", errors="replace", timeout=60, check=True)
    rows = result.stdout.splitlines()
    if len(rows) < 2 or not rows[0].startswith("name"):
        raise ValueError("Unrecognized pdffonts output.")
    fonts = []
    for row in rows[2:]:
        match = FONT_COLUMNS.fullmatch(row)
        if not match:
            raise ValueError(f"Unrecognized pdffonts font row: {row.strip()}")
        name, kind, encoding, embedded, subset, unicode_map, object_id, generation = match.groups()
        fonts.append(dict(
            name=re.sub(r"^[A-Z]{6}\+", "", name.strip()),
            type=kind.strip(), encoding=encoding.strip(),
            embedded=embedded == "yes", subset=subset == "yes", unicode_map=unicode_map == "yes",
            object_id=f"{object_id} {generation}",
        ))
    return fonts


def page_lines(pdf, page, frame):
    flags = pdf.TEXTFLAGS_RAWDICT & ~pdf.TEXT_PRESERVE_IMAGES
    data = page.get_text("rawdict", clip=pdf.INFINITE_RECT(), flags=flags)
    rotation = page.rotation_matrix
    for block in data["blocks"]:
        for line in block.get("lines", ()):
            spans = [span for span in line["spans"] if span.get("alpha", 255)]
            text = normalize("".join(char["c"] for span in spans for char in span["chars"]))
            if not text:
                continue
            bounds = pdf.Rect()
            visible_spans = []
            for span in spans:
                glyphs = [char for char in span["chars"] if not char["c"].isspace()]
                if glyphs:
                    # In justified text a trailing space can extend well
                    # beyond the margin even when every visible glyph fits.
                    boxes = [glyph["bbox"] for glyph in glyphs
                             if glyph["bbox"][0] < glyph["bbox"][2] and glyph["bbox"][1] < glyph["bbox"][3]]
                    if boxes:
                        x0, y0, x1, y1 = zip(*boxes)
                        bounds |= pdf.Rect(min(x0), min(y0), max(x1), max(y1)) * rotation
                    visible_spans.append((span, len(glyphs)))
            style = max(visible_spans, key=lambda span: span[1])[0]
            center_y = (bounds.y0 + bounds.y1) / 2
            area = "body"
            if center_y < frame.y0 and bounds.y1 <= frame.y0 + 1:
                area = "head"
            elif center_y > frame.y1 and bounds.y0 >= frame.y1 - 1:
                area = "foot"
            yield Line(text, bounds, center_y, style["size"], bool(style["flags"] & pdf.TEXT_FONT_BOLD),
                       area, font_key(style["font"]), bool(style["flags"] & pdf.TEXT_FONT_ITALIC),
                       line["dir"][0] > .99 and abs(line["dir"][1]) < .02)


def outside(box, frame, tolerance, *, horizontal_only=False):
    return (box.x0 < frame.x0 - tolerance or box.x1 > frame.x1 + tolerance
            or (not horizontal_only
                and (box.y0 < frame.y0 - tolerance or box.y1 > frame.y1 + tolerance)))


def page_frame(args, trim, number, is_weasyprint, *, wide_table=False):
    profile = args.profile
    size, margins = (
        GALLERY_FRAMES.get(profile, PROFILES[profile]) if args.gallery else PROFILES[profile]
    )
    orientation = getattr(args, "orientation", None)
    if args.paper:
        size = paper_points(args.paper, orientation)
    elif orientation:
        size = tuple(sorted(size, reverse=orientation == "landscape"))
    if trim.width > trim.height and not args.gallery and profile not in FIXED_PAPER:
        if wide_table or (not orientation and (not args.paper or args.paper in PAPER_SIZES)):
            size = tuple(sorted(size, reverse=True))
        # WeasyPrint's wide page inherits the base print frame except where
        # the named page defines its own margins (book and thesis).
        if (wide_table or not orientation) and is_weasyprint and profile not in {"book", "thesis", "poster", "large-print"}:
            margins = REPORT_MARGINS
    top, right, bottom, left = margins
    if profile == "book" and number % 2 == 0:
        right, left = left, right
    return size, args.margins or (top, right, bottom, left)


def sparse_page(pdf, page, body, frame, profile):
    # This avoids rendering ordinary text-heavy pages and gives figures and paths
    # a chance to count as content when there is little or no extractable text.
    if profile == "slides" and body:
        return False
    if len({round(line.center_y / 4) for line in body}) > 5:
        return False
    if sum(len(line.text) for line in body) > 320:
        return False
    scale = 0.35
    raster = page.get_pixmap(matrix=pdf.Matrix(scale, scale), colorspace=pdf.csGRAY, annots=False)
    window = (frame * pdf.Matrix(scale, scale)).irect & raster.irect
    # Trim the physical image to the body frame so furniture does not count.
    samples = raster.samples
    # The stock slide background fills the page. A blank dark slide must not
    # count its background as content. The top trim supplies the base tone.
    background = median(samples[:raster.width]) if profile == "slides" else 255
    ink_rows = []
    for row in range(window.y0, window.y1):
        start = (row - raster.y) * raster.stride + window.x0 - raster.x
        if sum(abs(sample - background) > 27 for sample in samples[start:start + window.width]) > 1:
            ink_rows.append(row)
    if len(ink_rows) <= window.height * 0.07:
        return True
    return ink_rows[-1] - ink_rows[0] <= window.height * 0.12


def reading_order(line):
    return line.center_y, line.bounds.x0


def heading_candidates(body, bookmarks, typical_size, profile):
    # Totals, key figures and display headlines can be prominent without
    # introducing any following content in an invoice or slide.
    use_type_size = profile not in {"invoice", "slides"} and typical_size is not None
    for line in body:
        if line.text in bookmarks:
            yield line
        elif use_type_size and len(line.text) <= 120 and (
            line.size >= typical_size * 1.24 or (line.bold and line.size >= typical_size * 1.12)
        ):
            yield line


def has_follower(line, candidates):
    return any(other.y0 >= line.bounds.y1 - 2
               and min(other.x1, line.bounds.x1) > max(other.x0, line.bounds.x0)
               for other in candidates)


def line_style(line):
    return line.face, round(line.size, 1), line.bold, line.italic


def book_prose_run(lines, typical_size):
    styles = {line_style(line) for line in lines}
    return len(styles) == 1 and all(
        line.left_to_right and not line.bold and not line.italic
        and abs(line.size - typical_size) < .15 for line in lines
    )


def book_distinction(body, bookmarks, typical_size, frame, number, add):
    if typical_size is None or len(body) < 3:
        return

    def full_prose(line):
        return (line.bounds.width >= frame.width * .86 and len(line.text) >= 35
                and abs(line.bounds.x0 - frame.x0) <= 2)

    # Compare against this page's near-full consecutive lines, where neither
    # a short paragraph ending nor a first-line indent distorts the cadence.
    pitch_samples = [
        second.center_y - first.center_y
        for first, second in zip(body, body[1:])
        if full_prose(first) and full_prose(second)
        and book_prose_run((first, second), typical_size)
        and typical_size <= second.center_y - first.center_y <= 1.65 * typical_size
    ]
    pitch = median(pitch_samples) if len(pitch_samples) >= 2 else None
    if pitch is not None:
        for upper, ending, start in zip(body, body[1:], body[2:]):
            if (full_prose(upper) and full_prose(start)
                    and ending.bounds.width <= frame.width * .75
                    and abs(ending.bounds.x0 - frame.x0) <= 2
                    and SENTENCE_END.search(ending.text) and start.text[0].isupper()
                    and book_prose_run((upper, ending, start), typical_size)
                    and abs(ending.center_y - upper.center_y - pitch) <= 1.5
                    and abs(start.center_y - ending.center_y - pitch) <= 1.5):
                add("paragraph-undifferentiated",
                    f"Likely new paragraph has the same inset and line spacing as its neighbors: "
                    f"{start.text[:100]}", page=number)
                break

    for heading, first, second in zip(body, body[1:], body[2:]):
        if (heading.text not in bookmarks or not heading.left_to_right
                or not book_prose_run((first, second), typical_size)
                or len(first.text) < 35 or len(second.text) < 35
                or abs(second.bounds.x0 - frame.x0) > 2
                or not typical_size <= second.center_y - first.center_y <= 1.65 * typical_size):
            continue
        heading_gap = first.bounds.y0 - heading.bounds.y1
        prose_gap = second.bounds.y0 - first.bounds.y1
        if (heading_gap < prose_gap - 1.5
                or (heading_gap <= prose_gap + 1 and line_style(heading) == line_style(first))):
            add("heading-undifferentiated",
                f"Outline heading merges with the following prose: {heading.text[:100]} "
                f"(gap {heading_gap:.1f} pt, prose line gap {prose_gap:.1f} pt).", page=number)
            break


def check_preprint(pdf, document, args, add):
    metadata = document.metadata
    title = metadata.get("title") or ""
    if not title.strip() or TEMPLATE_FIELD.search(title):
        add("preprint-title-metadata", "Set a resolved plain-text title in PDF metadata.", severity="error")
    author = (metadata.get("author") or "").strip()
    if TEMPLATE_FIELD.search(author) or (args.anonymous and author):
        add("preprint-author-metadata", "Unexpected author metadata in this export.", severity="error")
    heading = False
    for number, page in enumerate(document, start=1):
        content = page.get_text("dict", flags=pdf.TEXTFLAGS_TEXT)
        spans = [span for block in content["blocks"] for line in block.get("lines", ())
                 for span in line["spans"] if span["text"].strip()]
        if not spans:
            add("preprint-no-text", "Expected selectable manuscript text.", page=number, severity="error")
        if TEMPLATE_FIELD.search("".join(span["text"] for span in spans)):
            add("preprint-unfilled-field", "Unfilled LaTeX template marker.", page=number, severity="error")
        bold = [span for span in spans if span["flags"] & pdf.TEXT_FONT_BOLD]
        if number == 1:
            if not any("sans" in font_key(span["font"]) and abs(span["size"] - 14.35) < .3
                       and span["color"] == 0 for span in bold):
                add("preprint-title-style", "Expected a bold, black 14.35 pt sans-serif title.", page=1)
            if not any(normalize(span["text"]) == args.abstract_label
                       and abs(span["size"] - 9) < .3
                       and abs((span["bbox"][0] + span["bbox"][2] - page.rect.width) / 2) < 3
                       for span in bold):
                add("preprint-abstract", "Expected a centered, bold 9 pt abstract heading.", page=1)
        heading |= any("sans" in font_key(span["font"]) and abs(span["size"] - 12) < .3
                       and span["color"] == 0x152F41
                       and abs(span["bbox"][0] - 22 * MM) < 2 for span in bold)
    if not heading:
        add("preprint-section-style", "Expected a dark 12 pt sans-serif section heading on the 22 mm margin.")


def inspect(pdf, args, heads):
    with pdf.open(args.pdf) as document:
        return inspect_document(pdf, document, args, heads)


def inspect_document(pdf, document, args, heads):
    previous = pdf.TOOLS.set_small_glyph_heights()
    try:
        pdf.TOOLS.set_small_glyph_heights(True)
        return _inspect_document(pdf, document, args, heads)
    finally:
        pdf.TOOLS.set_small_glyph_heights(previous)


def _inspect_document(pdf, document, args, heads):
    fonts = font_inventory(args.pdf)
    findings = []
    summaries = []

    def add(code, message, *, page=None, severity="warning"):
        findings.append(dict(code=code, page=page, severity=severity, message=message))

    if not getattr(pdf, "TEXT_ACCURATE_BBOXES", 0):
        add("table-check-unavailable", "Update PyMuPDF to check ruled table rows for overlap.")

    allowed = bundled_font_names() if not args.allow_font else set()
    def family_key(name):
        return "".join(char for char in name.casefold() if char.isalnum())

    custom = {family_key(name) for name in args.custom_font}
    styles = re.compile(r"(?:regular|roman|bold|italic|oblique|thin|light|medium|semibold|black|heavy|"
                        r"extrabold|extralight|demibold|condensed|expanded|ps|mt|it)*")
    for font in fonts:
        if not font["embedded"]:
            add("font-unembedded", font["name"], severity="error")
        recognized = (any(name.casefold() in font["name"].casefold() for name in args.allow_font)
                      if args.allow_font else font_key(font["name"]) in allowed
                      or (args.profile == "latex-preprint" and PREPRINT_FONT.match(font_key(font["name"]))))
        actual = family_key(re.sub(r"-Identity-[HV]$", "", font["name"], flags=re.I))
        if not recognized and not any(actual.startswith(name) and styles.fullmatch(actual[len(name):])
                                      for name in custom):
            add("font-unexpected", font["name"], severity="error")
    for name in args.expect_font:
        if not any(name.casefold() in font["name"].casefold() for font in fonts):
            add("font-missing", name, severity="error")

    if not document.is_pdf or document.needs_pass or not len(document):
        raise ValueError("An unlocked PDF with at least one page is required.")
    if args.profile == "latex-preprint":
        check_preprint(pdf, document, args, add)
    specified = set(heads) | set(args.allow_blank) | set(args.allow_missing_head)
    if specified - set(range(1, len(document) + 1)):
        raise ValueError(f"Page numbers must be between 1 and {len(document)}.")

    bookmarks = defaultdict(set)
    for _, name, number in document.get_toc():
        bookmarks[number].add(normalize(name))

    sizes = Counter()
    prose_sizes = Counter()
    is_weasyprint = document.metadata.get("producer", "").startswith("WeasyPrint")
    for number, page in enumerate(document, start=1):
        trim = page.rect
        (width, height), margins = page_frame(args, trim, number, is_weasyprint)
        if trim.width > trim.height and width < height and hasattr(page, "find_tables"):
            # Wide evidence tables may occupy their own landscape sheet.
            if page.find_tables().tables:
                (width, height), margins = page_frame(args, trim, number, is_weasyprint, wide_table=True)
        if (not args.margins or args.paper or args.orientation) and (
            abs(trim.width - width) > 1 or abs(trim.height - height) > 1
        ):
            add("page-size-unexpected",
                f"Expected {width:.1f} × {height:.1f} pt, found "
                f"{trim.width:.1f} × {trim.height:.1f} pt.",
                page=number)
        top, right, bottom, left = margins
        frame = pdf.Rect(left, top, trim.width - right, trim.height - bottom)
        if frame.is_empty:
            raise ValueError(f"Margins leave no body area on page {number}.")

        lines = sorted(page_lines(pdf, page, frame), key=reading_order)
        body = [line for line in lines if line.area == "body"]
        for line in body:
            sizes[round(line.size, 1)] += min(len(line.text), 100)
            if len(line.text) >= 40 and not line.bold:
                prose_sizes[round(line.size, 1)] += len(line.text)
        images = [pdf.Rect(image["bbox"]) * page.rotation_matrix for image in page.get_image_info()]
        scan_page(pdf, page, number, frame, trim, lines, body, images, args, heads, add)
        summaries.append((body, images, frame))

    typical_size = (prose_sizes or sizes).most_common(1)[0][0] if sizes else None
    for number, (body, images, frame) in enumerate(summaries, start=1):
        for heading in heading_candidates(body, bookmarks[number], typical_size, args.profile):
            followers = [line.bounds for line in body if line is not heading]
            if not has_follower(heading, followers + images):
                add("heading-isolated", heading.text, page=number)
                break
        if args.profile == "book":
            book_distinction(body, bookmarks[number], typical_size, frame, number, add)

    return dict(pdf=str(args.pdf), pages=len(summaries), fonts=fonts, findings=findings)


def table_rule_collision(pdf, page, frame):
    """Find a ruled row boundary that cuts through text in multiple columns."""
    accurate = getattr(pdf, "TEXT_ACCURATE_BBOXES", 0)
    if not accurate:
        return None

    rotation = page.rotation_matrix
    rules = defaultdict(set)
    for path in page.get_cdrawings():
        if path["type"] != "s" or not 0 < path["width"] <= 1.5:
            continue
        for item in path["items"]:
            if item[0] != "l":
                continue
            start, end = (pdf.Point(point) * rotation for point in item[1:])
            if abs(start.y - end.y) >= .1 or not frame.y0 <= start.y <= frame.y1:
                continue
            left, right = sorted((start.x, end.x))
            if right - left >= frame.width * .35:
                rules[round(left, 1), round(right, 1)].add(round(start.y, 1))

    # A single underline or callout divider is not a pattern of table rules.
    candidates = [(left, right, y) for (left, right), rows in rules.items()
                  if len(rows) >= 3 for y in sorted(rows)]
    if not candidates:
        return None

    flags = (pdf.TEXTFLAGS_RAWDICT & ~pdf.TEXT_PRESERVE_IMAGES) | accurate
    glyphs = []
    for block in page.get_text("rawdict", flags=flags)["blocks"]:
        for line in block.get("lines", ()):
            for span in line["spans"]:
                if span.get("alpha", 255):
                    glyphs.extend(pdf.Rect(char["bbox"]) * rotation for char in span["chars"]
                                  if char["c"].isalnum())

    intervals = VerticalIntervals((box.y0 + .5, box.y1 - .5) for box in glyphs)
    for left, right, y in candidates:
        hits = [glyphs[i].x0 for i in intervals.overlaps(y, y)
                if left <= glyphs[i].x0 and glyphs[i].x1 <= right]
        if hits and max(hits) - min(hits) >= .15 * (right - left):
            return y
    return None


def prose_collision(lines):
    prose = sorted((line for line in lines if line.left_to_right and len(line.text) >= 20),
                   key=lambda line: line.center_y)
    for index, first in enumerate(prose):
        for following in range(index + 1, len(prose)):
            second = prose[following]
            delta = second.center_y - first.center_y
            if delta >= .45 * first.size:
                break
            overlap = min(first.bounds.x1, second.bounds.x1) - max(first.bounds.x0, second.bounds.x0)
            if (delta < .45 * second.size and overlap > .6 * min(first.bounds.width, second.bounds.width)
                    and first.text != second.text):
                return first
    return None


def scan_page(pdf, page, number, frame, trim, lines, body, images, args, heads, add):
    over_trim = []
    over_margin = []
    frontispiece = args.profile == "thesis" and number == 1
    running_head_expected = number in heads or (args.running_head and not frontispiece)
    for line in lines:
        furniture = line.area != "body" and (
            args.profile not in DISPLAY_PROFILES or (line.area == "head" and running_head_expected)
        )
        if outside(line.bounds, trim, args.tolerance):
            over_trim.append(line)
        elif outside(line.bounds, frame, args.tolerance, horizontal_only=furniture):
            over_margin.append(line)
    for code, selected, severity in (("text-outside-page", over_trim, "error"),
                                     ("text-in-margin", over_margin, "warning")):
        if selected:
            line = selected[0]
            box = ", ".join(f"{coordinate:.1f}" for coordinate in line.bounds)
            add(code, f"{len(selected)} line(s), first at [{box}] pt: {line.text[:120]}",
                page=number, severity=severity)
    if not args.allow_bleed and any(outside(box, frame, args.tolerance) for box in images):
        add("image-in-margin", "At least one image box crosses the body margins.", page=number)
    collision = table_rule_collision(pdf, page, frame) if body else None
    if collision is not None:
        add("table-text-overlap",
            f"A horizontal table rule crosses visible text near y={collision:.1f} pt.", page=number)
    collision = prose_collision(body)
    if collision:
        add("prose-text-overlap", f"Prose baselines are unusually close near y={collision.center_y:.1f} pt.",
            page=number, severity="error")
    traces = page.get_texttrace()
    for code, message in rendered_text_findings(pdf, page, traces).items():
        add(code, message, page=number, severity="error")
    for code, message in table_geometry_findings(pdf, page, frame, traces, args.min_table_font).items():
        add(code, message, page=number, severity="error")

    for line in lines:
        if raw_math(line.text):
            add("raw-tex", line.text[:140], page=number)
            break
    if number not in args.allow_blank and sparse_page(pdf, page, body, frame, args.profile):
        add("page-sparse", "Very little visible material in the body area.", page=number)

    header = [line.text for line in lines if line.area == "head"
              and (line.text == heads.get(number) or not FOLIO.fullmatch(line.text))]
    if number not in heads and (len(header) >= 3 or (len(header) >= 2 and sum(map(len, header)) > 110)):
        add("possible-prose-in-running-head", "Review the multiple lines of text in the top margin.", page=number)
    if number in heads:
        if heads[number] != " ".join(header):
            actual = ", ".join(header) or "(empty)"
            add("head-unexpected", f"Expected {heads[number]!r}, found {actual}.",
                page=number, severity="error")
    elif running_head_expected and number not in args.allow_missing_head and not header:
        add("head-missing", "No visible running-head text in the top margin.",
            page=number, severity="error")


class LayoutOptionsParser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def layout_options(argv=None):
    parser_type = argparse.ArgumentParser if argv is None else LayoutOptionsParser
    parser = parser_type(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--profile", choices=PROFILES, default="report")
    paper = parser.add_mutually_exclusive_group()
    paper.add_argument("--paper", type=str.lower,
                       help="Expected paper for a Markdown profile")
    paper.add_argument("--gallery", action="store_true",
                       help="Use the native example trim and body frame")
    parser.add_argument("--margins", type=float, nargs=4, metavar=("TOP", "RIGHT", "BOTTOM", "LEFT"),
                        help="Override all body margins in PDF points")
    parser.add_argument("--tolerance", type=float, default=3, help="Overflow tolerance in PDF points")
    parser.add_argument("--running-head", action="store_true",
                        help="Require a running head on every page except the thesis frontispiece")
    parser.add_argument("--allow-missing-head", type=int, action="append", default=[], metavar="PAGE")
    parser.add_argument("--expect-head", action="append", default=[], metavar="PAGE=TEXT",
                        help="Require specific text in the running head, even without --running-head")
    parser.add_argument("--allow-blank", type=int, action="append", default=[], metavar="PAGE",
                        help="Accept a blank or sparse body on the selected page")
    parser.add_argument("--allow-bleed", action="store_true", help="Allow image boxes outside body margins")
    parser.add_argument("--expect-font", action="append", default=[], metavar="TEXT",
                        help="Require an inventory name containing TEXT, case-insensitive")
    parser.add_argument("--orientation", choices=("portrait", "landscape"))
    parser.add_argument("--custom-font", action="append", default=[], metavar="FAMILY",
                        help="Allow this family in addition to the bundled fonts")
    parser.add_argument("--allow-font", action="append", default=[], metavar="TEXT",
                        help="Replace the bundled-font allowlist with supplied name substrings")
    parser.add_argument("--abstract-label", default="Abstract",
                        help="Expected abstract heading in the LaTeX preprint")
    parser.add_argument("--anonymous", action="store_true",
                        help="Require empty PDF author metadata in the LaTeX preprint")
    parser.add_argument("--min-table-font", type=float, default=8, metavar="PT",
                        help="Minimum type size in detected table cells (default: 8 pt)")
    parser.add_argument("--strict", action="store_true", help="Fail on review warnings as well as errors")
    parser.add_argument("--json", action="store_true", help="Emit a machine-readable report")
    args = parser.parse_args(argv)
    if args.profile != "latex-preprint" and (args.anonymous or args.abstract_label != "Abstract"):
        parser.error("--anonymous and --abstract-label apply to the LaTeX preprint.")
    if args.paper:
        try:
            paper_points(args.paper)
        except ValueError as error:
            parser.error(str(error))
    if (args.paper or args.orientation) and args.profile in FIXED_PAPER:
        parser.error(f"The {args.profile} profile has a fixed paper size.")
    if any(not math.isfinite(number) or number < 0 for number in [args.tolerance, *(args.margins or [])]):
        parser.error("Margins and tolerance must be finite and nonnegative.")
    if not math.isfinite(args.min_table_font) or args.min_table_font <= 0:
        parser.error("The table type minimum must be finite and positive.")
    if any(not any(c.isalnum() for c in name) for name in args.custom_font):
        parser.error("Custom font families must contain letters or digits.")
    if any(not text.strip() for text in args.expect_font + args.allow_font):
        parser.error("Font names must be nonempty.")
    heads = {}
    for value in args.expect_head:
        number, separator, text = value.partition("=")
        if not separator or not number.isascii() or not number.isdigit() or not normalize(text):
            parser.error("--expect-head needs PAGE=TEXT.")
        number = int(number)
        if number in heads:
            parser.error("Only one --expect-head is allowed per page.")
        heads[number] = normalize(text)

    return parser, args, heads


def main():
    parser, args, heads = layout_options()
    try:
        import pymupdf
    except ImportError as error:
        from pymupdf_runtime import find_pymupdf
        alternate = find_pymupdf(skip_current=True) if error.name == "pymupdf" else None
        if alternate:
            return subprocess.call([alternate, str(Path(__file__).resolve()), *sys.argv[1:]])
        parser.exit(2, f"Could not load PyMuPDF in {sys.executable}: {error}\n")
    try:
        report = inspect(pymupdf, args, heads)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        parser.exit(2, f"Could not check layout: {error}\n")
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        fonts = ", ".join(font["name"] for font in report["fonts"]) or "none"
        print(f"Checked {report['pages']} page(s). Font resources: {fonts}.")
        for finding in report["findings"]:
            location = f" page {finding['page']}" if finding["page"] else ""
            print(f"{finding['severity'].upper()}{location} [{finding['code']}] {finding['message']}")
        if not report["findings"]:
            print("No findings from the automated layout checks.")
    return int(any(finding["severity"] == "error" or args.strict for finding in report["findings"]))


if __name__ == "__main__":
    sys.exit(main())
