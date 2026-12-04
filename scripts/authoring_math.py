"""Convert opt-in Markdown equations to vector images for the WeasyPrint route."""

import json
from pathlib import Path
import re

from authoring_config import sha256


def apply_math(ast, inputs, run, tool, nodes):
    formulas = [node for node in nodes(ast["blocks"]) if node["t"] == "Math"]
    if not formulas:
        return
    if len(formulas) > 200 or any(len(node["c"][1]) > 12000 for node in formulas):
        raise ValueError("The SVG math batch exceeds its supported size.")
    alternatives = {}
    for node in nodes(ast["blocks"]):
        if node["t"] != "Span":
            continue
        attributes, children = node["c"]
        alt = dict(attributes[2]).get("alt")
        if alt and len(children) == 1 and children[0]["t"] == "Math":
            alternatives[id(children[0])] = alt
    request = [{"source": expr, "display": mode["t"] == "DisplayMath"} for mode, expr in
               (node["c"] for node in formulas)]
    helper = Path(__file__).with_name("math_svg.cjs")
    generated = run([tool("node"), helper], input=json.dumps(request), capture_output=True, check=False)
    if generated.returncode:
        if "Cannot find module 'mathjax-full" in generated.stderr:
            raise ValueError("SVG math needs mathjax-full@3.2.2 on Node's module path.")
        raise ValueError(generated.stderr.strip().splitlines()[0])
    results = json.loads(generated.stdout)
    for index, (node, item, result) in enumerate(zip(formulas, request, results, strict=True), 1):
        content = result["svg"].encode("utf-8")
        height = result["height"]
        alignment = re.fullmatch(r"vertical-align:\s*(-?[0-9.]+ex);?", result["alignment"] or "")
        if not re.fullmatch(r"[0-9.]+ex", height) or not alignment:
            raise ValueError(f"Unexpected sizing from MathJax for equation {index}.")
        file = inputs.snapshot(f"equation-{index:03d}.svg", content)
        alt = alternatives.get(id(node), "TeX equation: " + item["source"])
        style = f"height:{height};width:auto;vertical-align:{alignment[1]}"
        classes = ["omni-display-math"] if item["display"] else ["omni-inline-math"]
        node.update(t="Image", c=[["", classes, [["style", style]]],
                                 [{"t": "Str", "c": alt}], [file.as_uri(), ""]])
        inputs.math.append({"svg_sha256": sha256(content), "tex_sha256": sha256(item["source"].encode()),
                            "display": item["display"], "alt": alt, "alternative_supplied": id(node) in alternatives})
