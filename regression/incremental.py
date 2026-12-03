"""Exercise compression eligibility through the CLI using only Python and qpdf."""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parent
FIXTURES = ROOT / "specialist" / "fixtures"
SCRIPT = ROOT.parent / "scripts" / "compression_candidates.py"


def append_revision(source, destination, replacements=None):
    data = source.read_bytes()
    previous = int(re.search(rb"startxref\s+(\d+)\s+%%EOF\s*\Z", data)[1])
    qpdf_objects = json.loads(subprocess.check_output(
        ["qpdf", "--json=2", "--json-key=qpdf", "--json-stream-data=none", source], timeout=30
    ))["qpdf"][1]
    trailer = qpdf_objects["trailer"]["value"]
    new_object = trailer["/Size"]
    objects = {**(replacements or {}), new_object: b"<< /Producer (Regression revision) >>"}

    updated = bytearray(data + b"\n")
    offsets = []
    for number, content in sorted(objects.items()):
        offsets.append((number, len(updated)))
        updated.extend(f"{number} 0 obj\n".encode() + content + b"\nendobj\n")
    xref = len(updated)
    updated.extend(b"xref\n")
    for number, offset in offsets:
        updated.extend(f"{number} 1\n{offset:010d} 00000 n \n".encode())
    updated.extend(
        f"trailer\n<< /Size {new_object + 1} /Root {trailer['/Root']} "
        f"/Info {new_object} 0 R /Prev {previous} >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    destination.write_bytes(updated)


def compare(source, expect=None):
    source_bytes = source.read_bytes()
    output = source.with_suffix(".candidates")
    result = subprocess.run(
        [sys.executable, SCRIPT, source, output, "--keep-version"],
        capture_output=True, text=True, timeout=120,
    )
    if expect is None:
        passed = result.returncode == 0 and (output / "qpdf-preserve.pdf").is_file()
    else:
        passed = result.returncode == 1 and expect in result.stderr and not output.exists()
    if not passed or source.read_bytes() != source_bytes:
        raise RuntimeError(f"{source.name}: unexpected result\n{result.stdout}{result.stderr}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    results = []

    def case(name, operation):
        if not shutil.which("qpdf"):
            results.append(dict(name=name, status="skip", detail="qpdf is required"))
            return
        try:
            with tempfile.TemporaryDirectory() as work:
                operation(Path(work))
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            results.append(dict(name=name, status="fail", detail=str(error)))
        else:
            results.append(dict(name=name, status="pass", detail="compression eligibility verified"))

    def unsigned_source(work):
        source = work / "unsigned-xref-stream.pdf"
        subprocess.run(["qpdf", "--object-streams=generate", FIXTURES / "table.pdf", source],
                       check=True, timeout=30)
        return source

    def incremental(work):
        first = work / "unsigned-incremental.pdf"
        append_revision(unsigned_source(work), first)
        second = work / "unsigned-twice-incremental.pdf"
        append_revision(first, second)
        compare(second)

    signed = FIXTURES / "signed.pdf"

    def hidden_signature(work):
        hidden = work / "signature-in-prior-revision.pdf"
        # These are the catalog, form graph and signature objects in signed.pdf.
        replacements = dict.fromkeys(range(9, 14), b"null")
        replacements[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
        append_revision(signed, hidden, replacements)
        compare(hidden, "Earlier PDF revision (1 back): Signature or document timestamp structure found")

    def attachment(work):
        attached = work / "unsigned-with-embedded-pdf.pdf"
        subprocess.run(["qpdf", "--stream-data=uncompress", unsigned_source(work), "--add-attachment",
                        signed, "--", attached], check=True, timeout=30)
        if b"/ByteRange" not in attached.read_bytes():
            raise RuntimeError("The PDF attachment must be stored uncompressed for this check.")
        compare(attached)

    def linearized(work, signed_source):
        source = signed if signed_source else unsigned_source(work)
        result = work / "linearized.pdf"
        subprocess.run(["qpdf", "--linearize", source, result], check=True, timeout=30)
        compare(result, "Signature or document timestamp" if signed_source else None)

    case("unsigned-twice-incremental.pdf", incremental)
    case("signature-in-prior-revision.pdf", hidden_signature)
    case("unsigned-with-embedded-pdf.pdf", attachment)
    case("unsigned-xref-stream-linearized.pdf", lambda work: linearized(work, False))
    case("signed-linearized.pdf", lambda work: linearized(work, True))
    if args.json:
        print(json.dumps(results, indent=2))
    else:
        for row in results:
            print(f"{row['status'].upper()} {row['name']}: {row['detail']}")
    if any(row["status"] == "fail" for row in results):
        return 1
    return 2 if any(row["status"] == "skip" for row in results) else 0


if __name__ == "__main__":
    sys.exit(main())
