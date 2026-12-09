"""Resolve table header associations in the logical structure of a tagged PDF/UA-1."""
from dataclasses import dataclass
import re

import pikepdf as pdf


@dataclass
class Cell:
    role: str
    node: object
    row: int
    col: int
    rows: int
    cols: int
    attrs: dict

    @property
    def position(self):
        return self.row, self.col


def role_of(node, role_map):
    role = str(node.S)
    path = set()
    while role in role_map:
        if role in path:
            raise ValueError(f"Cycle in role map at {role}")
        path.add(role)
        role = str(role_map[role])
    return role


def items(value):
    if isinstance(value, pdf.Array):
        return list(value)
    return [] if value is None else [value]


def table_attributes(node, classes):
    def properties(attributes):
        result = {}
        for attr in attributes:
            if isinstance(attr, pdf.Dictionary) and attr.get("/O") == pdf.Name.Table:
                for key in ("/Scope", "/Headers", "/ColSpan", "/RowSpan"):
                    if key in attr:
                        if key in result and result[key] != attr[key]:
                            raise ValueError(f"Conflicting Table attribute {key} on {node.objgen}")
                        result[key] = attr[key]
        return result

    class_attributes = []
    for name in items(node.get("/C")):
        if isinstance(name, pdf.Name):
            if str(name) not in classes:
                raise ValueError(f"Unknown attribute class {name} on {node.objgen}")
            class_attributes.extend(items(classes[str(name)]))
    inherited = properties(class_attributes)
    inherited.update(properties(items(node.get("/A"))))
    return inherited


def collect_tables(root):
    role_map = root.get("/RoleMap", {})
    tables = []
    stack = [(root.K, None, None)]
    seen = set()
    while stack:
        node, table, row = stack.pop()
        if isinstance(node, pdf.Array) and node.is_indirect:
            if node.objgen in seen:
                raise ValueError("Repeated indirect array in structure tree")
            seen.add(node.objgen)
        if isinstance(node, pdf.Array):
            stack.extend((child, table, row) for child in reversed(list(node)))
            continue
        if not isinstance(node, pdf.Dictionary) or "/S" not in node:
            continue
        if node.is_indirect:
            if node.objgen in seen:
                raise ValueError("Repeated structure element in table traversal")
            seen.add(node.objgen)
        role = role_of(node, role_map)
        if role == "/Table":
            table, row = [], None
            tables.append(table)
        elif role == "/TR":
            if table is None:
                raise ValueError("TR has no containing Table")
            row = []
            table.append(row)
        elif role in ("/TD", "/TH"):
            if row is None:
                raise ValueError(f"{role} has no containing row")
            row.append((role, node))
        stack.append((node.get("/K"), table, row))
    return tables


def build_cells(table, classes):
    cells, spanning = [], []
    for r, row in enumerate(table, 1):
        col = 1
        spanning = [cell for cell in spanning if cell.row + cell.rows > r]
        for role, node in row:
            attrs = table_attributes(node, classes)
            rows, cols = attrs.get("/RowSpan", 1), attrs.get("/ColSpan", 1)
            if type(rows) is not int or type(cols) is not int or min(rows, cols) < 1:
                raise ValueError(f"Invalid table span on object {node.objgen}")
            for above in sorted(spanning, key=lambda cell: cell.col):
                if above.col <= col < above.col + above.cols:
                    col = above.col + above.cols
                elif col < above.col < col + cols:
                    raise ValueError(f"Overlapping table cells at row {r}, column {col}")
            if r + rows - 1 > len(table):
                raise ValueError(f"RowSpan extends past the last row at row {r}, column {col}")
            cell = Cell(role, node, r, col, rows, cols, attrs)
            cells.append(cell)
            if rows > 1:
                spanning.append(cell)
            col += cols
    return cells


def fills_axis(intervals, start, end):
    for left, right in sorted(intervals):
        if left > start:
            break
        start = max(start, right)
        if start >= end:
            return True
    return False


def scoped_headers(headers, cell):
    row_intervals, col_intervals, positions = [], [], set()
    for header in headers:
        scope = header.attrs.get("/Scope")
        if scope in (pdf.Name.Column, pdf.Name.Both) and header.row < cell.row:
            left = max(cell.col, header.col)
            right = min(cell.col + cell.cols, header.col + header.cols)
            if left < right:
                col_intervals.append((left, right))
                positions.add(header.position)
        if scope in (pdf.Name.Row, pdf.Name.Both) and header.col < cell.col:
            top = max(cell.row, header.row)
            bottom = min(cell.row + cell.rows, header.row + header.rows)
            if top < bottom:
                row_intervals.append((top, bottom))
                positions.add(header.position)
    if (fills_axis(row_intervals, cell.row, cell.row + cell.rows) or
            fills_axis(col_intervals, cell.col, cell.col + cell.cols)):
        return positions
    return set()


def explicit_headers(cell, headers_by_id, table_number):
    links = cell.attrs["/Headers"]
    location = f"table {table_number} cell {cell.position}"
    # An unassociated header can be a root of the header hierarchy. Typst
    # explicitly serializes its empty header array. Data cells still need a
    # real association and malformed or dangling entries are errors.
    if cell.role == "/TH" and isinstance(links, pdf.Array) and not len(links):
        return set()
    if not isinstance(links, pdf.Array) or not len(links):
        raise ValueError(f"Empty or invalid /Headers on {location}")
    positions = set()
    for key in links:
        if not isinstance(key, pdf.String) or bytes(key) not in headers_by_id:
            raise ValueError(f"{location}: /Headers does not identify a TH in the same table")
        header = headers_by_id[bytes(key)]
        if header.position == cell.position or header.position in positions:
            raise ValueError(f"{location}: duplicate or self-referencing header")
        positions.add(header.position)
    return positions


def parse_expectations(specifications):
    expected = {}
    for spec in specifications:
        match = re.fullmatch(r"([1-9]\d*):([1-9]\d*):([1-9]\d*)=([1-9]\d*):([1-9]\d*)", spec)
        if not match:
            raise ValueError("Expected TABLE:ROW:COL=HEADER_ROW:HEADER_COL with one-based indexes")
        table, row, col, head_row, head_col = map(int, match.groups())
        expected.setdefault((table, row, col), set()).add((head_row, head_col))
    return expected


def check_tables(root, expected, show):
    """Check all explicit header targets and simple forward row/column scopes.

    Complex geometry without explicit associations is reported for manual review.
    The caller has already checked that indexed IDs resolve to the actual objects.
    """
    tables = collect_tables(root)
    remaining = set(expected)
    total = 0
    for number, table in enumerate(tables, 1):
        cells = build_cells(table, root.get("/ClassMap", {}))
        headers = [cell for cell in cells if cell.role == "/TH"]
        by_id = {bytes(h.node.ID): h for h in headers if "/ID" in h.node}
        for cell in cells:
            if "/Headers" in cell.attrs:
                positions = explicit_headers(cell, by_id, number)
            elif cell.role == "/TD":
                positions = scoped_headers(headers, cell)
            else:
                continue
            if cell.role != "/TD":
                continue
            if not positions:
                raise ValueError(f"Table {number} data cell {cell.position} has no explicit TH "
                                 "or covering simple row/column scope; review the grid and its header relationships")
            if show:
                print(f"Table {number} TD {cell.row}:{cell.col} -> TH {sorted(positions)}")
            address = (number, cell.row, cell.col)
            if address in expected:
                if positions != expected[address]:
                    raise ValueError(f"Missing source-expected or unexpected header on cell {address}: "
                                     f"expected {sorted(expected[address])}, found {sorted(positions)}")
                remaining.remove(address)
            total += 1
    if remaining:
        raise ValueError(f"Missing source-expected table header relationship(s): {sorted(remaining)}")
    if tables:
        print(f"Verified header associations for {total} data cells across {len(tables)} table(s).")
