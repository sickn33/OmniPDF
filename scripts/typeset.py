"""Typeset Markdown, HTML or Typst to a fresh tagged PDF."""
import argparse
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from publish_pdf import publish_new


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
    "letter": ("us-letter", "Letter", "11in"),
    "legal": ("us-legal", "Legal", "14in"),
}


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


def run(command, **kwargs):
    if not kwargs.get("capture_output"):
        kwargs["stderr"] = subprocess.PIPE
    result = subprocess.run(command, check=True, text=True, encoding="utf-8", **kwargs)
    if result.stderr:
        print(result.stderr.strip(), file=sys.stderr)
    return result


def tool(name):
    executable = shutil.which(os.environ.get("OMNIPDF_" + name.upper(), name))
    if not executable:
        raise ValueError(f"{name} is required for this route and could not be located.")
    return executable


def weasy_environment():
    env = os.environ.copy()
    if sys.platform == "darwin" and "DYLD_FALLBACK_LIBRARY_PATH" not in env:
        brew = shutil.which("brew")
        if brew:
            prefix = run([brew, "--prefix"], capture_output=True).stdout.strip()
            env["DYLD_FALLBACK_LIBRARY_PATH"] = str(Path(prefix) / "lib")
    return env


def verify_ua(pdf, validator):
    result = subprocess.run([validator, "--format", "json", "--flavour", "ua1", pdf],
                            capture_output=True, text=True, encoding="utf-8")
    try:
        jobs = json.loads(result.stdout)["report"]["jobs"]
    except (ValueError, KeyError) as error:
        detail = result.stderr.strip()
        raise ValueError(f"veraPDF did not return a readable report (status {result.returncode}): {detail}") from error
    if len(jobs) == 1 and len(jobs[0].get("validationResult", [])) == 1:
        report = jobs[0]["validationResult"][0]
        if report["compliant"] and result.returncode == 0:
            return
        failures = report.get("details", {}).get("ruleSummaries", [])
        detail = "\n".join(f"  {item['clause']} test {item['testNumber']}: {item['description']}"
                           for item in failures if item["ruleStatus"] == "FAILED")
        raise ValueError("veraPDF rejected the PDF/UA-1 candidate. " + report["statement"] + "\n" + detail)
    raise ValueError("veraPDF returned no PDF/UA-1 validation result.")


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
    doc = json.loads(run([pandoc, "--from", "markdown+smart", "--to", "json", source],
                         capture_output=True).stdout)
    meta = doc["meta"]
    title = args.title or meta_text(meta.get("title")).strip()
    if not title:
        title = next((meta_text(block["c"][2]).strip() for block in doc["blocks"]
                      if block["t"] == "Header" and block["c"][0] == 1), "") or source.stem
    language = args.lang or meta_text(meta.get("lang")) or "en"
    match = LANGUAGE.fullmatch(language)
    if not match:
        raise ValueError(f"Unsupported language tag {language!r}. Use e.g. en, it, ar or zh-Hans.")
    primary, part, suffix = match.groups()
    region = suffix or (part if part and (len(part) == 2 or part.isdigit()) else None)
    if args.title:
        meta["title"] = {"t": "MetaInlines", "c": [{"t": "Str", "c": title}]}
    for key in ("bibliography", "csl"):
        field = meta.get(key)
        if not field:
            continue
        values = field["c"] if field["t"] == "MetaList" else [field]
        for value in values:
            reference = meta_text(value).strip()
            local = source.parent / reference
            if reference and local.is_file():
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
        "omni-paper": PAPER_SIZES[args.paper][0] if args.paper else None,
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
        "omni-one-column": article and (args.one_column or has_wide_table(doc["blocks"])),
    }
    for key, condition in profile_flags.items():
        meta.pop(key, None)
        if condition:
            meta[key] = {"t": "MetaBool", "c": True}
    if not meta.get("title") and not any(
        item["t"] == "Header" and item["c"][0] == 1 for item in doc["blocks"]
    ):
        meta["title"] = meta["pagetitle"]
    return json.dumps(doc, ensure_ascii=False)


def has_wide_table(node):
    if isinstance(node, dict):
        if node.get("t") == "Table" and len(node["c"][2]) >= 8:
            return True
        return has_wide_table(list(node.values()))
    if isinstance(node, list):
        return any(has_wide_table(item) for item in node)
    return False


def typst_available():
    executable = shutil.which(os.environ.get("OMNIPDF_TYPST", "typst"))
    if not executable:
        return None
    version = run([executable, "--version"], capture_output=True).stdout
    number = re.search(r"typst (\d+)\.(\d+)", version)
    return executable if number and tuple(map(int, number.groups())) >= (0, 15) else None


class HtmlMath(HTMLParser):
    def handle_starttag(self, tag, attrs):
        if tag in {"math", "mjx-container"}:
            raise ValueError("WeasyPrint cannot render live HTML mathematics. Supply a pre-rendered SVG with alternative text.")


def render_markdown(args, source, intermediate, engine):
    pandoc = tool("pandoc")
    ast = markdown_metadata(args, source, pandoc)
    work = intermediate.parent
    command = [pandoc, "--from", "json", "--standalone", "--output", intermediate,
               "--resource-path", str(source.parent), "--lua-filter", ASSETS / "authoring.lua"]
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
            command += ["--bibliography", path.resolve(strict=True)]
    if args.csl:
        command += ["--csl", args.csl.resolve(strict=True)]
    # Pandoc resolve relative bibliography and assets against the manuscript.
    run(command, input=ast, cwd=work if engine == "typst" else source.parent)


def paper_stylesheet(work, profile, paper):
    _, size, height = PAPER_SIZES[paper]
    portrait = ("", " portrait") if profile in {"book", "report"} else (f" {profile}",)
    rules = [f"@page{name} {{ size: {size}; }}" for name in portrait]
    wide_page = {"thesis": "thesis-wide", "large-print": "large-print-wide"}.get(profile, "wide")
    rules.append(f"@page {wide_page} {{ size: {size} landscape; }}")
    if profile == "thesis":
        rules.append(f".omni-thesis {{ --thesis-paper-height: {height}; }}")
    stylesheet = work / "paper.css"
    stylesheet.write_text("\n".join(rules), encoding="utf-8")
    return stylesheet


def render(args, source, work):
    verify_bundled_fonts()
    markdown = source.suffix.lower() in MARKDOWN
    native_typst = source.suffix.lower() == ".typ"
    if not markdown and not native_typst and source.suffix.lower() not in HTML:
        raise ValueError("Choose a Markdown, HTML or Typst source.")
    supports_typst = args.profile in TYPST_PROFILES
    if markdown and args.profile == "scientific-article" and (args.engine == "weasyprint" or args.css):
        raise ValueError("The scientific-article profile requires Typst. Select --engine typst without --css.")
    if not markdown and args.profile not in {"report", "book"}:
        raise ValueError(f"The {args.profile} profile accepts Markdown. Set layout in native HTML or Typst sources.")
    if args.one_column and (not markdown or args.profile != "scientific-article"):
        raise ValueError("--one-column requires a Markdown scientific-article.")
    if args.paper and not markdown:
        raise ValueError("--paper requires Markdown. Set page dimensions in the native source.")
    if args.paper and args.profile in {"slides", "poster"}:
        raise ValueError(f"The {args.profile} profile has a fixed page size.")
    typst = typst_available() if (args.engine != "weasyprint" and supports_typst and not args.css
                                  and (markdown or native_typst)) else None
    engine = args.engine
    if engine == "auto":
        article = markdown and args.profile == "scientific-article"
        engine = "typst" if typst or native_typst or article else "weasyprint"
    if engine == "typst" and not supports_typst:
        raise ValueError(f"The {args.profile} profile requires WeasyPrint. Select --engine weasyprint.")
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
        intermediate = work / ("work.typ" if engine == "typst" else "work.html")
        render_markdown(args, source, intermediate, engine)
    else:
        intermediate = source
    if engine == "typst":
        command = [typst, "compile", "--font-path", ASSETS / "fonts"]
        if markdown:
            command.append("--ignore-system-fonts")
        if args.pdf_ua:
            command += ["--pdf-standard", "ua-1"]
        run([*command, intermediate, candidate])
    else:
        if not markdown:
            HtmlMath().feed(source.read_text(encoding="utf-8"))
        command = [tool("weasyprint"), "--base-url", source.parent.as_uri() + "/",
                   "--stylesheet", ASSETS / "print.css"]
        if markdown:
            command.append("--presentational-hints")
        if args.profile == "book":
            command += ["--stylesheet", ASSETS / "book.css"]
        elif args.profile != "report":
            command += ["--stylesheet", ASSETS / "typeset-profiles.css"]
        if args.paper:
            command += ["--stylesheet", paper_stylesheet(work, args.profile, args.paper)]
        if args.running_head:
            command += ["--stylesheet", ASSETS / "running-head.css"]
        if args.css:
            command += ["--stylesheet", args.css.resolve(strict=True)]
        command += ["--pdf-variant", "pdf/ua-1"] if args.pdf_ua else ["--pdf-tags"]
        run([*command, intermediate, candidate], env=weasy_environment())
    return candidate, engine


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--engine", choices=("auto", "typst", "weasyprint"), default="auto")
    parser.add_argument("--profile", choices=PROFILES, default="report",
                        help="Set the layout for a Markdown manuscript")
    parser.add_argument("--lang")
    parser.add_argument("--title")
    parser.add_argument("--toc", action="store_true")
    parser.add_argument("--toc-depth", type=int, choices=range(1, 7), default=6)
    parser.add_argument("--running-head", action="store_true")
    parser.add_argument("--one-column", action="store_true", help="Use one body column for a scientific article")
    parser.add_argument("--paper", type=str.lower, choices=PAPER_SIZES,
                        help="Override the paper size for a Markdown print profile")
    parser.add_argument("--pdf-ua", action="store_true",
                        help="Request PDF/UA-1 and fail unless veraPDF passes the final bytes")
    parser.add_argument("--validator", help="Path to veraPDF (defaults to OMNIPDF_VERAPDF or PATH)")
    parser.add_argument("--css", type=Path, help="Layer an additional CSS stylesheet with WeasyPrint")
    parser.add_argument("--citeproc", action="store_true", help="Use citeproc for inline references")
    parser.add_argument("--bibliography", type=Path, action="append")
    parser.add_argument("--csl", type=Path)
    args = parser.parse_args()
    try:
        source = args.source.resolve(strict=True)
        output = args.output.absolute()
        if output.suffix.lower() != ".pdf":
            raise ValueError("The output must have a .pdf extension.")
        if output.exists() or output.is_symlink():
            raise ValueError(f"Output already exists: {output}")
        if args.validator and not args.pdf_ua:
            raise ValueError("--validator is used with --pdf-ua.")
        validator = (args.validator or tool("verapdf")) if args.pdf_ua else None
        with tempfile.TemporaryDirectory(prefix=".omnipdf-", dir=output.parent) as directory:
            candidate, engine = render(args, source, Path(directory))
            if validator:
                verify_ua(candidate, validator)
            publish_new(candidate, output)
        print(f"{output} ({engine})")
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


if __name__ == "__main__":
    main()
