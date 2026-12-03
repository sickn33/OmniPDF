"""Encrypt an unsigned local PDF with distinct opening/owner passwords and AES-256."""
import argparse
import getpass
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import warnings

from compression_candidates import check_rewrite_eligibility
from publish_pdf import publish_new
from qpdf_json import qpdf_executable


def passwords(from_stdin):
    if from_stdin:
        payload = sys.stdin.buffer.read(8193)
        if len(payload) > 8192:
            raise ValueError("Secret input exceeds 8192 bytes.")
        try:
            values = json.loads(payload.decode("utf-8"))
        except (ValueError, UnicodeError):
            raise ValueError("Expected UTF-8 JSON with opening and owner passwords.") from None
        if not isinstance(values, dict) or set(values) != {"opening", "owner"}:
            raise ValueError("Expected exactly the JSON keys opening and owner.")
        opening, owner = values["opening"], values["owner"]
    else:
        if not sys.stdin.isatty():
            raise ValueError("A terminal or a protected --passwords-stdin pipe is required.")
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            opening = getpass.getpass("Opening password: ")
            owner = getpass.getpass("Owner password: ")
    for value in (opening, owner):
        if not isinstance(value, str) or not value:
            raise ValueError("Both passwords must be nonempty strings.")
        if any(c in value for c in "\r\n\0") or len(value.encode("utf-8")) > 127:
            raise ValueError("Use at most 127 UTF-8 bytes and no line breaks or NUL.")
    if opening == owner:
        raise ValueError("The opening and owner passwords must differ.")
    return opening, owner


def qpdf(arguments):
    if any(any(c in item for c in "\r\n\0") for item in arguments):
        raise ValueError("A filename or argument contains a newline or NUL.")
    # Keep secrets and backend diagnostics (which can echo unsupported options) off argv/logs.
    return subprocess.run([qpdf_executable(), "@-"], input=("\n".join(arguments) + "\n").encode("utf-8"),
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=120)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--passwords-stdin", action="store_true",
                        help="read one JSON object from a trusted secret provider")
    args = parser.parse_args()
    source = args.source.resolve(strict=True)
    if args.output.exists() or args.output.is_symlink():
        parser.exit(1, "Destination already exists. Supply a new path.\n")
    check_rewrite_eligibility(source)
    opening, owner = passwords(args.passwords_stdin)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as temp:
        candidate = str(Path(temp).resolve() / "encrypted.pdf")
        result = qpdf([str(source), "--encrypt", "--user-password=" + opening,
                       "--owner-password=" + owner, "--bits=256", "--", candidate])
        if result.returncode:
            raise ValueError("Encryption failed. Check source, output directory and qpdf >= 11.7.")
        if qpdf(["--requires-password", candidate]).returncode != 0:
            raise ValueError("The candidate does not require an opening password.")
        for secret, role in [(opening, "userpasswordmatched"), (owner, "ownerpasswordmatched")]:
            result = qpdf(["--password=" + secret, "--json=2", "--json-key=encrypt", candidate])
            if result.returncode:
                raise ValueError("Credential verification failed.")
            info = json.loads(result.stdout)["encrypt"]
            parameters = info["parameters"]
            if (not info["encrypted"] or not info[role] or info["userpasswordmatched"] == info["ownerpasswordmatched"]
                    or parameters["bits"] != 256 or parameters["streammethod"] != "AESv3"
                    or parameters["stringmethod"] != "AESv3"):
                raise ValueError("The encryption method or credential roles failed verification.")
        if qpdf(["--password=" + opening, "--check", candidate]).returncode:
            raise ValueError("The encrypted output failed qpdf validation.")
        publish_new(Path(candidate), args.output)
    print("Verified AES-256, password-required opening and both credential roles.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, EOFError, ValueError, KeyError, getpass.GetPassWarning, subprocess.TimeoutExpired) as error:
        sys.exit(f"Could not encrypt PDF: {error}")
