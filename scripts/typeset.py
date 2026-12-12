"""Typeset Markdown, HTML or Typst to a fresh tagged PDF."""
import argparse
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
from urllib.parse import unquote, urlsplit
from urllib.request import url2pathname

from publish_pdf import publish_new
from authoring_config import (AuthoringInputs, DEFAULT_PAPER, PROFILE_DEFAULT_THEMES, THEMES,
                              asset_target, margin_points, paper_points, pt, theme_names)
from tool_runtime import executable_path, probe_version, version_number, weasy_environment


ASSETS = Path(__file__).resolve().parents[1] / "assets"
LABELS = {"it": "Indice", "fr": "Table des matières", "de": "Inhaltsverzeichnis",
          "es": "Índice", "pt": "Sumário", "ar": "المحتويات", "zh": "目录"}
ABSTRACT_LABELS = {"it": "Riassunto", "fr": "Résumé", "de": "Zusammenfassung",
                   "es": "Resumen", "pt": "Resumo", "ar": "الملخص", "zh": "摘要"}
MARKDOWN = {".md", ".markdown", ".mdown", ".mkd"}
HTML = {".html", ".htm"}
LANGUAGE = re.compile(r"([a-zA-Z]{2,3})(?:-([a-zA-Z]{2}|\d{3}|[a-zA-Z]{4}))?(?:-([a-zA-Z]{2}|\d{3}))?")
PROFILES = ("report", "book", "letter", "thesis", "scientific-article", "manual",
            "contract", "cv", "invoice", "slides", "poster", "large-print")
TYPST_PROFILES = {"report", "book", "letter", "thesis", "scientific-article"}
PAPER_SIZES = {
    "a4": ("a4", "A4", "297mm"),
    "a5": ("a5", "A5", "210mm"),
    "a2": ("a2", "A2", "594mm"),
    "a3": ("a3", "A3", "420mm"),
    "letter": ("us-letter", "Letter", "11in"),
    "6x9": ("6x9", "6in 9in", "9in"),
    "legal": ("us-legal", "Legal", "14in"),
}


def list_themes() -> dict[str, list | dict]:
    """List bundled themes, their effective font families and automatic profile choices."""
    catalog = json.loads(THEMES.read_text(encoding="utf-8"))
    themes = []
    for name, tokens in sorted(catalog.items()):
        heading = "Source Serif 4" if tokens["display"] == "serif" else "Source Sans 3"
        themes.append({
            "name": name, **{key: tokens[key] for key in ("style", "display", "paper", "ink", "accent")},
            "heading_font": tokens.get("heading_font", heading),
            "body_font": tokens.get("body_font", "Source Serif 4"),
            "mono_font": tokens.get("mono_font", "Source Code Pro"),
        })
    return {"themes": themes, "profile_defaults": dict(PROFILE_DEFAULT_THEMES)}


def list_charts() -> dict[str, list]:
    """List supported deterministic CSV chart types and their input schemas."""
    from chart import CHART_CATALOG, SPEC_FIELDS
    return {
        "charts": [{"type": kind, **meta} for kind, meta in sorted(CHART_CATALOG.items())],
        "spec_fields": sorted(SPEC_FIELDS),
    }


def list_profiles() -> dict[str, list]:
    """List supported Markdown layout profiles, default paper sizes and auto-selected themes."""
    return {
        "profiles": [
            {
                "name": name,
                "default_theme": PROFILE_DEFAULT_THEMES[name],
                "default_paper": DEFAULT_PAPER.get(name, "a4"),
                "engines": ["typst"] if name == "scientific-article" else (
                    ["typst", "weasyprint"] if name in {"report", "book", "thesis", "letter"} else ["weasyprint"]
                ),
            }
            for name in PROFILES
        ]
    }


def list_components() -> dict[str, list]:
    """List shared dual-engine Markdown fenced Div components (Typst and WeasyPrint)."""
    return {
        "components": [
            {"class": "callout", "aliases": ["note"], "structure": "Short aside paragraph or block.", "engines": ["typst", "weasyprint"]},
            {"class": "cards", "aliases": [], "structure": "Nested child Divs rendered in a 2- or 3-column card grid.", "engines": ["typst", "weasyprint"]},
            {"class": "checklist", "aliases": [], "structure": "Bullet list of verification or action items with ballot boxes.", "engines": ["typst", "weasyprint"]},
            {"class": "comparison", "aliases": [], "structure": "Two nested child Divs rendered side by side with top-accented panels.", "engines": ["typst", "weasyprint"]},
            {"class": "cover", "aliases": [], "structure": "Opening cover page with heading and optional deck; followed by a page break.", "engines": ["typst", "weasyprint"]},
            {"class": "executive-summary", "aliases": [], "structure": "Opening synthesis band for executive results.", "engines": ["typst", "weasyprint"]},
            {"class": "key-finding", "aliases": [], "structure": "Top-ruled individual conclusion block.", "engines": ["typst", "weasyprint"]},
            {"class": "metrics", "aliases": ["kpi"], "structure": "Two or three nested .kpi Divs (value first, label second).", "engines": ["typst", "weasyprint"]},
            {"class": "pullquote", "aliases": ["source", "attribution"], "structure": "Accented quotation block optionally followed by a .source Div.", "engines": ["typst", "weasyprint"]},
            {"class": "steps", "aliases": ["timeline"], "structure": "Ordered list of actions or dated milestones along a vertical accent axis.", "engines": ["typst", "weasyprint"]},
            {"class": "tags", "aliases": [], "structure": "Short metadata labels rendered as pill badges.", "engines": ["typst", "weasyprint"]},
            {"class": "tip", "aliases": [], "structure": "Accent-ruled practical guidance admonition.", "engines": ["typst", "weasyprint"]},
            {"class": "two-column", "aliases": [], "structure": "Two nested child Divs rendered side by side.", "engines": ["typst", "weasyprint"]},
            {"class": "warning", "aliases": [], "structure": "Ink-ruled high-priority caution admonition.", "engines": ["typst", "weasyprint"]},
        ]
    }


def list_fonts() -> dict[str, list]:
    """List bundled font families with their face counts, weights and styles."""
    css = (ASSETS / "fonts.css").read_text(encoding="utf-8")
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
    families = {}
    for block in re.findall(r"@font-face\s*\{([^{}]*)\}", css):
        declarations = dict(part.strip().split(":", 1) for part in block.split(";") if part.strip())
        family = declarations["font-family"].strip().strip("\"'")
        faces = families.setdefault(family, [])
        faces.append((int(declarations.get("font-weight", 400)), declarations.get("font-style", "normal").strip()))
    return {"families": [
        {"family": family, "faces": len(faces), "weights": sorted({weight for weight, _ in faces}),
         "styles": sorted({style for _, style in faces})}
        for family, faces in sorted(families.items())
    ]}


def verify_bundled_fonts():
    directory = ASSETS / "fonts"
    manifest = (directory / "SHA256SUMS").read_text(encoding="utf-8")
    for line in manifest.splitlines():
        expected, relative = line.split(maxsplit=1)
        file = directory / relative
        if not file.is_file():
            raise ValueError(f"Missing bundled asset {relative}. Restore the OmniPDF font bundle.")
        with file.open("rb") as stream:
            observed = hashlib.file_digest(stream, "sha256").hexdigest()
        if observed != expected:
            raise ValueError(f"Unexpected bundled asset {relative}. Restore the OmniPDF font bundle.")


def run(command, *, check=True, **kwargs):
    if not kwargs.get("capture_output"):
        kwargs["stderr"] = subprocess.PIPE
    result = subprocess.run(command, check=check, text=True, encoding="utf-8", timeout=180, **kwargs)
    if result.stderr and not kwargs.get("capture_output"):
        print(result.stderr.strip(), file=sys.stderr)
    return result


def tool(name):
    executable = executable_path(name)
    if not executable:
        raise ValueError(f"{name} is required for this route and could not be located.")
    return executable


def validator_build(report):
    """Name the validator build that produced a verdict, without a second process."""
    candidates = [report.get("buildInformation")]
    candidates += [job.get("buildInformation") for job in report.get("jobs") or [] if isinstance(job, dict)]
    for item in candidates:
        if not isinstance(item, dict):
            continue
        # Current releases list one entry per component; the CLI reports as "apps".
        releases = item.get("releaseDetails")
        versions = {entry.get("id"): entry.get("version") for entry in releases
                    if isinstance(entry, dict)} if isinstance(releases, list) else {}
        for component in ("apps", "validation-model", "core"):
            version = versions.get(component)
            if isinstance(version, str) and version.strip():
                return {"name": "veraPDF", "version": version.strip()}
        version = item.get("version")
        if isinstance(version, str) and version.strip():
            company = item.get("companyName")
            return {"name": company.strip() if isinstance(company, str) and company.strip() else "veraPDF",
                    "version": version.strip()}
    return None


def verify_ua(pdf, validator):
    """Return the PDF/UA-1 verdict with the validator build and the retained report."""
    try:
        result = run([validator, "--format", "json", "--flavour", "ua1", pdf],
                     capture_output=True, check=False)
    except subprocess.TimeoutExpired as error:
        raise ValueError(f"veraPDF timed out after {error.timeout} seconds.") from error
    try:
        document = json.loads(result.stdout)["report"]
        jobs = document["jobs"]
        [job] = jobs if isinstance(jobs, list) else []
        results = job["validationResult"]
        [report] = results if isinstance(results, list) else []
        compliant = report["compliant"]
        profile = report["profileName"]
        status = report["jobEndStatus"]
        if type(compliant) is not bool or not isinstance(profile, str) or not isinstance(status, str):
            raise ValueError("Invalid validation result fields.")
    except (ValueError, KeyError, TypeError) as error:
        detail = result.stderr.strip()
        raise ValueError(f"veraPDF did not return a readable validation result (status {result.returncode}). {detail}") from error
    if profile != "PDF/UA-1 validation profile":
        raise ValueError(f"veraPDF returned an unexpected validation profile {profile!r}.")
    if status != "normal":
        raise ValueError(f"veraPDF did not finish normally ({status!r}).")
    if not compliant:
        details = report.get("details")
        summaries = details.get("ruleSummaries") if isinstance(details, dict) else None
        failures = [f"  {item.get('clause')} test {item.get('testNumber')}: {item.get('description')}"
                    for item in summaries if isinstance(item, dict) and item.get("ruleStatus") == "FAILED"
                    and all(key in item for key in ("clause", "testNumber", "description"))] if isinstance(summaries, list) else []
        raise ValueError("\n".join(["veraPDF rejected the PDF/UA-1 candidate.", *failures]))
    if result.returncode != 0:
        raise ValueError(f"veraPDF exited with status {result.returncode}. {result.stderr.strip()}")
    return {"status": "pass", "flavour": "ua1", "profile": profile, "compliant": True,
            "validator": validator_build(document),
            "report_sha256": hashlib.sha256(result.stdout.encode("utf-8")).hexdigest()}, result.stdout


def meta_text(node):
    if isinstance(node, dict):
        kind, data = node.get("t"), node.get("c")
        if kind in {"MetaString", "Str", "Math", "Code"}:
            return data if isinstance(data, str) else data[-1]
        if kind in {"Space", "SoftBreak", "LineBreak"}:
            return " "
        if kind == "Quoted":
            opening, closing = ("‘", "’") if data[0]["t"] == "SingleQuote" else ("“", "”")
            return opening + meta_text(data[1]) + closing
        if kind in {"Span", "Link", "Image"}:
            return meta_text(data[1])
        return meta_text(data)
    if isinstance(node, list):
        return "".join(meta_text(item) for item in node)
    return ""


def markdown_metadata(args, source, pandoc):
    command = [pandoc, "--from", "markdown+smart", "--to", "json"]
    if args.workspace_root:
        command.append("--sandbox")
    doc = json.loads(run([*command, source], capture_output=True).stdout)
    meta = doc["meta"]
    args.design.apply_markdown(args, source, meta, meta_text)
    heading_blocks = ast_nodes(doc["blocks"]) if args.profile in {"book", "thesis"} else iter(doc["blocks"])
    h1 = [block for block in heading_blocks if block["t"] == "Header" and block["c"][0] == 1]
    title = args.title or meta_text(meta.get("title")).strip()
    if not title:
        title = (meta_text(h1[0]["c"][2]).strip() if h1 else "") or source.stem
    language = args.lang or meta_text(meta.get("lang")) or "en"
    args.design.lang = language
    match = LANGUAGE.fullmatch(language)
    if not match:
        raise ValueError(f"Unsupported language tag {language!r}. Use e.g. en, it, ar or zh-Hans.")
    primary, part, suffix = match.groups()
    region = suffix or (part if part and (len(part) == 2 or part.isdigit()) else None)
    if args.title:
        meta["title"] = {"t": "MetaInlines", "c": [{"t": "Str", "c": title}]}
    for key in ("bibliography", "csl", "citation-abbreviations"):
        field = meta.get(key)
        if not field:
            continue
        values = field["c"] if field["t"] == "MetaList" else [field]
        for value in values:
            reference = meta_text(value).strip()
            local = source.parent / reference
            if args.workspace_root:
                local = args.design.resolve(local)
                if not local.is_file():
                    raise ValueError(f"Missing workspace {key} file.")
            if reference and local.is_file():
                if args.quality:
                    args.design.track(local)
                value.update(t="MetaString", c=str(local.resolve()))
    article = args.profile == "scientific-article"
    meta.pop("omni-paper", None)
    for key, value in {
        "lang": language,
        "pagetitle": title,
        "omni-title": title,
        "toc-title": LABELS.get(primary.lower(), "Contents"),
        "dir": "rtl" if primary.lower() in {"ar", "fa", "he", "ur"} else None,
        "omni-profile": args.profile,
        "omni-paper": PAPER_SIZES[args.paper][0] if args.paper in PAPER_SIZES else None,
        "omni-fallback-title": source.stem,
        "omni-abstract-label": ABSTRACT_LABELS.get(primary.lower(), "Abstract"),
        "omni-language": primary.lower(),
        "omni-region": region.upper() if region and len(region) == 2 else None,
        "omni-running-head": "true" if args.running_head else None,
        "omni-toc": str(args.toc_depth) if args.toc else None,
    }.items():
        if value is not None:
            meta[key] = {"t": "MetaInlines", "c": [{"t": "Str", "c": value}]}
    profile_flags = {
        "omni-letter": args.profile == "letter",
        "omni-thesis": args.profile == "thesis",
        "omni-article": article,
        "omni-invoice": args.profile == "invoice",
        "omni-one-column": article and (args.one_column or has_wide_table(doc["blocks"], 6)),
        "omni-ragged-right": args.ragged_right,
        "omni-inline-slide-title": args.inline_slide_title,
    }
    for key, condition in profile_flags.items():
        meta.pop(key, None)
        if condition:
            meta[key] = {"t": "MetaBool", "c": True}
    if not meta.get("title") and not h1:
        meta["title"] = meta["pagetitle"]
    return doc


def ast_nodes(node):
    if isinstance(node, dict):
        if "t" in node:
            yield node
        for value in node.values():
            yield from ast_nodes(value)
    elif isinstance(node, list):
        for value in node:
            yield from ast_nodes(value)


def compatible_markdown(args, doc, engine, typst):
    nodes = list(ast_nodes(doc))
    raw_formats = {node["c"][0] for node in nodes if node["t"] in {"RawBlock", "RawInline"}}
    has_math = any(node["t"] == "Math" for node in nodes)
    html_formats = {"html", "html5"}
    if (args.engine == "auto" and engine == "typst" and args.profile != "scientific-article"
            and raw_formats and raw_formats <= html_formats and (not has_math or args.math_svg)):
        engine = "weasyprint"
    accepted = {"typst"} if engine == "typst" else html_formats
    incompatible = raw_formats - accepted
    if incompatible:
        detail = ", ".join(sorted(incompatible))
        raise ValueError(f"{engine} cannot preserve Markdown raw content in {detail} format. "
                         "Replace the raw block or inline with native Markdown, or use a profile and engine that support it.")
    if engine == "weasyprint" and has_math and not args.math_svg:
        suggestion = ("Use --engine typst without --css, or supply equations as described SVG images."
                      if args.profile in TYPST_PROFILES and not raw_formats
                      else "Provide the equations as pre-rendered SVGs with alternative text, or use a Typst-capable profile.")
        if not typst and args.profile in TYPST_PROFILES and not raw_formats:
            suggestion = "Install Typst 0.15 or newer and use --engine typst without --css, or use pre-rendered SVGs with alternative text."
        raise ValueError(f"The WeasyPrint route cannot preserve live equations for {args.profile}. {suggestion}")
    return engine


def has_wide_table(node, minimum):
    if isinstance(node, dict):
        if node.get("t") == "Table" and len(node["c"][2]) >= minimum:
            return True
        return has_wide_table(list(node.values()), minimum)
    if isinstance(node, list):
        return any(has_wide_table(item, minimum) for item in node)
    return False


def typst_available():
    executable = executable_path("typst")
    if not executable:
        return None
    status, banner = probe_version("typst", executable)
    version = version_number("typst", banner) if status == 0 else None
    return executable if version and tuple(map(int, version.split(".")[:2])) >= (0, 15) else None


class HtmlMath(HTMLParser):
    def handle_starttag(self, tag, attrs):
        if tag in {"math", "mjx-container"}:
            raise ValueError("WeasyPrint cannot render live HTML mathematics. Supply a pre-rendered SVG with alternative text.")


def render_markdown(args, source, intermediate, engine, doc, pandoc):
    ast = json.dumps(doc, ensure_ascii=False)
    work = intermediate.parent
    command = [pandoc, "--from", "json", "--standalone", "--output", intermediate,
               "--variable", f"theme-style={args.design.tokens['style']}",
               "--resource-path", os.pathsep.join(map(str, (work, source.parent))),
               "--lua-filter", ASSETS / "authoring.lua"]
    variables = {f"custom-{role}-font": family for role, family in args.design.fonts.items()}
    if args.orientation or (args.paper and args.paper not in PAPER_SIZES):
        width, height = selected_size(args)
        variables.update({"custom-paper-width": pt(width), "custom-paper-height": pt(height),
                          "custom-wide-width": pt(max(width, height)), "custom-wide-height": pt(min(width, height))})
    if args.margin:
        for side, points in zip(("top", "right", "bottom", "left"), margin_points(args.margin)):
            variables[f"custom-margin-{side}"] = pt(points)
    if args.font_size is not None:
        variables["custom-font-size"] = pt(args.font_size)
    if args.line_height is not None:
        variables["custom-line-height"] = str(args.line_height)
    for name, value in variables.items():
        command += ["-V", f"{name}={value}"]
    if args.workspace_root:
        command.append("--sandbox")
    if args.quality:
        command.append("--fail-if-warnings")
    if engine == "typst":
        command += ["--to", "typst", "--template", ASSETS / "omnipdf.typst", "--extract-media", "media"]
    else:
        command += ["--to", "html5", "--template", ASSETS / "omnipdf.html",
                    "--syntax-highlighting=none", "--html-q-tags",
                    "--lua-filter", ASSETS / "paged-footnotes.lua"]
    if args.citeproc or args.bibliography or args.csl or '"bibliography":' in ast:
        command += ["--citeproc"]
    if args.bibliography:
        for path in args.bibliography:
            local = path.resolve(strict=True)
            if args.quality:
                args.design.track(local)
            command += ["--bibliography", local]
    if args.csl:
        local = args.csl.resolve(strict=True)
        if args.quality:
            args.design.track(local)
        command += ["--csl", local]
    # Pandoc resolve relative bibliography and assets against the manuscript.
    run(command, input=ast, cwd=work if engine == "typst" else source.parent)


def selected_size(args):
    default = DEFAULT_PAPER.get(args.profile, "a4")
    return paper_points(args.paper or default, args.orientation)


def profile_stylesheet(work, args):
    profile = args.profile
    rules = []
    width, height = selected_size(args)
    normal = ("", " portrait") if profile in {"book", "report"} else (f" {profile}",)
    wide = " " + {"thesis": "thesis-wide", "large-print": "large-print-wide"}.get(profile, "wide")
    if args.paper or args.orientation:
        rules.extend(f"@page{name} {{ size: {pt(width)} {pt(height)}; }}" for name in normal)
        rules.append(f"@page{wide} {{ size: {pt(max(width, height))} {pt(min(width, height))}; }}")
        if profile == "thesis":
            rules.append(f".omni-thesis {{ --thesis-paper-height: {pt(height)}; }}")
    if profile == "poster":
        scale = {"a2": 1, "a3": .707, "a4": .5, "a5": .35, "letter": .5, "legal": .5, "6x9": .35}
        rules.append(f".omni-poster {{ --poster-scale: {scale.get(args.paper or 'a2', min(width, height) / paper_points('a2')[0])}; }}")
    if args.margin:
        lengths = " ".join(pt(n) for n in margin_points(args.margin))
        for name in (*normal, wide):
            for side in ("", ":left", ":right", ":first"):
                rules.append(f"@page{name}{side} {{ margin: {lengths}; }}")
    if args.font_size:
        rules.append(f"body.omni-markdown {{ font-size: {pt(args.font_size)}; --reading-size: {pt(args.font_size)}; }}")
    if args.line_height:
        rules.append(f"body.omni-markdown {{ line-height: {args.line_height}; }}")
    if args.ragged_right:
        rules.append(".omni-book p { text-align: start; hyphens: manual; }")
    if args.body_size:
        rules.append(f".omni-large-print {{ --reading-size: {args.body_size}pt; }}")
    stylesheet = work / "profile.css"
    stylesheet.write_text("\n".join(rules), encoding="utf-8")
    return stylesheet


def render_latex(args, source, work):
    if args.engine not in {"auto", "tectonic"}:
        raise ValueError("A LaTeX source requires the Tectonic route.")
    if (args.profile != "report" or args.title or args.lang or args.toc or args.bibliography
            or args.csl or args.citeproc or args.running_head or args.paper or args.orientation
            or args.body_size or args.ragged_right or args.inline_slide_title or args.one_column
            or args.css or args.pdf_ua):
        raise ValueError("Set layout, metadata, bibliography and PDF standards in the LaTeX project.")
    command = [tool("tectonic"), "-X", "compile", "--untrusted", "--outdir", work]
    if args.quality or args.keep_work:
        command.append("--keep-logs")
    run([*command, source.name], cwd=source.parent)
    if args.quality:
        log = (work / source.with_suffix(".log").name).read_text(encoding="utf-8", errors="replace")
        if re.search(r"There were undefined (?:references|citations)|(?:Reference|Citation) .* undefined", log):
            raise ValueError("The LaTeX build has an unresolved citation or reference. Inspect the compilation log.")
    return work / source.with_suffix(".pdf").name, "tectonic"


def render(args, source, work):
    markdown = source.suffix.lower() in MARKDOWN
    if not markdown and any((args.theme, args.brand, args.brief, args.accent, args.author, args.organization, args.logo, args.math_svg,
                             args.ink, args.muted, args.paper_color, args.surface, args.border, args.heading_font,
                             args.body_font, args.mono_font, args.font_dir, args.margin, args.font_size is not None,
                             args.line_height is not None)):
        raise ValueError("Theme, brand and brief options require the Markdown authoring route.")
    if args.workspace_root and not markdown and source.suffix.lower() not in HTML:
        raise ValueError("Workspace rendering supports Markdown and HTML sources.")
    if source.suffix.lower() == ".tex":
        return render_latex(args, source, work)
    if args.engine == "tectonic":
        raise ValueError("The Tectonic route requires a .tex source.")
    verify_bundled_fonts()
    native_typst = source.suffix.lower() == ".typ"
    if not markdown and not native_typst and source.suffix.lower() not in HTML:
        raise ValueError("Choose a Markdown, HTML, Typst or LaTeX source.")
    supports_typst = args.profile in TYPST_PROFILES
    if markdown and args.profile == "scientific-article" and (args.engine == "weasyprint" or args.css):
        raise ValueError("The scientific-article profile requires Typst. Select --engine typst without --css.")
    if not markdown and args.profile not in {"report", "book"}:
        raise ValueError(f"The {args.profile} profile accepts Markdown. Set layout in native HTML or Typst sources.")
    if markdown:
        pandoc = tool("pandoc")
        doc = markdown_metadata(args, source, pandoc)
        local_images = []
        if args.quality or args.workspace_root:
            for node in ast_nodes(doc):
                if node["t"] != "Image":
                    continue
                reference = unquote(node["c"][2][0])
                if args.workspace_root:
                    if urlsplit(reference).scheme or reference.startswith(("//", "\\")):
                        raise ValueError("Workspace images must be local file paths.")
                    local = args.design.resolve(source.parent / reference)
                    if not local.is_file():
                        raise ValueError(f"Missing workspace image: {reference}")
                else:
                    if not reference or "://" in reference or reference.startswith(("data:", "file:")):
                        continue
                    local = source.parent / reference
                if local.is_file() and not reference.endswith(".chart.json"):
                    local_images.append((node["c"][2], local.resolve()))
    if args.one_column and (not markdown or args.profile != "scientific-article"):
        raise ValueError("--one-column requires a Markdown scientific-article.")
    if args.paper and not markdown:
        raise ValueError("--paper requires Markdown. Set page dimensions in the native source.")
    if args.orientation and (not markdown or args.profile == "slides"):
        raise ValueError("--orientation requires a Markdown print profile.")
    if args.body_size and (not markdown or args.profile != "large-print"):
        raise ValueError("--body-size is available for Markdown large-print.")
    if args.ragged_right and (not markdown or args.profile != "book"):
        raise ValueError("--ragged-right is available for Markdown books.")
    if args.inline_slide_title and (not markdown or args.profile != "slides"):
        raise ValueError("--inline-slide-title is available for Markdown slides.")
    if any((args.paper, args.margin, args.font_size, args.line_height)) and args.profile == "slides":
        raise ValueError(f"The {args.profile} profile has a fixed page size.")
    typst = typst_available() if (args.engine != "weasyprint" and supports_typst and not args.css
                                  and (markdown or native_typst)) else None
    engine = args.engine
    if engine == "auto":
        article = markdown and args.profile == "scientific-article"
        engine = "typst" if typst or native_typst or article else "weasyprint"
    if engine == "typst" and not supports_typst:
        raise ValueError(f"The {args.profile} profile requires WeasyPrint. Select --engine weasyprint.")
    if markdown:
        engine = compatible_markdown(args, doc, engine, typst)
    if engine == "typst" and not typst:
        raise ValueError("The Typst route requires Typst 0.15 or newer, a Markdown or Typst source, and no --css.")
    if engine == "weasyprint" and native_typst:
        raise ValueError("A native Typst source requires the Typst engine.")
    if not markdown and (args.title or args.lang or args.toc or args.bibliography or args.csl or args.citeproc):
        raise ValueError("Set title, language, contents and citations in the native HTML or Typst source.")
    if native_typst and (args.profile != "report" or args.running_head):
        raise ValueError("Set profile and page furniture in the native Typst source.")
    candidate = work / "candidate.pdf"
    if markdown:
        from authoring_brief import read_brief

        args.design.add_logo(doc["meta"], engine)
        args.design.prepare_charts(doc, source, engine, ast_nodes, meta_text)
        if engine == "weasyprint" and args.math_svg:
            from authoring_math import apply_math
            apply_math(doc, args.design, run, tool, ast_nodes)
        if args.brief:
            read_brief(args.design, args, doc, ast_nodes, meta_text,
                       args.paper or DEFAULT_PAPER.get(args.profile, "a4"))
        intermediate = work / ("work.typ" if engine == "typst" else "work.html")
        source_inventory = json.dumps(doc, ensure_ascii=False) if args.quality or args.keep_work else None
        for index, (target, local) in enumerate(local_images, 1):
            args.design.track(local)
            if engine == "typst":
                staged = work / f"omni-source-image-{index:04d}{local.suffix}"
                shutil.copyfile(local, staged)
                with staged.open("rb") as stream:
                    fingerprint = hashlib.file_digest(stream, "sha256").hexdigest()
                if fingerprint != args.design.files[local]:
                    raise ValueError(f"{local.name} changed during the build.")
                target[0] = asset_target(staged, engine, work)
            else:
                target[0] = local.as_uri()
        render_markdown(args, source, intermediate, engine, doc, pandoc)
        if source_inventory is not None:
            (work / "source.json").write_text(source_inventory, encoding="utf-8")
    else:
        intermediate = source
    if engine == "typst":
        command = [typst, "compile", "--font-path", ASSETS / "fonts"]
        if args.font_dir:
            command += ["--font-path", args.font_dir]
            if args.design.webfonts:
                command += ["--font-path", args.design.typst_webfonts()]
        if args.workspace_root:
            packages = work / "packages"
            packages.mkdir()
            # The 0.15 downloader loads its CA file before opening a connection.
            # A directory can never supply that file, even for computed imports.
            command[1:1] = ["--cert", packages]
            command += ["--package-path", packages, "--package-cache-path", packages]
        if markdown and (args.workspace_root or args.font_dir or not args.design.fonts):
            command.append("--ignore-system-fonts")
        if args.pdf_ua:
            command += ["--pdf-standard", "ua-1"]
        command += [intermediate, candidate]
        if args.workspace_root:
            # Typst 0.15 downloads cache misses through its environment proxy.
            # Reserve the proxy port without listening so no request can leave.
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as blocker:
                blocker.bind(("127.0.0.1", 0))
                proxy = f"http://127.0.0.1:{blocker.getsockname()[1]}"
                env = os.environ.copy()
                for key in ("http_proxy", "https_proxy", "all_proxy", "no_proxy"):
                    env[key] = env[key.upper()] = "" if key == "no_proxy" else proxy
                run(command, env=env)
        else:
            run(command)
    else:
        HtmlMath().feed(intermediate.read_text(encoding="utf-8"))
        command = [tool("weasyprint"), "--base-url", source.parent.as_uri() + "/",
                   "--stylesheet", ASSETS / "print.css"]
        if markdown:
            command.append("--presentational-hints")
        if args.profile == "book":
            command += ["--stylesheet", ASSETS / "book.css"]
        elif args.profile != "report":
            command += ["--stylesheet", ASSETS / "typeset-profiles.css"]
        if any((args.paper, args.orientation, args.ragged_right, args.body_size, args.margin, args.font_size, args.line_height)):
            command += ["--stylesheet", profile_stylesheet(work, args)]
        if args.running_head:
            command += ["--stylesheet", ASSETS / "running-head.css"]
        if markdown:
            command += ["--stylesheet", args.design.stylesheet(args.profile)]
        if args.css:
            local = args.css.resolve(strict=True)
            if args.quality:
                args.design.track(local)
            command += ["--stylesheet", local]
        command += ["--pdf-variant", "pdf/ua-1"] if args.pdf_ua else ["--pdf-tags"]
        if args.workspace_root:
            command[:1] = [workspace_weasy_python(command[0]), Path(__file__).resolve(),
                           "--workspace-weasy", args.workspace_root]
        result = run([*command, intermediate, candidate], env=weasy_environment(),
                     stdout=subprocess.PIPE if args.workspace_root else None)
        if args.workspace_root:
            args.weasy_version = result.stdout.strip()
        if args.quality and re.search(r"^ERROR:", result.stderr, re.MULTILINE):
            raise ValueError("WeasyPrint reported an asset or rendering error. Review the renderer diagnostics.")
    return candidate, engine


def workspace_weasy_python(executable):
    launcher = Path(executable).resolve()
    with launcher.open("rb") as stream:
        first_line = stream.readline(4096)
    if first_line.startswith(b"#!"):
        words = shlex.split(os.fsdecode(first_line[2:].strip()))
        if words and Path(words[0]).name == "env":
            words = [word for word in words[1:] if word != "-S"]
        if words and re.fullmatch(r"python(?:[0-9.]+)?", Path(words[0]).name):
            interpreter = shutil.which(words[0])
            if interpreter:
                return interpreter
    for name in ("python.exe", "python3", "python"):
        sibling = launcher.with_name(name)
        if sibling.is_file() and os.access(sibling, os.X_OK):
            return str(sibling)
    return sys.executable


def workspace_weasy(root, argv):
    from weasyprint import HTML, __version__
    from weasyprint.__main__ import main as render_html
    from weasyprint import urls

    bounds = AuthoringInputs(root, workspace_root=root)
    rejected = []

    def local_url(url):
        try:
            parts = urlsplit(url)
            if parts.scheme == "file" and not parts.netloc:
                return bounds.resolve(Path(url2pathname(parts.path))).as_uri()
            if parts.scheme == "data":
                return url
            raise ValueError("Workspace resources must be local.")
        except ValueError as error:
            rejected.append(error)
            raise

    if hasattr(urls, "URLFetcher"):
        class WorkspaceFetcher(urls.URLFetcher):
            def fetch(self, url, headers=None):
                return super().fetch(local_url(url), headers)

        fetcher = WorkspaceFetcher(fail_on_errors=True)
    else:
        # WeasyPrint 67 and earlier use a callable instead of URLFetcher.
        def fetcher(url):
            return urls.default_url_fetcher(local_url(url))

    def workspace_html(*args, **kwargs):
        kwargs["url_fetcher"] = fetcher
        return HTML(*args, **kwargs)

    render_html(argv, HTML=workspace_html)
    if rejected:
        raise rejected[0]
    print(f"WeasyPrint version {__version__}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, nargs="?")
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument("--list-themes", action="store_true", help="Print bundled themes and profile defaults as JSON")
    parser.add_argument("--list-fonts", action="store_true", help="Print bundled font families as JSON")
    parser.add_argument("--list-charts", action="store_true", help="Print supported CSV chart types and schemas as JSON")
    parser.add_argument("--list-components", action="store_true", help="Print shared dual-engine Markdown components as JSON")
    parser.add_argument("--list-profiles", action="store_true", help="Print Markdown layout profiles and defaults as JSON")
    parser.add_argument("--workspace-root", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--engine", choices=("auto", "typst", "weasyprint", "tectonic"), default="auto")
    parser.add_argument("--profile", choices=PROFILES, default="report",
                        help="Set the layout for a Markdown manuscript")
    parser.add_argument("--lang")
    parser.add_argument("--title")
    parser.add_argument("--toc", action="store_true")
    parser.add_argument("--toc-depth", type=int, choices=range(1, 7), default=6)
    parser.add_argument("--running-head", action=argparse.BooleanOptionalAction)
    parser.add_argument("--theme", choices=(*theme_names(), "auto"),
                        help="Choose a Markdown palette or use auto to select one by profile")
    parser.add_argument("--brand", type=Path, help="Use a project brand profile (JSON or YAML)")
    parser.add_argument("--brief", type=Path, help="Apply a publication brief (JSON or YAML)")
    parser.add_argument("--math-svg", action="store_true", help="Render Markdown equations with optional MathJax under WeasyPrint")
    parser.add_argument("--accent", help="Override the theme accent as #RRGGBB")
    parser.add_argument("--author", help="Override Markdown author metadata and credit")
    parser.add_argument("--organization", help="Override the Markdown organization credit")
    parser.add_argument("--logo", type=Path, help="Override the Markdown brand logo (local PNG or JPEG)")
    parser.add_argument("--one-column", action="store_true", help="Use one body column for a scientific article")
    for role in ("ink", "muted", "paper-color", "surface", "border"):
        parser.add_argument("--" + role, help=f"Override the {role} color as #RRGGBB")
    for role in ("heading", "body", "mono"):
        parser.add_argument(f"--{role}-font", help=f"Use a custom {role} font family")
    parser.add_argument("--font-dir", type=Path, help="Local directory of custom fonts")
    parser.add_argument("--margin", help="One, two or four comma-separated lengths in mm, cm, in or pt")
    parser.add_argument("--font-size", type=float, help="Body font size in points (8..24)")
    parser.add_argument("--line-height", type=float, help="Body line-height multiplier (1.15..2.2)")
    parser.add_argument("--paper", type=str.lower,
                        help="Override the paper size for a Markdown print profile")
    parser.add_argument("--orientation", choices=("portrait", "landscape"),
                        help="Set Markdown print orientation")
    parser.add_argument("--ragged-right", action="store_true",
                        help="Set a book with even word spacing and a ragged edge")
    parser.add_argument("--body-size", type=int, choices=range(18, 33), metavar="18..32",
                        help="Minimum body and table type in a large-print edition, in points")
    parser.add_argument("--inline-slide-title", action="store_true",
                        help="Put the title on the first Markdown slide with its content")
    parser.add_argument("--expect-pages", type=int, metavar="N",
                        help="Verify the final page count before publishing")
    parser.add_argument("--pdf-ua", action="store_true",
                        help="Request PDF/UA-1 and fail unless veraPDF passes the final bytes")
    parser.add_argument("--validator", help="Path to veraPDF (defaults to OMNIPDF_VERAPDF or PATH)")
    parser.add_argument("--validator-report", type=Path,
                        help="Retained veraPDF report path, defaults to PDF stem with .verapdf.json")
    parser.add_argument("--css", type=Path, help="Layer an additional CSS stylesheet with WeasyPrint")
    parser.add_argument("--citeproc", action="store_true", help="Use citeproc for inline references")
    parser.add_argument("--bibliography", type=Path, action="append")
    parser.add_argument("--csl", type=Path)
    parser.add_argument("--quality", choices=("publication",),
                        help="Check PDF structure, layout and observable source anchors before publishing")
    parser.add_argument("--key-column", type=int, metavar="N",
                        help="One-based identifying column for publication table checks")
    parser.add_argument("--table-csv", type=Path, action="append", default=[], metavar="PATH",
                        help="Supply an RFC 4180 UTF-8 CSV file as the expected source for a table in document order")
    parser.add_argument("--report", type=Path, help="QA report path, defaults to PDF stem with .qa.json")
    parser.add_argument("--preview-dir", type=Path, help="Page PNG directory, defaults to PDF stem with .qa-pages")
    parser.add_argument("--keep-work", type=Path, help="Save intermediates and logs in a fresh directory")
    parser.add_argument("--anonymous", action="store_true", help="Check blank author metadata on a LaTeX preprint")
    parser.add_argument("--allow-blank", type=int, action="append", default=[], metavar="PAGE",
                        help="Allow an intentional blank or sparse page in the publication check")
    parser.add_argument("--allow-missing-head", type=int, action="append", default=[], metavar="PAGE",
                        help="Allow an intentional missing running head on this page")
    parser.add_argument("--expect-head", action="append", default=[], metavar="PAGE=TEXT",
                        help="Check the exact running-head text on this page")
    args = parser.parse_args()
    if args.list_themes or args.list_fonts or args.list_charts or args.list_components or args.list_profiles:
        catalog = list_themes() if args.list_themes else {}
        if args.list_fonts:
            catalog.update(list_fonts())
        if args.list_charts:
            catalog.update(list_charts())
        if args.list_components:
            catalog.update(list_components())
        if args.list_profiles:
            catalog.update(list_profiles())
        print(json.dumps(catalog, indent=2))
        return 0
    missing = [name for name in ("source", "output") if getattr(args, name) is None]
    if missing:
        parser.error("the following arguments are required: " + ", ".join(missing))
    if args.brief:
        args.quality = "publication"
    try:
        if args.workspace_root:
            args.workspace_root = args.workspace_root.resolve(strict=True)
        source = args.source.resolve(strict=True)
        output = args.output.parent.resolve() / args.output.name
        if output.suffix.lower() != ".pdf":
            raise ValueError("The output must have a .pdf extension.")
        if output.exists() or output.is_symlink():
            raise ValueError(f"Output already exists: {output}")
        if args.validator and not args.pdf_ua:
            raise ValueError("--validator is used with --pdf-ua.")
        if args.validator_report and (not args.pdf_ua or not args.quality):
            raise ValueError("--validator-report requires --pdf-ua and --quality publication.")
        if args.expect_pages is not None and args.expect_pages < 1:
            raise ValueError("--expect-pages must be a positive integer.")
        if args.table_csv and not args.quality:
            raise ValueError("--table-csv requires --quality publication.")
        args.table_csv = [path.resolve(strict=True) for path in args.table_csv]
        if args.key_column is not None:
            if args.key_column < 1 or not args.quality:
                raise ValueError("--key-column requires a positive integer and --quality publication.")
            if source.suffix.lower() not in MARKDOWN | HTML and not args.table_csv:
                raise ValueError("--key-column requires a Markdown, HTML or --table-csv source.")
        if any((args.report, args.preview_dir, args.allow_blank, args.allow_missing_head, args.expect_head)) and not args.quality:
            raise ValueError("QA artifacts and layout review options require --quality publication.")
        if args.anonymous and (not args.quality or source.suffix.lower() != ".tex"):
            raise ValueError("--anonymous requires a LaTeX source and --quality publication.")
        paths = [output]
        if args.quality:
            report_path = args.report or output.with_suffix(".qa.json")
            preview_path = args.preview_dir or output.with_suffix(".qa-pages")
            args.report = report_path.parent.resolve() / report_path.name
            args.preview_dir = preview_path.parent.resolve() / preview_path.name
            paths.extend((args.report, args.preview_dir))
            if args.pdf_ua:
                validator_path = args.validator_report or output.with_suffix(".verapdf.json")
                args.validator_report = validator_path.parent.resolve() / validator_path.name
                paths.append(args.validator_report)
        if args.keep_work:
            args.keep_work = args.keep_work.parent.resolve() / args.keep_work.name
            paths.append(args.keep_work)
        if (len(set(paths)) != len(paths) or
                any(path in other.parents for path in paths for other in paths if path != other)):
            raise ValueError("Choose distinct output, report, validator, preview and work paths.")
        for path in paths[1:]:
            if path.exists() or path.is_symlink() or not path.parent.is_dir():
                raise ValueError(f"Choose a fresh artifact path in an existing directory: {path}")
        qpdf = tool("qpdf") if args.expect_pages is not None and not args.quality else None
        validator = (args.validator or tool("verapdf")) if args.pdf_ua else None
        with tempfile.TemporaryDirectory(prefix=".omnipdf-", dir=output.parent) as directory:
            complete_build(args, source, Path(directory), output, qpdf, validator)
    except subprocess.CalledProcessError as error:
        executable = Path(error.cmd[0]).name
        detail = (error.stderr or "").strip()
        if "Traceback (most recent call last):" in detail:
            detail = detail.splitlines()[-1]
        if "\nstack traceback:" in detail:
            detail = detail.split("\nstack traceback:", 1)[0].replace(str(ASSETS) + os.sep, "")
        message = f"{executable} exited with status {error.returncode}."
        if detail:
            message += "\n" + detail
        parser.exit(1, f"Typesetting failed: {message}\n")
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Typesetting failed: {error}\n")


def check_pages(expected, actual):
    if actual != expected:
        raise ValueError(f"Expected {expected} page(s), rendered {actual}. "
                         "Adjust the source grouping, images or page geometry.")


def complete_build(args, source, work, output, qpdf, validator):
    args.design = AuthoringInputs(work, workspace_root=args.workspace_root)
    args.design.resolve(source)
    for path in args.table_csv:
        args.design.track(path)
    if args.quality:
        from publication_checks import digest, publish_previews, publish_report, verify
        source_hash = digest(source)
    phase = "render"
    keep_attempted = False
    validation = None
    try:
        candidate, engine = render(args, source, work)
        args.design.verify_inputs()
        phase = "verification"
        if qpdf:
            page_count = int(run([qpdf, "--show-npages", candidate], capture_output=True).stdout)
            check_pages(args.expect_pages, page_count)
        if validator:
            validation, raw = verify_ua(candidate, validator)
            (work / "verapdf-ua1.json").write_text(raw, encoding="utf-8")
            if args.quality:
                publish_new(work / "verapdf-ua1.json", args.validator_report)
        if args.quality:
            report = verify(args, source, work, candidate, engine, run, tool, ast_nodes, meta_text, validation)
            if engine == "weasyprint" and args.workspace_root:
                report["tools"][engine] = args.weasy_version
            if args.expect_pages:
                check_pages(args.expect_pages, report["pages"])
            if source_hash != report["source_sha256"] or source_hash != digest(source):
                raise ValueError("The manuscript changed during the build. Repeat the checks with a stable source.")
            args.design.verify_inputs()
            publish_previews(work, args.preview_dir)
            if report["status"] == "checks-failed":
                publish_report(report, work, args.report)
                raise ValueError(f"Publication checks failed. Review {args.report}.")
        phase = "publish"
        if args.quality:
            publish_report(report, work, args.report)
        try:
            if args.keep_work:
                keep_attempted = True
                shutil.copytree(work, args.keep_work)
            publish_new(candidate, output)
        except OSError:
            if args.quality:
                args.report.unlink()
            raise
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        if args.quality and not args.report.exists():
            description = (error.stderr or str(error)) if isinstance(error, subprocess.CalledProcessError) else str(error)
            publish_report({"schema": 1, "status": "incomplete", "phase": phase, "error": description,
                            "source": str(source), "source_sha256": source_hash,
                            "output": str(output), "visual_review": {"status": "not-performed"}},
                           work, args.report)
        if args.keep_work and not keep_attempted:
            try:
                shutil.copytree(work, args.keep_work)
            except OSError as work_error:
                print(f"Could not retain the work directory: {work_error}", file=sys.stderr)
        raise
    print(f"{output} ({engine})")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--workspace-weasy"]:
        workspace_weasy(Path(sys.argv[2]), sys.argv[3:])
    else:
        main()
