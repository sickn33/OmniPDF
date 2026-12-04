"""Build or verify a deterministic SVG against its original CSV and chart spec."""

import argparse
import csv
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_FLOOR
import io
import math
from pathlib import Path
import re
import sys
import unicodedata
from xml.etree import ElementTree as XML

from authoring_config import AuthoringInputs, canonical, fields, load_object, sha256, string, theme_tokens


TYPES = {"bar", "line", "waterfall", "hbar", "donut", "candlestick"}
SPEC_FIELDS = {"schema", "type", "data", "data_sha256", "alt", "unit", "locale", "decimals"}


def chart_data(spec, data):
    if not isinstance(spec.get("type"), str) or spec["type"] not in TYPES:
        raise ValueError("Chart type must be bar, line, waterfall, hbar, donut or candlestick.")
    if sha256(data) != spec.get("data_sha256"):
        raise ValueError("Chart CSV SHA-256 differs from the original-data pin in the specification.")
    try:
        table = list(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True))
    except csv.Error as error:
        raise ValueError(f"Invalid chart CSV: {error}") from error
    waterfall = spec["type"] == "waterfall"
    kind = spec["type"]
    max_rows = {"line": 10, "hbar": 12, "donut": 6, "candlestick": 14}.get(kind, 8)
    minimum = 1 if kind in {"bar", "hbar"} else 3 if waterfall else 2
    if not table or not minimum <= len(table) - 1 <= max_rows:
        raise ValueError(f"{spec['type']} charts require {minimum} to {max_rows} CSV data rows.")
    header, *rows = table
    if (header[:1] != ["category"] or len(set(header)) != len(header)
            or any(len(row) != len(header) for row in rows)
            or (waterfall and header != ["category", "value", "kind"])
            or (kind in {"hbar", "donut"} and len(header) != 2)
            or (kind == "candlestick" and header != ["category", "open", "high", "low", "close"])
            or (kind in {"bar", "line"} and not 2 <= len(header) <= 4)):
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


def width_estimate(text, size):
    return sum(size if unicodedata.east_asian_width(char) in {"W", "F"} else size * .59 for char in text)


def legend_positions(names, left, right, baseline):
    # Reserve room for wide glyphs in the bundled and fallback faces at 14 px.
    # Include the 22 px marker and a gap after each label.
    widths = [22 + 17.5 * len(name) + 10 for name in names]
    positions = []
    x = left
    for index, width in enumerate(widths):
        fixed_x = left + index * 192
        x = max(x, fixed_x) if fixed_x + width <= right else x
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
    root = XML.Element("svg", {"xmlns": "http://www.w3.org/2000/svg", "viewBox": f"0 0 {width} {height}",
                               "width": str(width), "height": str(height), "role": "img",
                               "aria-labelledby": "chart-description", "xml:lang": locale})
    XML.SubElement(root, "desc", id="chart-description").text = alt
    XML.SubElement(root, "metadata").text = canonical({"specification": spec, "theme_sha256": palette["sha256"]})

    def draw(element, **attributes):
        return XML.SubElement(root, element, {key.replace("_", "-"): (f"{value:.3f}" if isinstance(value, float) else str(value))
                                            for key, value in attributes.items()})

    def text(x, y, label, size=14, anchor="start", fill=None):
        draw("text", x=x, y=y, font_family="Source Sans 3, Noto Sans Arabic, Noto Sans CJK SC",
             font_size=size, text_anchor=anchor, fill=fill or token["ink"]).text = label

    def rule(x1, y1, x2, y2, stroke, weight=1, **options):
        draw("line", x1=x1, y1=y1, x2=x2, y2=y2, stroke=stroke, stroke_width=weight, **options)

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
    marks = waterfall_marks(values, kinds) if kinds else []
    if kind in {"hbar", "donut", "candlestick"}:
        return specialized_svg(spec, labels, names, values, palette, alt, unit, locale, decimals)
    extent = [point for pair in marks for point in pair] if marks else actual
    minimum = min(extent) if kind == "line" else min(Decimal(0), *extent)
    maximum = max(extent) if kind == "line" else max(Decimal(0), *extent)
    low, high, step = nice_scale(minimum, maximum)
    tick_decimals = max(0, -step.normalize().as_tuple().exponent)
    tick_decimals = max(tick_decimals, decimals if high - low < 1 else 0)
    ticks = [low + step * i for i in range(int((high - low) / step) + 1)]
    show_legend = len(names) > 1 or bool(marks) or not unit
    width, height = 680, (318 if len(names) == 1 else 302) if show_legend else 284
    left = max(64, max(width_estimate(number(v, tick_decimals, locale), 13) for v in ticks) + 18)
    right, top, bottom = 655, 35, 229
    if marks:
        legend = ("Totale", "Aumento", "Diminuzione") if locale == "it" else ("Total", "Increase", "Decrease")
    else:
        legend = names
    positions = legend_positions(legend, left, right, 292 if len(names) == 1 else 277) if show_legend else []
    if positions:
        height = max(height, positions[-1][1] + 25)
    slot = (right - left) / len(labels)
    if any(width_estimate(label, 14) > slot - 6 for label in labels):
        raise ValueError("A category label would crowd its neighbors. Shorten it or use fewer categories.")
    token = palette["tokens"]
    colors = (token["accent"], token["ink"], token["muted"])
    root, draw, text, rule = canvas(spec, palette, alt, locale, width, height)

    def ordinate(value):
        return bottom - float((value - low) / (high - low)) * (bottom - top)

    def center(index):
        return left + (index + .5) * slot

    draw("rect", x=0, y=0, width=width, height=height, fill=token["paper"])
    for value in ticks:
        ypos = ordinate(value)
        rule(left, ypos, right, ypos, token["border"], 1.15 if not value else .5)
        text(left - 9, ypos + 4, number(value, tick_decimals, locale), 13, "end", token["muted"])
    if unit:
        text(left, 17, unit, fill=token["muted"])

    for index, label in enumerate(labels):
        text(center(index), bottom + 22, label, 14, "middle")
        if len(names) == 1:
            value = number(values[index][0], decimals, locale)
            if width_estimate(value, 13) > slot - 6:
                raise ValueError("A value label would crowd its neighbors. Use fewer categories or smaller units.")
            text(center(index), bottom + 40, value, 13, "middle", token["muted"])

    if kind == "line":
        for j, name in enumerate(names):
            points = [(center(i), ordinate(row[j])) for i, row in enumerate(values)]
            style = {"stroke_dasharray": ("", "8 4", "2 4")[j]} if j else {}
            draw("polyline", points=" ".join(f"{x:.3f},{y:.3f}" for x, y in points),
                 fill="none", stroke=colors[j], stroke_width=2.5, **style)
            for x, y in points:
                draw("circle", cx=x, cy=y, r=3.4, fill=token["paper"], stroke=colors[j], stroke_width=2)
    else:
        bar_width = min(58, slot * .72 / len(names))
        for i, row in enumerate(values):
            for j, value in enumerate(row):
                start, end = marks[i] if marks else (Decimal(0), value)
                x = center(i) + (j - len(row) / 2) * bar_width
                y1, y2 = ordinate(start), ordinate(end)
                fill = (token["ink"] if kinds[i] == "total" else token["muted"] if value < 0 else colors[0]) if marks else colors[j]
                if y1 == y2:
                    rule(x + 1, y1, x + bar_width - 1, y1, fill, 1.1)
                else:
                    draw("rect", x=x + 1, y=min(y1, y2), width=bar_width - 2, height=abs(y2-y1), fill=fill)
                if marks and i + 1 < len(marks):
                    rule(x + bar_width, y2, center(i+1) - bar_width/2, y2, token["muted"], .9, stroke_dasharray="4 3")

    legend_colors = (token["ink"], token["accent"], token["muted"]) if marks else colors
    for j, (name, color, (x, legend_y)) in enumerate(zip(legend, legend_colors, positions)):
        if kind == "line":
            options = {"stroke_dasharray": ("", "8 4", "2 4")[j]} if j else {}
            rule(x, legend_y, x + 17, legend_y, color, 2.5, **options)
        else:
            draw("rect", x=x, y=legend_y - 5, width=14, height=10, fill=color)
        text(x + 22, legend_y + 5, name)
    XML.indent(root)
    return XML.tostring(root, encoding="utf-8") + b"\n"


def specialized_svg(spec, labels, names, values, palette, alt, unit, locale, decimals):
    kind = spec["type"]
    token = palette["tokens"]
    width = 680
    height = 68 + 30 * len(labels) if kind == "hbar" else 300
    root, draw, text, rule = canvas(spec, palette, alt, locale, width, height)
    draw("rect", x=0, y=0, width=width, height=height, fill=token["paper"])
    formatted = lambda value: number(value, decimals, locale)
    if unit:
        text(24, 21, unit, fill=token["muted"])
    if kind == "hbar":
        shown = [row[0] for row in values]
        low, high = min(Decimal(0), *shown), max(Decimal(0), *shown)
        span = high - low or Decimal(1)
        left = max(174, max(width_estimate(label, 15) for label in labels) + 32)
        plot = 650 - left - max(width_estimate(formatted(amount), 14) for amount in shown) - 16
        if plot < 250:
            raise ValueError("Horizontal bar labels leave too little room for their marks.")
        zero = left + plot * float(-low / span)
        rule(zero, 32, zero, height - 19, token["border"])
        for index, (label, amount) in enumerate(zip(labels, shown)):
            y = 44 + 30 * index
            tip = left + plot * float((amount - low) / span)
            text(22, y + 13, label, 15)
            draw("rect", x=min(zero, tip), y=y, width=max(1, abs(tip-zero)), height=17, fill=token["accent"])
            text(654, y + 13, formatted(amount), 14, "end", token["ink"])
    elif kind == "donut":
        shown = [row[0] for row in values]
        total = sum(shown)
        if any(value <= 0 for value in shown) or any(value / total < Decimal(".025") for value in shown):
            raise ValueError("Donut slices must be positive and cover at least 2.5% each. Use horizontal bars for smaller shares.")
        colors = (token["accent"], token["ink"], token["muted"], token["border"], token["surface"], token["paper"])
        angle = -math.pi / 2
        for index, (label, amount) in enumerate(zip(labels, shown)):
            finish = angle + math.tau * float(amount / total)
            point = lambda a, r: (175 + r*math.cos(a), 149 + r*math.sin(a))
            coords = [point(a, r) for a, r in ((angle, 111), (finish, 111), (finish, 68), (angle, 68))]
            a, b, c, d = (f"{x:.3f},{y:.3f}" for x, y in coords)
            arc = int(finish-angle > math.pi)
            draw("path", d=f"M {a} A 111 111 0 {arc} 1 {b} L {c} A 68 68 0 {arc} 0 {d} Z",
                 fill=colors[index], stroke=token["ink"], stroke_width=.65)
            y = 54 + index * 36
            draw("rect", x=324, y=y-12, width=13, height=13, fill=colors[index], stroke=token["ink"], stroke_width=.65)
            value = f"{formatted(amount)}  ·  {number(amount / total * 100, 1, locale)}%"
            if width_estimate(label, 15) + width_estimate(value, 14) > 290:
                raise ValueError("Donut labels would crowd. Shorten category labels or use smaller units.")
            text(350, y, label, 15)
            text(656, y, value, 14, "end")
            angle = finish
        text(175, 155, formatted(total), 18, "middle")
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
            draw("rect", x=x-slot*.22, y=min(ypos(opening), ypos(close)), width=slot*.44,
                 height=max(1, abs(ypos(opening)-ypos(close))), fill=fill, stroke=tone, stroke_width=2)
            text(x, 249, label, 13, "middle")
        text(left, 278, "Outline: close ≥ open · Solid: close < open" if locale == "en"
             else "Contorno: chiusura ≥ apertura · Pieno: chiusura < apertura", fill=token["muted"])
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
    parser.add_argument("--theme", choices=("classic", "editorial"), default="classic")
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
