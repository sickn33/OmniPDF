"""Verify recovered projects, research, rendering adapters, native forms and Word."""

if not __debug__:
    raise SystemExit("Run regressions without -O or PYTHONOPTIMIZE so all checks execute.")


import argparse
import asyncio
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile

import pymupdf as pdf

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "scripts"


def cli(tool, *args):
    return subprocess.run([sys.executable, SKILL / tool, *args], capture_output=True, encoding="utf-8", timeout=150)


def data(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def ready(proc):
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def resume(work):
    source = work / "report.md"
    shutil.copyfile(ROOT / "examples/first-report.md", source)
    target = work / "candidate.pdf"
    state = work / "state.json"
    assert cli("typeset.py", source, target, "--quality", "publication", "--engine", "typst").returncode == 0
    evidence = work / "evidence.txt"
    approved_evidence = "Complete test budget."
    evidence.write_text(approved_evidence, encoding="utf-8")
    register = data(work / "sources.json", {"schema": 1, "sources": [
        {"id": "budget", "location": "evidence.txt", "version": "1", "consultation": "full-text",
         "sha256": hashlib.sha256(evidence.read_bytes()).hexdigest()}], "claims": []})
    approved_register = register.read_bytes()
    register.write_text("{}", encoding="utf-8")
    init = cli("project_state.py", state, "init", "--manuscript", "report.md", "--sources", "sources.json")
    assert init.returncode == 1 and not state.exists()
    register.write_bytes(approved_register)
    ready(cli("project_state.py", state, "init", "--manuscript", "report.md", "--sources", "sources.json"))
    ready(cli("project_state.py", state, "note", "decision", "Approve the pilot budget layout."))
    attach = (state, "attach", "candidate.pdf", "candidate.qa.json", "--previews", "candidate.qa-pages")
    assert ready(cli("project_state.py", *attach))["remaining_pages"] == [1]
    result = ready(cli("project_state.py", state, "review", "--page", "1"))
    categories = result["remaining_manual_checks"]
    category = categories[0]
    for outcome in ("fail", "pending"):
        result = ready(cli("project_state.py", state, "review", "--check", category, outcome, "Synthetic review fixture."))
        assert result["status"] == "in-review" and category in result["remaining_manual_checks"]
        assert cli("project_state.py", state, "receipt", "unready.json").returncode == 1
        assert not (work / "unready.json").exists()
    for item in categories:
        ready(cli("project_state.py", state, "review", "--check", item, "pass", "Synthetic review fixture."))
    legacy = json.loads(state.read_text())
    legacy["review"]["manual_review"][category] = "Old review note"
    legacy_path = data(work / "legacy-manual.json", legacy)
    assert category in ready(cli("project_state.py", legacy_path, "status"))["remaining_manual_checks"]
    assert cli("project_state.py", legacy_path, "receipt", "legacy-result.json").returncode == 1
    result = ready(cli("project_state.py", *attach))
    assert result["status"] == "review-complete" and not result["remaining_pages"]
    approved_register = register.read_bytes()
    previous = state.read_bytes()
    register.write_text("{}", encoding="utf-8")
    rejected = cli("project_state.py", state, "reopen", "Accept revision")
    assert rejected.returncode == 1 and state.read_bytes() == previous
    register.write_bytes(approved_register + b"\n")
    result = ready(cli("project_state.py", state, "status"))
    assert result["status"] == "stale" and result["changed_files"] == ["sources.json"]
    assert cli("project_state.py", state, "receipt", "changed-register.json").returncode == 1
    assert not (work / "changed-register.json").exists()
    register.write_bytes(approved_register)
    evidence.write_text("Changed test budget.", encoding="utf-8")
    for issue in ("changed", "missing"):
        result = ready(cli("project_state.py", state, "status"))
        assert result["status"] == "stale" and result["source_register"]["source_changes"] == [
            {"source": "budget", "issue": issue}]
        rejected = cli("project_state.py", state, "receipt", "changed-sources.json")
        assert rejected.returncode == 1 and "source register" in rejected.stderr
        assert not (work / "changed-sources.json").exists()
        evidence.unlink(missing_ok=True)
    evidence.write_text(approved_evidence, encoding="utf-8")
    assert ready(cli("project_state.py", state, "receipt", "review.json"))["status"] == "verified-delivery"
    source.write_text(source.read_text() + "\nThe later edit changes the build.\n", encoding="utf-8")
    result = ready(cli("project_state.py", state, "status"))
    assert result["status"] == "stale" and result["changed_files"] == ["report.md"]
    assert cli("project_state.py", state, "receipt", "stale.json").returncode == 1
    revised = work / "revised.pdf"
    assert cli("typeset.py", source, revised, "--quality", "publication", "--engine", "typst").returncode == 0
    assert ready(cli("project_state.py", state, "attach", "revised.pdf", "revised.qa.json",
                     "--previews", "revised.qa-pages"))["remaining_pages"] == [1]
    return "Recovered review progress and blocked receipts for nonpassing checks, stale evidence and a changed manuscript"


def supporting_revision(work):
    source = work / "report.md"
    source.write_text("---\ntitle: Asset review\nlang: en\n---\n\n# Findings\n\n"
                      "The approved figure uses a solid fill to make the revision visible.\n\n"
                      "![A square](figure.svg)\n\n"
                      "Compare the fill with the approved version before recording the review.\n", encoding="utf-8")
    asset = work / "figure.svg"
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="72" height="72">'
           '<rect width="72" height="72" fill="{}"/></svg>')
    asset.write_text(svg.format("#245663"), encoding="utf-8")
    state = work / "state.json"
    ready(cli("project_state.py", state, "init", "--manuscript", "report.md", "--input", "figure.svg"))

    def build(name):
        run = cli("typeset.py", source, work / f"{name}.pdf", "--quality", "publication", "--engine", "typst")
        qa = json.loads((work / f"{name}.qa.json").read_text())
        assert run.returncode == 0, (run.stderr, qa)
        assert {"path": "figure.svg", "sha256": hashlib.sha256(asset.read_bytes()).hexdigest()} in qa["build_inputs"]
        return state, "attach", f"{name}.pdf", f"{name}.qa.json", "--previews", f"{name}.qa-pages"

    attach = build("first")
    result = ready(cli("project_state.py", *attach))
    ready(cli("project_state.py", state, "review", "--page", "1"))
    for category in result["remaining_manual_checks"]:
        ready(cli("project_state.py", state, "review", "--check", category, "pass", "Reviewed the synthetic figure."))
    assert ready(cli("project_state.py", *attach))["status"] == "review-complete"
    legacy = json.loads(state.read_text())
    del legacy["build"]["bound_supporting_files"]
    legacy_path = data(work / "legacy.json", legacy)
    assert ready(cli("project_state.py", legacy_path, "status"))["unbound_supporting_files"] == ["figure.svg"]
    assert cli("project_state.py", legacy_path, "receipt", "legacy-receipt.json").returncode == 1
    asset.write_text(svg.format("#d0e7e5"), encoding="utf-8")
    previous = state.read_bytes()
    rejected = cli("project_state.py", *attach)
    assert rejected.returncode == 1 and "reopen" in rejected.stderr and state.read_bytes() == previous
    status = ready(cli("project_state.py", state, "status"))
    assert status["status"] == "stale" and status["changed_files"] == ["figure.svg"]
    assert cli("project_state.py", state, "receipt", "stale.json").returncode == 1
    assert ready(cli("project_state.py", state, "reopen", "Accept the new asset."))["status"] == "planning"
    rejected = cli("project_state.py", *attach)
    assert rejected.returncode == 1 and "does not match an input recorded by the build" in rejected.stderr
    result = ready(cli("project_state.py", *build("fresh")))
    assert result["status"] == "in-review" and result["remaining_pages"] == [1]
    return "An accepted asset revision requires a matching build and renews the review"


def sources(work):
    ledger = work / "ledger.txt"
    ledger.write_text("Complete log, 41 readings.", encoding="utf-8")
    register = data(work / "sources.json", {"schema": 1, "sources": [
        {"id": "log", "location": "ledger.txt", "version": "2026-12", "consultation": "full-text",
         "sha256": hashlib.sha256(ledger.read_bytes()).hexdigest()}],
        "claims": [{"id": "readings", "section": "Results", "text": "41 readings",
                    "evidence": [{"source": "log", "locator": "Paragraph 1"}]},
                   {"id": "missing", "section": "Results", "text": "62% attributed to the second channel"}]})
    for invalid in ({"schema": True}, {"sources": {}}, {"claims": ""}, {"claims": [1]}, {"sources": [[]]}):
        malformed = data(work / "malformed.json", {"schema": 1, "sources": [], "claims": [], **invalid})
        rejected = cli("source_register.py", malformed)
        assert rejected.returncode == 1 and not rejected.stdout, invalid
    initial = cli("source_register.py", register)
    assert initial.returncode == 2 and json.loads(initial.stdout)["claims"][0]["status"] == "linked"
    ledger.write_text("Complete log, 42 readings.", encoding="utf-8")
    altered = cli("source_register.py", register)
    assert altered.returncode == 2 and json.loads(altered.stdout)["source_changes"] == [{"source": "log", "issue": "changed"}]
    original, revision = work / "base.md", work / "new.md"
    original.write_text("The approved value is 41.", encoding="utf-8")
    revision.write_text("Approved value: 42.", encoding="utf-8")
    result = ready(cli("editorial_review.py", original, "--revision", revision, "--sources", register))
    assert any(item["category"] == "protected-details" and item["removed"] == {"41": 1} for item in result["observations"])
    assert any(item["category"] == "source" and item["id"] == "missing" for item in result["observations"])
    return "Linked consulted passages, flagged changed and missing evidence, and detected an altered amount"


def signed_numbers(work):
    original, revision = work / "original.md", work / "revised.md"
    original.write_text("Rates: -5.2%, −41 euro, 1e3, $−25, −.4E−2, 1 500‰. Date: 2026-12-04.", encoding="utf-8")
    revision.write_text("Rates: +5.2%, 41 euro, 1e6, $+25, +.4E−2, 1 600‰. Date: 2026-12-04.", encoding="utf-8")
    result = ready(cli("editorial_review.py", original, "--revision", revision))
    difference = next(item for item in result["observations"] if item["category"] == "protected-details")
    assert set(difference["removed"]) == {"-5.2%", "−41", "1e3", "$−25", "−.4E−2", "1 500‰"}, difference
    assert set(difference["added"]) == {"+5.2%", "41", "1e6", "$+25", "+.4E−2", "1 600‰"}, difference
    return "Detected polarity, exponent and grouped-number revisions while preserving the date"


def brand_network(_work):
    import io
    import socket
    from unittest.mock import patch

    sys.path.insert(0, str(SKILL))
    from brand_extract import open_website

    def addresses(host, port, **kwargs):
        ip = "8.8.8.8" if host == "public.test" else "127.0.0.1"
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))]

    with patch("socket.getaddrinfo", side_effect=addresses), patch("socket.socket") as socket_factory:
        connection = socket_factory.return_value
        class RedirectStream(io.BytesIO):
            def read(self, *args):
                raise AssertionError("Redirect response body was read")

        connection.makefile.return_value = RedirectStream(
            b"HTTP/1.1 302 Found\r\nLocation: http://private.test/\r\nContent-Length: 3000000\r\n\r\n")
        for host in ("private.test", "public.test"):
            try:
                open_website("http://" + host)
            except ValueError as error:
                assert "public IP" in str(error), error
            else:
                raise AssertionError("Private destination accepted")
        assert connection.makefile.return_value.closed
        connection.connect.assert_called_once_with(("8.8.8.8", 80))
    return "Direct and redirected private destinations were rejected before connection"


def workspace_packages(work):
    source, output = work / "packages.md", work / "packages.pdf"
    source.write_text('```{=typst}\n#import "@preview/example:0.1.0"\n```\n', encoding="utf-8")
    result = cli("typeset.py", source, output, "--workspace-root", work, "--engine", "typst")
    assert result.returncode and not output.exists(), result
    # The downloader must fail while reading the CA directory, before connecting.
    directory_error = "os error 5" if os.name == "nt" else "os error 21"
    assert directory_error in result.stderr and "example:0.1.0" in result.stderr, result.stderr
    return "Typst registry lookup failed locally before connecting"


def workspace_weasy_environment(work):
    source, output = work / "source.html", work / "result.pdf"
    source.write_text('<html lang="en"><title>Standalone</title><p>Selected renderer</p></html>',
                      encoding="utf-8")
    # The calling Python has no site-packages. Only the selected CLI's own
    # interpreter can import WeasyPrint and install the workspace fetcher.
    result = subprocess.run([sys.executable, "-S", SKILL / "typeset.py", source, output,
                             "--workspace-root", work, "--engine", "weasyprint"],
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    with pdf.open(output) as document:
        assert "Selected renderer" in document[0].get_text()
    return "Rendered with the selected WeasyPrint installation from a Python without site-packages"


def brand_graph(work):
    html = work / "site.html"
    html.write_text('<title>Harbor Company</title><meta name="theme-color" content="#654321">'
                    '<style>p{font-family:Source Sans 3,sans-serif}</style><img alt="Logo" src="/wordmark.png">')
    answer = ready(cli("brand_extract.py", "--html", html, "--base-url", "https://example.org"))
    assert answer["status"] == "needs-brand-review" and answer["color_candidates"][0] == "#654321"
    assert answer["font_candidates"][0] == "Source Sans 3" and answer["logo_candidates"] == ["https://example.org/wordmark.png"]
    svg = work / "diagram.svg"
    graph = """<svg xmlns="http://www.w3.org/2000/svg"><g data-omni-node="a" data-omni-box="0 0 20 20"/>
    <g data-omni-node="b" data-omni-box="90 0 20 20"/><g data-omni-node="c" data-omni-box="40 30 20 20"/>
    <path data-omni-edge="a-b" data-omni-from="a" data-omni-to="b" data-omni-segment="20 10 90 10"/></svg>"""
    svg.write_text(graph)
    assert ready(cli("diagram_geometry.py", svg))["status"] == "pass"
    svg.write_text(graph.replace("40 30 20 20", "40 0 20 20"))
    collision = cli("diagram_geometry.py", svg)
    assert collision.returncode == 1 and json.loads(collision.stdout)["findings"][0]["code"] == "edge-crosses-node"
    return "Extracted a reviewable website palette and found a connecting edge that crossed an unrelated node"


def static_form(work):
    source = work / "static.pdf"
    with pdf.open() as document:
        for rotation in (0, 90, 180, 270):
            page = document.new_page(width=320, height=266)
            page.insert_text((37, 45), "Application register")
            page.set_cropbox(pdf.Rect(10, 10, 305, 253))
            page.set_rotation(rotation)
        document.save(source)
    fields = [{"id": f"field-{n}", "page": n, "rect": [80, 95, 205, 127], "value": f"Entry {n}"} for n in range(1,5)]
    mapping = data(work / "mapping.json", {"schema": 1, "fields": fields})
    preview = work / "previews"
    approval = ready(cli("static_form.py", "preview", source, mapping, preview))["approval"]
    assert len(list(preview.glob("*.png"))) == 4
    output = work / "filled.pdf"
    assert ready(cli("static_form.py", "fill", source, mapping, output, "--approval", approval))["fields"] == 4
    with pdf.open(output) as document:
        for index, page in enumerate(document, 1):
            area = page.search_for(f"Entry {index}")[0] * page.rotation_matrix
            assert area.width > area.height and pdf.Rect(fields[index-1]["rect"]).contains(area)
    fields[0]["rect"][2] = 87
    data(mapping, {"schema": 1, "fields": fields})
    assert "approval" in cli("static_form.py", "fill", source, mapping, work/"stale.pdf", "--approval", approval).stderr
    assert "does not fit" in cli("static_form.py", "preview", source, mapping, work/"overflow").stderr
    return "Checked placement on four cropped rotations and rejected stale approval and text overflow"


def svg_math(work):
    source = work / "math.md"
    source.write_text("""
# Calculation

The adjusted value follows [$E=mc^2$]{alt="Energy equals mass times speed of light squared"}. Confirm the units on both sides before copying the calculated result.

[$$x=\\frac{3}{2}$$]{alt="x equals three halves"}

Retain the formula and its explanation together. The typeset result should keep the fraction bar and preserve the formula for a reader using assistive technology.
""", encoding="utf-8")
    output = work / "math.pdf"
    result = cli("typeset.py", source, output, "--engine", "weasyprint", "--profile", "manual",
                 "--math-svg", "--quality", "publication")
    assert result.returncode == 0, result.stderr
    report = json.loads(output.with_suffix(".qa.json").read_text())
    assert len(report["checks"]["math_svg"]["equations"]) == 2
    with pdf.open(output) as document:
        alts = {document.xref_get_key(xref, "Alt")[1] for xref in range(1, document.xref_length())}
        assert {"Energy equals mass times speed of light squared", "x equals three halves"} <= alts
    source.write_text(source.read_text().replace("E=mc^2", "\\unrecognizedOmniCommand"), encoding="utf-8")
    assert "MathJax could not render" in cli("typeset.py", source, work/"broken.pdf", "--engine",
                                             "weasyprint", "--profile", "manual", "--math-svg").stderr
    return "WeasyPrint rendered inline and block equations with tagged alternatives and stopped on invalid TeX"


def extra_charts(work):
    for kind, csv in (
        ("hbar", "category,Revenue\nA,40\nB,-20\n"),
        ("donut", "category,Revenue\nA,40\nB,30\nC,30\n"),
        ("candlestick", "category,open,high,low,close\nDay 1,40,52,34,48\nDay 2,48,54,30,37\n"),
    ):
        raw = csv.encode()
        values = work / f"{kind}.csv"
        values.write_bytes(raw)
        spec = data(work / f"{kind}.json", {"schema": 1, "type": kind, "data": values.name, "alt": "Test values",
                                          "data_sha256": hashlib.sha256(raw).hexdigest()})
        svg = work / f"{kind}.svg"
        ready(cli("chart.py", "build", spec, svg))
        assert ready(cli("chart.py", "check", spec, svg))["status"] == "verified"
    return "Horizontal bars, an annular share chart and candlestick marks rebuilt from pinned data"


def word(work):
    from docx import Document

    source = work / "source.md"
    source.write_text("# Ledger\n\nThe budget remains 41 units.\n\n| Record | Value |\n|---|---:|\n| Test | 41 |\n")
    first = work / "first.docx"
    assert ready(cli("docx_delivery.py", source, first, work/"first.pdf", "--expect-text", "41 units"))["status"] == "exported"
    edited = work / "word-edited.docx"
    document = Document(first)
    paragraph = next(paragraph for paragraph in document.paragraphs if "41 units" in paragraph.text)
    paragraph.text = paragraph.text.replace("41 units", "43 units")
    document.save(edited)
    reviewed = work / "reviewed.docx"
    result = ready(cli("docx_delivery.py", edited, reviewed, work/"revised.pdf",
                       "--comment", "Ledger", "Cross-check the ledger.", "--replace", "43 units", "44 units"))
    assert result["tracked_changes"] == 2 and result["comments_added"] == 1
    with ZipFile(reviewed) as package:
        markup = package.read("word/document.xml")
        assert b"<w:del " in markup and b"<w:ins " in markup and "word/comments.xml" in package.namelist()
    assert len(Document(reviewed).tables) == 1
    return "Re-exported a subsequent Word edit, preserved its table and recorded a comment and tracked replacement"


def word_run_assets(work):
    from docx import Document

    document = Document()
    with pdf.open() as image:
        page = image.new_page(width=40, height=20)
        page.draw_rect(page.rect, fill=(.1, .3, .6))
        page.get_pixmap().save(work / "figure.png")
    run = document.add_paragraph().add_run("Commented text ")
    run.bold = True
    run.add_picture(str(work / "figure.png"))
    run.add_text("41 units plus notes.")
    source = work / "mixed.docx"
    document.save(source)
    original_media = (work / "figure.png").read_bytes()
    for name, options in (("comment", ("--comment", "Commented text", "Check the heading.")),
                          ("replacement", ("--replace", "41 units", "44 units")),
                          ("combined", ("--comment", "Commented text", "Heading reviewed.",
                                        "--replace", "41 units", "44 units"))):
        reviewed, rendered = work / f"{name}.docx", work / f"{name}.pdf"
        ready(cli("docx_delivery.py", source, reviewed, rendered, *options))
        with ZipFile(reviewed) as package:
            assert package.read("word/media/image1.png") == original_media
            markup = package.read("word/document.xml")
            anchor = markup.index(b"<w:drawing>")
            assert markup.index(b"Commented text") < anchor < markup.index(b"41 units")
            assert markup.count(b"<w:drawing>") == 1
        with pdf.open(rendered) as output:
            assert output[0].get_image_info() and ("44 units" if "--replace" in options else "41 units") in output[0].get_text()
    refused = cli("docx_delivery.py", source, work / "crossing.docx", work / "crossing.pdf",
                  "--replace", "text 41 units", "revised text")
    assert refused.returncode == 1 and "cannot cross" in refused.stderr and not (work / "crossing.docx").exists()
    return "Comments and tracked changes retained the inline image and its position in Word and PDF"


def discovery(work):
    themes = ready(cli("typeset.py", "--list-themes"))
    catalog = json.loads((ROOT / "assets/themes.json").read_text(encoding="utf-8"))
    assert [row["name"] for row in themes["themes"]] == sorted(catalog)
    for row in themes["themes"]:
        tokens = catalog[row["name"]]
        assert all(row[key] == tokens[key] for key in ("style", "display", "paper", "ink", "accent"))
        for key in ("heading_font", "body_font", "mono_font"):
            assert row[key] and row[key] == tokens.get(key, row[key])
    assert len(themes["profile_defaults"]) == 12 and themes["profile_defaults"]["report"] == "executive"
    assert set(themes["profile_defaults"].values()) <= catalog.keys()
    fonts = ready(cli("typeset.py", "--list-fonts"))
    families = {row["family"]: row for row in fonts["families"]}
    assert len(families) == 16 and [row["family"] for row in fonts["families"]] == sorted(families)
    assert families["Barlow Condensed"]["weights"] == [400, 700]
    assert families["Source Serif 4"] == {"family": "Source Serif 4", "faces": 4,
                                         "weights": [400, 700], "styles": ["italic", "normal"]}
    assert ready(cli("typeset.py", "--list-themes", "--list-fonts")) == {**themes, **fonts}
    charts = ready(cli("typeset.py", "--list-charts"))
    assert len(charts["charts"]) == 20 and {"heatmap", "radar", "funnel", "box_plot", "stacked_hbar", "diverging_hbar"} <= {
        c["type"] for c in charts["charts"]
    }
    assert "x_unit" in charts["spec_fields"]
    components = ready(cli("typeset.py", "--list-components"))
    assert len(components["components"]) == 14 and {"warning", "tip", "comparison", "checklist"} <= {
        c["class"] for c in components["components"]
    }
    profiles = ready(cli("typeset.py", "--list-profiles"))
    assert len(profiles["profiles"]) == 12 and any(
        p["name"] == "scientific-article" and p["engines"] == ["typst"] for p in profiles["profiles"]
    )
    assert ready(cli("typeset.py", "--list-themes", "--list-fonts", "--list-charts", "--list-components", "--list-profiles")) == {
        **themes, **fonts, **charts, **components, **profiles
    }
    for args in ((), (work / "source.md",)):
        assert cli("typeset.py", *args).returncode == 2
    return (f"Discovered {len(catalog)} themes, {len(charts['charts'])} chart types, "
            f"{len(components['components'])} components, profile defaults and {len(families)} bundled font families")


def mcp_check(work):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    shutil.copyfile(ROOT / "examples/first-report.md", work/"report.md")

    async def probe():
        params = StdioServerParameters(command=sys.executable,
                                       args=[str(SKILL/"mcp_server.py"), "--workspace", str(work)],
                                       env=dict(os.environ))
        async with stdio_client(params) as streams:
            async with ClientSession(*streams) as session:
                await session.initialize()
                tools = {item.name: item for item in (await session.list_tools()).tools}
                assert {"profiles", "doctor", "render", "preview", "check_delivery"} <= tools.keys()
                for name in ("list_themes", "list_fonts"):
                    assert tools[name].annotations.readOnlyHint and not tools[name].inputSchema["properties"]
                    result = await session.call_tool(name, {})
                    assert not result.isError and result.structuredContent == ready(cli("typeset.py", "--" + name.replace("_", "-")))
                result = await session.call_tool("render", {"source": "report.md", "output": "result.pdf", "engine": "typst"})
                assert not result.isError and (work/"result.pdf").is_file(), result
                result = await session.call_tool("preview", {"path": "result.qa-pages/page-0001.png"})
                assert not result.isError and result.content[0].type == "image"
                rejected = await session.call_tool("render", {"source": "../outside.md", "output": "wrong.pdf"})
                assert rejected.isError and not (work/"wrong.pdf").exists()
                with tempfile.TemporaryDirectory(dir=work.parent) as sibling:
                    outside = Path(sibling) / "figure.png"
                    shutil.copyfile(work / "result.qa-pages/page-0001.png", outside)
                    reference = "../" + outside.parent.name + "/figure.png"
                    if os.name != "nt":
                        (work / "figure.png").symlink_to(outside)
                        reference = "figure.png"
                    (work / "image.md").write_text(f"![Cover]({reference})", encoding="utf-8")
                    for publication in (True, False):
                        rejected = await session.call_tool("render", {"source": "image.md",
                            "output": f"image-{publication}.pdf", "publication": publication})
                        assert rejected.isError and "outside the workspace" in str(rejected.content)
                        assert not (work / f"image-{publication}.pdf").exists()

    asyncio.run(probe())
    return "Called an actual MCP stdio server for PDF generation and preview and checked project path bounds"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    base = ("pandoc", "typst", "qpdf", "pdffonts", "pdftotext", "pdfinfo")
    cases = [
        ("CLI theme and font discovery", discovery, (), None),
        ("resume a reviewed project", resume, base, None),
        ("bind changed supporting assets to a fresh build", supporting_revision, base, None),
        ("source evidence and editorial review", sources, (), None),
        ("editorial comparison of signed and scientific numbers", signed_numbers, (), None),
        ("brand website destination policy", brand_network, (), None),
        ("offline workspace Typst compilation", workspace_packages, ("pandoc", "typst"), None),
        ("standalone workspace WeasyPrint environment", workspace_weasy_environment, ("weasyprint",), None),
        ("brand candidates and diagram geometry", brand_graph, (), None),
        ("static form review and fill", static_form, ("qpdf",), None),
        ("WeasyPrint SVG math", svg_math, ("pandoc","weasyprint","node","qpdf","pdffonts","pdftotext","pdfinfo"),
            lambda: subprocess.run(["node","-p","require.resolve('mathjax-full/js/mathjax.js')"],
                                   capture_output=True).returncode == 0),
        ("three more chart types", extra_charts, (), None),
        ("editable Word review and re-export", word, ("pandoc","soffice","qpdf","pdftotext"),
            lambda: importlib.util.find_spec("docx") is not None),
        ("retain an image within an edited Word run", word_run_assets, ("soffice","qpdf","pdftotext"),
            lambda: importlib.util.find_spec("docx") is not None),
        ("MCP authoring over stdio", mcp_check, base, lambda: importlib.util.find_spec("mcp") is not None),
    ]
    rows = []
    for name, run, commands, optional in cases:
        missing = [command for command in commands if not shutil.which(os.environ.get("OMNIPDF_" + command.upper(), command))]
        if missing or (optional is not None and not optional()):
            rows.append({"name": name, "status": "skip", "detail": "Missing " + (", ".join(missing) or "optional library")})
            continue
        try:
            with tempfile.TemporaryDirectory(prefix="omni extensions café ") as candidate:
                info = run(Path(candidate))
            rows.append({"name": name, "status": "pass", "detail": info})
        except Exception as error:
            rows.append({"name": name, "status": "fail", "detail": f"{type(error).__name__}: {error}"})
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        for item in rows:
            print(f"{item['status'].upper()} {item['name']}: {item['detail']}")
    return 1 if any(row["status"] == "fail" for row in rows) else 2 if any(row["status"] == "skip" for row in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
