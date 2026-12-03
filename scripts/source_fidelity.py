"""Compare the observable Markdown content with text and cells in the rendered PDF."""
from collections import Counter
from contextlib import redirect_stdout
from dataclasses import dataclass
import re
from statistics import median
import sys
from types import SimpleNamespace
import unicodedata

from check_layout import page_frame


EXTRACTION_CHARACTERS = str.maketrans({"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "‐": "-"})
INLINE_REVIEW = {"Math", "Note", "Image", "Cite", "RawInline"}
LIST_PREFIX = r"(?:[•◦▪–—*+-]|\(?\d+(?:\.\d+)*[.)]|[A-Za-z][.)])\s+"
TOC_LEADER = re.compile(r"(?:\.\s*){4,}(?:\u2060?\d+)?$")


def normalized(text):
    return " ".join(unicodedata.normalize("NFC", text.translate(EXTRACTION_CHARACTERS)).replace("\u00ad", "").split())


def table_rows(table, nodes, inline_text):
    _, specs, head, bodies, foot = table["c"][1:]
    groups = [head[1], *(rows for body in bodies for rows in body[2:4]), foot[1]]
    rows = []
    for row in (item for group in groups for item in group):
        cells = row[1]
        if (len(cells) != len(specs) or any(cell[2:4] != [1, 1] for cell in cells)
                or len(cells) < 2):
            return None
        values = []
        for cell in cells:
            blocks = cell[4]
            if any(block["t"] not in {"Plain", "Para"} for block in blocks):
                return None
            if any(node["t"] in INLINE_REVIEW for node in nodes(blocks)):
                return None
            values.append(normalized(" ".join(inline_text(block) for block in blocks)))
        rows.append(tuple(values))
    if not rows or len(head[1]) != 1 or any(not cell for cell in rows[0]):
        return None
    return rows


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
                        visit([{"t": "Plain", "c": term}])
                        for entry in definitions:
                            visit(entry)
                else:
                    for entry in content if kind == "BulletList" else content[1]:
                        visit(entry)
            elif kind == "Table":
                rows = table_rows(block, nodes, inline_text)
                if rows is None:
                    manual["complex tables"] += 1
                else:
                    tables.append(rows)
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


def body_lines(document, layout_text, profile, paper, has_toc, toc_objects, notes):
    from pymupdf import Rect, TEXTFLAGS_DICT, TEXT_PRESERVE_IMAGES

    args = SimpleNamespace(profile=profile, paper=paper, gallery=False, margins=None)
    weasy = document.metadata.get("producer", "").startswith("WeasyPrint")
    orderings = (([], []), ([], []))
    layout_pages = layout_text.split("\f")
    for number, page in enumerate(document, 1):
        _, (top, right, bottom, left) = page_frame(args, page.rect, number, weasy)
        bottom = page.rect.height - bottom
        layout_page = layout_pages[number - 1] if number <= len(layout_pages) else ""
        # Typst can encode a discretionary hyphen as an empty MuPDF span.
        # Poppler retains the soft hyphen. Only reattach it on matching lines.
        poppler_hyphens = Counter(normalized(line) for line in layout_page.splitlines()
                                  if line.rstrip().endswith("\u00ad"))
        for sort, (output, tentative) in zip((False, True), orderings):
            soft_breaks = poppler_hyphens.copy()
            blocks = page.get_text("dict", sort=sort, flags=TEXTFLAGS_DICT & ~TEXT_PRESERVE_IMAGES)["blocks"]
            lines = []
            for block in blocks:
                for line in block.get("lines", ()):
                    box = Rect(line["bbox"]) * page.rotation_matrix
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


def word_pattern(word):
    parts = []
    for index, char in enumerate(word):
        following = word[index + 1:index + 2]
        literal = re.escape(char)
        if char in "-‐" and index and word[index - 1].isalnum() and following.isalnum():
            # Keep source hyphens, including those in hyphenated identifiers.
            literal = rf"(?:{literal}|[-‐]\n)"
        elif char.isalpha() and following.isalpha():
            literal += r"(?:[-‐\u00ad]\n)?"
        parts.append(literal)
    return "".join(parts)


def prose_findings(anchors, flow):
    cursor = 0
    findings = []
    for index, (kind, expected) in enumerate(anchors, 1):
        expression = r"\s+".join(map(word_pattern, expected.split()))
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


def layout_rows(layout_text):
    return [ObservedRow(tuple((normalized(value),) for value in re.split(r"\s{2,}", line.strip())), number)
            for number, page in enumerate(layout_text.split("\f"), 1)
            for line in page.splitlines() if line.strip()]


@dataclass
class ObservedRow:
    cells: tuple
    page: int | None

    def matches(self, values):
        return len(self.cells) == len(values) and all(cell_matches(parts, value) for parts, value in zip(self.cells, values))


def cell_matches(parts, expected):
    if len(parts) < 2:
        return (parts[0] if parts else "") == expected
    expression = ""
    for index, part in enumerate(parts):
        if (index + 1 < len(parts) and re.search(r"[^\W\d_][-‐]$", part)
                and re.match(r"[^\W\d_]", parts[index + 1])):
            expression += re.escape(part[:-1]) + f"(?:{re.escape(part[-1])} ?)?"
        else:
            expression += re.escape(part)
            if index + 1 < len(parts):
                expression += " ?"
    return re.fullmatch(expression, expected) is not None


def tagged_rows(structure_text):
    """Read TH and TD text from Poppler's indented structure listing."""
    row, cell, row_depth, cell_depth = None, None, -1, -1
    for line in structure_text.splitlines():
        value = line.lstrip(" ")
        depth = len(line) - len(value)
        if row is not None and depth <= row_depth:
            yield ObservedRow(tuple(map(tuple, row)), None)
            row, cell = None, None
        if cell is not None and depth <= cell_depth:
            cell = None
        if re.match(r"TR(?:\s|:|$)", value):
            row, row_depth = [], depth
        elif row is not None and re.match(r"T[HD](?:\s|:|$)", value):
            cell, cell_depth = [], depth
            row.append(cell)
        elif cell is not None and value.startswith('"') and value.endswith('"'):
            text = normalized(value[1:-1])
            if text:
                cell.append(text)
    if row is not None:
        yield ObservedRow(tuple(map(tuple, row)), None)


def geometric_rows(document, strategy):
    for number, page in enumerate(document, 1):
        # Some PyMuPDF releases print a layout recommendation on stdout.
        with redirect_stdout(sys.stderr):
            finder = page.find_tables(strategy=strategy)
        for table in sorted(finder.tables, key=lambda item: (item.bbox[1], item.bbox[0])):
            for row in table.rows:
                cells = tuple(tuple(normalized(part) for part in page.get_textbox(cell).splitlines() if part.strip())
                              if cell else () for cell in row.cells)
                yield ObservedRow(cells, number)


def table_findings(tables, evidence):
    findings = []
    cursor = 0
    verified = 0
    for index, table in enumerate(tables, 1):
        header, *rows = table
        start = next((i for i in range(cursor, len(evidence)) if evidence[i].matches(header)), None)
        if start is None:
            findings.append({"code": "table-header-unverified", "assessment": "inconclusive",
                             "table": index, "expected": list(header)})
        else:
            page = evidence[start].page
            cursor = start + 1
            verified += 1
        for row_number, row in enumerate(rows, 1):
            actual = None
            if start is not None:
                while cursor < len(evidence):
                    candidate = evidence[cursor]
                    if candidate.matches(header):
                        if candidate.page == page or row_number == 1:
                            break
                        cursor += 1
                        page = candidate.page
                        continue
                    cursor += 1
                    if len(candidate.cells) == len(row):
                        page = candidate.page
                        actual = candidate
                        break
            if actual and actual.matches(row):
                verified += 1
            else:
                finding = {"code": "table-row-unverified", "assessment": "inconclusive",
                           "table": index, "row": row_number, "expected": list(row)}
                if actual and row[0] and cell_matches(actual.cells[0], row[0]):
                    finding.update(code="table-cell-mismatch", assessment="difference",
                                   observed=[" ".join(cell) for cell in actual.cells])
                    if page is not None:
                        finding["page"] = page
                findings.append(finding)
    return verified, findings


def source_checks(document, ast, nodes, inline_text, layout_text, *, profile="report", paper=None, structure_text=""):
    anchors, tables, manual = inventory(ast, nodes, inline_text)
    checked = Counter()
    problems = []
    if anchors:
        has_toc = bool(ast.get("meta", {}).get("omni-toc"))
        body = body_lines(document, layout_text, profile, paper, has_toc,
                          toc_annotations(structure_text) if has_toc else (), note_patterns(ast, nodes, inline_text))
        attempts = (assess_prose(anchors, lines, tentative) for lines, tentative in body)
        prose = min(attempts, key=lambda items: (len(items), sum(item["assessment"] != "inconclusive" for item in items)))
        checked.update(kind for kind, _ in anchors)
        checked.subtract(finding["kind"] for finding in prose)
        problems.extend(prose)
    if tables:
        results = [table_findings(tables, layout_rows(layout_text))]
        if results[0][1]:
            semantic = list(tagged_rows(structure_text))
            if semantic:
                results.append(table_findings(tables, semantic))
            if all(result[1] for result in results):
                for strategy in ("lines_strict", "lines"):
                    evidence = list(geometric_rows(document, strategy))
                    if evidence:
                        results.append(table_findings(tables, evidence))
        verified, findings = min(results, key=lambda result: (len(result[1]),
                                 -sum(finding["assessment"] == "difference" for finding in result[1])))
        checked["simple table rows"] = verified
        problems.extend(findings)
    uris = {link["uri"] for page in document for link in page.get_links() if link.get("uri")}
    for node in nodes(ast["blocks"]):
        if node["t"] != "Link":
            continue
        target = node["c"][2][0]
        if not target.startswith(("https://", "http://", "mailto:")):
            manual["internal or relative links"] += 1
        elif target not in uris:
            problems.append({"code": "external-link-missing", "assessment": "difference", "expected": target})
        else:
            checked["external link destinations"] += 1
    checked = +checked
    status = ("fail" if any(item["assessment"] != "inconclusive" for item in problems)
              else "inconclusive" if problems else "partial" if checked and manual
              else "pass" if checked else "manual-review" if manual else "not-applicable")
    return {"status": status, "checked": dict(checked), "manual_review": dict(manual), "findings": problems}
