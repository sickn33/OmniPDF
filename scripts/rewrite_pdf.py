"""Inspect active and historical PDF revisions before a full rewrite."""
import argparse
import json
import mmap
import os
from pathlib import Path
import re
import subprocess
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
        raise ValueError(f"Input requires inspection before a full rewrite: {detail}")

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
    parser.add_argument("input", type=Path, nargs="+")
    parser.add_argument("--json", action="store_true", help="emit the result for each source")
    args = parser.parse_args()
    outcomes = []
    for path in args.input:
        try:
            check_rewrite_eligibility(path)
        except (ValueError, OSError) as error:
            outcomes.append({"source": str(path), "status": "incompatible", "reason": str(error)})
        else:
            outcomes.append({"source": str(path), "status": "eligible", "signature_status": "unsigned"})
    if args.json:
        print(json.dumps(outcomes, indent=2))
    else:
        for result in outcomes:
            print(f"{result['source']}: {result.get('reason', 'unsigned and eligible for a full rewrite')}")
    return int(any(result["status"] == "incompatible" for result in outcomes))


if __name__ == "__main__":
    raise SystemExit(main())
