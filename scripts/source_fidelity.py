"""Compare the observable Markdown content with text and cells in the rendered PDF."""
from collections import Counter
import re
from statistics import median
from types import SimpleNamespace
import unicodedata

from check_layout import VerticalIntervals, page_frame
from table_fidelity import INLINE_REVIEW, assess_tables, normalized, source_table, table_inventory


LIST_PREFIX = r"(?:[•◦▪–—*+-]|\(?\d+(?:\.\d+)*[.)]|[A-Za-z][.)])\s+"
TOC_LEADER = re.compile(r"(?:\.\s*){4,}(?:\u2060?\d+)?$")


def inventory(ast, nodes, inline_text):
    anchors, tables = [], []
    manual = Counter()

    def visit(blocks):
        for block in blocks:
            kind, content = block["t"], block.get("c")
            if kind in {"Plain", "Para", "Header"}:
                inlines = content[2] if kind == "Header" else content
                nested = Counter(item["t"] for item in nodes(inlines) if item["t"] in INLINE_REVIEW)
                # Unsupported inline objects can change the PDF text and its order.
                if nested:
                    manual.update(nested)
                    manual["text with complex inlines"] += 1
                    continue
                text = normalized(inline_text(inlines))
                if text:
                    anchors.append(("headings" if kind == "Header" else "plain paragraphs", text))
            elif kind in {"BlockQuote", "Div", "BulletList", "OrderedList", "DefinitionList"}:
                if kind in {"BlockQuote", "Div"}:
                    visit(content if kind == "BlockQuote" else content[1])
                elif kind == "DefinitionList":
                    for term, definitions in content:
                        if definitions and definitions[0] and definitions[0][0]["t"] in {"Plain", "Para"}:
                            first, *continuation = definitions[0]
                            visit([{"t": "Plain", "c": [*term, {"t": "Space"}, *first["c"]]}])
                            visit(continuation)
                            for entry in definitions[1:]:
                                visit(entry)
                        else:
                            visit([{"t": "Plain", "c": term}])
                            for entry in definitions:
                                visit(entry)
                else:
                    for entry in content if kind == "BulletList" else content[1]:
                        visit(entry)
            elif kind == "Table":
                if table := source_table(block, nodes, inline_text, manual):
                    tables.append(table)
                if normalized(inline_text(content[1])):
                    manual["table captions"] += 1
            elif kind not in {"Null", "HorizontalRule"}:
                manual[kind] += 1

    visit(ast["blocks"])
    for key in ("title", "subtitle", "author", "date", "abstract"):
        if key in ast.get("meta", {}):
            manual["document metadata"] += 1
    return anchors, tables, manual


def toc_annotations(structure_text):
    """Use link object references inside tagged contents entries."""
    depth = None
    objects = set()
    for line in structure_text.splitlines():
        value = line.lstrip(" ")
        indent = len(line) - len(value)
        if depth is not None and indent <= depth:
            depth = None
        if re.match(r"TOC(?:\s|:|$)", value) and depth is None:
            depth = indent
        elif depth is not None and (match := re.fullmatch(r"Object (\d+) \d+", value)):
            objects.add(int(match[1]))
    return objects


def contents_regions(page, lines, width, toc_objects):
    from pymupdf import LINK_GOTO, LINK_NAMED

    links = [link for link in page.get_links() if link["kind"] in (LINK_GOTO, LINK_NAMED)]
    if toc_objects:
        return [link["from"] for link in links if link["xref"] in toc_objects]
    # WeasyPrint exposes the generated navigation as a tagged list. Its links
    # cover a long dotted leader and the page number as well as the label.
    leaders = [(box, text) for box, text in lines if box.width >= width / 4 and TOC_LEADER.search(text)]
    page_numbers = [box for box, text in lines if text.isdecimal()]
    regions = []
    for link in links:
        region = link["from"]
        for box, text in leaders:
            if covers_line(region, box) and (text[-1].isdecimal() or any(
                covers_line(region, number) and 0 <= number.x0 - box.x1 <= 8
                and abs(number.y0 - box.y0) < 2 for number in page_numbers
            )):
                regions.append(region)
                break
    return regions


def covers_line(region, line):
    middle = (line.y0 + line.y1) / 2
    return (region.y0 - 1 <= middle <= region.y1 + 1
            and min(region.x1, line.x1) - max(region.x0, line.x0) >= 0.8 * line.width)


def note_patterns(ast, nodes, inline_text):
    patterns = []
    for node in nodes(ast["blocks"]):
        if node["t"] != "Note":
            continue
        blocks = node["c"]
        if any(block["t"] not in {"Plain", "Para"} for block in blocks):
            continue
        content = normalized(" ".join(inline_text(block) for block in blocks))
        if content:
            expression = r"\s+".join(map(word_pattern, content.split()))
            patterns.append(re.compile(rf"(?P<marker>\d+[.)]?\s*)?{expression}"))
    return patterns


def footnote_regions(lines, patterns, bottom):
    """Separate source-matched trailing notes using typography and position."""
    if not patterns:
        return [], []
    trailing = sorted(((box, text) for box, text in lines if box.y1 >= bottom - 100),
                      key=lambda line: (line[0].y0, line[0].x0))
    if not trailing or trailing[-1][0].y1 < bottom - 18:
        return [], []
    body_heights = [box.height for box, _ in lines if box.y1 < bottom - 100]
    body_height = median(body_heights) if body_heights else 0
    confirmed, ambiguous = [], []
    while trailing:
        for start in range(len(trailing) - 1, -1, -1):
            tail = trailing[start:]
            text = "\n".join(line for _, line in tail)
            match = next((match for pattern in patterns if (match := pattern.fullmatch(text))), None)
            if match:
                smaller = all(box.height <= body_height * .95 for box, _ in tail)
                regions = confirmed if match["marker"] and smaller else ambiguous
                regions.extend(box for box, _ in tail)
                del trailing[start:]
                break
        else:
            break
    return confirmed, ambiguous


class PageText:
    """Share one text extraction per page across publication checks."""

    def __init__(self):
        self.blocks = {}
        self.annotations = {}

    def read(self, page, links=None):
        from pymupdf import TEXTFLAGS_DICT, TEXT_PRESERVE_IMAGES

        number = page.number
        if number not in self.blocks:
            textpage = page.get_textpage(flags=TEXTFLAGS_DICT & ~TEXT_PRESERVE_IMAGES)
            self.blocks[number] = textpage.extractDICT()["blocks"]
            if links is None:
                links = [link for link in page.get_links() if link.get("uri")]
            self.annotations[number] = page_annotations(page, links, textpage) if links else []
        return self.blocks[number]


def body_lines(document, layout_text, profile, paper, has_toc, toc_objects, notes, *, page_text=None,
               sort_orders=(False, True)):
    from pymupdf import Rect

    page_text = page_text or PageText()
    args = SimpleNamespace(profile=profile, paper=paper, gallery=False,
                           margins=getattr(page_text, "margins", None))
    weasy = document.metadata.get("producer", "").startswith("WeasyPrint")
    orderings = [([], []) for _ in sort_orders]
    layout_pages = layout_text.split("\f")
    for number, page in enumerate(document, 1):
        _, (top, right, bottom, left) = page_frame(args, page.rect, number, weasy)
        bottom = page.rect.height - bottom
        layout_page = layout_pages[number - 1] if number <= len(layout_pages) else ""
        # Typst can encode a discretionary hyphen as an empty MuPDF span.
        # Poppler retains the soft hyphen. Only reattach it on matching lines.
        poppler_hyphens = Counter(normalized(line) for line in layout_page.splitlines()
                                  if line.rstrip().endswith("\u00ad"))
        rotation = page.rotation_matrix
        for sort, (output, tentative) in zip(sort_orders, orderings):
            soft_breaks = poppler_hyphens.copy()
            blocks = page_text.read(page)
            if sort:
                blocks = sorted(blocks, key=lambda block: (block["bbox"][3], block["bbox"][0]))
            lines = []
            for block in blocks:
                for line in block.get("lines", ()):
                    box = Rect(line["bbox"]) * rotation
                    middle = (box.y0 + box.y1) / 2
                    if not top - 1 <= middle <= bottom + 1:
                        continue
                    raw = "".join(span["text"] for span in line["spans"])
                    text = normalized(raw)
                    if text:
                        hyphenated = raw.rstrip().endswith("\u00ad") or soft_breaks[text] > 0
                        if hyphenated:
                            soft_breaks[text] -= 1
                        lines.append((box, text + "\u00ad" if hyphenated else text))
            toc = contents_regions(page, lines, page.rect.width - left - right, toc_objects) if has_toc else ()
            footnotes, ambiguous = footnote_regions(lines, notes, bottom)
            for box, text in lines:
                if box in footnotes or any(covers_line(region, box) for region in toc):
                    continue
                output.append(text)
                if box not in ambiguous:
                    tentative.append(text)
    return orderings


def cjk_break(left, right):
    if not right or (left.isascii() and right.isascii()):
        return False
    wide = any(unicodedata.east_asian_width(char) in {"W", "F"} for char in (left, right))
    return (wide and unicodedata.category(left) not in {"Ps", "Pi"}
            and unicodedata.category(right) not in {"Pe", "Pf", "Po", "Mn", "Mc"}
            and right not in "ー々ぁぃぅぇぉっゃゅょァィゥェォッャュョ")


def word_pattern(word):
    parts = []
    for index, char in enumerate(word):
        following = word[index + 1:index + 2]
        literal = re.escape(char)
        if char in "-‐" and index and word[index - 1].isalnum() and following.isalnum():
            # Keep source hyphens, including those in hyphenated identifiers.
            literal = rf"(?:{literal}|[-‐]\n)"
        elif cjk_break(char, following):
            literal += r"\n?"
        elif char.isalpha() and following.isalpha():
            literal += r"(?:[-‐\u00ad]\n)?"
        parts.append(literal)
    return "".join(parts)


def prose_findings(anchors, flow):
    flow = flow.replace("\u200b", "")
    cursor = 0
    findings = []
    for index, (kind, expected) in enumerate(anchors, 1):
        expression = r"\s+".join(map(word_pattern, expected.replace("\u200b", "").split()))
        if kind == "headings" or len(expected) < 30:
            expression = rf"^[ \t]*(?:{LIST_PREFIX})?{expression}[ \t]*$"
        else:
            expression = rf"(?<!\w){expression}(?!\w)"
        pattern = re.compile(expression, re.MULTILINE)
        match = pattern.search(flow, cursor)
        if match:
            cursor = match.end()
        else:
            seen = pattern.search(flow) is not None
            findings.append({
                "code": "anchor-occurrence-unverified" if seen else "body-text-unverified",
                "assessment": "inconclusive" if seen else "text-not-found",
                "kind": kind, "source_occurrence": index, "expected": expected,
            })
    return findings


def assess_prose(anchors, lines, tentative):
    findings = prose_findings(anchors, "\n".join(lines))
    if findings and len(lines) != len(tentative):
        unverified = {item["source_occurrence"] for item in prose_findings(anchors, "\n".join(tentative))}
        for item in findings:
            if item["source_occurrence"] not in unverified:
                item.update(assessment="inconclusive", reason="Footnote boundary could not be established.")
    return findings


def annotated_links(document, page_text=None):
    """Recover the text covered by each URI annotation, at glyph granularity."""
    page_text = page_text or PageText()

    annotations = []
    for page in document:
        if page.number not in page_text.annotations:
            links = [link for link in page.get_links() if link.get("uri")]
            if not links:
                continue
            page_text.read(page, links)
        annotations.extend(page_text.annotations[page.number])
    return annotations


def page_annotations(page, links, textpage):
    annotations = []
    lines = [line for block in textpage.extractRAWDICT()["blocks"] for line in block.get("lines", ())]
    intervals = VerticalIntervals((line["bbox"][1], line["bbox"][3]) for line in lines)
    derotate = page.derotation_matrix
    seen = set()
    targets = [(link["from"] * derotate, link["uri"]) for link in links]
    for box, uri in sorted(targets, key=lambda item: (item[0].y0, item[0].x0)):
        identity = (uri, tuple(round(coord, 2) for coord in box))
        if identity in seen:
            continue
        seen.add(identity)
        parts = []
        for index in intervals.overlaps(box.y0, box.y1):
            line = lines[index]
            x0, y0, x1, y1 = line["bbox"]
            if x0 >= box.x1 or x1 <= box.x0 or y0 >= box.y1 or y1 <= box.y0:
                continue
            chars = []
            for span in line["spans"]:
                for char in span["chars"]:
                    left, top, right, bottom = char["bbox"]
                    if (box.x0 - .2 <= (left + right) / 2 <= box.x1 + .2
                            and box.y0 - 1 <= (top + bottom) / 2 <= box.y1 + 1):
                        chars.append(char["c"])
            if chars:
                parts.append("".join(chars))
        annotations.append((uri, normalized(" ".join(parts)), page.number + 1, box))
    return annotations


NON_ASCII_ESCAPE = re.compile(r"(?:%[89A-Fa-f][0-9A-Fa-f])+")


def link_identity(target):
    """Compare a source address with the engine's encoded form of the same address."""
    def restore(match):
        try:
            return bytes(int(value, 16) for value in re.findall(r"[0-9A-Fa-f]{2}", match.group(0))).decode("utf-8")
        except UnicodeDecodeError:
            return match.group(0)
    # Decode only escapes of non-ASCII bytes, so reserved characters keep the
    # meaning the source gave them, and compare precomposed accents as one form.
    return unicodedata.normalize("NFC", NON_ASCII_ESCAPE.sub(restore, target))


def assess_links(document, ast, nodes, inline_text, manual, page_text=None):
    links = []
    for node in nodes(ast["blocks"]):
        if node["t"] != "Link":
            continue
        _, content, (target, _) = node["c"]
        if not target.startswith(("https://", "http://", "mailto:")):
            manual["internal or relative links"] += 1
        elif not (label := normalized(inline_text(content))) or any(item["t"] == "Image" for item in nodes(content)):
            manual["non-text external links"] += 1
        else:
            links.append((target, label))
    if not links:
        return 0, []
    annotations = annotated_links(document, page_text)
    annotation_indices = {}
    identity_of = []
    for index, (target, _, _, _) in enumerate(annotations):
        identity = link_identity(target)
        identity_of.append(identity)
        annotation_indices.setdefault(identity, []).append(index)
    claimed = set()
    problems = []
    # Match the complete labels first. Engines can emit a separate annotation
    # per rendered line when one source link wraps.
    for occurrence, (target, label) in sorted(enumerate(links, 1), key=lambda item: -len(item[1][1])):
        expression = r"\s+".join(map(word_pattern, label.split()))
        pattern = re.compile(expression)
        match = None
        identity = link_identity(target)
        for index in annotation_indices.get(identity, ()):
            combined = []
            for offset in range(index, len(annotations)):
                uri, text, page, box = annotations[offset]
                if offset in claimed or identity_of[offset] != identity or not text:
                    break
                if offset > index:
                    _, _, prior_page, prior_box = annotations[offset - 1]
                    if (page != prior_page or box.y0 <= prior_box.y0 + 1
                            or box.y0 - prior_box.y1 > 1.5 * max(box.height, prior_box.height)):
                        break
                combined.append(text)
                if pattern.fullmatch("\n".join(combined)):
                    match = range(index, offset + 1)
                    break
                if len(" ".join(combined)) >= len(label) + len(combined):
                    break
            if match is not None:
                claimed.update(match)
                break
        if match is None:
            problems.append({"code": "external-link-missing" if identity not in annotation_indices else "external-link-label-unverified",
                             "assessment": "difference", "source_occurrence": occurrence,
                             "expected": target, "label": label})
    return len(links) - len(problems), sorted(problems, key=lambda item: item["source_occurrence"])


def source_checks(document, ast, nodes, inline_text, layout_text, *, profile="report", paper=None,
                  structure_text="", key_column=None, page_text=None):
    page_text = page_text or PageText()
    anchors, tables, manual = inventory(ast, nodes, inline_text)
    checked = Counter()
    problems = []
    if anchors:
        has_toc = bool(ast.get("meta", {}).get("omni-toc"))
        toc = toc_annotations(structure_text) if has_toc else ()
        notes = note_patterns(ast, nodes, inline_text)
        def score_order(sort):
            (body,) = body_lines(document, layout_text, profile, paper, has_toc, toc, notes,
                                 page_text=page_text, sort_orders=(sort,))
            return assess_prose(anchors, *body)

        prose = score_order(False)
        if prose:
            prose = min(prose, score_order(True),
                        key=lambda items: (len(items), sum(item["assessment"] != "inconclusive" for item in items)))
        checked.update(kind for kind, _ in anchors)
        checked.subtract(finding["kind"] for finding in prose)
        problems.extend(prose)
    summaries = []
    advisories = []
    if tables:
        for summary, findings, warnings in assess_tables(document, tables, structure_text, key_column, layout_text):
            summaries.append(summary)
            checked["simple table rows"] += summary["rows_verified"]
            checked["partially verified table rows"] += summary["rows_partially_verified"]
            problems.extend(findings)
            advisories.extend(warnings)
    checked["external link destinations"], findings = assess_links(document, ast, nodes, inline_text, manual, page_text)
    problems.extend(findings)
    checked = +checked
    status = ("fail" if any(item["assessment"] != "inconclusive" for item in problems)
              else "inconclusive" if problems else "partial" if checked and manual
              else "pass" if checked else "manual-review" if manual else "not-applicable")
    report = {"status": status, "checked": dict(checked), "manual_review": dict(manual), "findings": problems,
              "tables": summaries, "advisories": advisories}
    if summaries:
        report["table_inventory"] = table_inventory(summaries)
    return report
