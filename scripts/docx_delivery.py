"""Pair a genuinely editable Word file with a checked PDF export."""

import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from publication_checks import digest
from publish_pdf import publish_new


def run(*args):
    try:
        return subprocess.run(args, capture_output=True, check=True, encoding="utf-8", timeout=180).stdout
    except subprocess.CalledProcessError as error:
        raise ValueError(f"{Path(args[0]).name} failed: {error.stderr.strip()}") from error


def paragraphs(container):
    yield from container.paragraphs
    for table in container.tables:
        seen = set()
        for row in table.rows:
            for cell in row.cells:
                if cell._tc not in seen:
                    seen.add(cell._tc)
                    yield from paragraphs(cell)


def split_run(document, needle):
    from docx.oxml.ns import qn
    from docx.text.run import Run

    hits = [run for paragraph in paragraphs(document) for run in paragraph.runs if needle in run.text]
    if not needle or len(hits) != 1 or hits[0].text.count(needle) != 1:
        raise ValueError(f"Expected a single contiguous Word run for {needle!r}.")
    run = hits[0]
    content = run.text
    start = content.index(needle)
    end = start + len(needle)
    ranges = ((0, start), (start, end), (end, len(content)))
    chunks = [deepcopy(run._r) for _ in ranges]
    for chunk in chunks:
        chunk.clear_content()
    textual = set(run._r.xpath("w:br | w:cr | w:noBreakHyphen | w:ptab | w:t | w:tab"))
    offset = 0
    for node in run._r:
        if node is run._r.rPr:
            continue
        text = str(node) if node in textual else ""
        if not text:
            if start < offset < end:
                raise ValueError("A Word review selection cannot cross an embedded object or control. "
                                 "Select text on either side separately.")
            chunks[0 if offset <= start else 2].append(deepcopy(node))
            continue
        for chunk, (low, high) in zip(chunks, ranges):
            left, right = max(low, offset), min(high, offset + len(text))
            if left >= right:
                continue
            piece = deepcopy(node)
            if node.tag == qn("w:t"):
                piece.text = text[left - offset:right - offset]
                if piece.text != piece.text.strip():
                    piece.set(qn("xml:space"), "preserve")
            chunk.append(piece)
        offset += len(text)
    for chunk in chunks:
        if any(node.tag != qn("w:rPr") for node in chunk):
            run._r.addprevious(chunk)
    run._r.getparent().remove(run._r)
    return Run(chunks[1], run._parent)


def review_docx(document, edits, comments, author):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.text.run import Run

    for needle, note in comments:
        document.add_comment(split_run(document, needle), text=note, author=author)
    ids = [int(node.get(qn("w:id"))) for node in document._element.xpath(".//w:ins|.//w:del")
           if (node.get(qn("w:id")) or "").isdigit()]
    current = max(ids, default=0) + 1
    owned = set()
    for old, new in edits:
        selected = split_run(document, old)
        current_run = selected._r
        for tag, text in (("del", old), ("ins", new)):
            revision = OxmlElement(f"w:{tag}")
            revision.set(qn("w:id"), str(current))
            revision.set(qn("w:author"), author)
            owned.add(str(current))
            current += 1
            copied = deepcopy(current_run)
            if tag == "del":
                for child in copied.xpath("./w:t"):
                    child.tag = qn("w:delText")
            else:
                Run(copied, selected._parent).text = text
            revision.append(copied)
            current_run.addprevious(revision)
        current_run.getparent().remove(current_run)
    return owned


def accept_owned(document, owned):
    from docx.oxml.ns import qn

    for node in document._element.xpath(".//w:ins|.//w:del"):
        if node.get(qn("w:id")) not in owned:
            continue
        if node.tag == qn("w:ins"):
            for child in list(node):
                node.addprevious(child)
        node.getparent().remove(node)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("docx", type=Path)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--reference-doc", type=Path)
    parser.add_argument("--comment", action="append", nargs=2, default=[], metavar=("TEXT", "COMMENT"))
    parser.add_argument("--replace", action="append", nargs=2, default=[], metavar=("OLD", "NEW"))
    parser.add_argument("--author", default="Editorial Review")
    parser.add_argument("--expect-text", action="append", default=[])
    args = parser.parse_args()
    try:
        from docx import Document
        if args.docx.suffix.lower() != ".docx" or args.pdf.suffix.lower() != ".pdf":
            raise ValueError("The two destinations must end in .docx and .pdf.")
        if any(path.exists() or path.is_symlink() for path in (args.docx, args.pdf)):
            raise ValueError("Choose fresh PDF and Word destinations.")
        with tempfile.TemporaryDirectory(dir=args.docx.parent) as temp:
            work = Path(temp).resolve()
            source = args.source.resolve(strict=True)
            manuscript = work / "input.docx"
            if source.suffix.lower() == ".docx":
                if args.reference_doc:
                    raise ValueError("A reference Word style document applies to Markdown input.")
                shutil.copyfile(source, manuscript)
            else:
                command = ["pandoc", "-f", "markdown", "-t", "docx", source, "-o", manuscript,
                           "--resource-path", str(source.parent)]
                if args.reference_doc:
                    command.extend(("--reference-doc", args.reference_doc.resolve(strict=True)))
                run(*command)
            document = Document(manuscript)
            body = list(paragraphs(document))
            if not any(paragraph.text.strip() for paragraph in body):
                raise ValueError("The Word export needs editable body text.")
            owned = review_docx(document, args.replace, args.comment, args.author)
            emitted = work / "editable.docx"
            document.save(emitted)
            accept_owned(document, owned)
            render = work / "candidate.docx"
            document.save(render)
            office = os.environ.get("OMNIPDF_SOFFICE", "soffice")
            run(office, "-env:UserInstallation=" + (work / "lo-profile").as_uri(), "--headless", "--convert-to",
                "pdf", "--outdir", work, render)
            candidate = work / "candidate.pdf"
            text = " ".join(run("pdftotext", candidate, "-").split())
            requested = args.expect_text + [new for _, new in args.replace if new]
            if not text or any(" ".join(phrase.split()) not in text for phrase in requested):
                raise ValueError("The PDF export did not preserve the requested editable-text anchors.")
            run("qpdf", "--check", candidate)
            publish_new(emitted, args.docx)
            try:
                publish_new(candidate, args.pdf)
            except OSError:
                args.docx.unlink()
                raise
            print(json.dumps({"status": "exported", "docx_sha256": digest(args.docx), "pdf_sha256": digest(args.pdf),
                              "checked_anchors": len(requested), "tracked_changes": len(owned),
                              "comments_added": len(args.comment)}, indent=2))
    except ImportError as error:
        parser.exit(1, f"Word delivery requires python-docx 1.2 or newer: {error}\n")
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Word delivery: {error}\n")


if __name__ == "__main__":
    main()
