"""Resolve a beautiful-mermaid graph SVG to static OmniPDF colors and fonts."""

import argparse
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as XML

from authoring_config import colors, theme_names, theme_tokens
from publish_pdf import publish_new


SVG = "http://www.w3.org/2000/svg"
FONTS = "Source Sans 3, Noto Sans Arabic, Noto Sans CJK SC"
ROLES = {"--bg": "paper", "--fg": "ink", "--line": "border", "--accent": "accent",
         "--muted": "muted", "--surface": "surface", "--border": "border"}
FUNCTION = re.compile(r"(?:var|color-mix)\(([^()]*)\)")
HEX = re.compile(r"#(?:[a-fA-F\d]{3}|[a-fA-F\d]{6})", re.ASCII)


def declarations(style):
    return dict((key.strip(), value.strip()) for entry in style.split(";") if ":" in entry
                for key, value in (entry.split(":", 1),))


def rgb(color):
    color = {"black": "#000000", "white": "#ffffff"}.get(color.lower(), color)
    if not HEX.fullmatch(color):
        raise ValueError(f"Unsupported diagram color {color!r}.")
    digits = color[1:]
    return tuple(int(part, 16) for part in (map(lambda c: c * 2, digits) if len(digits) == 3
                  else (digits[i:i+2] for i in (0, 2, 4))))


def mix(arguments):
    space, sep, values = arguments.partition(",")
    operands = values.split(",")
    if not sep or space.strip() != "in srgb" or len(operands) != 2:
        raise ValueError("Only two-color sRGB color-mix expressions are supported.")
    channels, weights = [], []
    for operand in operands:
        match = re.fullmatch(r"\s*(\S+)(?:\s+(\d+(?:\.\d+)?)%)?\s*", operand)
        if not match:
            raise ValueError(f"Invalid color-mix operand {operand!r}.")
        channels.append(rgb(match[1]))
        weights.append(None if match[2] is None else float(match[2]))
    if weights == [None, None]:
        weights = [50.0, 50.0]
    elif None in weights:
        weights[weights.index(None)] = 100.0 - next(value for value in weights if value is not None)
    if not sum(weights) or not all(0 <= weight <= 100 for weight in weights):
        raise ValueError("Diagram color percentages must be between zero and one hundred.")
    return "#" + "".join(f"{round((a*weights[0]+b*weights[1])/sum(weights)):02x}"
                         for a, b in zip(*channels))


def resolve(value, definitions, seen=frozenset()):
    def replace(token):
        if token[0].startswith("color-mix"):
            return mix(token[1])
        name, _, fallback = token[1].partition(",")
        name = name.strip()
        color = definitions.get(name, fallback.strip())
        if name in seen or not color:
            raise ValueError(f"Unresolved diagram color {name!r}.")
        return resolve(color, definitions, seen | {name})

    for _ in range(24):
        value, count = FUNCTION.subn(replace, value)
        if not count:
            if "var(" in value or "color-mix(" in value:
                raise ValueError("Could not resolve a diagram color expression.")
            return value
    raise ValueError("Diagram color expressions are too deeply nested.")


def normalize(data, tokens):
    if len(data) > 2_000_000 or re.search(rb"<!DOCTYPE|<!ENTITY", data, re.IGNORECASE):
        raise ValueError("Use a standalone SVG graph without a DOCTYPE or entities.")
    root = XML.fromstring(data)
    initial = declarations(root.get("style", ""))
    if root.tag != f"{{{SVG}}}svg" or not {"--bg", "--fg"} <= initial.keys():
        raise ValueError("Expected a beautiful-mermaid graph SVG with root --bg and --fg roles.")
    definitions = {key: value for key, value in initial.items() if key.startswith("--")}
    definitions.update({key: tokens[role] for key, role in ROLES.items()})
    edge_context = set()
    for node in root.iter():
        tag = node.tag.removeprefix(f"{{{SVG}}}")
        role = " ".join((node.get("class", ""), node.get("id", ""), node.get("data-type", ""))).lower()
        if ("edge" in role or "connector" in role or any(key.startswith("data-edge") for key in node.attrib)
                or node in edge_context):
            edge_context.add(node)
            edge_context.update(node)
        edge_text = node in edge_context or "muted" in node.get("fill", "").lower()
        if tag in {"script", "foreignObject", "image", "iframe"} or not node.tag.startswith(f"{{{SVG}}}"):
            raise ValueError(f"Unsupported diagram element {tag}.")
        for key, value in list(node.attrib.items()):
            if key.lower().startswith("on") or (key.rsplit("}", 1)[-1] == "href" and not value.startswith("#")):
                raise ValueError("Diagram must use local shapes and fragment links.")
            if key == "style":
                style = {k: resolve(v, definitions) for k, v in declarations(value).items() if not k.startswith("--")}
                if "font-family" in style:
                    style["font-family"] = FONTS
                node.set(key, ";".join(f"{k}:{v}" for k, v in style.items()))
            else:
                node.set(key, resolve(value, definitions))
        if tag == "style":
            css = re.sub(r"@import\s+url\([^)]*\)\s*;", "", node.text or "", flags=re.I)
            css = re.sub(r"--[\w-]+\s*:\s*[^;{}]+;?", "", css)
            css = re.sub(r"font-family\s*:\s*[^;}]+", "font-family: " + FONTS, css)
            if "@" in css:
                raise ValueError("Unsupported SVG stylesheet rule.")
            node.text = resolve(css, definitions)
        if tag in {"text", "tspan"}:
            node.set("font-family", FONTS)
            if edge_text:
                edge_context.update(node)
            weight = "400" if edge_text else "600"
            node.set("font-weight", weight)
            style = declarations(node.get("style", ""))
            style.update({"font-family": FONTS, "font-weight": weight})
            node.set("style", ";".join(f"{key}:{value}" for key, value in style.items()))
        stylesheet = (node.text or "") if tag == "style" else ""
        resources = re.findall(r"url\(([^)]*)\)", "\n".join((*node.attrib.values(), stylesheet)), re.I)
        if any(not value.strip(" \t\r\n'\"").startswith("#") for value in resources):
            raise ValueError("External SVG resources cannot be normalized.")
    XML.register_namespace("", SVG)
    return XML.tostring(root, encoding="utf-8") + b"\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--theme", choices=theme_names(), default="classic")
    parser.add_argument("--accent")
    args = parser.parse_args()
    try:
        tokens = theme_tokens(args.theme, colors({"accent": args.accent}, "--accent") if args.accent else {})
        result = normalize(args.source.read_bytes(), tokens)
        with TemporaryDirectory(dir=args.output.parent) as temp:
            path = Path(temp) / "diagram.svg"
            path.write_bytes(result)
            publish_new(path, args.output)
    except (OSError, ValueError, XML.ParseError) as error:
        parser.exit(1, f"Diagram normalization failed: {error}\n")


if __name__ == "__main__":
    main()
