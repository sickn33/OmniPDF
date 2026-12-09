"""Check whether selectable PDF glyphs contribute legible marks to the page."""
from collections import defaultdict
from math import ceil, floor
import unicodedata


def glyphs(pdf, page, regions):
    flags = (pdf.TEXTFLAGS_RAWDICT & ~pdf.TEXT_PRESERVE_IMAGES) | pdf.TEXT_ACCURATE_BBOXES
    # The small-glyph-height path shifts the precise outline extents for some
    # fonts. Get accurate glyph shapes with that fallback disabled.
    old = pdf.TOOLS.set_small_glyph_heights()
    pdf.TOOLS.set_small_glyph_heights(False)
    try:
        blocks = page.get_text("rawdict", flags=flags)["blocks"]
    finally:
        pdf.TOOLS.set_small_glyph_heights(old)
    for block in blocks:
        for line in block.get("lines", ()):
            for span in line["spans"]:
                for char in span["chars"]:
                    if (not char.get("synthetic") and char["c"].isprintable()
                            and not char["c"].isspace() and not unicodedata.combining(char["c"])
                            and in_regions(pdf, char["origin"], regions)):
                        yield char, span


def in_regions(pdf, origin, regions):
    return regions is None or any(pdf.Point(origin) in region for region in regions)


def glyph_key(origin, char):
    return tuple(round(value, 2) for value in origin), char


def transparent_glyphs(pdf, traces, regions):
    unpainted = [run for run in traces if run["type"] == 3 or run["opacity"] <= .01]
    transparent = set()
    for run in unpainted:
        for codepoint, _, origin, _ in run["chars"]:
            char = chr(codepoint)
            if char.isprintable() and not char.isspace() and in_regions(pdf, origin, regions):
                transparent.add(glyph_key(origin, char))
    if transparent:
        # A fill/stroke pair may intentionally suppress one paint operation.
        for run in traces:
            if run["type"] != 3 and run["opacity"] > .01:
                transparent.difference_update(glyph_key(origin, chr(codepoint))
                                              for codepoint, _, origin, _ in run["chars"])
    return transparent


def comparison_renders(pdf, page, matrix):
    render = dict(matrix=matrix, colorspace=pdf.csGRAY, annots=False)
    raster = page.get_pixmap(**render)
    with pdf.open() as clone:
        clone.insert_pdf(page.parent, from_page=page.number, to_page=page.number,
                         links=False, widgets=False, annots=False)
        stripped = clone[0]
        clip = stripped.rect * stripped.derotation_matrix
        stripped.add_redact_annot(clip, fill=False, cross_out=False)
        stripped.apply_redactions(images=pdf.PDF_REDACT_IMAGE_NONE,
                                  graphics=pdf.PDF_REDACT_LINE_ART_NONE,
                                  text=pdf.PDF_REDACT_TEXT_REMOVE)
        backdrop = stripped.get_pixmap(**render)

    if next(page.annots(), None) is not None or next(page.widgets(), None) is not None:
        # Paint the same original appearances over both rasters. MuPDF's Print
        # usage evaluates /Print independently of /NoView, including for fields.
        mupdf = pdf.mupdf
        source = mupdf.pdf_page_from_fz_page(page.this)
        transform = mupdf.FzMatrix(*matrix)
        for pixmap in (raster, backdrop):
            device = mupdf.fz_new_draw_device(mupdf.FzMatrix(), pixmap.this)
            try:
                cookie = mupdf.FzCookie()
                mupdf.pdf_run_page_annots_with_usage(source, device, transform, "Print", cookie)
                mupdf.pdf_run_page_widgets_with_usage(source, device, transform, "Print", cookie)
            finally:
                mupdf.fz_close_device(device)
    return raster, backdrop


# Compare linear luminance as well as 8-bit tone distance, since equal 8-bit
# distances can offer very different contrast against light and dark papers.
LUMINANCE = tuple(.05 + ((value / 255 + .055) / 1.055) ** 2.4 if value > 10
                  else .05 + value / 255 / 12.92 for value in range(256))
LOW_INK_LIMIT = tuple(max((ink for ink in range(paper + 1)
                          if paper - ink >= 28 and LUMINANCE[paper] >= 2.25 * LUMINANCE[ink]),
                         default=-1) for paper in range(256))
HIGH_INK_LIMIT = tuple(min((ink for ink in range(paper, 256)
                           if ink - paper >= 28 and LUMINANCE[ink] >= 2.25 * LUMINANCE[paper]),
                          default=256) for paper in range(256))


def ink_in_glyph(box, raster, final, backdrop, *, narrow_mark):
    # Use pixel centers in the glyph's advance so an adjacent glyph cannot
    # satisfy the check merely by touching the outside of its rectangle.
    left = max(raster.x, ceil(box.x0 - .5))
    right = min(raster.x + raster.width, floor(box.x1 + .5))
    if left >= right:
        return None
    top = max(raster.y, floor(box.y0))
    bottom = min(raster.y + raster.height, ceil(box.y1))
    if top >= bottom:
        return None
    contrast_rows = 0
    low, high, difference = 255, 0, 0
    stride = raster.stride
    # Some embedded fonts report the full em for punctuation even when
    # precise boxes are requested. A period or hyphen only needs one row.
    required_rows = 1 if narrow_mark else max(1, (bottom - top) // 3)
    for y in range(top, bottom):
        start = (y - raster.y) * stride + left - raster.x
        end = start + right - left
        for pixel, paper in zip(final[start:end], backdrop[start:end]):
            if pixel <= LOW_INK_LIMIT[paper] or pixel >= HIGH_INK_LIMIT[paper]:
                contrast_rows += 1
                if contrast_rows >= required_rows:
                    return None
                break

    for y in range(top, bottom):
        start = (y - raster.y) * stride + left - raster.x
        end = start + right - left
        for pixel, paper in zip(final[start:end], backdrop[start:end]):
            if pixel <= LOW_INK_LIMIT[paper] or pixel >= HIGH_INK_LIMIT[paper]:
                break
            difference = max(difference, abs(pixel - paper))
            low, high = min(low, paper), max(high, paper)
    return low, high, difference, contrast_rows


def rendered_text_findings(pdf, page, traces=None, *, regions=None):
    """Return findings for glyphs whose origins lie in the unrotated page regions."""
    if not getattr(pdf, "TEXT_ACCURATE_BBOXES", 0):
        return {"text-visibility-unavailable": "Update PyMuPDF to inspect rendered glyph visibility."}
    regions = tuple(pdf.Rect(region) for region in regions) if regions is not None else None
    items = list(glyphs(pdf, page, regions))
    findings = {}
    unpainted = transparent_glyphs(pdf, page.get_texttrace() if traces is None else traces, regions)
    if unpainted:
        _, label = min(unpainted)
        findings["text-invisible"] = f"A selectable glyph is transparent or uses invisible text rendering: {label!r}."
    if not items:
        return findings

    rotation = page.rotation_matrix
    rect = page.rect
    scale = min(2, 3000 / max(rect.width, rect.height))
    matrix = pdf.Matrix(scale, scale)
    raster, backdrop = comparison_renders(pdf, page, matrix)
    if backdrop.irect != raster.irect:
        findings["text-visibility-unavailable"] = "The background render differs from the original page bounds."
        return findings
    final, papers = raster.samples, backdrop.samples
    transform = rotation * matrix
    missing = defaultdict(list)
    for char, span in items:
        box = pdf.Rect(char["bbox"])
        if box.is_empty or box * rotation not in rect:
            continue
        label = char["c"]
        if unpainted and glyph_key(char["origin"], label) in unpainted:
            continue
        narrow_mark = unicodedata.category(label).startswith("P") or label in "−=·"
        ink = ink_in_glyph(box * transform, raster, final, papers, narrow_mark=narrow_mark)
        if ink is not None:
            missing[id(span)].append((char, span, box, ink))

    for failed in missing.values():
        # The exact box of an isolated punctuation mark can enclose less than
        # one stable raster row (for example a period at very small sizes).
        for char, span, box, (low, high, difference, rows) in failed:
            label = char["c"]
            if box.height < 1 and (len(span["chars"]) > 1 and len(failed) == 1):
                continue
            displayed = box * rotation
            place = f"{label!r} near x={displayed.x0:.1f}, y={displayed.y0:.1f} pt."
            if not span.get("alpha", 255):
                # Identified directly from PDF text operations above.
                continue
            if difference <= 8 and high <= 8 and span["color"] <= 0x080808:
                code, message = "text-invisible-on-dark-background", "Dark glyph leaves no contrasting marks"
            elif difference <= 8 and low >= 247 and span["color"] >= 0xf7f7f7:
                code, message = "text-invisible-on-light-background", "Light glyph leaves no contrasting marks"
            elif difference > 8 or rows:
                code, message = "text-low-contrast", "Too little legible ink remains for"
            else:
                code, message = "text-obscured", "No visible ink survives for"
            findings.setdefault(code, f"{message} {place}")
    return findings
