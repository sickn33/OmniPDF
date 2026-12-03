"""Read-only inventory of a PDF's current revision. Requires PyMuPDF."""
import argparse
import getpass
import json
import os
import subprocess
import sys
from pathlib import Path


def text_evidence(page, image_info):
    import pymupdf

    image_areas = [pymupdf.Rect(image["bbox"]) for image in image_info]
    painted = nonpainting = hidden_on_image = 0
    for span in page.get_texttrace():
        count = len(span["chars"])
        if span["type"] == 3 or span.get("opacity") == 0:
            nonpainting += count
            bounds = pymupdf.Rect(span["bbox"])
            if any(bounds.intersects(area) for area in image_areas):
                hidden_on_image += count
        else:
            painted += count
    return {
        "painted_glyph_events": painted,
        "nonpainting_glyph_events": nonpainting,
        "nonpainting_glyph_events_in_spans_overlapping_images": hidden_on_image,
        "possible_ocr_overlay": bool(hidden_on_image),
    }


def signature_widget(document, field, page_number):
    # A widget may inherit its value from a parent field.
    xref = field.xref
    seen = set()
    while xref not in seen:
        seen.add(xref)
        kind, _ = document.xref_get_key(xref, "V")
        if kind != "null":
            break
        kind, parent = document.xref_get_key(xref, "Parent")
        if kind != "xref":
            break
        xref = int(parent.split()[0])
    kind, _ = document.xref_get_key(xref, "V")
    _, subfilter = document.xref_get_key(xref, "V/SubFilter")
    return {
        "field": field.field_name,
        "physical_page": page_number,
        "value_present": kind != "null",
        "subfilter": None if subfilter == "null" else subfilter,
        "byte_range_present": document.xref_get_key(xref, "V/ByteRange")[0] == "array",
    }


def inspect(path, password_fd=None, *, password_stdin=False):
    import pymupdf

    with pymupdf.open(path) as document:
        if not document.is_pdf:
            raise ValueError("Expected PDF input")
        needs_password = bool(document.needs_pass)
        encrypted = document.xref_get_key(-1, "Encrypt")[0] != "null"
        if needs_password:
            if password_stdin:
                try:
                    supplied = sys.stdin.buffer.readline().decode("utf-8").rstrip("\r\n")
                except UnicodeDecodeError:
                    raise ValueError("Expected a UTF-8 password line on stdin") from None
            elif password_fd is not None:
                with os.fdopen(os.dup(password_fd), "r", encoding="utf-8") as secret:
                    supplied = secret.readline().rstrip("\r\n")
            elif sys.stdin.isatty():
                supplied = getpass.getpass("PDF password: ")
            else:
                return {
                    "inspection_status": "password_required", "encrypted": True,
                    "opening_password_required": True,
                    "next_step": "Use an interactive terminal or provide the opening password on a protected --password-stdin pipe.",
                }
            if not document.authenticate(supplied):
                raise ValueError("PDF authentication failed")
        catalog = document.pdf_catalog()
        meta = document.metadata
        signatures = []
        pages = []
        for page in document:
            widgets = list(page.widgets())
            number = page.number + 1
            signatures.extend(signature_widget(document, field, number) for field in widgets
                              if field.field_type == pymupdf.PDF_WIDGET_TYPE_SIGNATURE)
            images = page.get_image_info()
            pages.append({
                "physical_page": number,
                "page_label": page.get_label(),
                "rotation_degrees": page.rotation,
                "media_box_pt": list(page.mediabox),
                "crop_box_pt": list(page.cropbox),
                "trim_box_pt": list(page.trimbox),
                "bleed_box_pt": list(page.bleedbox),
                "text_characters": len(page.get_text().strip()),
                "text_rendering": text_evidence(page, images),
                "displayed_image_count": len(images),
                "widget_types": [field.field_type_string for field in widgets],
                "annotations": sum(1 for _ in page.annots()),
                "links": len(page.get_links()),
            })
        return {
            "inspection_status": "complete",
            "pdf_version": meta["format"].split()[-1],
            "encrypted": encrypted,
            "opening_password_required": needs_password,
            "encryption_method": meta.get("encryption"),
            "structure_tree_present": document.xref_get_key(catalog, "StructTreeRoot")[0] != "null",
            "marked_as_tagged": document.xref_get_key(catalog, "MarkInfo/Marked") == ("bool", "true"),
            "xfa_present": document.xref_get_key(catalog, "AcroForm/XFA")[0] != "null",
            "page_count": len(document),
            "outline_entries": len(document.get_toc()),
            "embedded_files": document.embfile_count(),
            "signature_flags": document.get_sigflags(),
            "signature_widgets": signatures,
            "document_permission_entries": [name for name in ("DocMDP", "UR", "UR3")
                                            if document.xref_get_key(catalog, "Perms/" + name)[0] != "null"],
            "signature_scope": "Page widgets and catalog permissions in the current revision. Use pdfsig or pyHanko to verify signatures and inspect revision history before rewriting.",
            "text_scope": "Text counts describe painting instructions. Hidden text overlapping images is consistent with OCR. Text origin and final visibility require visual review.",
            "pages": pages,
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    secret = parser.add_mutually_exclusive_group()
    secret.add_argument("--password-stdin", action="store_true", help="read one UTF-8 password line from stdin")
    secret.add_argument("--password-fd", type=int, help="read one UTF-8 password line from an inherited file descriptor")
    args = parser.parse_args()
    if os.name == "nt" and args.password_fd not in (None, 0):
        parser.error("Inherited password descriptors above stdin require POSIX. Use --password-stdin on Windows.")
    try:
        report = inspect(args.input, args.password_fd, password_stdin=args.password_stdin)
        print(json.dumps(report, indent=2))
        if report["inspection_status"] == "password_required":
            sys.exit(2)
    except ModuleNotFoundError as error:
        if error.name != "pymupdf":
            parser.exit(1, f"PyMuPDF could not load dependency {error.name} in {sys.executable}.\n")
        from pymupdf_runtime import find_pymupdf
        candidate = find_pymupdf(skip_current=True)
        if candidate:
            command = [candidate, str(Path(__file__).resolve()), *sys.argv[1:]]
            try:
                if os.name == "nt":
                    sys.exit(subprocess.call(command, stdin=sys.stdin, stdout=sys.stdout, stderr=sys.stderr))
                os.execv(candidate, command)
            except OSError as launch_error:
                parser.exit(1, f"Could not start the alternate PyMuPDF interpreter: {launch_error}\n")
        parser.exit(2, f"PyMuPDF is missing in {sys.executable} and the alternate interpreters checked. "
                       "Use a Python environment with pymupdf, or use pdfinfo -box for page geometry.\n")
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"Could not inspect PDF: {error}\n")
