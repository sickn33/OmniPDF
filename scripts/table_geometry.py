"""Detect undersized type and colliding columns in identifiable PDF tables."""
from contextlib import redirect_stdout
from dataclasses import dataclass
from io import StringIO


@dataclass
class TextRun:
    box: object
    baseline: float
    size: float
    text: str


def positioned_runs(pdf, page, frame, traces):
    rotation = page.rotation_matrix
    for trace in traces:
        if trace["type"] != 0 or trace["opacity"] <= .01 or trace["wmode"] != 0:
            continue
        direction = pdf.Point(trace["dir"]) * rotation - pdf.Point(0, 0) * rotation
        if abs(direction.y) > .02:
            continue
        previous = None
        box = pdf.Rect()
        text = []
        for code, _, origin, bounds in trace["chars"]:
            char = chr(code)
            if char.isspace() or not char.isprintable():
                continue
            glyph = pdf.Rect(bounds) * rotation
            baseline = (pdf.Point(origin) * rotation).y
            if previous is not None and (abs(baseline - previous) > 1.5
                                         or glyph.x0 - box.x1 > 1.6 * trace["size"]):
                if frame.y0 <= previous <= frame.y1:
                    yield TextRun(box, previous, trace["size"], "".join(text))
                box = pdf.Rect()
                text = []
            previous = baseline
            box |= glyph
            text.append(char)
        if previous is not None and frame.y0 <= previous <= frame.y1:
            yield TextRun(box, previous, trace["size"], "".join(text))


def rows_on_baselines(runs):
    rows = []
    for run in sorted(runs, key=lambda run: run.baseline):
        if not rows or run.baseline - rows[-1][0].baseline > 1.5:
            rows.append([])
        rows[-1].append(run)
    return [sorted(row, key=lambda run: run.box.x0) for row in rows]


def similarly_aligned(first, second):
    return min(abs(first.box.x0 - second.box.x0), abs(first.box.x1 - second.box.x1),
               abs(first.box.x0 + first.box.x1 - second.box.x0 - second.box.x1) / 2) <= 2


def recurring_rows(rows):
    # With no vector rules, require at least three consistently aligned columns
    # over several lines. This excludes ordinary paragraphs and two-column prose.
    candidates = [row for row in rows if len(row) >= 3
                  and sum(right.box.x0 - left.box.x1 >= 5 for left, right in zip(row, row[1:])) >= 2]
    for first, second, third in zip(candidates, candidates[1:], candidates[2:]):
        steps = second[0].baseline - first[0].baseline, third[0].baseline - second[0].baseline
        pitch = sum(steps) / 2
        if not 8 <= pitch <= 54 or min(steps) < .5 * max(steps):
            continue
        if all(sum(any(similarly_aligned(run, reference) for reference in second)
                   for run in other) >= 3 for other in (first, third)):
            yield first[0].baseline - pitch, third[0].baseline + pitch, second


def ruled_regions(pdf, page, rows):
    if len(rows) < 2 or not page.get_cdrawings():
        return []
    # MuPDF prints an optional layout-package suggestion on first use.
    with redirect_stdout(StringIO()):
        tables = page.find_tables(strategy="lines")
    fragments = [table for table in tables if table.col_count >= 2]
    regions = []
    for table in fragments:
        box = pdf.Rect(table.bbox)
        if table.row_count >= 2 or any(other is not table and other.col_count == table.col_count
                                      and abs(other.bbox[0] - box.x0) <= 2
                                      and abs(other.bbox[2] - box.x1) <= 2
                                      for other in fragments):
            regions.append(box)
    return regions


def table_rows(pdf, page, rows):
    regions = ruled_regions(pdf, page, rows)
    repeated = list(recurring_rows(rows))
    for row in rows:
        baseline = row[0].baseline
        cells = [run for run in row if any(region.y0 <= baseline <= region.y1
                                           and region.x0 <= run.box.x0 <= region.x1 for region in regions)]
        if len(cells) >= 2:
            yield cells
            continue
        for top, bottom, reference in repeated:
            if top <= baseline <= bottom and sum(any(similarly_aligned(run, ref) for ref in reference)
                                                 for run in row) >= 2:
                left = reference[0].box.x0 - 4
                right = reference[-1].box.x1 + 4
                yield [run for run in row if left <= run.box.x0 and run.box.x1 <= right]
                break


def table_geometry_findings(pdf, page, frame, traces, minimum):
    rows = rows_on_baselines(positioned_runs(pdf, page, frame, traces))
    findings = {}
    for row in table_rows(pdf, page, rows):
        if row:
            smallest = min(row, key=lambda run: run.size)
            if smallest.size + .05 < minimum:
                findings.setdefault("table-text-too-small",
                                    f"Table text {smallest.text[:35]!r} is {smallest.size:.2f} pt. "
                                    f"Required minimum is {minimum:g} pt.")
        for left, right in zip(row, row[1:]):
            overlap = min(left.box.x1, right.box.x1) - right.box.x0
            # Distinct cells with overlapping horizontal advances can read as
            # concatenated values even if their ink happens not to touch.
            if overlap >= max(1.25, .16 * min(left.size, right.size)):
                findings.setdefault("table-column-collision",
                                    f"Adjacent column text {left.text[:30]!r} and {right.text[:30]!r} overlaps "
                                    f"near y={left.baseline:.1f} pt.")
    return findings
