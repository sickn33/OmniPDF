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
    return "Verified Italian decimals and rejected changed CSV bytes, an invalid total and malformed rows"


def chart_legend_bounds(work):
    font = pdf.Font(fontfile=str(ROOT / "assets/fonts/SourceSans3-Regular.otf"))
    for kind, names in (
        ("line", ("Marketing investment", "International revenue", "Quarterly gross revenue")),
        ("bar", ("W" * 23, "M" * 23, "w" * 23)),
    ):
        csv = work / f"{kind}.csv"
        csv.write_text("category," + ",".join(names) + "\nA,999999999990,920000000000,990000000000\n"
                       "B,-10000000000,980000000000,1000000000000\n", encoding="utf-8")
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
        "executive-band": ("executive", "consulting", "nordic", "classic"),
        "classical": ("monograph", "academic", "formal", "botanical", "ivory"),
        "dark-deck": ("obsidian", "midnight"),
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
                if role not in {"style", "display"}:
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


def editorial_title_rendering(work):
    sys.path.insert(0, str(SCRIPTS))
    from authoring_config import theme_names, theme_tokens

    source = work / "title.md"
    source.write_text("---\ntitle: Quarterly review\n---\n\nThe board reviewed the quarterly results.\n",
                      encoding="utf-8")
    for theme in theme_names():
        target = work / f"{theme}.pdf"
        result = cli("typeset.py", source, target, "--engine", "typst", "--theme", theme)
        assert result.returncode == 0, (theme, result.stderr)
        tokens = theme_tokens(theme)
        serif_title = tokens["style"] == "monochrome" or tokens["display"] == "serif"
        family = "SourceSerif4" if serif_title else "SourceSans3"
        accented_title = tokens["style"] == "executive-band" and theme != "classic"
        title_color = tokens["accent"] if accented_title else tokens["ink"]
        with pdf.open(target) as document:
            assert_page_paper(document[0], tokens["paper"])
            titles = [span for block in document[0].get_text("dict")["blocks"]
                      for line in block.get("lines", []) for span in line["spans"]
                      if span["text"] == "Quarterly review"]
            assert titles and all(span["font"].startswith(family) and
                                  span["color"] == int(title_color[1:], 16) for span in titles), (theme, titles)
    return "Verified title font family and color in Typst PDFs for every curated theme"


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
        ("brand precedence and logo", precedence, (*base, "typst")),
        ("chart filename with spaces", chart_spaces, (*base, "typst")),
        ("chart determinism and tampering", chart_tampering, ()),
        ("chart legend fits wide axes and labels", chart_legend_bounds, ()),
        ("editorial theme tokens and chart copy", editorial_tokens_and_chart_copy, ()),
        ("editorial titles in rendered PDFs", editorial_title_rendering, (*base, "typst")),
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
