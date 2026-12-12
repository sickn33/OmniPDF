"""Exercise themes, CSV geometry and briefs through public authoring commands."""

if not __debug__:
    raise SystemExit("Run regressions without -O or PYTHONOPTIMIZE so all checks execute.")


import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from xml.etree import ElementTree

import pymupdf as pdf

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "marketing"
SCRIPTS = ROOT / "scripts"


def cli(script, *args):
    return subprocess.run([sys.executable, SCRIPTS / script, *args], capture_output=True, encoding="utf-8", timeout=90)


def json_write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def evidence(target):
    return json.loads(target.with_suffix(".qa.json").read_text(encoding="utf-8"))


def charts_and_theme(work, engine):
    builds = []
    for theme in ("classic", "editorial"):
        target = work / f"{theme}.pdf"
        retained = work / f"{theme}-intermediates"
        brand = EXAMPLE / ("brand-editorial.yaml" if theme == "editorial" else "brand-classic.json")
        result = cli("typeset.py", EXAMPLE / "base/report.md", target, "--engine", engine, "--theme", theme,
                     "--brand", brand, "--brief", EXAMPLE / "brief.yaml", "--keep-work", retained)
        assert result.returncode == 0, (result.stderr, evidence(target).get("layout"))
        qa = evidence(target)
        assert qa["pages"] == 3 and qa["status"] == "ready-for-visual-review"
        assert qa["theme"]["name"] == theme and qa["checks"]["brief"]["status"] == "pass"
        assert qa["visual_review"]["status"] == "pending" and qa["visual_review"]["checklist"]
        assert {item["status"] for item in qa["checks"]["brief"]["requirements"]} == {"verified", "review"}
        charts = qa["checks"]["charts"]["assets"]
        assert [item["type"] for item in charts] == ["bar", "line", "waterfall"], charts
        accent = qa["theme"]["tokens"]["accent"]
        for item in charts:
            snapshot = item["snapshot"]
            assert item["figure_tag"] == "verified" and item["visual_review"] == "pending"
            for suffix, key in (("svg", "svg_sha256"), ("spec.json", "spec_sha256"), ("source.csv", "data_sha256")):
                path = retained / "omni-assets" / f"{snapshot}.{suffix}"
                assert hashlib.sha256(path.read_bytes()).hexdigest() == item[key]
            assert accent in (retained / "omni-assets" / f"{snapshot}.svg").read_text(encoding="utf-8")
        with pdf.open(target) as document:
            first = document[0]
            colors = {span["color"] for block in first.get_text("dict")["blocks"]
                      for line in block.get("lines", []) for span in line["spans"] if "Markdown" in span["text"]}
            assert int(accent[1:], 16) in colors, colors
            assert qa["brand"]["organization"] in first.get_text()
            assert document.metadata["author"] == "Campaign Measurement Team"
            assert all(item["caption"] in " ".join(page.get_text().split()) for item, page in zip(charts, document))
            if engine == "typst":
                # Typst keeps its chart labels in the emitted text layer.
                labels = [span for block in first.get_text("dict")["blocks"] for line in block.get("lines", [])
                          for span in line["spans"] if span["text"] == "10"]
                assert labels and all(span["font"].startswith("SourceSans3") for span in labels), labels
            elif theme == "editorial":
                body = [span for block in document[1].get_text("dict")["blocks"] for line in block.get("lines", [])
                        for span in line["spans"] if "Keep the launch" in span["text"]]
                assert body and all(span["color"] == int(qa["theme"]["tokens"]["ink"][1:], 16) for span in body), body
        builds.append(qa)
    assert builds[0]["theme"]["sha256"] != builds[1]["theme"]["sha256"]
    assert builds[0]["source_sha256"] == builds[1]["source_sha256"]
    assert builds[0]["checks"]["source_anchors"]["checked"] == builds[1]["checks"]["source_anchors"]["checked"]
    return f"{engine} preserved text and rendered all three tagged charts under both brand palettes"


def precedence(work):
    logo = work / "mark.png"
    pixmap = pdf.Pixmap(pdf.csRGB, pdf.IRect(0, 0, 80, 40), False)
    pixmap.clear_with(80)
    pixmap.save(logo)
    brand = json_write(work / "brand.json", {
        "schema": 1, "theme": "editorial", "author": "Brand author", "organization": "Brand group",
        "lang": "fr", "paper": "letter", "logo": logo.name, "running_head": True,
    })
    source = work / "source.md"
    source.write_text("""---
title: Config precedence
author: Manuscript author
organization: Manuscript group
theme: editorial
lang: it
paper: a5
brand-colors:
  accent: '#315b33'
---

# Verification

The publication must render author and organization credits, along with a small logo. Check the paper size and language in the output as well.

[Local project reference](#verification)
""", encoding="utf-8")
    target = work / "config.pdf"
    run = cli("typeset.py", source, target, "--engine", "typst", "--brand", brand, "--theme", "classic",
              "--author", "CLI author", "--accent", "#783b58", "--no-running-head", "--quality", "publication")
    assert run.returncode == 0, (run.stderr, evidence(target))
    qa = evidence(target)
    assert qa["theme"]["name"] == "classic" and qa["theme"]["tokens"]["accent"] == "#783b58"
    assert qa["brand"]["logo_sha256"] == hashlib.sha256(logo.read_bytes()).hexdigest()
    assert qa["checks"]["source_anchors"]["manual_review"]["brand logo"] == 1
    with pdf.open(target) as document:
        assert document.metadata["author"] == "CLI author"
        assert "Manuscript group" in document[0].get_text()
        assert document.xref_get_key(document.pdf_catalog(), "Lang") == ("string", "it")
        assert abs(document[0].rect.width - 419.53) < 1
        assert document[0].get_images(), "Brand logo did not render"
        assert not document[0].get_textbox(pdf.Rect(0, 0, 410, 48)).strip(), "CLI running-head override did not take effect"
    return "Explicit theme, accent, author and furniture won. Manuscript language, paper and organization beat brand values."


REVIEW_TEXT = (
    "Record the family, size and color of the visible text before approving this edition. "
    "Compare a heading with its paragraph at the intended print dimensions.\n\n"
    "Read the sample at normal size and follow each line across the sheet. Check the first "
    "and last words against the manuscript and confirm that the page leaves room for notes.\n\n"
)


def custom_palette(work):
    source = work / "palette.md"
    source.write_text("---\ncustom-font-size: 99pt\ncustom-paper-width: 90pt\n"
                      "custom-paper-height: 90pt\n---\n\n# Palette review\n\n"
                      "The approved palette applies to this sheet.\n\n" + REVIEW_TEXT, encoding="utf-8")
    colors = dict(ink="#161822", muted="#424855", accent="#763858", paper="#fffcf8",
                  surface="#f4eee8", border="#aba7a3")
    options = []
    for role, color in colors.items():
        options.extend(("--paper-color" if role == "paper" else "--" + role, color))
    target = work / "palette.pdf"
    run = cli("typeset.py", source, target, "--engine", "typst", "--quality", "publication", *options)
    assert run.returncode == 0, run.stderr
    tokens = evidence(target)["theme"]["tokens"]
    assert all(tokens[role] == color for role, color in colors.items())
    with pdf.open(target) as document:
        page = document[0]
        assert abs(page.rect.width - 595.28) < 1 and abs(page.rect.height - 841.89) < 1
        assert_page_paper(page, colors["paper"])
        assert all(span["size"] < 99 for block in page.get_text("dict")["blocks"]
                   for line in block.get("lines", []) for span in line["spans"])
    rejected = work / "unreadable.pdf"
    run = cli("typeset.py", source, rejected, *options, "--muted", colors["paper"])
    assert run.returncode == 1 and "4.5:1 contrast" in run.stderr and not rejected.exists()
    return "Palette reached the PDF, low contrast was rejected and internal metadata was ignored"


def custom_fonts(work, engine):
    from fontTools.ttLib import TTFont

    # Give a local fixture an independent family and PostScript name to exercise publication QA.
    directory = work / "fonts"
    directory.mkdir()
    with TTFont(ROOT / "assets/fonts/SourceCodePro-Regular.otf") as font:
        names = {1: "Evidence Mono", 3: "EvidenceMono-Regular", 4: "Evidence Mono Regular",
                 6: "EvidenceMono-Regular"}
        for record in font["name"].names:
            if record.nameID in names:
                record.string = names[record.nameID].encode(record.getEncoding())
        cff = font["CFF "].cff
        cff.fontNames[0] = names[6]
        cff.topDictIndex[0].FamilyName = names[1]
        cff.topDictIndex[0].FullName = names[4]
        font.save(directory / "Evidence-Regular.otf")
    source = work / "fonts.md"
    source.write_text("# Font review\n\nBody specimen for the publication.\n\n```\ncode specimen\n```\n\n" + REVIEW_TEXT,
                      encoding="utf-8")
    target = work / "fonts.pdf"
    run = cli("typeset.py", source, target, "--engine", engine, "--theme", "slate", "--heading-font", "Source Serif 4",
              "--body-font", "Source Sans 3", "--mono-font", "Evidence Mono", "--font-dir", directory,
              "--quality", "publication")
    assert run.returncode == 0, run.stderr
    assert evidence(target)["checks"]["layout"]["status"] == "pass"
    with pdf.open(target) as document:
        spans = [span for page in document for block in page.get_text("dict")["blocks"]
                 for line in block.get("lines", []) for span in line["spans"]]
        for sample, family in (("Font review", "SourceSerif4"), ("Body specimen", "SourceSans3"),
                               ("code specimen", "EvidenceMono")):
            assert any(sample in span["text"] and family in span["font"].replace(" ", "").replace("-", "")
                       for span in spans), (sample, spans)
    return "Verified the requested heading, body and local code fonts in the published PDF"


def chart_spaces(work):
    shutil.copytree(EXAMPLE / "base", work / "base")
    base = work / "base"
    (base / "charts/channels.chart.json").rename(base / "charts/channel mix.chart.json")
    source = base / "report.md"
    source.write_text(source.read_text().replace("channels.chart.json", "channel%20mix.chart.json"))
    target = work / "spaces.pdf"
    run = cli("typeset.py", source, target, "--engine", "typst", "--quality", "publication",
              "--workspace-root", work)
    assert run.returncode == 0, run.stderr
    charts = evidence(target)["checks"]["charts"]["assets"]
    assert charts[0]["reference"] == "charts/channel mix.chart.json"
    return "Rendered a chart whose encoded Markdown reference contains a space"


def chart_tampering(work):
    source = EXAMPLE / "base/charts"
    for name in ("channels", "trend", "bridge"):
        spec = source / f"{name}.chart.json"
        target = work / f"{name}.svg"
        before = cli("chart.py", "build", spec, target)
        assert before.returncode == 0, before.stderr
        assert cli("chart.py", "check", spec, target).returncode == 0
        if name == "channels":
            content = target.read_text(encoding="utf-8")
            for changed in (content.replace(">38</text>", ">99</text>"), content.replace('width="680"', 'width="681"', 1)):
                assert changed != content
                target.write_text(changed, encoding="utf-8")
                assert "differs from" in cli("chart.py", "check", spec, target).stderr
    return "Deterministic rebuild verified all three chart types and rejected altered SVG labels and geometry"


def series_fixture(work, kind):
    data = (b"category,North,West,East,South,Central\nQ1,12,8,7,5,4\nQ2,0,9,10,6,2\n"
            if kind == "stacked_bar" else b"category,North,West,East\nQ1,-4,1,3\nQ2,0,2,4\nQ3,8,7,6\n")
    csv = work / f"{kind}.csv"
    csv.write_bytes(data)
    return json_write(work / f"{kind}.chart.json", {"schema": 1, "type": kind, "data": csv.name,
                      "data_sha256": hashlib.sha256(data).hexdigest(), "alt": f"Regional {kind} figures by quarter."})


def series_geometry(work):
    ns = {"s": "http://www.w3.org/2000/svg"}
    for kind in ("stacked_bar", "area"):
        spec = series_fixture(work, kind)
        svg = work / f"{kind}.svg"
        run = cli("chart.py", "build", spec, svg)
        assert run.returncode == 0, run.stderr
        original = svg.read_bytes()
        rebuilt = work / f"{kind}-rebuilt.svg"
        assert cli("chart.py", "build", spec, rebuilt).returncode == 0 and rebuilt.read_bytes() == original
        assert cli("chart.py", "check", spec, svg).returncode == 0
        root = ElementTree.fromstring(original)
        if kind == "stacked_bar":
            totals = [t for t in root.findall("s:text", ns) if t.get("font-weight") == "700"]
            assert [t.text for t in totals] == ["36", "27"]
            bars = [r for r in root.findall("s:rect", ns) if r.get("width") not in {"680", "14"}]
            assert len(bars) == 9 and len({r.get("fill") for r in bars}) == 5
            for total in totals:
                center = float(total.get("x"))
                segments = [r for r in bars if abs(float(r.get("x")) + float(r.get("width")) / 2 - center) < .01]
                tops = [float(r.get("y")) for r in segments]
                assert tops == sorted(tops, reverse=True) and float(total.get("y")) < min(tops)
        else:
            fills = root.findall("s:polygon", ns)
            lines = root.findall("s:polyline", ns)
            assert len(fills) == len(lines) == 3 and len({line.get("stroke-dasharray") for line in lines}) == 3
            baseline = lines[0].get("points").split()[0].split(",")[1]  # North starts at the CSV minimum.
            for fill, line in zip(fills, lines):
                points = fill.get("points").split()
                assert fill.get("fill-opacity") == "0.18" and points[1:-1] == line.get("points").split()
                assert points[0].split(",")[1] == points[-1].split(",")[1] == baseline
            end_x = float(lines[0].get("points").split()[-1].split(",")[0])
            assert [t.text for t in root.findall("s:text", ns) if float(t.get("x")) > end_x] == ["8", "7", "6"]
    return "Rebuilt and checked exact SVG bytes, stacked totals and signed area geometry"


def dark_charts(work, engine):
    source = work / "regional.md"
    sections = []
    for kind in ("stacked_bar", "area"):
        spec = series_fixture(work, kind)
        sections.append(f"# Regional {kind.replace('_', ' ')}\n\n{REVIEW_TEXT}![Regional figures by quarter.]({spec.name})\n")
    source.write_text(sections[0] + "\n::: {.page-start}\n\n" + sections[1] + "\n:::\n", encoding="utf-8")
    for theme in ("obsidian", "midnight"):
        target = work / f"{theme}.pdf"
        run = cli("typeset.py", source, target, "--engine", engine, "--theme", theme,
                  "--profile", "report", "--quality", "publication")
        assert run.returncode == 0, run.stderr
        qa = evidence(target)
        assert qa["theme"]["name"] == theme and qa["checks"]["layout"]["status"] == "pass"
        charts = qa["checks"]["charts"]["assets"]
        assert [c["type"] for c in charts] == ["stacked_bar", "area"] and all(c["figure_tag"] == "verified" for c in charts)
        strict = cli("check_layout.py", target, "--profile", "report", "--strict")
        assert strict.returncode == 0, strict.stdout + strict.stderr
        tokens = qa["theme"]["tokens"]
        paper = bytes.fromhex(tokens["paper"][1:])
        accent = bytes.fromhex(tokens["accent"][1:])
        with pdf.open(target) as document:
            assert len(document) == 2
            for page, opacity in zip(document, (.64, .18)):
                assert_page_paper(page, tokens["paper"])
                rgb = tuple(round(bg + opacity * (fg - bg)) for bg, fg in zip(paper, accent))
                pixels = page.get_pixmap().samples
                counts = Counter(zip(pixels[::3], pixels[1::3], pixels[2::3]))
                assert sum(n for color, n in counts.items() if max(abs(x-y) for x, y in zip(color, rgb)) <= 2) > 40, (theme, rgb)
    return f"{engine} rendered both chart types on obsidian and midnight paper with strict layout QA"


def chart_number_and_input(work):
    data = b"category,Revenue\nJanuary,1250.50\nFebruary,-32.72\n"
    csv = work / "data.csv"
    csv.write_bytes(data)
    spec = {"schema": 1, "type": "bar", "data": csv.name, "data_sha256": hashlib.sha256(data).hexdigest(),
            "alt": "Revenue by month in euros.", "locale": "it", "decimals": 2}
    path = json_write(work / "chart.json", spec)
    svg = work / "chart.svg"
    result = cli("chart.py", "build", path, svg)
    assert result.returncode == 0, result.stderr
    chart = svg.read_text(encoding="utf-8")
    assert ">1.250,50</text>" in chart and ">-32,72</text>" in chart
    csv.write_bytes(data.replace(b"1250.50", b"1250.60"))
    assert "original-data pin" in cli("chart.py", "check", path, svg).stderr
    for replacement, message in (
        (b"category,value,kind\nStart,100,total\nChange,20,delta\nEnd,130,total\n", "cumulative value"),
        (b"category,value,kind\nStart,100,total\nChange,20\nEnd,120,total\n", "CSV columns"),
    ):
        csv.write_bytes(replacement)
        json_write(path, {**spec, "type": "waterfall", "data_sha256": hashlib.sha256(replacement).hexdigest()})
        assert message in cli("chart.py", "build", path, work / "rejected.svg").stderr
    for kind, columns, rows, message in (
        ("stacked_bar", ["A"], 1, "CSV columns"), ("stacked_bar", list("ABCDEF"), 1, "CSV columns"),
        ("stacked_bar", ["A", "B"], 9, "data rows"), ("area", list("ABCD"), 2, "CSV columns"),
        ("area", ["A"], 1, "data rows"), ("area", ["A"], 11, "data rows"),
        ("stacked_bar", ["A", "B"], 1, "nonnegative"),
    ):
        cells = ["-1" if message == "nonnegative" else "1"] * len(columns)
        lines = [",".join(["category", *columns]), *[",".join([str(i), *cells]) for i in range(rows)]]
        csv.write_text("\n".join(lines), encoding="utf-8")
        json_write(path, {**spec, "type": kind, "data_sha256": hashlib.sha256(csv.read_bytes()).hexdigest()})
        assert message in cli("chart.py", "build", path, work / "rejected.svg").stderr
    return "Verified Italian decimals and rejected changed CSV bytes, an invalid total and malformed rows"


def chart_legend_bounds(work):
    font = pdf.Font(fontfile=str(ROOT / "assets/fonts/SourceSans3-Regular.otf"))
    for kind, names in (
        ("line", ("Marketing investment", "International revenue", "Quarterly gross revenue")),
        ("bar", ("W" * 23, "M" * 23, "w" * 23)),
        ("area", ("Marketing investment", "International revenue", "Quarterly gross revenue")),
        ("stacked_bar", ("W" * 23, "M" * 23, "w" * 23)),
    ):
        csv = work / f"{kind}.csv"
        second = "10000000000" if kind == "stacked_bar" else "-10000000000"
        csv.write_text("category," + ",".join(names) + "\nA,999999999990,920000000000,990000000000\n"
                       f"B,{second},980000000000,1000000000000\n", encoding="utf-8")
        spec = json_write(work / f"{kind}.json", {"schema": 1, "type": kind, "data": csv.name,
                          "data_sha256": hashlib.sha256(csv.read_bytes()).hexdigest(), "alt": "Series by quarter."})
        svg = work / f"{kind}.svg"
        result = cli("chart.py", "build", spec, svg)
        assert result.returncode == 0, result.stderr
        root = ElementTree.parse(svg).getroot()
        width, height = (int(root.attrib[key]) for key in ("width", "height"))
        entries = [item for item in root if item.tag.endswith("}text") and item.text in names]
        assert [item.text for item in entries] == list(names)
        ends = {}
        for item in entries:
            x, y = (float(item.attrib[key]) for key in ("x", "y"))
            end = x + font.text_length(item.text, fontsize=int(item.attrib["font-size"]))
            assert ends.get(y, 0) <= x - 22 < end < width - 12 and 0 < y < height - 8
            ends[y] = end
        assert len(ends) >= 2
        assert cli("chart.py", "check", spec, svg).returncode == 0
    return "Three-series legends fit the canvas at wide axis values and maximum label length"


def component_contrast(work):
    sys.path.insert(0, str(SCRIPTS))
    from authoring_config import contrast, theme_tokens

    source = work / "components.md"
    source.write_text(
        "---\ntitle: Readable components\n---\n\n"
        "::: takeaway\nCallout sample with [linked text](https://example.org).\n:::\n\n"
        "| Table heading | Other |\n|---|---|\n| First | A |\n| Striped row | B |\n\n"
        "```text\nsource code sample\n```\n", encoding="utf-8")
    for profile in ("slides", "poster"):
        for theme in ("classic", "editorial", "obsidian", "midnight"):
            target = work / f"{profile}-{theme}.pdf"
            args = ["--theme", theme] if theme != "classic" else []
            result = cli("typeset.py", source, target, "--profile", profile, "--engine", "weasyprint", *args)
            assert result.returncode == 0, result.stderr
            with pdf.open(target) as document:
                if theme in {"obsidian", "midnight"}:
                    assert_page_paper(document[0], theme_tokens(theme)["paper"])
                for phrase in ("Callout sample", "linked text", "Table heading", "Striped row", "source code sample"):
                    hits = [(page, span) for page in document for block in page.get_text("dict")["blocks"]
                            for line in block.get("lines", []) for span in line["spans"] if phrase in span["text"]]
                    assert len(hits) == 1, (profile, theme, phrase, hits)
                    page, span = hits[0]
                    clip = page.get_pixmap(matrix=pdf.Matrix(1.5, 1.5), clip=pdf.Rect(span["bbox"]))
                    rgb = Counter(zip(clip.samples[::3], clip.samples[1::3], clip.samples[2::3])).most_common(1)[0][0]
                    background = "#" + bytes(rgb).hex()
                    foreground = f"#{span['color']:06x}"
                    ratio = contrast(foreground, background)
                    assert ratio >= 4.5, (profile, theme, phrase, foreground, background, ratio)
    return "Verified PDF contrast for takeaways, links, table header and stripe, and code in light and dark slides and posters"


def editorial_tokens_and_chart_copy(work):
    sys.path.insert(0, str(SCRIPTS))
    from authoring_config import AuthoringInputs, contrast, theme_names, theme_tokens

    styles = {
        "monochrome": ("bw", "grayscale"),
        "masthead": ("editorial", "financial", "magazine", "terracotta", "newspaper"),
        "swiss-grid": ("swiss", "technical", "minimal", "architectural", "clinical", "slate"),
        "executive-band": ("executive", "consulting", "nordic", "classic", "bordeaux"),
        "classical": ("monograph", "academic", "formal", "botanical", "ivory"),
        "dark-deck": ("obsidian", "midnight"),
        "study-guide": ("study-guide",),
    }
    assert {theme: theme_tokens(theme)["style"] for theme in theme_names()} == {
        theme: style for style, names in styles.items() for theme in names}
    legacy_hashes = {
        "classic": "e49069a2025c57546fc226461d897c8a1326f8450d498ac1380884eaf70a8e26",
        "editorial": "d1e33ea394697d5225a9db1421bbca09c1c7b88994b4b8cf3ab9865edfa6603a",
    }
    for theme, fingerprint in legacy_hashes.items():
        design = AuthoringInputs(work, theme=theme, tokens=theme_tokens(theme))
        assert design.palette_record()["sha256"] == fingerprint, theme
    csv = work / "figures.csv"
    csv.write_bytes(b"category,Revenue\nJanuary,24\nFebruary,31\n")
    copy = {"headline": "Revenue rose in February", "subtitle": "Monthly revenue in euros",
            "source": "Source: monthly ledger", "note": "Net of returns"}
    spec = json_write(work / "figure.json", {"schema": 1, "type": "bar", "data": csv.name,
                      "data_sha256": hashlib.sha256(csv.read_bytes()).hexdigest(), "alt": "Monthly revenue.", **copy})
    for theme in theme_names():
        tokens = theme_tokens(theme)
        if theme in ("bw", "grayscale"):
            for role, value in tokens.items():
                if value.startswith("#"):
                    red, green, blue = bytes.fromhex(value[1:])
                    assert red == green == blue, (theme, role, value)
        for background in ("paper", "surface", "row_tint", "code_surface"):
            for foreground in ("ink", "muted", "accent"):
                assert contrast(tokens[foreground], tokens[background]) >= 4.5, (theme, foreground, background)
        svg = work / f"{theme}.svg"
        result = cli("chart.py", "build", spec, svg, "--theme", theme)
        assert result.returncode == 0, result.stderr
        texts = {node.text: node for node in ElementTree.parse(svg).getroot().findall("{*}text")}
        assert set(copy.values()) <= texts.keys()
        assert texts[copy["headline"]].get("font-weight") == "700"
        assert texts[copy["subtitle"]].get("fill") == tokens["muted"]
        sheet = AuthoringInputs(work, theme=theme, tokens=tokens).stylesheet().read_text()
        for key in ("hairline", "row_tint", "code_surface"):
            assert f"--omnipdf-{key.replace('_', '-')}: {tokens[key]}" in sheet
    return "Verified all palette contrast pairs, component tokens, and visible chart titles and credits"


def assert_page_paper(page, paper):
    pixel = page.get_pixmap(clip=pdf.Rect(1, 1, 2, 2)).samples
    # PDF rasterization can round an sRGB channel by one level.
    expected = bytes.fromhex(paper[1:])
    assert all(abs(a - b) <= 1 for a, b in zip(pixel, expected, strict=True)), (pixel.hex(), paper)


def editorial_title_rendering(work, engine):
    sys.path.insert(0, str(SCRIPTS))
    from authoring_config import theme_names, theme_tokens
    from check_layout import font_key

    source = work / "title.md"
    source.write_text("---\ntitle: Quarterly review\n---\n\nThe board reviewed the quarterly results.\n\n"
                      "`code specimen`\n\n" + REVIEW_TEXT, encoding="utf-8")
    for theme in theme_names():
        target = work / f"{theme}.pdf"
        result = cli("typeset.py", source, target, "--engine", engine, "--theme", theme)
        assert result.returncode == 0, (theme, result.stderr)
        margins = ("--margins", "55", "40", "56", "52") if theme == "study-guide" else ()
        layout = cli("check_layout.py", target, "--strict", *margins)
        assert layout.returncode == 0, (theme, layout.stdout, layout.stderr)
        tokens = theme_tokens(theme)
        display = "Source Serif 4" if tokens["display"] == "serif" else "Source Sans 3"
        with pdf.open(target) as document:
            page = document[0]
            assert_page_paper(page, tokens["paper"])
            spans = [span for block in page.get_text("dict")["blocks"]
                     for line in block.get("lines", []) for span in line["spans"]
                     if span["origin"][1] < page.rect.height - 44]
            for sample, family in (
                ("Quarterly review", tokens.get("heading_font", display)),
                ("The board reviewed", tokens.get("body_font", "Source Serif 4")),
                ("code specimen", tokens.get("mono_font", "Source Code Pro")),
            ):
                hits = [span for span in spans if sample in span["text"]]
                assert hits and all(font_key(span["font"]).startswith(font_key(family)) for span in hits), (
                    theme, sample, family, hits)
            if engine == "typst":
                accented = tokens["style"] in ("executive-band", "study-guide") and theme != "classic"
                color = int(tokens["accent" if accented else "ink"][1:], 16)
                assert all(span["color"] == color for span in spans if span["text"] == "Quarterly review")
    return "Verified each theme's embedded heading, body and code fonts with strict layout checks"


def study_guide_table(work, engine):
    source = work / "study.md"
    source.write_text(
        "---\ntitle: Field measurements\n---\n\n"
        "# Compare the groups\n\n"
        "::: {.callout}\nThe overall share is 20%.\n:::\n\n"
        "| Group | Count |\n| --- | --- |\n| North | 12 |\n| South | 8 |\n\n" + REVIEW_TEXT,
        encoding="utf-8",
    )
    target = work / "study.pdf"
    run = cli("typeset.py", source, target, "--theme", "study-guide", "--engine", engine,
              "--quality", "publication", "--expect-pages", "1")
    assert run.returncode == 0, (run.stderr, evidence(target)["checks"])
    qa = evidence(target)
    assert qa["checks"]["source_anchors"]["checked"]["simple table rows"] == 3
    with pdf.open(target) as document:
        page = document[0]
        bands = {tuple(round(channel * 255) for channel in shape["fill"])
                 for shape in page.get_drawings() if shape["fill"] is not None}
        assert {(215, 230, 232), (242, 245, 246), (237, 243, 244)} <= bands
        footer = page.get_text(clip=pdf.Rect(0, page.rect.height - 42, page.rect.width, page.rect.height))
        assert footer.split() == ["Field", "measurements", "1"]
    return "Verified the table and callout fills and the numbered footer under strict publication checks"


def brief_incompatible(work):
    target = work / "brief.pdf"
    retained = work / "rejected"
    brief = json_write(work / "brief.json", {"schema": 1, "profile": "letter"})
    result = cli("typeset.py", EXAMPLE / "base/report.md", target, "--engine", "typst",
                 "--brief", brief, "--keep-work", retained)
    assert result.returncode == 1 and "Brief requires profile" in result.stderr
    assert not target.exists() and not (retained / "candidate.pdf").exists() and evidence(target)["status"] == "incomplete"
    return "An incompatible brief stopped before rendering and left an actionable QA diagnostic"


def brief_detects_losses(work):
    hidden = work / "hide.css"
    hidden.write_text("figure { display: none; }", encoding="utf-8")
    target = work / "missing.pdf"
    brief = json_write(work / "brief.json", {"schema": 1, "max_pages": 2,
        "required_charts": ["charts/channels.chart.json"],
        "required_text": ["Keep the observation window fixed during the next review."] * 2})
    result = cli("typeset.py", EXAMPLE / "base/report.md", target, "--engine", "weasyprint",
                 "--brief", brief, "--css", hidden)
    assert result.returncode == 1 and not target.exists(), result.stderr
    qa = evidence(target)
    assert qa["checks"]["charts"]["status"] == "fail"
    brief = qa["checks"]["brief"]
    assert brief["status"] == "fail"
    failures = {item["requirement"]: item for item in brief["requirements"] if item["status"] == "unsatisfied"}
    assert failures.keys() == {"max_pages", "required_charts", "required_text"}, failures
    assert failures["required_text"]["minimum"] == 2 and failures["required_text"]["observed"] == 1, failures
    return "Rejected missing figures, exceeding page limit, and one body phrase offered for two occurrences"


def brief_pins_revised_data(work):
    copied = work / "source"
    shutil.copytree(EXAMPLE / "base", copied)
    source = copied / "charts/channels.csv"
    data = source.read_bytes().replace(b"Search,38", b"Search,39")
    source.write_bytes(data)
    path = copied / "charts/channels.chart.json"
    changed = json.loads(path.read_text(encoding="utf-8"))
    changed["data_sha256"] = hashlib.sha256(data).hexdigest()
    json_write(path, changed)
    target = work / "altered.pdf"
    result = cli("typeset.py", copied / "report.md", target, "--engine", "typst", "--brief", EXAMPLE / "brief.yaml")
    assert result.returncode == 1 and "pinned independently" in result.stderr and not target.exists(), result.stderr
    return "An independently fixed brief rejected CSV and spec that had been changed together"


def required_image(work):
    pixmap = pdf.Pixmap(pdf.csRGB, pdf.IRect(0, 0, 210, 80), False)
    pixmap.clear_with(90)
    pixmap.save(work / "map.png")
    source = work / "map.md"
    source.write_text("# Access plan\n\n![Map of the north entrance](map.png)\n\n"
                      "The committee should inspect the planned route and the alternative marked on this page. "
                      "Use the supplied version of the map for that check.\n", encoding="utf-8")
    brief = json_write(work / "brief.json", {"schema": 1, "required_images": ["map.png"]})
    candidate = work / "map.pdf"
    accepted = cli("typeset.py", source, candidate, "--brief", brief, "--engine", "typst")
    assert accepted.returncode == 0, accepted.stderr
    assert evidence(candidate)["checks"]["brief"]["requirements"][0]["status"] == "verified"
    sheet = work / "hide.css"
    sheet.write_text("figure { display: none; }", encoding="utf-8")
    rejected = work / "hidden.pdf"
    result = cli("typeset.py", source, rejected, "--brief", brief, "--engine", "weasyprint", "--css", sheet)
    assert result.returncode == 1 and not rejected.exists(), result.stderr
    assert evidence(rejected)["checks"]["brief"]["requirements"][0]["status"] == "unsatisfied"
    return "Required ordinary images carried alternative text and a hidden image failed the brief"


def revision_keeps_brief(work):
    previous, current = [work / name for name in ("initial.pdf", "revised.pdf")]
    for directory, target in (("base", previous), ("revision", current)):
        result = cli("typeset.py", EXAMPLE / directory / "report.md", target, "--engine", "typst",
                     "--brief", EXAMPLE / "brief.yaml", "--brand", EXAMPLE / "brand-classic.json")
        assert result.returncode == 0, (result.stderr, evidence(target).get("layout"))
    a, b = evidence(previous), evidence(current)
    assert a["checks"]["brief"] == b["checks"]["brief"]
    a, b = (report["checks"]["charts"]["assets"] for report in (a,b))
    assert a[0]["data_sha256"] == b[0]["data_sha256"]
    assert all(x["data_sha256"] != y["data_sha256"] for x, y in zip(a[1:], b[1:]))
    with pdf.open(current) as doc:
        assert "Week five produced 31" in doc[1].get_text()
        assert "EUR 2,350" in doc[2].get_text()
    return "The revision kept the accepted brief and stable data pin while supplying revised trend and allocation data"


def normalize_graph(work):
    src, dst = work / "raw.svg", work / "ready.svg"
    src.write_text("""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 220 70"
 style="--bg:#fff;--fg:#111;--accent:#2790c7">
<style>@import url(https://example.invalid/font.css); text {font-family: Other;}</style>
<rect width="220" height="70" fill="var(--bg)"/>
<rect x="4" y="4" width="100" height="62" fill="color-mix(in srgb, var(--accent) 25%, var(--bg))"/>
<text x="10" y="38" fill="var(--fg)">First node</text>
<g class="edge-label"><text x="120" y="38" fill="var(--muted)">Approved</text></g>
</svg>""", encoding="utf-8")
    result = cli("mermaid_normalize.py", src, dst, "--theme", "editorial")
    assert result.returncode == 0, result.stderr
    root = ElementTree.parse(dst).getroot()
    assert [element.get("fill") for element in root.findall("{*}rect")] == ["#fcf8ef", "#dcc8bd"]
    assert "Source Sans 3" in root.find("{*}text").get("font-family")
    assert int(root.find("{*}text").get("font-weight")) > int(root.find(".//{*}g/{*}text").get("font-weight"))
    assert "example.invalid" not in dst.read_text() and "var(" not in dst.read_text()
    assert cli("mermaid_normalize.py", dst, work / "again.svg").returncode == 1
    return "Resolved beautiful-mermaid roles and an sRGB mix, removed the web font, and rejected unsupported input"


def short_line_advisory(_work):
    sys.path.insert(0, str(SCRIPTS))
    from publication_checks import prose_advisories
    from typeset import ast_nodes, meta_text

    lines = ["The publication reviewer compares the complete section with the approved source and",
             "then records the verified value in the indexed decision register for the current",
             "cycle."]
    manuscript = {"blocks": [{"t": "Para", "c": [{"t": "Str", "c": " ".join(lines)}]}]}
    with pdf.open() as document:
        page = document.new_page()
        page.insert_text((72, 90), "\n".join(lines))
        assert prose_advisories(document, manuscript, ast_nodes, meta_text, "report") == [
            {"code": "short-final-prose-line", "page": 1, "text": "cycle."}]
        assert not prose_advisories(document, manuscript, ast_nodes, meta_text, "slides")
        manuscript["blocks"][0]["t"] = "CodeBlock"
        assert not prose_advisories(document, manuscript, ast_nodes, meta_text, "report")
    return "A short final prose line was advisory for a report and excluded for slides and code"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    base = ("pandoc", "qpdf", "pdffonts", "pdftotext", "pdfinfo")
    cases = [
        ("Typst branded charts", lambda work: charts_and_theme(work, "typst"), (*base, "typst")),
        ("WeasyPrint branded charts", lambda work: charts_and_theme(work, "weasyprint"), (*base, "weasyprint")),
        ("stacked bar and area geometry", series_geometry, ()),
        ("Typst dark charts", lambda work: dark_charts(work, "typst"), (*base, "typst")),
        ("WeasyPrint dark charts", lambda work: dark_charts(work, "weasyprint"), (*base, "weasyprint")),
        ("brand precedence and logo", precedence, (*base, "typst")),
        ("custom palette and metadata isolation", custom_palette, (*base, "typst")),
        ("custom fonts in Typst", lambda work: custom_fonts(work, "typst"), (*base, "typst")),
        ("custom fonts in WeasyPrint", lambda work: custom_fonts(work, "weasyprint"), (*base, "weasyprint")),
        ("chart filename with spaces", chart_spaces, (*base, "typst")),
        ("chart determinism and tampering", chart_tampering, ()),
        ("chart legend fits wide axes and labels", chart_legend_bounds, ()),
        ("editorial theme tokens and chart copy", editorial_tokens_and_chart_copy, ()),
        ("theme fonts in Typst", lambda work: editorial_title_rendering(work, "typst"), (*base, "typst")),
        ("theme fonts in WeasyPrint", lambda work: editorial_title_rendering(work, "weasyprint"), (*base, "weasyprint")),
        ("study guide layout in Typst", lambda work: study_guide_table(work, "typst"), (*base, "typst")),
        ("study guide layout in WeasyPrint", lambda work: study_guide_table(work, "weasyprint"), (*base, "weasyprint")),
        ("theme and component contrast in rendered PDFs", component_contrast, ("pandoc", "weasyprint")),
        ("Italian locale and chart data validation", chart_number_and_input, ()),
        ("brief incompatibility before render", brief_incompatible, (*base, "typst")),
        ("brief PDF counts and missing figures", brief_detects_losses, (*base, "weasyprint")),
        ("brief independent chart data pin", brief_pins_revised_data, (*base, "typst")),
        ("brief requires an ordinary image", required_image, (*base, "typst", "weasyprint")),
        ("revision keeps the brief", revision_keeps_brief, (*base, "typst")),
        ("normalize static diagram colors", normalize_graph, ()),
        ("profile-specific short prose advisory", short_line_advisory, ()),
    ]
    rows = []
    for name, check, dependencies in cases:
        missing = [exe for exe in dependencies if not shutil.which(os.environ.get("OMNIPDF_" + exe.upper(), exe))]
        if missing:
            rows.append({"name": name, "status": "skip", "detail": "Missing " + ", ".join(missing)})
            continue
        try:
            with tempfile.TemporaryDirectory(prefix="omnipdf brand café ") as path:
                detail = check(Path(path))
            rows.append({"name": name, "status": "pass", "detail": detail})
        except (AssertionError, OSError, ValueError, KeyError) as error:
            rows.append({"name": name, "status": "fail", "detail": str(error)})
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        for item in rows:
            print(f"{item['status'].upper()} {item['name']}: {item['detail']}")
    return 1 if any(row["status"] == "fail" for row in rows) else 2 if any(row["status"] == "skip" for row in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
