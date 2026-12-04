"""Check an annotated SVG's node boxes, label boxes and straight routes."""

import argparse
import json
import math
from pathlib import Path
from xml.etree import ElementTree as XML


def numbers(text, count):
    values = tuple(map(float, text.replace(",", " ").split()))
    if len(values) != count or not all(map(math.isfinite, values)):
        raise ValueError(f"Expected {count} finite coordinates.")
    return values


def overlaps(a, b):
    return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])


def crosses(a, b, rect):
    low, high = 0.0, 1.0
    for start, finish, minimum, maximum in zip(a, b, rect[:2], rect[2:]):
        if start == finish:
            if not minimum < start < maximum:
                return False
            continue
        limits = sorted(((minimum - start)/(finish-start), (maximum - start)/(finish-start)))
        low, high = max(low, limits[0]), min(high, limits[1])
    return low < high


def check_svg(svg):
    tree = XML.fromstring(svg)
    nodes, routes, labels = {}, [], []
    for element in tree.iter():
        attr = element.attrib
        if key := attr.get("data-omni-node"):
            if key in nodes:
                raise ValueError(f"Duplicate diagram node {key}.")
            x, y, w, h = numbers(attr["data-omni-box"], 4)
            if w <= 0 or h <= 0:
                raise ValueError(f"Invalid diagram node box {key}.")
            nodes[key] = (x, y, x + w, y + h)
        if key := attr.get("data-omni-label"):
            x, y, w, h = numbers(attr["data-omni-box"], 4)
            if w <= 0 or h <= 0:
                raise ValueError(f"Invalid diagram label box {key}.")
            labels.append((key, attr.get("data-omni-owner"), (x, y, x+w, y+h)))
        if key := attr.get("data-omni-edge"):
            points = numbers(attr["data-omni-segment"], 4)
            routes.append((key, attr["data-omni-from"], attr["data-omni-to"], points))
    if not nodes:
        raise ValueError("No annotated nodes were found.")
    findings = []
    items = list(nodes.items())
    for i, (name, box) in enumerate(items):
        for other, rect in items[i+1:]:
            if overlaps(box, rect):
                findings.append({"code": "nodes-overlap", "nodes": [name, other]})
    for i, (label, owner, bounds) in enumerate(labels):
        if owner and owner not in nodes:
            raise ValueError(f"Unknown node for label {label}.")
        for other, _, rect in labels[i+1:]:
            if overlaps(bounds, rect):
                findings.append({"code": "labels-overlap", "labels": [label, other]})
        for name, rect in items:
            if owner != name and overlaps(bounds, rect):
                findings.append({"code": "label-crosses-node", "label": label, "node": name})
    for edge, start, end, points in routes:
        if start not in nodes or end not in nodes:
            raise ValueError(f"Unknown endpoint for edge {edge}.")
        for name, rect in items:
            if name not in {start, end} and crosses(points[:2], points[2:], rect):
                findings.append({"code": "edge-crosses-node", "edge": edge, "node": name})
    return {"status": "fail" if findings else "pass", "nodes": len(nodes), "edges": len(routes), "findings": findings}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("svg", type=Path)
    args = parser.parse_args()
    try:
        result = check_svg(args.svg.read_bytes())
    except (OSError, ValueError, KeyError, XML.ParseError) as error:
        parser.exit(1, f"Diagram geometry: {error}\n")
    print(json.dumps(result, indent=2))
    return 1 if result["findings"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
