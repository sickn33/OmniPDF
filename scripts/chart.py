"""Build or verify a deterministic SVG against its original CSV and chart spec."""

import argparse
import csv
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_FLOOR
import io
import math
from pathlib import Path
import re
import sys
from xml.etree import ElementTree as XML

from authoring_config import (AuthoringInputs, canonical, contrast, fields, load_object,
                              sha256, string, theme_names, theme_tokens)


TYPES = {"bar", "line", "waterfall", "hbar", "donut", "candlestick", "stacked_bar", "area",
         "lollipop", "scatter", "slope", "grouped_hbar", "bullet", "dumbbell", "heatmap", "radar",
         "funnel", "box_plot", "stacked_hbar", "diverging_hbar"}
SPEC_FIELDS = {"schema", "type", "data", "data_sha256", "alt", "unit", "x_unit", "locale", "decimals",
               "headline", "subtitle", "source", "note"}
CHART_CATALOG = {
    "area": {"columns": "category,<series1..3>", "min_rows": 2, "max_rows": 10, "description": "Filled trend lines for one to three series."},
    "bar": {"columns": "category,<series1..3>", "min_rows": 1, "max_rows": 8, "description": "Vertical clustered bars with direct value labels."},
    "box_plot": {"columns": "category,min,q1,median,q3,max", "min_rows": 1, "max_rows": 10, "description": "Five-number statistical summary box-and-whisker plot."},
    "bullet": {"columns": "category,actual,target,max", "min_rows": 1, "max_rows": 10, "description": "KPI scorecard bars with qualitative bands and target markers."},
    "candlestick": {"columns": "category,open,high,low,close", "min_rows": 2, "max_rows": 14, "description": "OHLC financial range bars in time order."},
    "diverging_hbar": {"columns": "category,<left>,<right>", "min_rows": 1, "max_rows": 12, "description": "Mirrored horizontal bars extending left and right from a shared zero baseline."},
    "donut": {"columns": "category,<series>", "min_rows": 2, "max_rows": 6, "description": "Proportional ring chart with center total and share table."},
    "dumbbell": {"columns": "category,<start>,<end>", "min_rows": 1, "max_rows": 12, "description": "Horizontal range or before/after comparison dots."},
    "funnel": {"columns": "category,<series>", "min_rows": 2, "max_rows": 8, "description": "Stage-by-stage conversion funnel with direct counts and retention percentages."},
    "grouped_hbar": {"columns": "category,<series1..3>", "min_rows": 1, "max_rows": 8, "description": "Clustered horizontal bars for two or three series."},
    "hbar": {"columns": "category,<series>", "min_rows": 1, "max_rows": 12, "description": "Single-series horizontal bars with direct labels."},
    "heatmap": {"columns": "category,<col1..8>", "min_rows": 2, "max_rows": 10, "description": "Theme-tinted matrix heatmap with contrast-checked cell values."},
    "line": {"columns": "category,<series1..3>", "min_rows": 2, "max_rows": 10, "description": "Multi-series trend lines with direct endpoint labels."},
    "lollipop": {"columns": "category,<series>", "min_rows": 1, "max_rows": 12, "description": "Horizontal stem-and-dot chart with high data-ink ratio."},
    "radar": {"columns": "category,<series1..2>", "min_rows": 3, "max_rows": 8, "description": "Multi-axis polygon profile comparison for nonnegative metrics."},
    "scatter": {"columns": "label,x,y[,series]", "min_rows": 2, "max_rows": 30, "description": "Numeric X/Y scatter plot for up to three series (optional x_unit)."},
    "slope": {"columns": "category,<before>,<after>", "min_rows": 2, "max_rows": 10, "description": "Before-and-after slopegraph with collision-avoiding labels."},
    "stacked_bar": {"columns": "category,<series1..5>", "min_rows": 1, "max_rows": 8, "description": "Stacked nonnegative vertical bars with row totals."},
    "stacked_hbar": {"columns": "category,<series1..5>", "min_rows": 1, "max_rows": 10, "description": "Stacked nonnegative horizontal bars with row totals."},
    "waterfall": {"columns": "category,value,kind", "min_rows": 3, "max_rows": 8, "description": "Cumulative bridge from starting total through deltas to ending total."},
}


def chart_data(spec, data):
    if not isinstance(spec.get("type"), str) or spec["type"] not in TYPES:
        raise ValueError(f"Chart type must be one of {', '.join(sorted(TYPES))}.")
    if sha256(data) != spec.get("data_sha256"):
        raise ValueError("Chart CSV SHA-256 differs from the original-data pin in the specification.")
    try:
        table = list(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True))
    except csv.Error as error:
        raise ValueError(f"Invalid chart CSV: {error}") from error
    waterfall = spec["type"] == "waterfall"
    kind = spec["type"]
    max_rows = {"line": 10, "area": 10, "hbar": 12, "lollipop": 12, "donut": 6, "candlestick": 14,
                "scatter": 30, "slope": 10, "grouped_hbar": 8, "bullet": 10, "dumbbell": 12,
                "heatmap": 10, "radar": 8, "funnel": 8, "box_plot": 10,
                "stacked_hbar": 10, "diverging_hbar": 12}.get(kind, 8)
    minimum = (1 if kind in {"bar", "hbar", "lollipop", "stacked_bar", "grouped_hbar", "bullet",
                             "dumbbell", "box_plot", "stacked_hbar", "diverging_hbar"}
               else 3 if kind in {"waterfall", "radar"} else 2)
    if not table or not minimum <= len(table) - 1 <= max_rows:
        raise ValueError(f"{spec['type']} charts require {minimum} to {max_rows} CSV data rows.")
    header, *rows = table
    if kind == "scatter":
        if header not in (["label", "x", "y"], ["label", "x", "y", "series"]) or any(len(row) != len(header) for row in rows):
            raise ValueError("Scatter charts require label,x,y or label,x,y,series CSV columns.")
        labels = [string(row[0], "Point label", 22) for row in rows]
        if len(set(labels)) != len(labels):
            raise ValueError("Scatter point labels must be unique.")
        values, kinds, series_names = [], [], []
        for row in rows:
            try:
                amounts = [Decimal(row[1]), Decimal(row[2])]
            except InvalidOperation as error:
                raise ValueError(f"Invalid numeric coordinate for point {row[0]!r}.") from error
            if any(not v.is_finite() or abs(v) > 10**12 or (v != 0 and abs(v) < Decimal(".000001")) for v in amounts):
                raise ValueError("Use finite chart values with magnitude at most 10^12 and precision of six decimal places.")
            values.append(amounts)
            if len(header) == 4:
                group = string(row[3], "Series name", 23)
                kinds.append(group)
                if group not in series_names:
                    series_names.append(group)
        if len(series_names) > 3:
            raise ValueError("Scatter charts support at most three series groups.")
        return labels, (series_names or ["Series"]), values, kinds
    if (header[:1] != ["category"] or len(set(header)) != len(header)
            or any(len(row) != len(header) for row in rows)
            or (waterfall and header != ["category", "value", "kind"])
            or (kind in {"hbar", "lollipop", "donut", "funnel"} and len(header) != 2)
            or (kind in {"slope", "dumbbell", "diverging_hbar"} and len(header) != 3)
            or (kind == "grouped_hbar" and not 3 <= len(header) <= 4)
            or (kind == "heatmap" and not 3 <= len(header) <= 9)
            or (kind == "radar" and not 2 <= len(header) <= 3)
            or (kind == "bullet" and header != ["category", "actual", "target", "max"])
            or (kind == "box_plot" and header != ["category", "min", "q1", "median", "q3", "max"])
            or (kind == "candlestick" and header != ["category", "open", "high", "low", "close"])
            or (kind in {"stacked_bar", "stacked_hbar"} and not 3 <= len(header) <= 6)
            or (kind in {"bar", "line", "area"} and not 2 <= len(header) <= 4)):
        raise ValueError("CSV columns do not match the selected chart type. See the chart input guide.")
    labels = [string(row[0], "Category", 22) for row in rows]
    if len(set(labels)) != len(labels):
        raise ValueError("Chart category labels must be unique.")
    names = [string(name, "Series name", 23) for name in header[1:]]
    values = []
    kinds = []
    for row in rows:
        try:
            amounts = [Decimal(value) for value in (row[1:2] if waterfall else row[1:])]
        except InvalidOperation as error:
            raise ValueError(f"Invalid numeric value for category {row[0]!r}.") from error
        if any(not v.is_finite() or abs(v) > 10**12 or (v != 0 and abs(v) < Decimal(".000001")) for v in amounts):
            raise ValueError("Use finite chart values with magnitude at most 10^12 and precision of six decimal places.")
        if kind in {"stacked_bar", "stacked_hbar", "radar", "diverging_hbar"} and min(amounts) < 0:
            raise ValueError(f"{kind.replace('_', ' ').capitalize()} values must be nonnegative.")
        values.append(amounts)
        if waterfall:
            kinds.append(row[2])
    if waterfall and (kinds[0] != "total" or kinds[-1] != "total" or set(kinds) - {"total", "delta"}):
        raise ValueError("Waterfall rows use total or delta, with a starting and ending total.")
    return labels, (["Value"] if waterfall else names), values, kinds


def number(value, decimals, locale):
    result = f"{value if value else Decimal(0):,.{decimals}f}"
    return result.translate(str.maketrans(",.", ".,")) if locale == "it" else result


def nice_scale(low, high):
    # The 1/2/2.5/5 axis ladder is adapted from the chart implementation in
    # Kami. See licenses/kami.txt. Decimal arithmetic keeps totals exact.
    if low == high:
        high = low + 1
    raw = (high - low) / 5
    power = Decimal(10) ** raw.adjusted()
    step = next(power * Decimal(n) for n in ("1", "2", "2.5", "5", "10") if power * Decimal(n) >= raw)
    low = (low / step).to_integral_value(rounding=ROUND_FLOOR) * step
    high = (high / step).to_integral_value(rounding=ROUND_CEILING) * step
    return low, high, step


def waterfall_marks(values, kinds):
    running = None
    marks = []
    for (value,), kind in zip(values, kinds):
        if kind == "total":
            if running is not None and value != running:
                raise ValueError(f"Waterfall total {value} differs from cumulative value {running}.")
            start, running = Decimal(0), value
        else:
            start, running = running, running + value
        marks.append((start, running))
    return marks


# Printable ASCII advance widths in thousandths of an em from the bundled
# Source Sans 3 Regular and Bold. Reserve one em for fallback glyphs.
ADVANCES = (
    (
        200, 289, 426, 497, 497, 824, 609, 249, 303, 303, 418, 497, 249, 311, 249,
        350, 497, 497, 497, 497, 497, 497, 497, 497, 497, 497, 249, 249, 497, 497,
        497, 425, 847, 544, 588, 571, 615, 527, 494, 617, 652, 263, 480, 579, 486,
        727, 647, 664, 566, 664, 569, 534, 536, 645, 515, 786, 513, 476, 539, 303,
        350, 303, 497, 500, 542, 504, 553, 456, 555, 496, 292, 504, 544, 246, 247,
        495, 255, 829, 547, 542, 555, 555, 347, 419, 338, 544, 467, 719, 446, 467,
        425, 303, 241, 303, 497,
    ),
    (
        200, 340, 537, 528, 528, 857, 667, 300, 344, 344, 457, 528, 300, 332, 300,
        339, 528, 528, 528, 528, 528, 528, 528, 528, 528, 528, 300, 300, 528, 528,
        528, 463, 902, 573, 605, 582, 635, 548, 524, 638, 674, 301, 509, 614, 518,
        762, 665, 684, 596, 684, 613, 556, 556, 665, 556, 813, 567, 525, 541, 344,
        339, 344, 528, 500, 555, 527, 573, 467, 573, 518, 341, 534, 571, 276, 278,
        548, 286, 857, 572, 555, 573, 573, 398, 443, 383, 568, 523, 776, 514, 521,
        460, 344, 268, 344, 528,
    ),
)


def width_estimate(text, size, bold=False):
    widths = ADVANCES[bool(bold)]
    return size * sum(widths[ord(c) - 32] if " " <= c <= "~" else 1000 for c in text) / 1000


def wrapped(label, size, width, bold=False):
    lines = []
    while width_estimate(label, size, bold) > width:
        split = len(label)
        while width_estimate(label[:split], size, bold) > width:
            split -= 1
        space = label.rfind(" ", 0, split + 1)
        if space > 0:
            split = space
        lines.append(label[:split])
        label = label[split:].lstrip()
    return [*lines, label]


def legend_positions(names, left, right, baseline):
    widths = [22 + width_estimate(name, 14) + 18 for name in names]
    positions = []
    x = left
    for width in widths:
        if x + width > right:
            x = left
            baseline += 23
        if x + width > right:
            raise ValueError("A series name is too wide for the legend. Shorten it or use smaller units.")
        positions.append((x, baseline))
        x += width
    return positions


def canvas(spec, palette, alt, locale, width, height):
    token = palette["tokens"]
    def copy_lines(key, size):
        if key not in spec:
            return []
        return wrapped(string(spec[key], f"Chart {key}", 500), size, width - 48, key == "headline")

    heading = [(line, 22) for line in copy_lines("headline", 22)]
    heading.extend((line, 15) for line in copy_lines("subtitle", 15))
    credits = copy_lines("source", 13) + copy_lines("note", 13)
    header = sum(size + 6 for _, size in heading) + (10 if heading else 0)
    full_height = height + header + (18 * len(credits) + 12 if credits else 0)
    root = XML.Element("svg", {"xmlns": "http://www.w3.org/2000/svg", "viewBox": f"0 {-header} {width} {full_height}",
                               "width": str(width), "height": str(full_height), "role": "img",
                               "aria-labelledby": "chart-description", "xml:lang": locale})
    XML.SubElement(root, "desc", id="chart-description").text = alt
    XML.SubElement(root, "metadata").text = canonical({"specification": spec, "theme_sha256": palette["sha256"]})

    def draw(element, **attributes):
        return XML.SubElement(root, element, {key.replace("_", "-"): (f"{value:.3f}" if isinstance(value, float) else str(value))
                                            for key, value in attributes.items()})

    def text(x, y, label, size=14, anchor="start", fill=None, weight=400):
        draw("text", x=x, y=y, font_family="Source Sans 3, Noto Sans Arabic, Noto Sans CJK SC",
             font_size=size, text_anchor=anchor, font_weight=weight, style="font-variant-numeric:tabular-nums",
             fill=fill or token["ink"]).text = label

    def rule(x1, y1, x2, y2, stroke, weight=1, **options):
        draw("line", x1=x1, y1=y1, x2=x2, y2=y2, stroke=stroke, stroke_width=weight, **options)

    draw("rect", x=0, y=-header, width=width, height=full_height, fill=token["paper"])
    y = -header + 4
    for line, size in heading:
        y += size + 6
        text(24, y, line, size, fill=token["ink" if size == 22 else "muted"], weight=700 if size == 22 else 400)
    for index, line in enumerate(credits):
        text(24, height + 12 + index * 18, line, 13, fill=token["muted"])
    return root, draw, text, rule


def render_svg(spec, data, palette):
    fields(spec, SPEC_FIELDS, "Chart specification")
    labels, names, values, kinds = chart_data(spec, data)
    alt = string(spec.get("alt"), "Chart alternative text", 800)
    unit = string(spec["unit"], "Chart unit", 38) if "unit" in spec else ""
    locale = spec.get("locale", "en")
    if locale not in ("en", "it"):
        raise ValueError("Chart locale must be en or it.")
    decimals = spec.get("decimals", 0)
    if type(decimals) is not int or not 0 <= decimals <= 6:
        raise ValueError("Chart decimals must be an integer from zero to six.")
    tick_quantum = Decimal(1).scaleb(-decimals)
    actual = [v for row in values for v in row]
    if any(v != v.quantize(tick_quantum) for v in actual):
        raise ValueError("Set enough chart decimals to preserve the CSV values.")
    kind = spec["type"]
    marks = waterfall_marks(values, kinds) if kind == "waterfall" else []
    if kind in {"hbar", "lollipop", "donut", "candlestick", "scatter", "slope", "grouped_hbar", "bullet",
                "dumbbell", "heatmap", "radar", "funnel", "box_plot", "stacked_hbar", "diverging_hbar"}:
        return specialized_svg(spec, labels, names, values, kinds, palette, alt, unit, locale, decimals)
    extent = [point for pair in marks for point in pair] if marks else actual
    continuous = kind in {"line", "area"}
    if kind == "stacked_bar":
        extent = [sum(row) for row in values]
    minimum = min(extent) if kind == "line" else min(Decimal(0), *extent)
    maximum = max(extent) if continuous else max(Decimal(0), *extent)
    low, high, step = nice_scale(minimum, maximum)
    tick_decimals = max(0, -step.normalize().as_tuple().exponent)
    tick_decimals = max(tick_decimals, decimals if high - low < 1 else 0)
    ticks = [low + step * i for i in range(int((high - low) / step) + 1)]
    show_legend = kind == "area" or len(names) > 1 or bool(marks) or not unit
    width = 680
    left = max(64, max(width_estimate(number(v, tick_decimals, locale), 13) for v in ticks) + 18)
    right, top, bottom = 655, 35, 229
    if marks:
        legend = ("Totale", "Aumento", "Diminuzione") if locale == "it" else ("Total", "Increase", "Decrease")
    else:
        legend = names
    positions = legend_positions(legend, left, min(right, left + 410), 34 if unit else 14) if show_legend else []
    if positions:
        offset = positions[-1][1] + 18
        top, bottom = top + offset, bottom + offset
    height = bottom + 42
    if continuous:
        right -= max(width_estimate(number(v, decimals, locale), 13) for v in values[-1]) + 8
    slot = (right - left) / len(labels)
    if any(width_estimate(label, 14) > slot - 6 for label in labels):
        raise ValueError("A category label would crowd its neighbors. Shorten it or use fewer categories.")
    token = palette["tokens"]
    colors = (token["accent"], token["ink"], token["muted"])
    if kind == "stacked_bar":
        colors = (token["accent"], token["ink"], blend(token["accent"], token["paper"], .36),
                  token["muted"], blend(token["ink"], token["paper"], .48))
        if len(set(colors)) < len(colors):
            colors = tuple(blend(token["ink"], token["paper"], n) for n in (0, .38, .16, .52, .28))
    root, draw, text, rule = canvas(spec, palette, alt, locale, width, height)

    def ordinate(value):
        return bottom - float((value - low) / (high - low)) * (bottom - top)

    def center(index):
        return left + (index + .5) * slot

    bar_width = min(58, slot * .72 / len(names))
    if kind == "stacked_bar":
        bar_width = min(58, slot * .72)
    for value in ticks:
        ypos = ordinate(value)
        edge = left
        # Leave air between the grid and solid marks. Continuous intersections
        # with rectangular bars also resemble ruled cells to PDF table readers.
        if not continuous and value:
            for i, row in enumerate(values):
                limits = marks[i] if marks else (min(0, *row), max(0, *row))
                if kind == "stacked_bar":
                    limits = (0, extent[i])
                if min(limits) <= value <= max(limits):
                    half = (1 if kind == "stacked_bar" else len(row)) * bar_width / 2 + 8
                    if edge < center(i) - half:
                        rule(edge, ypos, center(i) - half, ypos, token["hairline"], .7)
                    edge = center(i) + half
        if edge < right:
            rule(edge, ypos, right, ypos, token["border"] if not value else token["hairline"], 1.5 if not value else .7)
        text(left - 9, ypos + 4, number(value, tick_decimals, locale), 13, "end", token["muted"])
    if unit:
        text(left, 17, unit, fill=token["muted"])

    for index, label in enumerate(labels):
        text(center(index), bottom + 22, label, 14, "middle")

    if continuous:
        paths = [[(center(i), ordinate(row[j])) for i, row in enumerate(values)] for j in range(len(names))]
        if kind == "area":
            baseline = ordinate(minimum)
            for color, points in zip(colors, paths):
                polygon = [(points[0][0], baseline), *points, (points[-1][0], baseline)]
                draw("polygon", points=" ".join(f"{x:.3f},{y:.3f}" for x, y in polygon),
                     fill=color, fill_opacity="0.18")
        endpoints = {}
        previous = top - 18
        for j in sorted(range(len(names)), key=lambda j: ordinate(values[-1][j])):
            previous = max(previous + 17, ordinate(values[-1][j]))
            endpoints[j] = previous
        shift = max(0, previous - bottom)
        for j, points in enumerate(paths):
            style = {"stroke_dasharray": ("", "8 4", "2 4")[j]} if j else {}
            draw("polyline", points=" ".join(f"{x:.3f},{y:.3f}" for x, y in points),
                 fill="none", stroke=colors[j], stroke_width=2.5, **style)
            for x, y in points:
                draw("circle", cx=x, cy=y, r=3.4, fill=token["paper"], stroke=colors[j], stroke_width=2)
            end_y = endpoints[j] - shift
            rule(x + 4, y, x + 12, end_y, colors[j], .8)
            text(x + 16, end_y + 4, number(values[-1][j], decimals, locale), 13, fill=colors[j])
    elif kind == "stacked_bar":
        for i, row in enumerate(values):
            x = center(i) - bar_width / 2
            total = Decimal(0)
            for value, color in zip(row, colors):
                if not value:
                    continue
                bottom_y = ordinate(total)
                total += value
                top_y = ordinate(total)
                draw("rect", x=x, y=top_y, width=bar_width, height=bottom_y - top_y, fill=color)
                if total != value:
                    rule(x, bottom_y, x + bar_width, bottom_y, token["paper"], .8)
            label = number(total, decimals, locale)
            size = min(13, (slot - 6) / width_estimate(label, 1, True))
            text(center(i), ordinate(total) - 6, label, size, "middle", weight=700)
    else:
        increase = blend(token["accent"], "#23705a", .65)
        decrease = blend(token["accent"], "#944230", .75)
        for i, row in enumerate(values):
            for j, value in enumerate(row):
                start, end = marks[i] if marks else (Decimal(0), value)
                x = center(i) + (j - len(row) / 2) * bar_width
                y1, y2 = ordinate(start), ordinate(end)
                fill = colors[j]
                if marks:
                    fill = token["ink"] if kinds[i] == "total" else decrease if value < 0 else increase
                if y1 == y2:
                    rule(x + 1, y1, x + bar_width - 1, y1, fill, 1.1)
                else:
                    draw("rect", x=x + 1, y=min(y1, y2), width=bar_width - 2, height=abs(y2-y1), fill=fill)
                if marks and kinds[i] == "total":
                    rule(x + 1, y2, x + bar_width - 1, y2, token["accent"], 2)
                if marks and i + 1 < len(marks):
                    rule(x + bar_width, y2, center(i+1) - bar_width/2, y2, token["border"], .65, stroke_dasharray="3 3")
                label = number(value, decimals, locale)
                if marks and kinds[i] == "delta" and value >= 0:
                    label = "+" + label
                size = min(13, (slot - 6) / width_estimate(label, 1))
                label_y = y2 - 5 if value >= 0 else y2 + 14
                if len(row) > 1 and width_estimate(label, size) > bar_width - 2:
                    label_y = y2 - 5 - j * (size + 1)
                if marks and kinds[i] == "delta" and width_estimate(label, size) + 6 <= (slot - bar_width) / 2:
                    text(x + bar_width + 5, y2 - 5, label, size)
                else:
                    text(x + bar_width / 2, label_y, label, size, "middle")

    legend_colors = (token["ink"], increase, decrease) if marks else colors
    for j, (name, color, (x, legend_y)) in enumerate(zip(legend, legend_colors, positions)):
        if continuous:
            options = {"stroke_dasharray": ("", "8 4", "2 4")[j]} if j else {}
            rule(x, legend_y, x + 17, legend_y, color, 2.5, **options)
        else:
            draw("rect", x=x, y=legend_y - 5, width=14, height=10, fill=color)
        text(x + 22, legend_y + 5, name)
    XML.indent(root)
    return XML.tostring(root, encoding="utf-8") + b"\n"


def blend(first, second, fraction):
    channels = [round(int(first[i:i+2], 16) * (1-fraction) + int(second[i:i+2], 16) * fraction)
                for i in (1, 3, 5)]
    return "#" + bytes(channels).hex()


def specialized_svg(spec, labels, names, values, kinds, palette, alt, unit, locale, decimals):
    kind = spec["type"]
    token = palette["tokens"]
    width = 680
    if kind == "scatter":
        return scatter_svg(spec, labels, names, values, kinds, palette, alt, unit, locale, decimals)
    if kind == "slope":
        return slope_svg(spec, labels, names, values, palette, alt, unit, locale, decimals)
    if kind == "grouped_hbar":
        return grouped_hbar_svg(spec, labels, names, values, palette, alt, unit, locale, decimals)
    if kind == "bullet":
        return bullet_svg(spec, labels, values, palette, alt, unit, locale, decimals)
    if kind == "dumbbell":
        return dumbbell_svg(spec, labels, names, values, palette, alt, unit, locale, decimals)
    if kind == "heatmap":
        return heatmap_svg(spec, labels, names, values, palette, alt, unit, locale, decimals)
    if kind == "radar":
        return radar_svg(spec, labels, names, values, palette, alt, unit, locale, decimals)
    if kind == "funnel":
        return funnel_svg(spec, labels, values, palette, alt, unit, locale, decimals)
    if kind == "box_plot":
        return box_plot_svg(spec, labels, values, palette, alt, unit, locale, decimals)
    if kind == "stacked_hbar":
        return stacked_hbar_svg(spec, labels, names, values, palette, alt, unit, locale, decimals)
    if kind == "diverging_hbar":
        return diverging_hbar_svg(spec, labels, names, values, palette, alt, unit, locale, decimals)
    height = 68 + 30 * len(labels) if kind in {"hbar", "lollipop"} else 300
    root, draw, text, rule = canvas(spec, palette, alt, locale, width, height)
    formatted = lambda value: number(value, decimals, locale)
    if unit:
        text(24, 21, unit, fill=token["muted"])
    if kind in {"hbar", "lollipop"}:
        shown = [row[0] for row in values]
        low, high = min(Decimal(0), *shown), max(Decimal(0), *shown)
        low, high, step = nice_scale(low, high)
        span = high - low
        pad = 12 if kind == "lollipop" else 8
        left = max(width_estimate(label, 15) for label in labels) + 44
        left += max((width_estimate(formatted(v), 14) + pad for v in shown if v < 0), default=0)
        plot = 658 - left - max((width_estimate(formatted(v), 14) + pad for v in shown if v >= 0), default=0)
        if plot < 100:
            raise ValueError("Horizontal bar labels leave too little room for their marks.")
        zero = left + plot * float(-low / span)
        for index in range(int(span / step) + 1):
            tick = low + step * index
            x = left + plot * float((tick-low) / span)
            rule(x, 32, x, height - 19, token["hairline"] if tick else token["border"], .7 if tick else 1.5)
        for index, (label, amount) in enumerate(zip(labels, shown)):
            y = 44 + 30 * index
            tip = left + plot * float((amount - low) / span)
            text(22, y + 13, label, 15)
            if kind == "lollipop":
                cy = y + 8.5
                if amount:
                    rule(zero, cy, tip, cy, token["accent"], 2.4)
                draw("circle", cx=tip, cy=cy, r=5.4, fill=token["accent"], stroke=token["paper"], stroke_width=1.5)
                text(tip + (10 if amount >= 0 else -10), y + 13, formatted(amount), 14, "start" if amount >= 0 else "end")
            else:
                if amount:
                    # Subtracting rounded coordinates can erase small nonzero values.
                    length = Decimal(str(plot)) * abs(amount) / span
                    width = format(length, "f") if length < Decimal(".001") else float(length)
                    draw("rect", x=min(zero, tip), y=y, width=width, height=17, fill=token["accent"])
                text(tip + (6 if amount >= 0 else -6), y + 13, formatted(amount), 14, "start" if amount >= 0 else "end")
    elif kind == "donut":
        shown = [row[0] for row in values]
        total = sum(shown)
        if any(value <= 0 for value in shown) or any(value / total < Decimal(".025") for value in shown):
            raise ValueError("Donut slices must be positive and cover at least 2.5% each. Use horizontal bars for smaller shares.")
        colors = (token["accent"], blend(token["accent"], token["paper"], .50), token["ink"],
                  token["border"], blend(token["accent"], token["paper"], .72), token["muted"])
        angle = -math.pi / 2
        for index, (label, amount) in enumerate(zip(labels, shown)):
            finish = angle + math.tau * float(amount / total)
            point = lambda a, r: (175 + r*math.cos(a), 149 + r*math.sin(a))
            coords = [point(a, r) for a, r in ((angle, 111), (finish, 111), (finish, 68), (angle, 68))]
            a, b, c, d = (f"{x:.3f},{y:.3f}" for x, y in coords)
            arc = int(finish-angle > math.pi)
            draw("path", d=f"M {a} A 111 111 0 {arc} 1 {b} L {c} A 68 68 0 {arc} 0 {d} Z",
                 fill=colors[index], stroke=token["paper"], stroke_width=1.5)
            y = 54 + index * 36
            draw("rect", x=324, y=y-12, width=13, height=13, fill=colors[index], stroke=token["ink"], stroke_width=.65)
            value = formatted(amount)
            if width_estimate(label, 15) + width_estimate(value, 14) > 238:
                raise ValueError("Donut labels would crowd. Shorten category labels or use smaller units.")
            text(350, y, label, 15)
            text(600, y, value, 14, "end")
            text(656, y, number(amount / total * 100, 1, locale) + "%", 14, "end", token["muted"])
            angle = finish
        center = formatted(total)
        text(175, 150, center, min(30, 118 / width_estimate(center, 1, True)), "middle", weight=700)
        text(175, 173, "Totale" if locale == "it" else "Total", 13, "middle", token["muted"])
    else:
        if any(lo > min(o, c) or hi < max(o, c) for o, hi, lo, c in values):
            raise ValueError("Candlestick low and high must enclose both open and close.")
        low, high, step = nice_scale(min(row[2] for row in values), max(row[1] for row in values))
        precision = max(decimals, -step.normalize().as_tuple().exponent)
        ticks = [low + step * index for index in range(int((high - low) / step)+1)]
        left = max(75, 16 + max(width_estimate(number(value, precision, locale), 12) for value in ticks))
        right, bottom = 654, 225
        slot = (right - left) / len(labels)
        if any(width_estimate(label, 13) > slot - 5 for label in labels):
            raise ValueError("Candlestick labels would crowd. Shorten labels or use fewer rows.")
        ypos = lambda value: bottom - 192 * float((value - low) / (high - low))
        for value in ticks:
            y = ypos(value)
            rule(left, y, right, y, token["border"], .5)
            text(left-8, y+4, number(value, precision, locale), 12, "end")
        for index, ((opening, hi, lo, close), label) in enumerate(zip(values, labels)):
            x = left + slot*(index+.5)
            fill = token["paper"] if close >= opening else token["ink"]
            tone = token["accent"] if close >= opening else token["ink"]
            rule(x, ypos(hi), x, ypos(lo), tone, 1.8)
            if opening == close:
                rule(x-slot*.22, ypos(close), x+slot*.22, ypos(close), tone, 2)
            else:
                # Preserve small differences even when both screen coordinates round alike.
                extent = 192 * abs(opening - close) / (high - low)
                body_height = format(extent, "f") if extent < Decimal(".001") else float(extent)
                draw("rect", x=x-slot*.22, y=min(ypos(opening), ypos(close)), width=slot*.44,
                     height=body_height, fill=fill, stroke=tone, stroke_width=2)
            text(x, 249, label, 13, "middle")
        text(left, 278, "Outline: close ≥ open · Solid: close < open" if locale == "en"
             else "Contorno: chiusura ≥ apertura · Pieno: chiusura < apertura", fill=token["muted"])
    XML.indent(root)
    return XML.tostring(root, encoding="utf-8") + b"\n"


def scatter_svg(spec, labels, names, values, kinds, palette, alt, unit, locale, decimals):
    token = palette["tokens"]
    x_unit = string(spec["x_unit"], "Chart X unit", 38) if "x_unit" in spec else ""
    xs = [row[0] for row in values]
    ys = [row[1] for row in values]
    x_low, x_high, x_step = nice_scale(min(xs), max(xs))
    y_low, y_high, y_step = nice_scale(min(ys), max(ys))
    x_prec = max(0, -x_step.normalize().as_tuple().exponent, decimals if x_high - x_low < 1 else 0)
    y_prec = max(0, -y_step.normalize().as_tuple().exponent, decimals if y_high - y_low < 1 else 0)
    x_ticks = [x_low + x_step * i for i in range(int((x_high - x_low) / x_step) + 1)]
    y_ticks = [y_low + y_step * i for i in range(int((y_high - y_low) / y_step) + 1)]
    width = 680
    left = max(64, max(width_estimate(number(v, y_prec, locale), 13) for v in y_ticks) + 18)
    right, top, bottom = 652, 34, 246
    show_legend = bool(kinds)
    positions = legend_positions(names, left, min(right, left + 430), 34 if unit else 14) if show_legend else []
    if positions:
        offset = positions[-1][1] + 18
        top, bottom = top + offset, bottom + offset
    height = bottom + (54 if x_unit else 36)
    root, draw, text, rule = canvas(spec, palette, alt, locale, width, height)
    colors = (token["accent"], token["ink"], token["muted"])
    px = lambda val: left + float((val - x_low) / (x_high - x_low)) * (right - left)
    py = lambda val: bottom - float((val - y_low) / (y_high - y_low)) * (bottom - top)
    for val in y_ticks:
        y = py(val)
        rule(left, y, right, y, token["border"] if not val else token["hairline"], 1.3 if not val else .7)
        text(left - 9, y + 4, number(val, y_prec, locale), 13, "end", token["muted"])
    for val in x_ticks:
        x = px(val)
        rule(x, top, x, bottom, token["border"] if not val else token["hairline"], 1.3 if not val else .7)
        text(x, bottom + 19, number(val, x_prec, locale), 13, "middle", token["muted"])
    if unit:
        text(left, 17, unit, fill=token["muted"])
    if x_unit:
        text((left + right) / 2, bottom + 40, x_unit, 13, "middle", token["muted"])

    def marker(cx, cy, group_index, color):
        if group_index == 0:
            draw("circle", cx=cx, cy=cy, r=4.8, fill=color, stroke=token["paper"], stroke_width=1.2)
        elif group_index == 1:
            draw("rect", x=cx - 4.2, y=cy - 4.2, width=8.4, height=8.4, fill=color, stroke=token["paper"], stroke_width=1.2)
        else:
            pts = f"{cx:.3f},{cy-5.6:.3f} {cx+5.6:.3f},{cy:.3f} {cx:.3f},{cy+5.6:.3f} {cx-5.6:.3f},{cy:.3f}"
            draw("polygon", points=pts, fill=color, stroke=token["paper"], stroke_width=1.2)

    placed = []
    label_points = len(labels) <= 10
    for idx, (label, (xv, yv)) in enumerate(zip(labels, values)):
        group_index = names.index(kinds[idx]) if kinds else 0
        cx, cy = px(xv), py(yv)
        marker(cx, cy, group_index, colors[group_index])
        if label_points:
            lw = width_estimate(label, 12)
            for dx, dy, anchor in ((0, -9, "middle"), (0, 17, "middle"), (8, 4, "start"), (-8, 4, "end")):
                lx = cx + dx
                ly = cy + dy
                x0 = lx - lw / 2 if anchor == "middle" else (lx if anchor == "start" else lx - lw)
                box = (x0 - 2, ly - 12, x0 + lw + 2, ly + 2)
                if box[0] < left or box[2] > right or box[1] < top - 12 or box[3] > bottom:
                    continue
                if not any(not (box[2] < b[0] or box[0] > b[2] or box[3] < b[1] or box[1] > b[3]) for b in placed):
                    placed.append(box)
                    text(lx, ly, label, 12, anchor, token["ink"])
                    break
    for j, (name, (x, legend_y)) in enumerate(zip(names, positions)):
        marker(x + 7, legend_y, j, colors[j])
        text(x + 22, legend_y + 5, name)
    XML.indent(root)
    return XML.tostring(root, encoding="utf-8") + b"\n"


def slope_svg(spec, labels, names, values, palette, alt, unit, locale, decimals):
    token = palette["tokens"]
    formatted = lambda value: number(value, decimals, locale)
    all_vals = [v for row in values for v in row]
    low, high, _ = nice_scale(min(all_vals), max(all_vals))
    width = 680
    top, bottom = 58, max(248, 58 + 24 * len(labels))
    height = bottom + 30
    left_texts = [f"{lbl}  {formatted(row[0])}" for lbl, row in zip(labels, values)]
    right_texts = [f"{formatted(row[1])}  {lbl}" for lbl, row in zip(labels, values)]
    left_margin = max(width_estimate(t, 13) for t in left_texts) + 32
    right_margin = max(width_estimate(t, 13) for t in right_texts) + 32
    x1 = max(140.0, min(250.0, left_margin))
    x2 = min(width - 140.0, max(width - 250.0, width - right_margin))
    if x2 - x1 < 120:
        raise ValueError("Slope chart labels leave too little room for the connecting lines.")
    root, draw, text, rule = canvas(spec, palette, alt, locale, width, height)
    if unit:
        text(24, 21, unit, fill=token["muted"])
    text(x1, 42, names[0], 14, "middle", token["ink"], weight=700)
    text(x2, 42, names[1], 14, "middle", token["ink"], weight=700)
    rule(x1, top - 6, x1, bottom + 6, token["border"], 1.2)
    rule(x2, top - 6, x2, bottom + 6, token["border"], 1.2)
    py = lambda val: bottom - float((val - low) / (high - low)) * (bottom - top)

    def spread(raw_ys):
        ordered = sorted(range(len(raw_ys)), key=lambda i: raw_ys[i])
        out = {}
        prev = top - 16
        for i in ordered:
            prev = max(prev + 16, raw_ys[i])
            out[i] = prev
        shift = max(0, prev - bottom)
        return {i: y - shift for i, y in out.items()}

    y1_raw = [py(row[0]) for row in values]
    y2_raw = [py(row[1]) for row in values]
    y1_lbl = spread(y1_raw)
    y2_lbl = spread(y2_raw)
    for i, (row, ltxt, rtxt) in enumerate(zip(values, left_texts, right_texts)):
        rising = row[1] > row[0]
        falling = row[1] < row[0]
        color = token["accent"] if rising else token["ink"] if falling else token["muted"]
        style = {"stroke_dasharray": "5 3"} if falling else {}
        rule(x1, y1_raw[i], x2, y2_raw[i], color, 2.2 if rising else 1.7, **style)
        draw("circle", cx=x1, cy=y1_raw[i], r=3.6, fill=color, stroke=token["paper"], stroke_width=1)
        draw("circle", cx=x2, cy=y2_raw[i], r=3.6, fill=color, stroke=token["paper"], stroke_width=1)
        text(x1 - 10, y1_lbl[i] + 4, ltxt, 13, "end", color)
        text(x2 + 10, y2_lbl[i] + 4, rtxt, 13, "start", color)
    XML.indent(root)
    return XML.tostring(root, encoding="utf-8") + b"\n"


def grouped_hbar_svg(spec, labels, names, values, palette, alt, unit, locale, decimals):
    token = palette["tokens"]
    formatted = lambda value: number(value, decimals, locale)
    flat = [v for row in values for v in row]
    low, high, step = nice_scale(min(Decimal(0), *flat), max(Decimal(0), *flat))
    span = high - low
    width = 680
    colors = (token["accent"], token["ink"], token["muted"])
    left = max(width_estimate(label, 14) for label in labels) + 38
    left += max((width_estimate(formatted(v), 12) + 8 for v in flat if v < 0), default=0)
    right_pad = max((width_estimate(formatted(v), 12) + 8 for v in flat if v >= 0), default=0)
    plot = width - 22 - left - right_pad
    if plot < 100:
        raise ValueError("Grouped horizontal bar labels leave too little room for their marks.")
    positions = legend_positions(names, left, min(width - 22, left + 430), 34 if unit else 14)
    top = positions[-1][1] + 22
    bar_h = 12
    group_h = bar_h * len(names) + 16
    height = top + group_h * len(labels) + 22
    root, draw, text, rule = canvas(spec, palette, alt, locale, width, height)
    if unit:
        text(24, 17, unit, fill=token["muted"])
    zero = left + plot * float(-low / span)
    for index in range(int(span / step) + 1):
        tick = low + step * index
        x = left + plot * float((tick - low) / span)
        rule(x, top - 6, x, height - 16, token["hairline"] if tick else token["border"], .7 if tick else 1.5)
    for i, (label, row) in enumerate(zip(labels, values)):
        gy = top + i * group_h
        text(22, gy + (bar_h * len(names)) / 2 + 4, label, 14)
        for j, amount in enumerate(row):
            y = gy + j * bar_h
            tip = left + plot * float((amount - low) / span)
            if amount:
                length = Decimal(str(plot)) * abs(amount) / span
                bw = format(length, "f") if length < Decimal(".001") else float(length)
                draw("rect", x=min(zero, tip), y=y, width=bw, height=bar_h - 2, fill=colors[j])
            text(tip + (6 if amount >= 0 else -6), y + 9, formatted(amount), 12, "start" if amount >= 0 else "end")
    for name, color, (lx, ly) in zip(names, colors, positions):
        draw("rect", x=lx, y=ly - 5, width=14, height=10, fill=color)
        text(lx + 22, ly + 5, name)
    XML.indent(root)
    return XML.tostring(root, encoding="utf-8") + b"\n"


def bullet_svg(spec, labels, values, palette, alt, unit, locale, decimals):
    token = palette["tokens"]
    formatted = lambda value: number(value, decimals, locale)
    for label, (actual, target, maximum) in zip(labels, values):
        if maximum <= 0 or actual < 0 or target < 0 or actual > maximum or target > maximum:
            raise ValueError(f"Bullet chart row {label!r} requires 0 <= actual, target <= max and max > 0.")
    width = 680
    readouts = [f"{formatted(a)} / {formatted(t)}" for a, t, _ in values]
    left = max(width_estimate(label, 14) for label in labels) + 38
    right_w = max(width_estimate(r, 13) for r in readouts) + 28
    plot = width - left - right_w
    if plot < 120:
        raise ValueError("Bullet chart labels leave too little room for their bars.")
    row_h = 34
    top = 48 if unit else 36
    height = top + row_h * len(labels) + 28
    root, draw, text, rule = canvas(spec, palette, alt, locale, width, height)
    if unit:
        text(24, 21, unit, fill=token["muted"])
    band_hi = token["surface"]
    band_mid = blend(token["border"], token["paper"], .55)
    band_lo = blend(token["border"], token["paper"], .32)
    for i, (label, (actual, target, maximum), readout) in enumerate(zip(labels, values, readouts)):
        y = top + i * row_h
        text(22, y + 14, label, 14)
        draw("rect", x=left, y=y, width=plot, height=20, fill=band_hi)
        draw("rect", x=left, y=y, width=plot * 0.75, height=20, fill=band_mid)
        draw("rect", x=left, y=y, width=plot * 0.50, height=20, fill=band_lo)
        bar_w = plot * float(actual / maximum)
        if actual:
            draw("rect", x=left, y=y + 5, width=bar_w, height=10, fill=token["accent"])
        tx = left + plot * float(target / maximum)
        rule(tx, y + 2, tx, y + 18, token["ink"], 2.4)
        text(left + plot + 10, y + 14, readout, 13, "start", token["ink"])
    legend_y = height - 10
    draw("rect", x=left, y=legend_y - 8, width=14, height=8, fill=token["accent"])
    text(left + 20, legend_y, "Effettivo" if locale == "it" else "Actual", 12, fill=token["muted"])
    rule(left + 95, legend_y - 10, left + 95, legend_y + 2, token["ink"], 2.4)
    text(left + 104, legend_y, "Obiettivo" if locale == "it" else "Target", 12, fill=token["muted"])
    XML.indent(root)
    return XML.tostring(root, encoding="utf-8") + b"\n"


def dumbbell_svg(spec, labels, names, values, palette, alt, unit, locale, decimals):
    token = palette["tokens"]
    formatted = lambda value: number(value, decimals, locale)
    flat = [v for row in values for v in row]
    low, high, step = nice_scale(min(flat), max(flat))
    span = high - low
    width = 680
    max_num = max(width_estimate(formatted(v), 12) for v in flat)
    left = max(width_estimate(label, 14) for label in labels) + 38 + max_num + 12
    plot = width - 22 - left - max_num - 12
    if plot < 100:
        raise ValueError("Dumbbell chart labels leave too little room for their range marks.")
    positions = legend_positions(names, left, min(width - 22, left + 400), 34 if unit else 14)
    top = positions[-1][1] + 22
    row_h = 30
    height = top + row_h * len(labels) + 22
    root, draw, text, rule = canvas(spec, palette, alt, locale, width, height)
    if unit:
        text(24, 17, unit, fill=token["muted"])
    px = lambda val: left + plot * float((val - low) / span)
    for index in range(int(span / step) + 1):
        tick = low + step * index
        x = px(tick)
        rule(x, top - 6, x, height - 16, token["hairline"] if tick else token["border"], .7 if tick else 1.5)
    for i, (label, (start_v, end_v)) in enumerate(zip(labels, values)):
        cy = top + i * row_h + 12
        x1, x2 = px(start_v), px(end_v)
        text(22, cy + 4, label, 14)
        rule(x1, cy, x2, cy, token["border"], 2.6)
        draw("circle", cx=x1, cy=cy, r=5.0, fill=token["paper"], stroke=token["ink"], stroke_width=2.0)
        draw("circle", cx=x2, cy=cy, r=5.4, fill=token["accent"], stroke=token["paper"], stroke_width=1.4)
        if x1 <= x2:
            text(x1 - 9, cy + 4, formatted(start_v), 12, "end", token["muted"])
            text(x2 + 9, cy + 4, formatted(end_v), 12, "start", token["ink"])
        else:
            text(x2 - 9, cy + 4, formatted(end_v), 12, "end", token["ink"])
            text(x1 + 9, cy + 4, formatted(start_v), 12, "start", token["muted"])
    for j, (name, (lx, ly)) in enumerate(zip(names, positions)):
        if j == 0:
            draw("circle", cx=lx + 6, cy=ly, r=4.8, fill=token["paper"], stroke=token["ink"], stroke_width=2.0)
        else:
            draw("circle", cx=lx + 6, cy=ly, r=5.0, fill=token["accent"], stroke=token["paper"], stroke_width=1.2)
        text(lx + 18, ly + 5, name)
    XML.indent(root)
    return XML.tostring(root, encoding="utf-8") + b"\n"


def heatmap_svg(spec, labels, names, values, palette, alt, unit, locale, decimals):
    token = palette["tokens"]
    formatted = lambda value: number(value, decimals, locale)
    flat = [v for row in values for v in row]
    lo, hi = min(flat), max(flat)
    span = hi - lo
    width = 680
    left = max(width_estimate(label, 13) for label in labels) + 34
    cols = len(names)
    plot_w = width - left - 24
    cell_w = plot_w / cols
    if cell_w < 46:
        raise ValueError("Heatmap columns leave too little room for readable cell labels.")
    cell_h = 30
    top = 56 if unit else 44
    height = top + cell_h * len(labels) + 46
    root, draw, text, rule = canvas(spec, palette, alt, locale, width, height)
    if unit:
        text(24, 21, unit, fill=token["muted"])
    for j, col in enumerate(names):
        cx = left + (j + 0.5) * cell_w
        text(cx, top - 10, col, 13, "middle", token["ink"], weight=700)
    for i, (label, row) in enumerate(zip(labels, values)):
        y = top + i * cell_h
        text(left - 10, y + cell_h / 2 + 4, label, 13, "end", token["ink"])
        for j, amount in enumerate(row):
            frac = 0.5 if span == 0 else float((amount - lo) / span)
            fill = blend(token["surface"], token["accent"], frac)
            ink_c = contrast(token["ink"], fill)
            paper_c = contrast(token["paper"], fill)
            fg = token["ink"] if ink_c >= paper_c else token["paper"]
            x = left + j * cell_w
            draw("rect", x=x + 1, y=y + 1, width=cell_w - 2, height=cell_h - 2, fill=fill, stroke=token["paper"], stroke_width=1)
            text(x + cell_w / 2, y + cell_h / 2 + 4, formatted(amount), 12, "middle", fg, weight=600)
    # 5-step scale swatch legend at bottom
    leg_y = top + cell_h * len(labels) + 22
    sw_x = left
    text(sw_x, leg_y + 4, formatted(lo), 12, "start", token["muted"])
    sw_start = sw_x + width_estimate(formatted(lo), 12) + 8
    for step_i in range(5):
        draw("rect", x=sw_start + step_i * 22, y=leg_y - 6, width=20, height=12,
             fill=blend(token["surface"], token["accent"], step_i / 4), stroke=token["hairline"], stroke_width=.5)
    text(sw_start + 5 * 22 + 8, leg_y + 4, formatted(hi), 12, "start", token["muted"])
    XML.indent(root)
    return XML.tostring(root, encoding="utf-8") + b"\n"


def radar_svg(spec, labels, names, values, palette, alt, unit, locale, decimals):
    token = palette["tokens"]
    flat = [v for row in values for v in row]
    _, high, _ = nice_scale(Decimal(0), max(flat) if max(flat) > 0 else Decimal(1))
    width, height = 680, 340
    cx, cy, radius = 340.0, 178.0, 108.0
    n = len(labels)
    root, draw, text, rule = canvas(spec, palette, alt, locale, width, height)
    if unit:
        text(24, 21, unit, fill=token["muted"])
    angles = [-math.pi / 2 + math.tau * i / n for i in range(n)]
    # Concentric grid polygons (25%, 50%, 75%, 100%)
    for ring in (0.25, 0.5, 0.75, 1.0):
        pts = " ".join(f"{cx + radius * ring * math.cos(a):.3f},{cy + radius * ring * math.sin(a):.3f}" for a in angles)
        draw("polygon", points=pts, fill="none", stroke=token["border"] if ring == 1.0 else token["hairline"],
             stroke_width=1.0 if ring == 1.0 else 0.7)
    for a, label in zip(angles, labels):
        ox, oy = cx + radius * math.cos(a), cy + radius * math.sin(a)
        rule(cx, cy, ox, oy, token["hairline"], 0.7)
        lx, ly = cx + (radius + 16) * math.cos(a), cy + (radius + 16) * math.sin(a)
        anchor = "middle" if abs(math.cos(a)) < 0.25 else ("start" if math.cos(a) > 0 else "end")
        text(lx, ly + 4, label, 13, anchor, token["ink"])
    # Scale label at top axis
    text(cx + 6, cy - radius + 12, number(high, decimals, locale), 11, "start", token["muted"])
    colors = (token["accent"], token["ink"])
    for j, name in enumerate(names):
        pts_list = []
        for i, a in enumerate(angles):
            r = radius * float(values[i][j] / high)
            pts_list.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        pts_str = " ".join(f"{x:.3f},{y:.3f}" for x, y in pts_list)
        style = {"stroke_dasharray": "6 3"} if j else {}
        draw("polygon", points=pts_str, fill=colors[j], fill_opacity="0.20", stroke=colors[j], stroke_width=2.2, **style)
        for px, py in pts_list:
            draw("circle", cx=px, cy=py, r=3.5, fill=token["paper"], stroke=colors[j], stroke_width=1.8)
    # Bottom-left legend
    leg_x = 24
    for j, name in enumerate(names):
        style = {"stroke_dasharray": "6 3"} if j else {}
        rule(leg_x, height - 16, leg_x + 18, height - 16, colors[j], 2.4, **style)
        text(leg_x + 24, height - 12, name, 13, "start", token["ink"])
        leg_x += 36 + width_estimate(name, 13) + 18
    XML.indent(root)
    return XML.tostring(root, encoding="utf-8") + b"\n"


def funnel_svg(spec, labels, values, palette, alt, unit, locale, decimals):
    token = palette["tokens"]
    formatted = lambda value: number(value, decimals, locale)
    shown = [row[0] for row in values]
    if any(v <= 0 for v in shown):
        raise ValueError("Funnel stage values must be strictly positive.")
    top_val = max(shown)
    first_val = shown[0]
    width = 680
    left = max(width_estimate(label, 14) for label in labels) + 34
    readouts = [f"{formatted(v)} ({number(v / first_val * 100, 1, locale)}%)" for v in shown]
    right_w = max(width_estimate(r, 13) for r in readouts) + 28
    plot = width - left - right_w
    if plot < 130:
        raise ValueError("Funnel stage labels leave too little room for the bars.")
    row_h = 34
    top = 48 if unit else 36
    height = top + row_h * len(labels) + 18
    root, draw, text, rule = canvas(spec, palette, alt, locale, width, height)
    if unit:
        text(24, 21, unit, fill=token["muted"])
    center_x = left + plot / 2
    n = len(labels)
    for i, (label, amount, readout) in enumerate(zip(labels, shown, readouts)):
        y = top + i * row_h
        bar_w = max(8.0, plot * float(amount / top_val))
        frac = i / max(1, n - 1) * 0.45
        fill = blend(token["accent"], token["surface"], frac)
        text(22, y + 16, label, 14, "start", token["ink"])
        draw("rect", x=center_x - bar_w / 2, y=y + 2, width=bar_w, height=22, rx=2, fill=fill, stroke=token["paper"], stroke_width=1)
        text(left + plot + 10, y + 16, readout, 13, "start", token["ink"])
    XML.indent(root)
    return XML.tostring(root, encoding="utf-8") + b"\n"


def box_plot_svg(spec, labels, values, palette, alt, unit, locale, decimals):
    token = palette["tokens"]
    formatted = lambda value: number(value, decimals, locale)
    for label, (lo, q1, med, q3, hi) in zip(labels, values):
        if not (lo <= q1 <= med <= q3 <= hi):
            raise ValueError(f"Box plot row {label!r} requires min <= q1 <= median <= q3 <= max.")
    flat = [v for row in values for v in row]
    low, high, step = nice_scale(min(flat), max(flat))
    prec = max(0, -step.normalize().as_tuple().exponent, decimals if high - low < 1 else 0)
    ticks = [low + step * i for i in range(int((high - low) / step) + 1)]
    width = 680
    left = max(64, max(width_estimate(number(v, prec, locale), 13) for v in ticks) + 18)
    right, top, bottom = 654, 42 if unit else 28, 246
    height = bottom + 40
    slot = (right - left) / len(labels)
    if any(width_estimate(label, 13) > slot - 6 for label in labels):
        raise ValueError("Box plot category labels would crowd. Shorten labels or use fewer categories.")
    root, draw, text, rule = canvas(spec, palette, alt, locale, width, height)
    if unit:
        text(left, 18, unit, fill=token["muted"])
    py = lambda val: bottom - float((val - low) / (high - low)) * (bottom - top)
    for val in ticks:
        y = py(val)
        rule(left, y, right, y, token["border"] if not val else token["hairline"], 1.3 if not val else .7)
        text(left - 9, y + 4, number(val, prec, locale), 13, "end", token["muted"])
    box_w = min(44.0, slot * 0.52)
    cap_w = box_w * 0.48
    for i, (label, (lo, q1, med, q3, hi)) in enumerate(zip(labels, values)):
        cx = left + (i + 0.5) * slot
        y_lo, y_q1, y_med, y_q3, y_hi = py(lo), py(q1), py(med), py(q3), py(hi)
        # Whiskers and caps
        rule(cx, y_hi, cx, y_q3, token["ink"], 1.5)
        rule(cx, y_q1, cx, y_lo, token["ink"], 1.5)
        rule(cx - cap_w / 2, y_hi, cx + cap_w / 2, y_hi, token["ink"], 1.5)
        rule(cx - cap_w / 2, y_lo, cx + cap_w / 2, y_lo, token["ink"], 1.5)
        # IQR box
        box_h = max(2.0, y_q1 - y_q3)
        draw("rect", x=cx - box_w / 2, y=y_q3, width=box_w, height=box_h,
             fill=token["surface"], stroke=token["accent"], stroke_width=1.8)
        # Median line
        rule(cx - box_w / 2, y_med, cx + box_w / 2, y_med, token["accent"], 2.6)
        text(cx, bottom + 22, label, 13, "middle", token["ink"])
    XML.indent(root)
    return XML.tostring(root, encoding="utf-8") + b"\n"


def stacked_hbar_svg(spec, labels, names, values, palette, alt, unit, locale, decimals):
    token = palette["tokens"]
    formatted = lambda value: number(value, decimals, locale)
    totals = [sum(row) for row in values]
    low, high, step = nice_scale(Decimal(0), max(totals) if totals else Decimal(1))
    span = high - low
    width = 680
    colors = (token["accent"], token["ink"], blend(token["accent"], token["paper"], .36),
              token["muted"], blend(token["ink"], token["paper"], .48))
    if len(set(colors)) < len(colors):
        colors = tuple(blend(token["ink"], token["paper"], n) for n in (0, .38, .16, .52, .28))
    left = max(width_estimate(label, 14) for label in labels) + 38
    right_pad = max(width_estimate(formatted(t), 13, True) for t in totals) + 18
    plot = width - 22 - left - right_pad
    if plot < 100:
        raise ValueError("Stacked horizontal bar labels leave too little room for their bars.")
    positions = legend_positions(names, left, min(width - 22, left + 430), 34 if unit else 14)
    top = positions[-1][1] + 22
    row_h = 30
    height = top + row_h * len(labels) + 22
    root, draw, text, rule = canvas(spec, palette, alt, locale, width, height)
    if unit:
        text(24, 17, unit, fill=token["muted"])
    for index in range(int(span / step) + 1):
        tick = low + step * index
        x = left + plot * float((tick - low) / span)
        rule(x, top - 6, x, height - 16, token["hairline"] if tick else token["border"], .7 if tick else 1.5)
    for i, (label, row, total) in enumerate(zip(labels, values, totals)):
        y = top + i * row_h
        text(22, y + 13, label, 14)
        running = Decimal(0)
        for amount, color in zip(row, colors):
            if not amount:
                continue
            x0 = left + plot * float((running - low) / span)
            running += amount
            x1 = left + plot * float((running - low) / span)
            draw("rect", x=x0, y=y, width=max(0.5, x1 - x0), height=18, fill=color)
            if running != amount:
                rule(x0, y, x0, y + 18, token["paper"], .8)
        end_x = left + plot * float((total - low) / span)
        text(end_x + 8, y + 13, formatted(total), 13, "start", token["ink"], weight=700)
    for name, color, (lx, ly) in zip(names, colors, positions):
        draw("rect", x=lx, y=ly - 5, width=14, height=10, fill=color)
        text(lx + 22, ly + 5, name)
    XML.indent(root)
    return XML.tostring(root, encoding="utf-8") + b"\n"


def diverging_hbar_svg(spec, labels, names, values, palette, alt, unit, locale, decimals):
    token = palette["tokens"]
    formatted = lambda value: number(value, decimals, locale)
    max_side = max((v for row in values for v in row), default=Decimal(1))
    _, bound, step = nice_scale(Decimal(0), max_side if max_side > 0 else Decimal(1))
    width = 680
    max_num = max(width_estimate(formatted(v), 12) for row in values for v in row)
    left = max(width_estimate(label, 14) for label in labels) + 36 + max_num + 10
    plot = width - 22 - left - max_num - 10
    if plot < 120:
        raise ValueError("Diverging horizontal bar labels leave too little room for their marks.")
    positions = legend_positions(names, left, min(width - 22, left + 400), 34 if unit else 14)
    top = positions[-1][1] + 22
    row_h = 30
    height = top + row_h * len(labels) + 22
    root, draw, text, rule = canvas(spec, palette, alt, locale, width, height)
    if unit:
        text(24, 17, unit, fill=token["muted"])
    center_x = left + plot / 2
    half_plot = plot / 2
    # Gridlines symmetrically around zero
    steps = int(bound / step)
    for k in range(-steps, steps + 1):
        gx = center_x + half_plot * float((step * k) / bound)
        rule(gx, top - 6, gx, height - 16, token["border"] if k == 0 else token["hairline"], 1.5 if k == 0 else .7)
    for i, (label, (left_v, right_v)) in enumerate(zip(labels, values)):
        y = top + i * row_h
        text(22, y + 13, label, 14)
        lw = half_plot * float(left_v / bound)
        rw = half_plot * float(right_v / bound)
        if left_v:
            draw("rect", x=center_x - lw, y=y, width=lw, height=17, fill=token["ink"])
        if right_v:
            draw("rect", x=center_x, y=y, width=rw, height=17, fill=token["accent"])
        text(center_x - lw - 6, y + 13, formatted(left_v), 12, "end", token["ink"])
        text(center_x + rw + 6, y + 13, formatted(right_v), 12, "start", token["ink"])
    for name, color, (lx, ly) in zip(names, (token["ink"], token["accent"]), positions):
        draw("rect", x=lx, y=ly - 5, width=14, height=10, fill=color)
        text(lx + 22, ly + 5, name)
    XML.indent(root)
    return XML.tostring(root, encoding="utf-8") + b"\n"


def load_chart(path, inputs, palette):
    raw = inputs.read(path, limit=256_000)
    spec = load_object(path, raw)
    name = string(spec.get("data"), "Chart data filename", 180)
    relative = Path(name)
    if relative.is_absolute() or ".." in relative.parts or relative.suffix.lower() != ".csv":
        raise ValueError("Chart data must name a project-relative CSV file.")
    target = (path.parent / relative).resolve(strict=True)
    if not target.is_relative_to(path.parent.resolve()):
        raise ValueError("Chart CSV must stay under the specification directory.")
    data = inputs.read(target, limit=1_000_000)
    svg = render_svg(spec, data, palette)
    record = {"spec_sha256": sha256(raw), "data_sha256": sha256(data), "svg_sha256": sha256(svg),
              "type": spec["type"], "alt": spec["alt"], "theme_sha256": palette["sha256"]}
    return svg, raw, data, record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("build", "check"))
    parser.add_argument("spec", type=Path)
    parser.add_argument("svg", type=Path)
    parser.add_argument("--theme", choices=theme_names(), default="classic")
    parser.add_argument("--accent")
    args = parser.parse_args()
    try:
        from authoring_config import colors
        inputs = AuthoringInputs(args.svg.parent, theme=args.theme, tokens=theme_tokens(
            args.theme, colors({"accent": args.accent}, "--accent") if args.accent else {}))
        rendered, _, _, record = load_chart(args.spec.resolve(strict=True), inputs, inputs.palette_record())
        inputs.verify_inputs()
        if args.operation == "build":
            from tempfile import TemporaryDirectory
            from publish_pdf import publish_new
            with TemporaryDirectory(dir=args.svg.parent) as temp:
                staged = Path(temp) / "chart.svg"
                staged.write_bytes(rendered)
                publish_new(staged, args.svg)
            record["status"] = "built"
        elif args.svg.read_bytes() != rendered:
            raise ValueError("SVG differs from the chart rebuilt with the original CSV and specification.")
        else:
            record["status"] = "verified"
    except (OSError, ValueError, KeyError, ArithmeticError) as error:
        parser.exit(1, f"Chart {args.operation} failed: {error}\n")
    print(canonical(record))


if __name__ == "__main__":
    main()
