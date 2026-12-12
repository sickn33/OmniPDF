#!/usr/bin/env python3
"""Generate a visual PDF specimen catalog of OmniPDF's bundled editorial themes."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from authoring_config import THEMES, contrast, theme_tokens
from publish_pdf import publish_new
from tool_runtime import executable_path


ROOT = Path(__file__).resolve().parents[1]
FONTS = ROOT / "assets" / "fonts"


def typst_font(family):
    return ("Barlow", "75%") if family == "Barlow Condensed" else (family, "100%")


def typst_escape(value):
    return value.replace("\\", "\\\\").replace('"', '\\"')


def theme_min_contrast(tokens):
    return min(
        contrast(tokens[fg], tokens[bg])
        for bg in ("paper", "surface", "row_tint", "code_surface")
        for fg in ("ink", "muted", "accent")
    )


def specimen_source(selected):
    lines = [
        '#set page(paper: "a4", margin: (x: 16mm, y: 16mm), footer: context align(right, text(font: "Source Sans 3", size: 8.5pt, fill: rgb("#555555"))[OmniPDF Theme Specimen · Page #counter(page).display() of #counter(page).final().first()]))',
        '#set text(font: "Source Sans 3", size: 9.5pt, fill: rgb("#1a1a1a"))',
        '#block(below: 12pt)[',
        '  #text(font: "Space Grotesk", size: 20pt, weight: "bold")[OmniPDF Editorial Theme Specimen]',
        '  #v(2pt)',
        f'  #text(size: 9.5pt, fill: rgb("#4b5563"))[{len(selected)} curated themes rendered with their bundled SIL OFL typefaces, verified WCAG AA contrast ratios, and palette tokens.]',
        ']',
    ]
    for idx, (name, tokens) in enumerate(selected):
        display_default = "Source Serif 4" if tokens["display"] == "serif" else "Source Sans 3"
        h_font, h_stretch = typst_font(tokens.get("heading_font", display_default))
        b_font, b_stretch = typst_font(tokens.get("body_font", "Source Serif 4"))
        m_font, _ = typst_font(tokens.get("mono_font", "Source Code Pro"))
        ratio = theme_min_contrast(tokens)
        swatches = ", ".join(
            f'("{role}", "{tokens[role]}")'
            for role in ("paper", "ink", "muted", "accent", "surface", "border", "hairline", "row_tint")
        )
        lines.extend([
            f'#block(width: 100%, breakable: false, inset: 13pt, radius: 4pt, fill: rgb("{tokens["paper"]}"), stroke: 0.75pt + rgb("{tokens["border"]}"), below: 10pt)[',
            f'  #grid(columns: (1fr, auto), align: horizon, [',
            f'    #text(font: "{typst_escape(h_font)}", stretch: {h_stretch}, size: 17pt, weight: "bold", fill: rgb("{tokens["ink"]}"))[{typst_escape(name)}]',
            f'  ], [',
            f'    #box(inset: (x: 6pt, y: 2.5pt), radius: 8pt, fill: rgb("{tokens["surface"]}"), stroke: 0.4pt + rgb("{tokens["hairline"]}"), text(font: "Source Sans 3", size: 8pt, weight: "semibold", fill: rgb("{tokens["accent"]}"))[{typst_escape(tokens["style"])} · min {ratio:.2f}:1])',
            f'  ])',
            f'  #v(3pt)',
            f'  #line(length: 34pt, stroke: 2pt + rgb("{tokens["accent"]}"))',
            f'  #v(5pt)',
            f'  #text(font: "{typst_escape(b_font)}", stretch: {b_stretch}, size: 9.8pt, fill: rgb("{tokens["ink"]}"))[The quick brown fox jumps over the lazy dog — 0123456789. Heading: {typst_escape(tokens.get("heading_font", display_default))} · Body: {typst_escape(tokens.get("body_font", "Source Serif 4"))}]',
            f'  #v(4pt)',
            f'  #block(width: 100%, inset: (x: 7pt, y: 4pt), fill: rgb("{tokens["code_surface"]}"), stroke: 0.4pt + rgb("{tokens["hairline"]}"), text(font: "{typst_escape(m_font)}", size: 8.2pt, fill: rgb("{tokens["muted"]}"))[--theme {typst_escape(name)}  ·  mono: {typst_escape(tokens.get("mono_font", "Source Code Pro"))}])',
            f'  #v(5pt)',
            f'  #grid(columns: (1fr,) * 8, gutter: 4pt, ..({swatches}).map(((role, hex)) => stack(spacing: 2pt, rect(width: 100%, height: 11pt, radius: 1.5pt, fill: rgb(hex), stroke: 0.35pt + rgb("{tokens["border"]}")), text(font: "Source Sans 3", size: 6.6pt, fill: rgb("{tokens["muted"]}"))[#role\\ #hex])))',
            ']',
        ])
        if idx % 3 == 2 and idx + 1 < len(selected):
            lines.append("#pagebreak()")
    return "\n".join(lines) + "\n"


def build_specimen(output: Path, names=None, style=None):
    catalog = json.loads(THEMES.read_text(encoding="utf-8"))
    if names:
        selected = [(n, theme_tokens(n)) for n in names]
    else:
        selected = [(n, theme_tokens(n)) for n in sorted(catalog)]
    if style:
        selected = [(n, t) for n, t in selected if t["style"] == style]
    if not selected:
        raise ValueError("No themes matched the requested filter.")
    typst = executable_path("typst")
    if not typst:
        raise ValueError("Typst executable not found on PATH or OMNIPDF_TYPST.")
    with TemporaryDirectory(dir=output.parent) as temp:
        src = Path(temp) / "specimen.typ"
        staged = Path(temp) / "specimen.pdf"
        src.write_text(specimen_source(selected), encoding="utf-8")
        proc = subprocess.run(
            [typst, "compile", "--root", str(temp), "--font-path", str(FONTS),
             "--ignore-system-fonts", "--ignore-embedded-fonts", str(src), str(staged)],
            capture_output=True, encoding="utf-8", check=False,
        )
        if proc.returncode:
            raise ValueError(f"Typst specimen build failed: {proc.stderr.strip()}")
        publish_new(staged, output)
    return {"output": str(output), "themes": [n for n, _ in selected], "count": len(selected)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Fresh output PDF path")
    parser.add_argument("--themes", nargs="+", help="Specific theme names to include")
    parser.add_argument("--style", help="Filter by structural style (e.g. dark-deck, swiss-grid)")
    args = parser.parse_args()
    try:
        output = args.output.parent.resolve() / args.output.name
        if output.suffix.lower() != ".pdf":
            raise ValueError("Output must have a .pdf extension.")
        if output.exists() or output.is_symlink():
            raise ValueError(f"Output already exists: {output}")
        result = build_specimen(output, names=args.themes, style=args.style)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Theme specimen failed: {error}\n")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
