"""Measure structural compression alternatives for an unsigned, unencrypted PDF.

Candidates still require separate fidelity checks. Uses qpdf and optionally PyMuPDF.
"""
import argparse
import json
import math
import mmap
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from qpdf_json import qpdf_executable


REVISION_END = re.compile(
    rb"(?<![^\r\n])[ \t]*startxref[\x00\t\n\f\r ]+([0-9]{1,20})"
    rb"[\x00\t\n\f\r ]+%%EOF[ \t]*(?:\r\n?|\n|\Z)"
)
PDF_WHITESPACE = re.compile(rb"[\x00\t\n\f\r ]*")
MAX_REVISIONS = 64
MAX_HISTORY_BYTES = 1024 ** 3


DEFAULT_TIMEOUT_SECONDS = 120


def run(args, timeout=DEFAULT_TIMEOUT_SECONDS):
    try:
        return subprocess.run(args, capture_output=True, encoding="utf-8", errors="replace", timeout=timeout,
                              env={**os.environ, "LC_ALL": "C"})
    except subprocess.TimeoutExpired as error:
        operation = next((arg for arg in args[1:] if isinstance(arg, str) and arg.startswith("--")), "rewrite")
        raise TimeoutError(f"{Path(args[0]).name} {operation} exceeded {timeout:g}s. "
                           "Use --timeout-seconds for a different per-command limit.") from error


def attempt_candidate(command, destination, timeout):
    try:
        result = run(command, timeout)
    except TimeoutError as error:
        reason = str(error)
    else:
        if result.returncode == 0:
            return True
        reason = result.stderr.strip() or f"exit status {result.returncode}"
    if destination.exists():
        destination.unlink()
    print(f"Skipped {destination.name}: {reason}", file=sys.stderr)
    return False


def inspect_revision(source, timeout=DEFAULT_TIMEOUT_SECONDS):
    qpdf = qpdf_executable()
    encrypted = run([qpdf, "--is-encrypted", source], timeout)
    if encrypted.returncode == 0:
        raise ValueError("Encrypted input: use its specific protection workflow.")
    if encrypted.returncode != 2:
        raise ValueError(f"Unable to determine encryption status: {encrypted.stderr.strip() or 'qpdf probe failed'}.")

    check = run([qpdf, "--suppress-recovery", "--check", source], timeout)
    if check.returncode != 0:
        detail = check.stderr.strip() or f"qpdf exited with status {check.returncode}"
        raise ValueError(f"Input requires inspection before optimization: {detail}")

    result = run([qpdf, "--suppress-recovery", "--json=2", "--json-key=encrypt", "--json-key=qpdf",
                  "--json-stream-data=none", source], timeout)
    if result.returncode != 0:
        detail = result.stderr.strip() or f"qpdf exited with status {result.returncode}"
        raise ValueError(f"Unable to inspect PDF signature structures: {detail}")

    try:
        data = json.loads(result.stdout)
        metadata, objects = data["qpdf"]
        trailer = objects["trailer"]["value"]
        if (metadata["jsonversion"] != 2 or data["encrypt"]["encrypted"] is not False
                or not isinstance(trailer, dict) or "/Root" not in trailer
                or "/Encrypt" in trailer):
            raise ValueError("unexpected PDF structure or ambiguous encryption status")
    except (ValueError, KeyError, TypeError) as error:
        raise ValueError(f"Unable to establish unsigned, unencrypted input: {error}") from error

    # Inspect dictionaries in the active xref, including inline and compressed objects.
    # JSON encodes PDF strings separately from names and omits stream contents.
    pending = list(objects.values())
    while pending:
        value = pending.pop()
        if isinstance(value, dict):
            if (value.get("/Type") in ("/Sig", "/DocTimeStamp") or "/ByteRange" in value
                    or (value.get("/FT") == "/Sig" and value.get("/V") is not None)
                    or any(value.get(key) is not None for key in ("/DocMDP", "/UR", "/UR3"))):
                raise ValueError("Signature or document timestamp structure found: preserve the original PDF.")
            if "/XFA" in value:
                raise ValueError("Signature status unknown for an XFA form: inspect before rewriting.")
            pending.extend(value.values())
        elif isinstance(value, list):
            pending.extend(value)

    if "/Prev" not in trailer:
        return None
    previous = trailer["/Prev"]
    if type(previous) is not int or previous <= 0:
        raise ValueError("Ambiguous /Prev in PDF trailer: inspect before rewriting.")
    return previous


def historical_boundary(data, xref, before):
    boundary = None
    for match in REVISION_END.finditer(data, xref + 1, before):
        if int(match[1]) == xref:
            if boundary is not None:
                raise ValueError("Multiple PDF revision boundaries match /Prev.")
            boundary = (match.start(), match.end())
    if boundary is None:
        raise ValueError("Unable to match /Prev to an earlier PDF revision.")
    return boundary


def check_rewrite_eligibility(source, timeout=DEFAULT_TIMEOUT_SECONDS):
    previous = inspect_revision(source, timeout)
    if previous is None:
        return
    with source.open("rb") as original, mmap.mmap(original.fileno(), 0, access=mmap.ACCESS_READ) as data:
        final = next((match for match in REVISION_END.finditer(data, max(0, len(data) - 4096))
                      if PDF_WHITESPACE.fullmatch(data, match.end())), None)
        if final is None or not 0 < int(final[1]) < final.start():
            raise ValueError("Unable to identify the final PDF revision boundary.")
        xref, marker = int(final[1]), final.start()
        current = source
        history_bytes = 0
        # A valid earlier revision can contain signatures missing from the current xref.
        # Keep one private scratch prefix at a time and verify it without repair.
        with tempfile.TemporaryDirectory(prefix="omnipdf-revision-") as directory:
            prefix = Path(directory) / "revision.pdf"
            for distance in range(1, MAX_REVISIONS + 1):
                if previous is None:
                    return
                if xref < previous < marker:
                    # The first xref of a linearized PDF can link forward within its revision.
                    result = run([qpdf_executable(), "--suppress-recovery", "--check-linearization", current], timeout)
                    if result.returncode == 0 and result.stdout.rstrip().endswith(": no linearization errors"):
                        return
                if previous >= xref:
                    raise ValueError("Unable to verify the PDF cross-reference chain.")
                if distance == MAX_REVISIONS:
                    raise ValueError("Too many PDF revisions to inspect automatically.")
                marker, end = historical_boundary(data, previous, xref)
                history_bytes += end
                if history_bytes > MAX_HISTORY_BYTES:
                    raise ValueError("PDF revision history is too large to inspect automatically.")
                with prefix.open("wb") as file:
                    for start in range(0, end, 1024 * 1024):
                        file.write(data[start:min(start + 1024 * 1024, end)])
                current, xref = prefix, previous
                try:
                    previous = inspect_revision(prefix, timeout)
                except ValueError as error:
                    raise ValueError(f"Earlier PDF revision ({distance} back): {error}") from error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("new_directory", type=Path)
    parser.add_argument("--keep-version", action="store_true", help="skip object stream generation")
    parser.add_argument("--python", help="additional Python interpreter to probe for PyMuPDF")
    parser.add_argument("--timeout-seconds", type=float, default=DEFAULT_TIMEOUT_SECONDS,
                        help="maximum seconds for each document-tool subprocess (default: 120)")
    args = parser.parse_args()
    if not math.isfinite(args.timeout_seconds) or args.timeout_seconds <= 0:
        parser.error("--timeout-seconds must be positive and finite")
    source = args.input.resolve(strict=True)
    try:
        check_rewrite_eligibility(source, args.timeout_seconds)
    except ValueError as error:
        parser.exit(1, f"{error}\n")
    directory = args.new_directory.resolve()
    directory.mkdir(exist_ok=False)
    candidates = [source]
    modes = ["preserve"] if args.keep_version else ["preserve", "generate"]
    for mode in modes:
        dest = directory / f"qpdf-{mode}.pdf"
        command = [qpdf_executable(), f"--object-streams={mode}", "--recompress-flate",
                   "--compression-level=9", source, dest]
        if attempt_candidate(command, dest, args.timeout_seconds):
            candidates.append(dest)
    if not args.keep_version:
        dest = directory / "mupdf.pdf"
        program = ("import sys,pymupdf\nwith pymupdf.open(sys.argv[1]) as doc:\n"
                   "    doc.save(sys.argv[2], garbage=4, deflate=True, use_objstms=1)")
        from pymupdf_runtime import find_pymupdf
        executable = find_pymupdf(args.python)
        if executable:
            if attempt_candidate([executable, "-c", program, source, dest], dest, args.timeout_seconds):
                candidates.append(dest)
        else:
            print("PyMuPDF unavailable in probed interpreters.", file=sys.stderr)
    if len(candidates) == 1:
        parser.exit(1, "No compression candidate was produced. See the tool diagnostics above.\n")
    if os.name == "nt":
        sys.stdout.reconfigure(encoding="utf-8")
    for path in sorted(candidates, key=lambda p: p.stat().st_size):
        print(f"{path.stat().st_size}\t{path}")


if __name__ == "__main__":
    try:
        main()
    except OSError as error:
        sys.exit(str(error))
