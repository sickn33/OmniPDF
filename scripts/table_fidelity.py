"""Verify row order and cell values inside structurally identified PDF tables."""

from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict, deque
from contextlib import redirect_stdout
import csv
from dataclasses import dataclass
from decimal import Decimal, localcontext
from difflib import SequenceMatcher
import hashlib
import json
import re
import sys
import unicodedata


EXTRACTION_CHARACTERS = str.maketrans({"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "‐": "-"})
INLINE_REVIEW = {"Math", "Note", "Image", "Cite", "RawInline"}
ROLES = re.compile(r"(Table|THead|TR|TH|TD)(?:\s|:|$)")
SPAN = re.compile(r"/(RowSpan|ColSpan) ([1-9][0-9]*)$")
MAX_GRID_COLUMNS = 1000
MAX_GRID_CELLS = 1_000_000


def normalized(text):
    return " ".join(unicodedata.normalize("NFC", text.translate(EXTRACTION_CHARACTERS)).replace("\u00ad", "").split())


@dataclass
class SourceTable:
    rows: list
    columns: int
    header_count: int

    @property
    def body_rows(self):
        return self.rows[self.header_count:]


@dataclass
class TableEvidence:
    rows: list
    extractor: str
    header_count: int | None = None
    page: int | None = None
    bbox: tuple | None = None

    @property
    def columns(self):
        return max(map(len, self.rows), default=0)


def expand_spans(rows, covered):
    """Place physical cells on the logical grid, including active row spans."""
    if len(rows) > MAX_GRID_CELLS:
        raise ValueError("Table exceeds the supported logical grid size.")
    grid = [{} for _ in rows]
    width = 0
    for row_index, cells in enumerate(rows):
        column = 0
        for value, row_span, col_span in cells:
            while column in grid[row_index]:
                column += 1
            width = max(width, column + col_span)
            if (not 1 <= row_span <= MAX_GRID_CELLS or not 1 <= col_span <= MAX_GRID_COLUMNS
                    or width > MAX_GRID_COLUMNS or width * len(rows) > MAX_GRID_CELLS):
                raise ValueError("Table exceeds the supported logical grid size.")
            for row in grid[row_index:row_index + row_span]:
                for index in range(column, column + col_span):
                    row.setdefault(index, covered)
            grid[row_index][column] = value
            column += col_span
    return [tuple(row.get(index, covered) for index in range(max(row, default=-1) + 1)) for row in grid]


def source_table(table, nodes, inline_text, manual):
    _, specs, head, bodies, foot = table["c"][1:]
    groups = [head[1], *(rows for body in bodies for rows in body[2:4]), foot[1]]
    rows = []
    for row in (item for group in groups for item in group):
        cells = []
        for cell in row[1]:
            row_span, col_span, blocks = cell[2:]
            complex_cell = (any(block["t"] not in {"Plain", "Para"} for block in blocks)
                            or any(node["t"] in INLINE_REVIEW for node in nodes(blocks)))
            if complex_cell:
                manual["complex table cells"] += 1
            value = None if complex_cell else normalized(" ".join(inline_text(block) for block in blocks))
            cells.append((value, row_span, col_span))
        rows.append(cells)
    width = len(specs)
    if width > MAX_GRID_COLUMNS or width * len(rows) > MAX_GRID_CELLS:
        raise ValueError("Table exceeds the supported logical grid size.")
    rows = [row + (None,) * (width - len(row)) for row in expand_spans(rows, None)]
    if not rows or not width:
        manual["empty tables"] += 1
        return None
    return SourceTable(rows, width, len(head[1]))


def csv_table(path):
    """Read an RFC 4180 UTF-8 CSV (optional BOM, first row as header) into a SourceTable."""
    with open(path, "r", encoding="utf-8-sig", newline="") as stream:
        rows = [[normalized(cell) for cell in row] for row in csv.reader(stream)]
    width = max(map(len, rows), default=0)
    if not rows or not width:
        raise ValueError(f"CSV table has no rows or columns: {path}")
    if width > MAX_GRID_COLUMNS or width * len(rows) > MAX_GRID_CELLS:
        raise ValueError("Table exceeds the supported logical grid size.")
    padded = [tuple(row) + ("",) * (width - len(row)) for row in rows]
    return SourceTable(padded, width, 1)


def pandoc_table(table):
    """Convert a SourceTable into a Pandoc Table AST node with plain cells."""
    def make_row(cells):
        return [["", [], []], [
            [["", [], []], {"t": "AlignDefault"}, 1, 1,
             [{"t": "Plain", "c": [{"t": "Str", "c": value}]}] if value else []]
            for value in cells
        ]]

    specs = [[{"t": "AlignDefault"}, {"t": "ColWidthDefault"}] for _ in range(table.columns)]
    head = [["", [], []], [make_row(row) for row in table.rows[:table.header_count]]]
    bodies = [[["", [], []], 0, [], [make_row(row) for row in table.body_rows]]]
    foot = [["", [], []], []]
    return {"t": "Table", "c": [["", [], []], [None, []], specs, head, bodies, foot]}


def tagged_tables(structure_text):
    """Keep Poppler TH/TD content scoped to its enclosing TR and Table."""
    tables = []
    stack = []
    for line in structure_text.splitlines():
        value = line.lstrip(" ")
        depth = len(line) - len(value)
        while stack and stack[-1][0] >= depth:
            stack.pop()
        parent = stack[-1][2] if stack else None
        if match := ROLES.match(value):
            role = match[1]
            if role == "Table":
                table = ([], [])
                tables.append(table)
                stack.append((depth, role, table))
            elif role == "THead" and stack and stack[-1][1] == "Table":
                stack.append((depth, role, parent))
            elif role == "TR" and stack and stack[-1][1] in {"THead", "Table"}:
                row = []
                parent[stack[-1][1] == "Table"].append(row)
                stack.append((depth, role, row))
            elif role in {"TD", "TH"} and stack and stack[-1][1] == "TR":
                cell = [[], 1, 1]
                parent.append(cell)
                stack.append((depth, role, cell))
        elif stack and stack[-1][1] in {"TD", "TH"}:
            if value.startswith('"') and value.endswith('"'):
                parent[0].append(value[1:-1])
            elif match := SPAN.fullmatch(value):
                parent[1 if match[1] == "RowSpan" else 2] = int(match[2])
    return [TableEvidence(expand_spans(head + body, ()), "tagged", len(head))
            for head, body in tables if any(head + body)]


def table_regions(page):
    """Locate tagged table content using MuPDF's page-local structure blocks."""
    import pymupdf

    regions = {}
    blocks = page.get_text("dict", flags=pymupdf.TEXT_COLLECT_STRUCTURE)["blocks"]
    pending = [(block, (), None, None) for block in blocks]
    while pending:
        block, path, table, cell = pending.pop()
        if "blocks" in block:
            path = (*path, block["index"])
            if block["std"] == "Table":
                table, cell = path, None
            elif block["std"] in {"TD", "TH"}:
                cell = path
            pending.extend((child, path, table, cell) for child in block["blocks"])
        elif table is not None and cell is not None and block["type"] == 0:
            box = pymupdf.Rect(block["bbox"])
            if not box.is_empty:
                regions.setdefault(table, defaultdict(list))[cell].append(box)
    return regions


def overlaps_tagged_cells(box, cells):
    # MuPDF can attach subsequent untagged text to the last tagged cell.
    # Require overlap with independent cells when available.
    needed = min(2, len(cells))
    for parts in cells.values():
        if any((box & part).get_area() > 0.5 * part.get_area() for part in parts):
            needed -= 1
            if needed == 0:
                return True
    return False


def discover_tables(document, tagged):
    import pymupdf

    visible = []
    locations = {}
    possible_headers = {}
    for page in document:
        number = page.number + 1
        regions = table_regions(page) if tagged else {}
        for path, cells in regions.items():
            first = min((box for boxes in cells.values() for box in boxes), key=lambda box: (box.y0, box.x0))
            locations.setdefault(path, (number, tuple(first)))
        # Some PyMuPDF releases print a layout recommendation on stdout.
        with redirect_stdout(sys.stderr):
            grids = page.find_tables(strategy="lines_strict").tables
            strategy = "lines_strict"
            if not grids:
                strategy = "lines"
                grids = page.find_tables(strategy=strategy).tables
        for grid in sorted(grids, key=lambda item: (item.bbox[1], item.bbox[0])):
            box = pymupdf.Rect(grid.bbox)
            if any(overlaps_tagged_cells(box, cells) for cells in regions.values()):
                continue
            rows = [tuple(tuple(value.splitlines()) if value else () for value in row) for row in grid.extract()]
            # Typst draws repeated headers as artifacts outside the structure
            # tree. Look for a grid immediately above this table's first
            # tagged cells on a later page, within the same column bounds.
            for path, cells in regions.items():
                if locations[path][0] >= number:
                    continue
                parts = [part for boxes in cells.values() for part in boxes]
                top = min(part.y0 for part in parts)
                if (box.y0 < top and abs(box.y1 - top) <= box.height / max(1, len(rows))
                        and all(box.x0 <= part.x0 and part.x1 <= box.x1
                                for part in parts if part.y0 == top)):
                    possible_headers.setdefault(len(visible), []).append(path)
            visible.append(TableEvidence(rows, f"find_tables:{strategy}", page=number, bbox=tuple(box)))
    if not visible:
        return tagged
    if len(locations) == len(tagged):
        by_path = dict(zip(sorted(locations), tagged))
        headers = {path: table_signature(table.rows[:table.header_count])
                   for path, table in by_path.items() if table.header_count}
        repeated = {index for index, paths in possible_headers.items()
                    if table_signature(visible[index].rows) in (headers.get(path) for path in paths)}
        visible = [grid for index, grid in enumerate(visible) if index not in repeated]
        if not visible:
            return tagged
        for path, table in by_path.items():
            table.page, table.bbox = locations[path]
    # Insert geometric discoveries in reading order, retaining the tag tree's
    # relative order even when its logical order differs from page layout.
    def position(table):
        return table.page, table.bbox[1], table.bbox[0]

    merged = []
    cursor = 0
    for table in tagged:
        while table.bbox and cursor < len(visible) and position(visible[cursor]) < position(table):
            merged.append(visible[cursor])
            cursor += 1
        merged.append(table)
    return merged + visible[cursor:]


def cell_text(parts):
    # Tagged output can split a line at an inline formatting boundary. Preserve
    # the explicit spacing in its fragments before applying normalization.
    return normalized("".join(parts))


def match_cell(parts, vocabulary):
    joined = cell_text(parts)
    if joined in vocabulary or not parts:
        return joined
    spaced = normalized(" ".join(parts))
    if spaced in vocabulary:
        return spaced
    # Poppler can present a discretionary hyphen as ordinary text and omit
    # the space at a soft-wrap boundary. Retain all other source characters.
    expression = ""
    for index, part in enumerate(parts):
        text = normalized(part)
        if not text:
            continue
        following = parts[index + 1:index + 2]
        if following and re.search(r"[^\W\d_]-$", text) and re.match(r"[^\W\d_]", following[0]):
            expression += re.escape(text[:-1]) + "-? ?"
        else:
            expression += re.escape(text) + " ?"
    if expression:
        pattern = re.compile(expression)
        matches = [value for value in vocabulary if pattern.fullmatch(value)]
        if len(matches) == 1:
            return matches[0]
    return spaced if len(parts) > 1 and not any(part != part.strip() for part in parts) else joined


def wrap_pairs(document):
    """Find breaks between touching horizontal text runs on adjacent baselines."""
    pairs = set()
    for page in document:
        lines = []
        for block in page.get_text("dict", flags=0)["blocks"]:
            for line in block.get("lines", ()):
                if line["dir"][0] < .99:
                    continue
                text = normalized("".join(span["text"] for span in line["spans"]))
                if text:
                    lines.append((line["bbox"], text.split()[0], text.split()[-1]))
        lines.sort(key=lambda line: (line[0][1], line[0][0]))
        tops = [box[1] for box, _, _ in lines]
        for box, _, last in lines:
            height = box[3] - box[1]
            first = bisect_right(tops, box[1] + .55 * height)
            after = bisect_right(tops, box[1] + 1.75 * height)
            for next_box, first_word, _ in lines[first:after]:
                if min(box[2], next_box[2]) > max(box[0], next_box[0]):
                    pairs.add((last, first_word))
    return pairs


def header_key(rows):
    return tuple(value.replace(" ", "") for value in rows)


class LayoutRows:
    """Use layout text only to enrich cells whose table and row already exist."""

    def __init__(self, text):
        self.rows = []
        self.cells = defaultdict(list)
        for page, page_text in enumerate(text.split("\f"), 1):
            for line in page_text.splitlines():
                if line.strip():
                    row = tuple(normalized(value) for value in re.split(r"\s{2,}", line.strip()))
                    for column, value in enumerate(row):
                        self.cells[len(row), column, value].append(len(self.rows))
                    self.rows.append((page, row))

    def candidates(self, row):
        indices = {index for column, value in enumerate(row) if value
                   for index in self.cells.get((len(row), column, value), ())}
        return [i for i in sorted(indices) if all(
            seen == known or (known and seen.startswith(known)) for known, seen in zip(row, self.rows[i][1])
        )]

    def supplements(self, tagged, canonical, vocabularies):
        if all(value in vocabulary for row in canonical for value, vocabulary in zip(row, vocabularies)):
            return canonical
        candidates = [self.candidates(tuple(value if value in vocabulary else cell_text(parts)
                                            for parts, value, vocabulary in zip(physical, row, vocabularies)))
                      if len(physical) == len(vocabularies) else [] for physical, row in zip(tagged, canonical)]
        # A match must be compatible with every available row in sequence. This
        # disambiguates repeated visible values and prevents reusing a PDF row.
        anchors = [i for i, matches in enumerate(candidates) if matches]
        earliest, latest = {}, {}
        cursor = -1
        for i in anchors:
            matches = candidates[i]
            j = bisect_right(matches, cursor)
            if j == len(matches):
                break
            cursor = earliest[i] = matches[j]
        cursor = len(self.rows)
        for i in reversed(anchors):
            matches = candidates[i]
            j = bisect_left(matches, cursor) - 1
            if j < 0:
                break
            cursor = latest[i] = matches[j]
        resolved = canonical.copy()
        if len(earliest) != len(anchors) or len(latest) != len(anchors):
            return resolved
        for i in anchors:
            full = self.rows[earliest[i]][1]
            if full == self.rows[latest[i]][1]:
                resolved[i] = tuple(shown if known not in vocabulary else known
                                    for known, shown, vocabulary in zip(canonical[i], full, vocabularies))
        return resolved

    def identify_page(self, table):
        body = table.rows[table.header_count or 0:]
        if not body:
            return None
        pages = [{self.rows[i][0] for i in self.candidates(tuple(cell_text(parts) for parts in row))}
                 for row in (body[0], body[-1])]
        shared = pages[0] & pages[1]
        return next(iter(shared)) if len(shared) == 1 else None


def join_continuations(tables, evidence, layout):
    if len(evidence) <= len(tables):
        return evidence
    starts = defaultdict(list)
    for table in tables:
        if table.body_rows:
            starts[header_key(value or "" for value in table.rows[0])].append(
                header_key(value or "" for value in table.body_rows[0]))
    joined = []
    previous_page = None
    for current in evidence:
        first_body = 1 if current.header_count is None else current.header_count
        header = tuple(cell_text(cell) for cell in current.rows[0])
        body_key = header_key(cell_text(cell) for cell in current.rows[first_body]) if first_body < len(current.rows) else ()
        page = current.page or layout.identify_page(current)
        related = starts[header_key(header)]
        if (joined and page is not None and previous_page == page - 1 and header
                and current.columns == joined[-1].columns
                and current.header_count == joined[-1].header_count
                and header == tuple(cell_text(cell) for cell in joined[-1].rows[0])
                and (current.header_count or current.header_count is None)
                and (len(related) <= 1 or body_key not in related)):
            # Layout confirms that the repeated header belongs to the next page.
            joined[-1].rows.extend(current.rows[first_body or 1:])
            joined[-1].page = None
        else:
            joined.append(current)
        previous_page = page
    return joined


def evidence_by_source(source, observed):
    """Pair observed tables with the source inventory and keep the tables left over."""
    if len(source) == len(observed):
        return list(observed), []
    # Realign later tables when an earlier table disappears. Headerless tables
    # use their first row and fall back to position if no key survives.
    expected = [header_key(value or "" for value in item.rows[0]) for item in source]
    actual = [header_key(cell_text(parts) for parts in item.rows[0]) for item in observed]
    pairs = [None] * len(source)
    claimed = set()
    for _, start, stop, observed_start, observed_stop in SequenceMatcher(None, expected, actual, autojunk=False).get_opcodes():
        for offset in range(min(stop - start, observed_stop - observed_start)):
            pairs[start + offset] = observed[observed_start + offset]
            claimed.add(observed_start + offset)
    return pairs, [(index, item) for index, item in enumerate(observed) if index not in claimed]


def table_signature(rows):
    """Compare table content whether cells hold source text or extracted parts."""
    return tuple(tuple(cell_text(value) if isinstance(value, (list, tuple)) else normalized(value or "")
                       for value in row) for row in rows)


def unmatched_summary(item, index, duplicate, inventory):
    """Describe an observed table that no source table accounts for."""
    summary = {"table": index, "pairing": "unverified" if inventory != "complete" else "unmatched-observed",
               "columns_expected": 0, "columns_observed": item.columns,
               "rows_expected": 0, "rows_observed": len(item.rows), "rows_verified": 0,
               "rows_partially_verified": 0, "extractor": item.extractor, "duplicate": duplicate}
    if item.page is not None:
        summary["page"] = item.page
    first = [cell_text(parts) for parts in item.rows[0]] if item.rows else []
    event = {"table": index, "columns_observed": item.columns, "rows_observed": len(item.rows),
             "first_row": first, "expected_tables": inventory == "complete"}
    if inventory != "complete":
        # A partial inventory such as a few CSV files may legitimately cover
        # only part of the document, so these tables stay outside the verdict.
        advisory = {"code": "table-outside-source-inventory", **event}
        return summary, [], [advisory]
    code = "table-duplicated" if duplicate else "table-extra"
    return summary, [{"code": code, "assessment": "difference", **event}], []


def corresponding_columns(source, actual):
    expected_columns = source.columns
    actual_columns = actual.columns
    if expected_columns == actual_columns:
        return dict(zip(range(expected_columns), range(actual_columns)))
    if actual.rows and source.header_count and (actual.header_count or actual.header_count is None):
        expected = header_key(value or "" for value in source.rows[0])
        observed = header_key(cell_text(parts) for parts in actual.rows[0])
        if len(expected) == expected_columns and len(observed) == actual_columns:
            matches = SequenceMatcher(None, expected, observed, autojunk=False)
            return {left: right for _, i, j, m, n in matches.get_opcodes() for left, right in zip(range(i, j), range(m, n))}
    return dict(zip(range(expected_columns), range(actual_columns)))


def row_similarity(expected, observed):
    candidates = [(wanted, seen) for wanted, seen in zip(expected, observed) if wanted is not None]
    if not candidates:
        return True
    first, second = candidates[0]
    shared = sum(wanted == seen and bool(wanted) for wanted, seen in candidates)
    return (bool(first) and first == second) or shared > len(candidates) / 2


def align_rows(expected, observed):
    """Pair intact rows first; identify moved, edited and unmatched rows once."""
    if not expected or not observed:
        return {}, set(), []
    if expected == observed:
        return {i: i for i in range(len(expected))}, set(), []
    signatures = {}
    expected_keys = []
    for row in expected:
        positions = tuple(i for i, value in enumerate(row) if value is not None)
        key = positions, tuple(row[i] for i in positions)
        expected_keys.append(key)
        signatures.setdefault(positions, set()).add(key)
    masks = sorted(signatures, key=lambda positions: -len(positions))
    observed_keys = []
    for row in observed:
        for positions in masks:
            key = positions, tuple(row[i] for i in positions)
            if key in signatures[positions]:
                observed_keys.append(key)
                break
        else:
            observed_keys.append((None, row))
    opcodes = SequenceMatcher(None, expected_keys, observed_keys, autojunk=False).get_opcodes()
    pairs = {}
    unmatched_observed = defaultdict(deque)
    unmatched_expected = []
    for tag, start, stop, observed_start, observed_stop in opcodes:
        if tag == "equal":
            pairs.update(zip(range(start, stop), range(observed_start, observed_stop)))
        else:
            unmatched_expected.extend(range(start, stop))
            for index in range(observed_start, observed_stop):
                unmatched_observed[observed_keys[index]].append(index)
    moved = set()
    for index in unmatched_expected:
        if matches := unmatched_observed.get(expected_keys[index]):
            pairs[index] = matches.popleft()
            moved.add(index)
    used = set(pairs.values())
    for tag, start, stop, observed_start, observed_stop in opcodes:
        if tag == "replace":
            source_indices = [i for i in range(start, stop) if i not in pairs]
            observed_indices = [i for i in range(observed_start, observed_stop) if i not in used]
            for i, j in zip(source_indices, observed_indices):
                if row_similarity(expected[i], observed[j]):
                    pairs[i] = j
                    used.add(j)
    source_keys = set(expected_keys)
    duplicates = [i for i, key in enumerate(observed_keys) if i not in used and key[0] and key in source_keys]
    return pairs, moved, duplicates


def column_stats(values):
    known = [value for value in values if value is not None]
    digest = hashlib.sha256(json.dumps(known, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    return {"nonempty": sum(bool(value) for value in known), "sha256": digest, "review_cells": len(values) - len(known)}


DECIMAL_DOT = re.compile(r"[+\-−]?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?$")
DECIMAL_COMMA = re.compile(r"[+\-−]?(?:[0-9]+|[0-9]{1,3}(?:\.[0-9]{3})+)(?:,[0-9]+)?$")


def column_sums(expected, observed):
    values = [value for value in expected + observed if value]
    if not values:
        return None
    dot = all(DECIMAL_DOT.fullmatch(value) for value in values)
    comma = all(DECIMAL_COMMA.fullmatch(value) for value in values)
    if not (dot or comma) or (dot and comma and any("," in value or "." in value for value in values)):
        return None  # Do not silently interpret an ambiguous thousands separator.
    transform = str.maketrans({"−": "-", ",": None} if dot else {"−": "-", ".": None, ",": "."})
    with localcontext() as context:
        context.prec = 2 * max(map(len, values)) + len(str(len(values)))
        return [format(sum((Decimal(value.translate(transform)) for value in column if value), Decimal(0)), "f")
                for column in (expected, observed)]


def columns_report(expected, observed, width):
    columns = []
    for i in range(width):
        want = [row[i] for row in expected]
        got = [row[i] for row in observed]
        reference, result = column_stats(want), column_stats(got)
        data = {"column": i + 1, "expected_nonempty": reference["nonempty"], "observed_nonempty": result["nonempty"],
                "expected_sha256": reference["sha256"], "observed_sha256": result["sha256"],
                "sha256_match": reference["sha256"] == result["sha256"], "review_cells": reference["review_cells"]}
        if sums := column_sums(want, got):
            data.update(expected_sum=sums[0], observed_sum=sums[1])
        columns.append(data)
    return columns


def restore_spans(source, cells, header_count):
    """Realign header cells when the extracted structure omits span coverage.

    A structure tree that declares no row or column spans reports only the
    physical header cells, while the source row leaves the covered positions
    empty. Place the reported cells on the source columns they occupy, and only
    when the two sets have exactly the same size.
    """
    restored = 0
    for index in range(min(header_count, len(cells), len(source.rows))):
        wanted = [position for position, value in enumerate(source.rows[index]) if value is not None]
        if len(wanted) == len(source.rows[index]):
            continue
        present = [value for value in cells[index] if value]
        if len(present) != len(wanted) or len(present) == len(cells[index]) and all(cells[index]):
            continue
        row = [""] * len(cells[index])
        for position, value in zip(wanted, present):
            row[position] = value
        if row != list(cells[index]):
            cells[index] = tuple(row)
            restored += 1
    return cells, restored


def table_comparison(source, actual, index, key_column, get_wrap_pairs, layout):
    observed = actual or TableEvidence([], "none")
    observed_width = observed.columns
    mapping = corresponding_columns(source, observed)
    expected = source.rows
    vocabularies = [{row[i] for row in expected if row[i] is not None} for i in range(source.columns)]
    cells = [tuple(match_cell(row[j], voc) if (j := mapping.get(i)) is not None and j < len(row) else ""
                   for i, voc in enumerate(vocabularies)) for row in observed.rows]
    extractor = observed.extractor
    if extractor == "tagged" and observed_width == source.columns == len(mapping):
        supplemented = layout.supplements(observed.rows, cells, vocabularies)
        if supplemented != cells:
            extractor = "tagged+poppler-layout"
            cells = supplemented
    header_count = observed.header_count if observed.header_count is not None else min(source.header_count, len(cells))
    cells, restored = restore_spans(source, cells, header_count)
    problems = defaultdict(list)
    advisories = []
    if actual is None:
        problems["table-structure-missing"].append({"reason": "No enclosing tagged or geometrically detected table was found."})
    if restored:
        advisories.append({"code": "table-header-span-not-declared", "table": index, "rows": restored,
                           "review": "The structure tree declared no row or column spans; header cells were placed "
                                     "on the source grid. Inspect the header in the rendered page."})
    if len(mapping) < source.columns or (not restored and any(len(row) < observed_width for row in observed.rows)):
        missing = [i + 1 for i in range(source.columns) if i not in mapping or any(mapping[i] >= len(row) for row in observed.rows)]
        problems["table-column-missing"].append({"columns": missing, "expected": source.columns, "observed": observed_width})
    if observed_width > len(mapping):
        extra = sorted(set(range(1, observed_width + 1)) - {column + 1 for column in mapping.values()})
        problems["table-column-extra"].append({"columns": extra, "expected": source.columns, "observed": observed_width})
    verified = partial = 0
    reviewed = defaultdict(set)
    for expected_start, expected_end, observed_start, observed_end, is_body in (
        (0, source.header_count, 0, header_count, False),
        (source.header_count, len(expected), header_count, len(cells), True),
    ):
        wanted = expected[expected_start:expected_end]
        actual_values = cells[observed_start:observed_end]
        # A dropped column should not turn every intact row into a deletion.
        comparable = [tuple(row[i] if i in mapping else None for i in range(source.columns)) for row in wanted]
        pairs, moved, duplicates = align_rows(comparable, actual_values)
        paired = set(pairs.values())
        for i, row in enumerate(wanted):
            source_row = expected_start + i
            event = {"row": i + 1 if is_body else i, "source_row": source_row + 1, "expected": list(row)}
            if i not in pairs:
                problems["table-row-missing"].append(event)
                continue
            j = pairs[i]
            seen = actual_values[j]
            observed_row = observed_start + j
            event.update(observed_row=observed_row + 1, observed=list(seen))
            if observed.page is not None:
                event["page"] = observed.page
            if i in moved:
                problems["table-row-order"].append(event)
            differences = []
            for column, value in enumerate(row):
                if value is None:
                    reviewed[observed_row].add(column)
                elif (mapped := mapping.get(column)) is not None and mapped < len(observed.rows[observed_row]):
                    if seen[column] != value:
                        if seen[column].replace("\u200b", "") == value:
                            advisories.append({"code": "table-cell-wrapped-midword", "table": index,
                                               "column": column + 1, **event})
                        differences.append(column + 1)
                    elif value and "\u200b" not in value:
                        parts = observed.rows[observed_row][mapped]
                        for left, right in zip(parts, parts[1:]):
                            a, b = normalized(left), normalized(right)
                            if a and b and a[-1].isalnum() and b[0].isalnum() and not left.rstrip().endswith("\u00ad"):
                                words = a.split()[-1], b.split()[0]
                                if any("".join(words) in word for word in value.split()) and words in get_wrap_pairs():
                                    advisories.append({"code": "table-cell-wrapped-midword", "table": index,
                                                       "column": column + 1, **event})
                                    break
            if differences:
                problems["table-cell-mismatch"].append({**event, "columns": differences})
            elif i not in moved and len(mapping) == source.columns == len(observed.rows[observed_row]):
                if any(value is None for value in row):
                    partial += 1
                else:
                    verified += 1
        for j, row in enumerate(actual_values):
            if j not in paired:
                code = "table-row-duplicated" if j in duplicates else "table-row-extra"
                problems[code].append({"observed_row": observed_start + j + 1, "observed": list(row)})
    body = [tuple(None if col in reviewed[row] else value for col, value in enumerate(cells[row]))
            for row in range(header_count, len(cells))]
    columns = columns_report(source.body_rows, body, source.columns)
    summary = {"table": index, "columns_expected": source.columns, "columns_observed": observed_width,
               "rows_expected": len(expected), "rows_observed": len(cells), "rows_verified": verified,
               "rows_partially_verified": partial, "extractor": extractor, "columns": columns,
               "last_column": columns[-1]}
    if key_column is not None:
        summary["key_column"] = columns[key_column - 1] if key_column <= source.columns else None
    findings = [{"code": code, "assessment": "difference", "table": index, **events[0],
                 **({"occurrences": events} if len(events) > 1 else {})} for code, events in problems.items()]
    return summary, findings, advisories


def assess_tables(document, tables, structure_text, key_column, layout_text, *, inventory="complete"):
    tagged = tagged_tables(structure_text)
    candidates = discover_tables(document, tagged)
    layout = LayoutRows(layout_text)
    observed, extras = evidence_by_source(tables, join_continuations(tables, candidates, layout))
    signatures = {table_signature(table.rows) for table in tables}
    breaks = None

    def get_wrap_pairs():
        nonlocal breaks
        if breaks is None:
            breaks = wrap_pairs(document)
        return breaks

    results = []
    for index, (source, actual) in enumerate(zip(tables, observed), 1):
        summary, findings, advisories = table_comparison(source, actual, index, key_column, get_wrap_pairs, layout)
        summary["pairing"] = "matched" if actual is not None else "missing-in-document"
        results.append((summary, findings, advisories))
    for offset, (_, item) in enumerate(extras):
        results.append(unmatched_summary(item, len(tables) + offset + 1,
                                        table_signature(item.rows) in signatures, inventory))
    return results


def table_inventory(summaries):
    """Count source tables against the tables found in the document."""
    pairing = Counter(item.get("pairing") for item in summaries)
    return {"expected": len(summaries) - pairing["unmatched-observed"] - pairing["unverified"],
            "observed": len(summaries) - pairing["missing-in-document"],
            "compared": pairing["matched"], "missing": pairing["missing-in-document"],
            "unmatched": pairing["unmatched-observed"] + pairing["unverified"],
            "unverified": pairing["unverified"]}
