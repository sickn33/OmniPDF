"""Measure structural compression alternatives for an unsigned, unencrypted PDF.

Candidates still require separate fidelity checks. Uses qpdf and optionally PyMuPDF.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import math
import os
from pathlib import Path
import sys

from qpdf_json import qpdf_executable
from rewrite_pdf import DEFAULT_TIMEOUT_SECONDS, check_rewrite_eligibility, run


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
    executable = qpdf_executable()

    def structural_candidate(mode):
        dest = directory / f"qpdf-{mode}.pdf"
        command = [executable, f"--object-streams={mode}", "--recompress-flate",
                   "--compression-level=9", source, dest]
        if attempt_candidate(command, dest, args.timeout_seconds):
            return dest

    with ThreadPoolExecutor(max_workers=2) as pool:
        candidates.extend(path for path in pool.map(structural_candidate, modes) if path)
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
