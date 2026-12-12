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
        "monochrome": ("bw", "grayscale", "inkwash"),
        "masthead": ("editorial", "financial", "magazine", "terracotta", "newspaper", "ochre", "vermilion", "gazette", "saffron", "terrazzo"),
        "swiss-grid": ("swiss", "technical", "minimal", "architectural", "clinical", "slate", "cobalt", "blueprint", "carbon", "mint", "signal", "glacier"),
        "executive-band": ("executive", "consulting", "nordic", "classic", "bordeaux", "evergreen", "crimson", "copper", "ocean", "amber", "indigo", "royal", "cerulean"),
        "classical": ("monograph", "academic", "formal", "botanical", "ivory", "sage", "parchment", "vellum", "cypress", "sepia"),
        "dark-deck": ("obsidian", "midnight", "graphite", "forest-dark", "plum", "nocturne", "espresso", "burgundy-dark", "terminal"),
        "study-guide": ("study-guide", "study-warm", "study-slate"),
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
        if theme in ("bw", "grayscale", "inkwash"):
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
        tokens = theme_tokens(theme)
        margins = ("--margins", "55", "40", "56", "52") if tokens["style"] == "study-guide" else ()
        layout = cli("check_layout.py", target, "--strict", *margins)
        assert layout.returncode == 0, (theme, layout.stdout, layout.stderr)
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


def lollipop_and_scatter(work):
    lolly_csv = work / "lolly.csv"
    lolly_csv.write_bytes(b"category,Delta\nNorth,18.5\nSouth,-6.0\nEast,11.0\nWest,0.0\n")
    lolly_spec = json_write(work / "lolly.chart.json", {
        "schema": 1, "type": "lollipop", "data": lolly_csv.name,
        "data_sha256": hashlib.sha256(lolly_csv.read_bytes()).hexdigest(),
        "alt": "Regional variance lollipop chart.", "unit": "Percent", "decimals": 1,
        "headline": "Regional shift", "source": "Source: pilot ledger",
    })
    lolly_svg = work / "lolly.svg"
    assert cli("chart.py", "build", lolly_spec, lolly_svg, "--theme", "cobalt").returncode == 0
    assert cli("chart.py", "check", lolly_spec, lolly_svg, "--theme", "cobalt").returncode == 0
    root = ElementTree.parse(lolly_svg).getroot()
    assert len(root.findall("{*}circle")) == 4
    texts = {node.text for node in root.findall("{*}text")}
    assert {"North", "South", "18.5", "-6.0", "Regional shift"} <= texts

    scat_csv = work / "scatter.csv"
    scat_csv.write_bytes(
        b"label,x,y,series\nAlpha,10,42,Core\nBeta,22,68,Core\nGamma,15,30,Pilot\nDelta,28,55,Pilot\nEpsilon,34,79,Edge\n"
    )
    scat_spec = json_write(work / "scatter.chart.json", {
        "schema": 1, "type": "scatter", "data": scat_csv.name,
        "data_sha256": hashlib.sha256(scat_csv.read_bytes()).hexdigest(),
        "alt": "Latency versus throughput scatter plot.", "unit": "Throughput (req/s)",
        "x_unit": "Latency (ms)", "decimals": 0, "headline": "System profile",
    })
    scat_svg = work / "scatter.svg"
    assert cli("chart.py", "build", scat_spec, scat_svg, "--theme", "nocturne").returncode == 0
    assert cli("chart.py", "check", scat_spec, scat_svg, "--theme", "nocturne").returncode == 0
    sroot = ElementTree.parse(scat_svg).getroot()
    # 3 distinct marker shapes (circle, rect, polygon) across points + legend
    assert len(sroot.findall("{*}circle")) >= 3
    assert len(sroot.findall("{*}rect")) >= 4  # background + 2 points + 1 legend
    assert len(sroot.findall("{*}polygon")) >= 2  # 1 point + 1 legend
    stexts = {node.text for node in sroot.findall("{*}text")}
    assert {"Throughput (req/s)", "Latency (ms)", "Core", "Pilot", "Edge", "System profile"} <= stexts

    # Reject >3 series in scatter
    bad_csv = work / "bad_scatter.csv"
    bad_csv.write_bytes(b"label,x,y,series\nA,1,2,S1\nB,2,3,S2\nC,3,4,S3\nD,4,5,S4\n")
    bad_spec = json_write(work / "bad_scatter.chart.json", {
        "schema": 1, "type": "scatter", "data": bad_csv.name,
        "data_sha256": hashlib.sha256(bad_csv.read_bytes()).hexdigest(),
        "alt": "Too many series.",
    })
    bad_run = cli("chart.py", "build", bad_spec, work / "bad.svg")
    assert bad_run.returncode == 1 and "at most three series" in bad_run.stderr

    # Slope chart (before vs after comparison)
    slope_csv = work / "slope.csv"
    slope_csv.write_bytes(b"category,2025,2026\nRetail,42,58\nDirect,35,31\nPartner,23,23\n")
    slope_spec = json_write(work / "slope.chart.json", {
        "schema": 1, "type": "slope", "data": slope_csv.name,
        "data_sha256": hashlib.sha256(slope_csv.read_bytes()).hexdigest(),
        "alt": "Channel share change from 2025 to 2026.", "unit": "Share (%)", "decimals": 0,
        "headline": "Channel mix shift",
    })
    slope_svg = work / "slope.svg"
    assert cli("chart.py", "build", slope_spec, slope_svg, "--theme", "evergreen").returncode == 0
    assert cli("chart.py", "check", slope_spec, slope_svg, "--theme", "evergreen").returncode == 0
    slroot = ElementTree.parse(slope_svg).getroot()
    assert len(slroot.findall("{*}circle")) == 6
    sltexts = {node.text for node in slroot.findall("{*}text")}
    assert {"2025", "2026", "Channel mix shift", "Share (%)"} <= sltexts

    # Embed all three in a Typst publication PDF on a dark theme
    md = work / "charts.md"
    md.write_text(
        "---\ntitle: Chart additions\n---\n\n"
        "![Regional shift.](lolly.chart.json)\n\n"
        "![System profile.](scatter.chart.json)\n\n"
        "![Channel mix shift.](slope.chart.json)\n\n" + REVIEW_TEXT,
        encoding="utf-8",
    )
    pdf_out = work / "charts.pdf"
    pub = cli("typeset.py", md, pdf_out, "--theme", "nocturne", "--engine", "typst", "--quality", "publication")
    assert pub.returncode == 0, pub.stderr
    assert evidence(pdf_out)["checks"]["layout"]["status"] == "pass"
    return "Verified lollipop, multi-series scatter and slope charts on light and dark themes with Typst publication QA"


def grouped_bullet_dumbbell(work):
    gh_csv = work / "gh.csv"
    gh_csv.write_bytes(b"category,Q1,Q2,Q3\nNorth,14,19,22\nSouth,11,13,17\nWest,8,12,15\n")
    gh_spec = json_write(work / "gh.chart.json", {
        "schema": 1, "type": "grouped_hbar", "data": gh_csv.name,
        "data_sha256": hashlib.sha256(gh_csv.read_bytes()).hexdigest(),
        "alt": "Quarterly orders by region.", "unit": "Orders", "decimals": 0,
        "headline": "Regional quarterly orders",
    })
    gh_svg = work / "gh.svg"
    assert cli("chart.py", "build", gh_spec, gh_svg, "--theme", "blueprint").returncode == 0
    assert cli("chart.py", "check", gh_spec, gh_svg, "--theme", "blueprint").returncode == 0
    assert {"North", "Q1", "Q2", "Q3", "Regional quarterly orders"} <= {
        n.text for n in ElementTree.parse(gh_svg).getroot().findall("{*}text")
    }

    bul_csv = work / "bullet.csv"
    bul_csv.write_bytes(b"category,actual,target,max\nRevenue,84,90,100\nRetention,92,88,100\nMargin,34,40,60\n")
    bul_spec = json_write(work / "bullet.chart.json", {
        "schema": 1, "type": "bullet", "data": bul_csv.name,
        "data_sha256": hashlib.sha256(bul_csv.read_bytes()).hexdigest(),
        "alt": "KPI scorecard against targets.", "unit": "Score", "decimals": 0,
        "headline": "Quarterly KPI targets", "locale": "it",
    })
    bul_svg = work / "bullet.svg"
    assert cli("chart.py", "build", bul_spec, bul_svg, "--theme", "crimson").returncode == 0
    assert cli("chart.py", "check", bul_spec, bul_svg, "--theme", "crimson").returncode == 0
    btexts = {n.text for n in ElementTree.parse(bul_svg).getroot().findall("{*}text")}
    assert {"84 / 90", "92 / 88", "Effettivo", "Obiettivo"} <= btexts

    bad_bul_csv = work / "bad_bullet.csv"
    bad_bul_csv.write_bytes(b"category,actual,target,max\nRevenue,120,90,100\n")
    bad_bul_spec = json_write(work / "bad_bullet.chart.json", {
        "schema": 1, "type": "bullet", "data": bad_bul_csv.name,
        "data_sha256": hashlib.sha256(bad_bul_csv.read_bytes()).hexdigest(),
        "alt": "Invalid bullet.",
    })
    bad_bul = cli("chart.py", "build", bad_bul_spec, work / "bad_bul.svg")
    assert bad_bul.returncode == 1 and "0 <= actual, target <= max" in bad_bul.stderr

    db_csv = work / "dumbbell.csv"
    db_csv.write_bytes(b"category,Baseline,Revised\nLatency,48,29\nThroughput,62,88\nError rate,18,7\n")
    db_spec = json_write(work / "dumbbell.chart.json", {
        "schema": 1, "type": "dumbbell", "data": db_csv.name,
        "data_sha256": hashlib.sha256(db_csv.read_bytes()).hexdigest(),
        "alt": "Before and after benchmark range.", "unit": "Index", "decimals": 0,
        "headline": "Benchmark shift",
    })
    db_svg = work / "dumbbell.svg"
    assert cli("chart.py", "build", db_spec, db_svg, "--theme", "espresso").returncode == 0
    assert cli("chart.py", "check", db_spec, db_svg, "--theme", "espresso").returncode == 0
    droot = ElementTree.parse(db_svg).getroot()
    assert len(droot.findall("{*}circle")) == 8  # 6 data dots + 2 legend dots
    assert {"Baseline", "Revised", "48", "29", "88"} <= {n.text for n in droot.findall("{*}text")}

    md = work / "more_charts.md"
    md.write_text(
        "---\ntitle: Extended chart suite\n---\n\n"
        "![Regional quarterly orders.](gh.chart.json)\n\n"
        "![Quarterly KPI targets.](bullet.chart.json)\n\n"
        "![Benchmark shift.](dumbbell.chart.json)\n\n" + REVIEW_TEXT,
        encoding="utf-8",
    )
    pdf_out = work / "more_charts.pdf"
    pub = cli("typeset.py", md, pdf_out, "--theme", "espresso", "--engine", "typst", "--quality", "publication")
    assert pub.returncode == 0, pub.stderr
    assert evidence(pdf_out)["checks"]["layout"]["status"] == "pass"
    return "Verified grouped_hbar, bullet and dumbbell charts with validation and dark-theme Typst publication QA"


def new_editorial_components(work, engine):
    source = work / "components.md"
    source.write_text(
        "---\ntitle: Release readiness review\n---\n\n"
        "::: {.warning}\n**Migration freeze.** Do not alter production schema during the cutover window.\n:::\n\n"
        "::: {.tip}\n**Fast verification.** Run the publication QA report before archiving the master copy.\n:::\n\n"
        ":::: {.comparison}\n"
        "::: {}\n**Current pipeline.** Manual table reconciliation took four hours per release cycle.\n:::\n"
        "::: {}\n**Automated pipeline.** Deterministic CSV pins verify every chart and table in twelve seconds.\n:::\n"
        "::::\n\n"
        "::: {.checklist}\n"
        "- Confirm all fifty editorial themes pass contrast checks.\n"
        "- Verify embedded fonts across Typst and WeasyPrint.\n"
        "- Archive the signed QA receipt with the final PDF.\n"
        ":::\n\n" + REVIEW_TEXT,
        encoding="utf-8",
    )
    target = work / f"components-{engine}.pdf"
    run = cli("typeset.py", source, target, "--theme", "evergreen", "--engine", engine, "--quality", "publication")
    assert run.returncode == 0, (engine, run.stderr)
    qa = evidence(target)
    assert qa["checks"]["layout"]["status"] == "pass"
    with pdf.open(target) as document:
        full_text = "\n".join(page.get_text() for page in document)
        for phrase in ("Migration freeze.", "Fast verification.", "Current pipeline", "Automated pipeline",
                       "Confirm all fifty editorial themes"):
            assert phrase in full_text, (engine, phrase)
    return f"Verified warning, tip, comparison and checklist components in {engine} under strict publication QA"


def heatmap_and_radar(work):
    hm_csv = work / "hm.csv"
    hm_csv.write_bytes(b"category,Q1,Q2,Q3,Q4\nNorth,12,24,36,48\nSouth,45,30,18,10\nEast,20,25,30,35\n")
    hm_spec = json_write(work / "hm.chart.json", {
        "schema": 1, "type": "heatmap", "data": hm_csv.name,
        "data_sha256": hashlib.sha256(hm_csv.read_bytes()).hexdigest(),
        "alt": "Quarterly regional activity matrix.", "unit": "Index", "decimals": 0,
        "headline": "Regional heatmap",
    })
    hm_svg = work / "hm.svg"
    assert cli("chart.py", "build", hm_spec, hm_svg, "--theme", "plum").returncode == 0
    assert cli("chart.py", "check", hm_spec, hm_svg, "--theme", "plum").returncode == 0
    hm_texts = {n.text for n in ElementTree.parse(hm_svg).getroot().findall("{*}text")}
    assert {"North", "South", "East", "Q1", "Q4", "10", "48", "Regional heatmap"} <= hm_texts

    rad_csv = work / "radar.csv"
    rad_csv.write_bytes(
        b"category,Current,Target\nSpeed,72,90\nAccuracy,88,95\nCoverage,64,85\nReliability,91,95\nClarity,80,90\n"
    )
    rad_spec = json_write(work / "radar.chart.json", {
        "schema": 1, "type": "radar", "data": rad_csv.name,
        "data_sha256": hashlib.sha256(rad_csv.read_bytes()).hexdigest(),
        "alt": "Five-axis capability comparison.", "unit": "Score", "decimals": 0,
        "headline": "Capability profile",
    })
    rad_svg = work / "radar.svg"
    assert cli("chart.py", "build", rad_spec, rad_svg, "--theme", "cobalt").returncode == 0
    assert cli("chart.py", "check", rad_spec, rad_svg, "--theme", "cobalt").returncode == 0
    rroot = ElementTree.parse(rad_svg).getroot()
    assert len(rroot.findall("{*}polygon")) == 6  # 4 grid rings + 2 data polygons
    assert {"Speed", "Accuracy", "Current", "Target", "Capability profile"} <= {
        n.text for n in rroot.findall("{*}text")
    }

    bad_rad_csv = work / "bad_radar.csv"
    bad_rad_csv.write_bytes(b"category,Score\nA,-5\nB,10\nC,15\n")
    bad_rad_spec = json_write(work / "bad_radar.chart.json", {
        "schema": 1, "type": "radar", "data": bad_rad_csv.name,
        "data_sha256": hashlib.sha256(bad_rad_csv.read_bytes()).hexdigest(),
        "alt": "Invalid radar.",
    })
    bad_rad = cli("chart.py", "build", bad_rad_spec, work / "bad_rad.svg")
    assert bad_rad.returncode == 1 and "nonnegative" in bad_rad.stderr

    md = work / "matrix_radar.md"
    md.write_text(
        "---\ntitle: Matrix and profile analysis\n---\n\n"
        "![Regional heatmap.](hm.chart.json)\n\n"
        "![Capability profile.](radar.chart.json)\n\n" + REVIEW_TEXT,
        encoding="utf-8",
    )
    pdf_out = work / "matrix_radar.pdf"
    pub = cli("typeset.py", md, pdf_out, "--theme", "plum", "--engine", "typst", "--quality", "publication")
    assert pub.returncode == 0, pub.stderr
    assert evidence(pdf_out)["checks"]["layout"]["status"] == "pass"
    return "Verified heatmap and radar charts on light and dark themes with Typst publication QA"


def funnel_and_box_plot(work):
    fn_csv = work / "funnel.csv"
    fn_csv.write_bytes(b"category,Users\nVisits,1000\nSignups,420\nActivated,210\nPaid,85\n")
    fn_spec = json_write(work / "funnel.chart.json", {
        "schema": 1, "type": "funnel", "data": fn_csv.name,
        "data_sha256": hashlib.sha256(fn_csv.read_bytes()).hexdigest(),
        "alt": "Acquisition conversion funnel.", "unit": "Accounts", "decimals": 0,
        "headline": "Conversion funnel",
    })
    fn_svg = work / "funnel.svg"
    assert cli("chart.py", "build", fn_spec, fn_svg, "--theme", "ocean").returncode == 0
    assert cli("chart.py", "check", fn_spec, fn_svg, "--theme", "ocean").returncode == 0
    ftexts = {n.text for n in ElementTree.parse(fn_svg).getroot().findall("{*}text")}
    assert {"Visits", "Paid", "1,000 (100.0%)", "85 (8.5%)", "Conversion funnel"} <= ftexts

    bp_csv = work / "box.csv"
    bp_csv.write_bytes(
        b"category,min,q1,median,q3,max\nNode A,12,24,31,40,58\nNode B,15,28,38,49,64\nNode C,9,18,22,29,41\n"
    )
    bp_spec = json_write(work / "box.chart.json", {
        "schema": 1, "type": "box_plot", "data": bp_csv.name,
        "data_sha256": hashlib.sha256(bp_csv.read_bytes()).hexdigest(),
        "alt": "Latency distribution by cluster node.", "unit": "ms", "decimals": 0,
        "headline": "Cluster latency spread",
    })
    bp_svg = work / "box.svg"
    assert cli("chart.py", "build", bp_spec, bp_svg, "--theme", "graphite").returncode == 0
    assert cli("chart.py", "check", bp_spec, bp_svg, "--theme", "graphite").returncode == 0
    broot = ElementTree.parse(bp_svg).getroot()
    assert len(broot.findall("{*}rect")) == 4  # background + 3 IQR boxes
    assert {"Node A", "Node B", "Node C", "Cluster latency spread"} <= {n.text for n in broot.findall("{*}text")}

    bad_bp_csv = work / "bad_box.csv"
    bad_bp_csv.write_bytes(b"category,min,q1,median,q3,max\nBroken,20,10,30,40,50\n")
    bad_bp_spec = json_write(work / "bad_box.chart.json", {
        "schema": 1, "type": "box_plot", "data": bad_bp_csv.name,
        "data_sha256": hashlib.sha256(bad_bp_csv.read_bytes()).hexdigest(),
        "alt": "Invalid box plot.",
    })
    bad_bp = cli("chart.py", "build", bad_bp_spec, work / "bad_bp.svg")
    assert bad_bp.returncode == 1 and "min <= q1 <= median <= q3 <= max" in bad_bp.stderr

    md = work / "funnel_box.md"
    md.write_text(
        "---\ntitle: Funnel and distribution review\n---\n\n"
        "![Conversion funnel.](funnel.chart.json)\n\n"
        "![Cluster latency spread.](box.chart.json)\n\n" + REVIEW_TEXT,
        encoding="utf-8",
    )
    pdf_out = work / "funnel_box.pdf"
    pub = cli("typeset.py", md, pdf_out, "--theme", "graphite", "--engine", "typst", "--quality", "publication")
    assert pub.returncode == 0, pub.stderr
    assert evidence(pdf_out)["checks"]["layout"]["status"] == "pass"
    return "Verified funnel and box_plot charts with validation and dark-theme Typst publication QA"


def stacked_and_diverging_hbar(work):
    sh_csv = work / "sh.csv"
    sh_csv.write_bytes(b"category,Core,Add-on,Services\nEnterprise,45,20,15\nMid-market,30,18,12\nSMB,22,10,5\n")
    sh_spec = json_write(work / "sh.chart.json", {
        "schema": 1, "type": "stacked_hbar", "data": sh_csv.name,
        "data_sha256": hashlib.sha256(sh_csv.read_bytes()).hexdigest(),
        "alt": "Revenue mix by segment.", "unit": "EUR k", "decimals": 0,
        "headline": "Segment revenue mix",
    })
    sh_svg = work / "sh.svg"
    assert cli("chart.py", "build", sh_spec, sh_svg, "--theme", "copper").returncode == 0
    assert cli("chart.py", "check", sh_spec, sh_svg, "--theme", "copper").returncode == 0
    assert {"Enterprise", "80", "60", "37", "Core", "Services"} <= {
        n.text for n in ElementTree.parse(sh_svg).getroot().findall("{*}text")
    }

    dv_csv = work / "dv.csv"
    dv_csv.write_bytes(b"category,Disagree,Agree\nClarity,12,74\nSpeed,18,68\nReliability,8,82\n")
    dv_spec = json_write(work / "dv.chart.json", {
        "schema": 1, "type": "diverging_hbar", "data": dv_csv.name,
        "data_sha256": hashlib.sha256(dv_csv.read_bytes()).hexdigest(),
        "alt": "User sentiment balance.", "unit": "Percent", "decimals": 0,
        "headline": "Survey balance",
    })
    dv_svg = work / "dv.svg"
    assert cli("chart.py", "build", dv_spec, dv_svg, "--theme", "forest-dark").returncode == 0
    assert cli("chart.py", "check", dv_spec, dv_svg, "--theme", "forest-dark").returncode == 0
    assert {"Clarity", "Disagree", "Agree", "12", "74", "82"} <= {
        n.text for n in ElementTree.parse(dv_svg).getroot().findall("{*}text")
    }

    md = work / "hbar20.md"
    md.write_text(
        "---\ntitle: Horizontal chart extensions\n---\n\n"
        "![Segment revenue mix.](sh.chart.json)\n\n"
        "![Survey balance.](dv.chart.json)\n\n" + REVIEW_TEXT,
        encoding="utf-8",
    )
    pdf_out = work / "hbar20.pdf"
    pub = cli("typeset.py", md, pdf_out, "--theme", "forest-dark", "--engine", "typst", "--quality", "publication")
    assert pub.returncode == 0, pub.stderr
    assert evidence(pdf_out)["checks"]["layout"]["status"] == "pass"
    return "Verified stacked_hbar and diverging_hbar charts on light and dark themes with Typst publication QA"


def theme_specimen_catalog(work):
    out = work / "specimen.pdf"
    run = cli("theme_specimen.py", out, "--style", "dark-deck")
    assert run.returncode == 0, run.stderr
    info = json.loads(run.stdout)
    assert info["count"] == 9 and set(info["themes"]) == {
        "obsidian", "midnight", "graphite", "forest-dark", "plum", "nocturne", "espresso", "burgundy-dark", "terminal"
    }
    with pdf.open(out) as document:
        assert len(document) == 3
        text = "\n".join(page.get_text() for page in document)
        for name in info["themes"]:
            assert name in text, name
    # Refuse overwriting an existing output path
    again = cli("theme_specimen.py", out, "--themes", "classic")
    assert again.returncode == 1 and "Output already exists" in again.stderr
    return "Verified theme_specimen.py PDF generation, style filtering and fresh-output protection"


def chart_specimen_catalog(work):
    for theme in ("evergreen", "nocturne"):
        out = work / f"charts-{theme}.pdf"
        run = cli("chart_specimen.py", out, "--theme", theme)
        assert run.returncode == 0, run.stderr
        info = json.loads(run.stdout)
        assert info["count"] == 20 and info["theme"] == theme
        with pdf.open(out) as document:
            assert len(document) == 10
    return "Verified chart_specimen.py builds all 20 deterministic charts on light and dark themes"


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
        ("lollipop and scatter charts", lollipop_and_scatter, (*base, "typst")),
        ("grouped_hbar, bullet and dumbbell charts", grouped_bullet_dumbbell, (*base, "typst")),
        ("new editorial components in Typst", lambda work: new_editorial_components(work, "typst"), (*base, "typst")),
        ("new editorial components in WeasyPrint", lambda work: new_editorial_components(work, "weasyprint"), (*base, "weasyprint")),
        ("heatmap and radar charts", heatmap_and_radar, (*base, "typst")),
        ("funnel and box_plot charts", funnel_and_box_plot, (*base, "typst")),
        ("stacked_hbar and diverging_hbar charts", stacked_and_diverging_hbar, (*base, "typst")),
        ("theme specimen PDF catalog", theme_specimen_catalog, ("typst",)),
        ("chart specimen PDF catalog", chart_specimen_catalog, ("typst",)),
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
