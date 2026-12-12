#!/usr/bin/env python3
"""Generate a visual PDF specimen showcasing all 20 deterministic OmniPDF chart types."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from authoring_config import AuthoringInputs, theme_names, theme_tokens
from chart import CHART_CATALOG, render_svg
from publish_pdf import publish_new
from tool_runtime import executable_path


ROOT = Path(__file__).resolve().parents[1]
FONTS = ROOT / "assets" / "fonts"

SAMPLES = {
    "area": (b"category,Direct,Partner\nQ1,18,12\nQ2,26,15\nQ3,31,19\nQ4,42,24\n", {"unit": "EUR k", "decimals": 0}),
    "bar": (b"category,2025,2026\nNorth,24,31\nSouth,19,25\nEast,28,34\nWest,16,22\n", {"unit": "Orders", "decimals": 0}),
    "box_plot": (b"category,min,q1,median,q3,max\nNode A,12,24,31,40,58\nNode B,15,28,38,49,64\nNode C,9,18,22,29,41\n", {"unit": "ms", "decimals": 0}),
    "bullet": (b"category,actual,target,max\nRevenue,84,90,100\nRetention,92,88,100\nMargin,34,40,60\n", {"unit": "Score", "decimals": 0}),
    "candlestick": (b"category,open,high,low,close\nMon,102,110,99,108\nTue,108,114,104,105\nWed,105,112,101,111\nThu,111,118,109,115\n", {"unit": "EUR", "decimals": 0}),
    "diverging_hbar": (b"category,Disagree,Agree\nClarity,12,74\nSpeed,18,68\nReliability,8,82\n", {"unit": "Percent", "decimals": 0}),
    "donut": (b"category,Share\nEnterprise,46\nMid-market,31\nSMB,23\n", {"unit": "Percent", "decimals": 0}),
    "dumbbell": (b"category,Baseline,Revised\nLatency,48,29\nThroughput,62,88\nErrors,18,7\n", {"unit": "Index", "decimals": 0}),
    "funnel": (b"category,Accounts\nVisits,1000\nSignups,420\nActivated,210\nPaid,85\n", {"unit": "Users", "decimals": 0}),
    "grouped_hbar": (b"category,Q1,Q2,Q3\nNorth,14,19,22\nSouth,11,13,17\nWest,8,12,15\n", {"unit": "Units", "decimals": 0}),
    "hbar": (b"category,Revenue\nEnterprise,82\nMid-market,54\nSMB,31\nDirect,19\n", {"unit": "EUR k", "decimals": 0}),
    "heatmap": (b"category,Q1,Q2,Q3,Q4\nNorth,12,24,36,48\nSouth,45,30,18,10\nEast,20,25,30,35\n", {"unit": "Index", "decimals": 0}),
    "line": (b"category,Core,Pilot\nJan,14,9\nFeb,19,14\nMar,23,21\nApr,29,26\n", {"unit": "Active", "decimals": 0}),
    "lollipop": (b"category,Delta\nNorth,18.5\nSouth,-6.0\nEast,11.0\nWest,4.5\n", {"unit": "Percent", "decimals": 1}),
    "radar": (b"category,Current,Target\nSpeed,72,90\nAccuracy,88,95\nCoverage,64,85\nReliability,91,95\nClarity,80,90\n", {"unit": "Score", "decimals": 0}),
    "scatter": (b"label,x,y,series\nAlpha,10,42,Core\nBeta,22,68,Core\nGamma,15,30,Pilot\nDelta,28,55,Pilot\nEpsilon,34,79,Edge\n", {"unit": "Throughput", "x_unit": "Latency (ms)", "decimals": 0}),
    "slope": (b"category,2025,2026\nRetail,42,58\nDirect,35,31\nPartner,23,23\n", {"unit": "Share (%)", "decimals": 0}),
    "stacked_bar": (b"category,Core,Add-on,Services\nQ1,20,10,6\nQ2,26,12,8\nQ3,31,15,10\nQ4,38,18,12\n", {"unit": "EUR k", "decimals": 0}),
    "stacked_hbar": (b"category,Core,Add-on,Services\nEnterprise,45,20,15\nMid-market,30,18,12\nSMB,22,10,5\n", {"unit": "EUR k", "decimals": 0}),
    "waterfall": (b"category,value,kind\nStart,100,total\nGrowth,28,delta\nChurn,-11,delta\nFX,-4,delta\nEnd,113,total\n", {"unit": "EUR k", "decimals": 0}),
}


def build_chart_specimen(output: Path, theme="executive", types=None):
    tokens = theme_tokens(theme)
    selected = list(types) if types else sorted(CHART_CATALOG)
    unknown = [k for k in selected if k not in CHART_CATALOG]
    if unknown:
        raise ValueError(f"Unknown chart types: {', '.join(unknown)}.")
    typst = executable_path("typst")
    if not typst:
        raise ValueError("Typst executable not found on PATH or OMNIPDF_TYPST.")
    with TemporaryDirectory(dir=output.parent) as temp:
        tmp = Path(temp)
        palette = AuthoringInputs(tmp, theme=theme, tokens=tokens).palette_record()
        lines = [
            f'#set page(paper: "a4", margin: (x: 16mm, y: 16mm), fill: rgb("{tokens["paper"]}"), footer: context align(right, text(font: "Source Sans 3", size: 8.5pt, fill: rgb("{tokens["muted"]}"))[OmniPDF Chart Specimen ({theme}) · Page #counter(page).display() of #counter(page).final().first()]))',
            f'#set text(font: "Source Sans 3", size: 9.5pt, fill: rgb("{tokens["ink"]}"))',
            '#block(below: 12pt)[',
            f'  #text(font: "Space Grotesk", size: 19pt, weight: "bold", fill: rgb("{tokens["ink"]}"))[OmniPDF Chart Specimen · {theme}]',
            '  #v(2pt)',
            f'  #text(size: 9.5pt, fill: rgb("{tokens["muted"]}"))[{len(selected)} deterministic CSV-backed SVG chart types rendered under the {theme} palette.]',
            ']',
        ]
        for idx, kind in enumerate(selected):
            csv_bytes, extra = SAMPLES[kind]
            spec = {
                "schema": 1, "type": kind, "data": f"{kind}.csv",
                "data_sha256": hashlib.sha256(csv_bytes).hexdigest(),
                "alt": f"Sample {kind} chart.",
                "headline": f"{kind}",
                "subtitle": CHART_CATALOG[kind]["description"],
                **extra,
            }
            svg_bytes = render_svg(spec, csv_bytes, palette)
            svg_path = tmp / f"{kind}.svg"
            svg_path.write_bytes(svg_bytes)
            lines.extend([
                f'#block(width: 100%, breakable: false, inset: 8pt, radius: 3pt, stroke: 0.5pt + rgb("{tokens["hairline"]}"), below: 10pt)[',
                f'  #image("{svg_path.name}", width: 100%)',
                ']',
            ])
            if idx % 2 == 1 and idx + 1 < len(selected):
                lines.append("#pagebreak()")
        src = tmp / "charts.typ"
        staged = tmp / "charts.pdf"
        src.write_text("\n".join(lines) + "\n", encoding="utf-8")
        proc = subprocess.run(
            [typst, "compile", "--root", str(tmp), "--font-path", str(FONTS),
             "--ignore-system-fonts", "--ignore-embedded-fonts", str(src), str(staged)],
            capture_output=True, encoding="utf-8", check=False,
        )
        if proc.returncode:
            raise ValueError(f"Typst chart specimen build failed: {proc.stderr.strip()}")
        publish_new(staged, output)
    return {"output": str(output), "theme": theme, "charts": selected, "count": len(selected)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Fresh output PDF path")
    parser.add_argument("--theme", choices=theme_names(), default="executive", help="Theme to apply")
    parser.add_argument("--types", nargs="+", help="Specific chart types to include")
    args = parser.parse_args()
    try:
        output = args.output.parent.resolve() / args.output.name
        if output.suffix.lower() != ".pdf":
            raise ValueError("Output must have a .pdf extension.")
        if output.exists() or output.is_symlink():
            raise ValueError(f"Output already exists: {output}")
        result = build_chart_specimen(output, theme=args.theme, types=args.types)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Chart specimen failed: {error}\n")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
